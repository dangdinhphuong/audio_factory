"""Measure a reference and one or more candidates.

usage: analyze.py OUTDIR label=audio[,words.json] label=audio[,words.json] ...
The first item is the reference. All audio is loudness-normalised to -23 LUFS before
level-dependent measurements, so loudness differences are not read as expression.
"""
import json
import subprocess
import sys
from pathlib import Path

import kaldi_native_fbank as knf
import librosa
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import onnxruntime as ort
import parselmouth
import pyloudnorm
import pyworld
from parselmouth.praat import call

HERE = Path(__file__).resolve().parent
SR = 16000


def load(path, sr=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def vad(x):
    """Silero VAD probability per 32 ms frame -> speech segments in seconds."""
    s = ort.InferenceSession(str(HERE / "models/silero_vad.onnx"), providers=["CPUExecutionProvider"])
    state = np.zeros((2, 1, 128), np.float32)
    ctx = np.zeros(64, np.float32)
    probs = []
    for i in range(0, len(x) - 511, 512):
        chunk = x[i:i + 512].astype(np.float32)
        p, state = s.run(None, {"input": np.concatenate([ctx, chunk])[None],
                                "state": state, "sr": np.array(SR, np.int64)})
        ctx = chunk[-64:]
        probs.append(float(p[0, 0]))
    segs, on = [], None
    for i, p in enumerate(probs + [0.0]):
        t = i * 512 / SR
        if on is None and p >= 0.5:
            on = t
        elif on is not None and p < 0.35:
            segs.append([on, t])
            on = None
    return segs


def embedding(x):
    s = ort.InferenceSession(str(HERE / "models/wespeaker.onnx"), providers=["CPUExecutionProvider"])
    opts = knf.FbankOptions()
    opts.frame_opts.samp_freq = SR
    opts.frame_opts.dither = 0
    opts.frame_opts.window_type = "hamming"
    opts.mel_opts.num_bins = 80
    fb = knf.OnlineFbank(opts)
    fb.accept_waveform(SR, (x * 32768).astype(np.float32).tolist())
    fb.input_finished()
    feats = np.stack([fb.get_frame(i) for i in range(fb.num_frames_ready)])
    feats -= feats.mean(0)
    e = s.run(None, {s.get_inputs()[0].name: feats[None].astype(np.float32)})[0][0]
    return e / np.linalg.norm(e)


def stats(v):
    v = np.asarray(v, float)
    if not len(v):
        return {}
    q = np.percentile(v, [5, 10, 50, 90, 95])
    return {"n": int(len(v)), "mean": float(v.mean()), "std": float(v.std()), "p5": float(q[0]),
            "p10": float(q[1]), "median": float(q[2]), "p90": float(q[3]), "p95": float(q[4])}


def measure(path, words_path):
    x = load(path)
    meter = pyloudnorm.Meter(SR)
    lufs = meter.integrated_loudness(x)
    y = x * 10 ** ((-23 - lufs) / 20)
    segs = vad(x)
    speech = np.concatenate([y[int(a * SR):int(b * SR)] for a, b in segs])
    mask_t = lambda t: np.any([(t >= a) & (t < b) for a, b in segs], axis=0)

    f0, t = pyworld.harvest(x, SR, f0_floor=75, f0_ceil=600, frame_period=10)
    voiced = (f0 > 0) & mask_t(t)
    med = float(np.median(f0[voiced]))
    st = 12 * np.log2(f0[voiced] / med)
    d = np.diff(12 * np.log2(np.where(voiced, f0, np.nan) / med)) / 0.01

    rms = librosa.feature.rms(y=y, frame_length=400, hop_length=160, center=True)[0]
    rt = np.arange(len(rms)) * 0.01
    db = 20 * np.log10(rms[mask_t(rt)] + 1e-9)

    snd = parselmouth.Sound(speech, SR)
    formant = snd.to_formant_burg(maximum_formant=5500)
    ft = formant.ts()
    forms = {f"F{i}": float(np.nanmedian([formant.get_value_at_time(i, a) for a in ft])) for i in (1, 2, 3)}
    harm = snd.to_harmonicity_cc().values
    pp = call(snd, "To PointProcess (periodic, cc)", 75, 600)
    jitter = call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3)
    shimmer = call([snd, pp], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6)
    spec = np.abs(librosa.stft(speech, n_fft=512, hop_length=160))
    cent = librosa.feature.spectral_centroid(S=spec, sr=SR)[0]
    ltas = 20 * np.log10(spec.mean(1) + 1e-9)

    pauses = [b[0] - a[1] for a, b in zip(segs, segs[1:])]
    active = sum(b - a for a, b in segs)
    total = len(x) / SR
    silent = [s for s, e in zip(np.sort(db), db) ][:0]
    noise_db = 20 * np.log10(np.percentile(rms, 2) + 1e-9)
    m = {
        "duration_s": total, "loudness_lufs": float(lufs), "noise_floor_dbfs_at_-23": float(noise_db),
        "snr_est_db": float(np.percentile(db, 75) - noise_db),
        "f0_median_hz": med, "f0_hz": stats(f0[voiced]), "f0_semitones_re_median": stats(st),
        "f0_slope_st_per_s_abs": stats(np.abs(d[np.isfinite(d)])),
        "energy_db": stats(db), "energy_range_p95_p5_db": float(np.percentile(db, 95) - np.percentile(db, 5)),
        "vad_ratio": active / total, "pause_count_ge_100ms": int(sum(p >= 0.1 for p in pauses)),
        "pause_per_min": 60 * sum(p >= 0.1 for p in pauses) / total,
        "pause_s": stats([p for p in pauses if p >= 0.1]),
        "speech_run_s": stats([b - a for a, b in segs]),
        "formants_hz": forms, "hnr_db": float(np.mean(harm[harm > -100])),
        "jitter_local": float(jitter), "shimmer_local": float(shimmer),
        "spectral_centroid_hz": stats(cent),
    }
    series = {"x": y, "t": t, "f0": np.where(voiced, f0, np.nan), "med": med, "rt": rt,
              "db": 20 * np.log10(rms + 1e-9), "pauses": [p for p in pauses if p >= 0.1], "ltas": ltas,
              "emb": embedding(speech)}
    if words_path:
        w = json.loads(Path(words_path).read_text(encoding="utf-8"))["words"]
        dur = [a["end"] - a["start"] for a in w]
        span = sum(dur)
        # Vietnamese: one written word is one syllable.
        m["syllables"] = len(w)
        m["speaking_rate_syl_per_s"] = len(w) / total
        m["articulation_rate_syl_per_s"] = len(w) / active
        m["syllable_s"] = stats(dur)
        rate = []
        for a in np.arange(0, total - 3, 1.0):
            n = sum(a <= q["start"] < a + 3 for q in w)
            rate.append(n / 3)
        m["local_rate_3s_window"] = stats(rate)
        m["mean_word_span_s"] = span / max(len(w), 1)
    return m, series


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    res, ser = {}, {}
    for item in sys.argv[2:]:
        label, rest = item.split("=", 1)
        parts = rest.split(",")
        res[label], ser[label] = measure(parts[0], parts[1] if len(parts) > 1 else None)
    ref = next(iter(res))
    for k in res:
        res[k]["speaker_cosine_to_reference"] = float(ser[k]["emb"] @ ser[ref]["emb"])
        res[k]["ltas_distance_db"] = float(np.mean(np.abs(
            (ser[k]["ltas"] - ser[k]["ltas"].mean()) - (ser[ref]["ltas"] - ser[ref]["ltas"].mean()))))
    # Ceiling for the cosine score: the reference against itself, first half vs second half.
    x = ser[ref]["x"]
    res[ref]["speaker_cosine_between_own_halves"] = float(
        embedding(x[:len(x) // 2]) @ embedding(x[len(x) // 2:]))
    (out / "audio_metrics.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")

    n = len(ser)
    for name, key in (("pitch_comparison", "f0"), ("energy_comparison", "db"), ("waveform_comparison", "x")):
        fig, ax = plt.subplots(n, 1, figsize=(14, 2.6 * n), sharex=True, sharey=True, squeeze=False)
        for a, (label, s) in zip(ax[:, 0], ser.items()):
            if key == "f0":
                a.plot(s["t"], 12 * np.log2(s["f0"] / s["med"]), lw=0.8)
                a.set_ylabel("semitones re median")
            elif key == "db":
                a.plot(s["rt"], s["db"], lw=0.7)
                a.set_ylabel("dB (at -23 LUFS)")
                a.set_ylim(-70, -5)
            else:
                a.plot(np.arange(len(s["x"])) / SR, s["x"], lw=0.3)
            a.set_title(label)
        ax[-1, 0].set_xlabel("seconds")
        fig.tight_layout()
        fig.savefig(out / f"{name}.png", dpi=110)
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(10, 4))
    bins = np.arange(0.1, 1.31, 0.1)
    ax.hist([np.clip(s["pauses"], 0, 1.29) for s in ser.values()], bins=bins, label=list(ser))
    ax.set_xlabel("pause length (s), >=100 ms, Silero VAD")
    ax.set_ylabel("count")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "pause_distribution.png", dpi=110)


if __name__ == "__main__":
    main()
