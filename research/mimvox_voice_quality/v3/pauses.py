"""V3 pause study. Run with the analysis venv after V3-D has been synthesized."""
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
from scipy.stats import wasserstein_distance

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "mimvox/engine/src"))
sys.path.insert(0, str(HERE.parent / "analysis"))
from analyze import vad  # noqa: E402
from mimvox_engine import vi_prosody as vp  # noqa: E402

SR = 44100


def load(p, sr=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def chunks(folder):
    return [sf.read(p, dtype="float32")[0] for p in sorted(folder.glob("chunk*.wav"))]


def inserted_samples(c, last):
    """The exact digital zeros the engine appended: 200 or 480 ms."""
    if last:
        return 0
    zeros = len(c) - (np.flatnonzero(c)[-1] + 1)
    return next((SR * ms // 1000 for ms in (480, 200) if zeros >= SR * ms // 1000), 0)


def edge_ms(c):
    """(leading, trailing) quiet of one chunk, by the controller's own threshold."""
    runs = vp._speech_runs(c, SR)
    return round(runs[0][0] * 1000 / SR), round((len(c) - runs[-1][1]) * 1000 / SR)


def pauses(x):
    runs = vp._speech_runs(x, SR)
    return [(a[1] / SR, b[0] / SR) for a, b in zip(runs, runs[1:])]


def main():
    mau = load(ROOT / "sample_file/mau.mp3")
    ref = vp.silences_ms(mau, SR)

    v2c, dc = chunks(HERE / "chunks_v2"), chunks(HERE / "chunks_d")
    joins, raw = [], []
    ins = [inserted_samples(c, i == len(v2c) - 1) for i, c in enumerate(v2c)]
    for c, n in zip(v2c, ins):
        raw.append(c[: len(c) - n])
    for i in range(len(raw) - 1):
        trail, lead = edge_ms(raw[i])[1], edge_ms(raw[i + 1])[0]
        added = round(ins[i] * 1000 / SR)
        joins.append({"join": i + 1, "model_trailing_ms": trail, "inserted_ms": added, "model_leading_ms": lead,
                      "total_ms": trail + added + lead})

    v2 = np.concatenate(v2c)
    d = np.concatenate(dc)
    have = vp.silences_ms(v2, SR)
    p90 = int(np.percentile(ref, 90))
    out = {
        "V1": load(HERE.parent / "baseline/A0_clone_output.mp3"),
        "V2": v2,
        "V3-A": np.concatenate(raw),
        "V3-B": vp.reshape_pauses(v2, SR, [min(p, p90) for p in have]),
        "V3-C": vp.reshape_pauses(v2, SR, vp.pace_targets(have, ref)),
        "V3-D": d,
    }
    out["V3-Final"] = vp.reshape_pauses(d, SR, vp.pace_targets(vp.silences_ms(d, SR), ref))

    def measure(x, sr_x):
        y = x if sr_x == SR else x
        p = vp.silences_ms(y, SR)
        x16 = np.interp(np.arange(0, len(y) / SR, 1 / 16000), np.arange(len(y)) / SR, y).astype(np.float64)
        speech = sum(b - a for a, b in vad(x16))
        dur = len(y) / SR
        return {"duration_s": round(dur, 2), "pauses_ms": p, "count": len(p), "per_min": round(60 * len(p) / dur, 1),
                "mean_ms": round(float(np.mean(p))), "median_ms": round(float(np.median(p))),
                "max_ms": max(p), "std_ms": round(float(np.std(p))),
                "silero_speech_s": round(speech, 2), "speech_ratio": round(speech / dur, 3),
                "energy": float(np.sum(np.square(y, dtype=np.float64))),
                "distance_to_reference_ms": round(float(wasserstein_distance(p, ref)), 1)}

    res = {"reference": measure(mau, SR)}
    res.update({k: measure(v, SR) for k, v in out.items()})
    for k, src in (("V3-A", "V2"), ("V3-B", "V2"), ("V3-C", "V2"), ("V3-Final", "V3-D")):
        res[k]["energy_kept_vs_source"] = round(res[k]["energy"] / res[src]["energy"], 4)
        res[k]["silero_speech_change_s"] = round(res[k]["silero_speech_s"] - res[src]["silero_speech_s"], 2)

    words = json.loads((HERE.parent / "analysis/words_mau.json").read_text(encoding="utf-8"))["words"]
    kinds = {"sentence": [], "phrase": [], "between_words": []}
    for a, b in pauses(mau):
        i = max((j for j, w in enumerate(words) if w["start"] < a), default=0)
        w, nxt = words[i]["w"], words[min(i + 1, len(words) - 1)]["w"]
        ms = round((b - a) * 1000)
        if w[-1:] in ".?!" or (nxt[:1].isupper() and nxt != "Tết"):
            kinds["sentence"].append(ms)
        elif w[-1:] in ",;:" or w.lower() in ("ạ", "nha", "ơi", "luôn", "á"):
            kinds["phrase"].append(ms)
        else:
            kinds["between_words"].append(ms)

    for v in res.values():
        v.pop("energy")
    (HERE / "pause_analysis.json").write_text(json.dumps(
        {"method": "pauses = gaps >=150 ms under (p95 frame level - 35 dB); speech time checked with Silero VAD",
         "v2_joins": joins, "reference_by_kind_ms": kinds, "variants": res}, indent=1, ensure_ascii=False),
        encoding="utf-8")
    with (HERE / "pause_timeline.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["version", "index", "start_s", "end_s", "duration_ms"])
        for name, x in [("reference", mau), *out.items()]:
            for i, (a, b) in enumerate(pauses(x), 1):
                w.writerow([name, i, f"{a:.3f}", f"{b:.3f}", round((b - a) * 1000)])

    items = [("reference", mau), *out.items()]
    fig, ax = plt.subplots(len(items), 1, figsize=(18, 1.7 * len(items)), sharex=True, sharey=True)
    for a, (name, x) in zip(ax, items):
        a.plot(np.arange(0, len(x), 20) / SR, x[::20], lw=0.3)
        for s, e in pauses(x):
            a.axvspan(s, e, color="red", alpha=0.3)
            a.text(s, 0.75, f"{(e - s) * 1000:.0f}", fontsize=6)
        a.set_title(f"{name}  ({len(x) / SR:.1f}s; red = pause, ms)", fontsize=9)
    fig.tight_layout()
    fig.savefig(HERE / "waveform_comparison.png", dpi=110)

    for name, x in out.items():
        if name != "V1":
            sf.write(HERE / f"{name}.wav", x, SR, subtype="PCM_16")
    shutil.copy(HERE / "V3-Final.wav", HERE / "clone_output_v3.wav")
    for dst in (HERE / "clone_output_v3.mp3", ROOT / "sample_file/clone_output_v3.mp3"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(HERE / "clone_output_v3.wav"), "-b:a", "192k",
                        str(dst)], check=True)
    shutil.copy(HERE / "clone_output_v3.wav", ROOT / "sample_file/clone_output_v3.wav")

    print(json.dumps(joins))
    print("ref kinds", {k: (len(v), int(np.median(v)) if v else None) for k, v in kinds.items()})
    for k, v in res.items():
        print(k, {a: b for a, b in v.items() if a != "pauses_ms"}, v["pauses_ms"])


if __name__ == "__main__":
    main()
