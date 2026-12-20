"""Build and measure V5 from already rendered chunks. Analysis venv; needs render_chunks.py to have run.

usage: build_v5.py            (writes outputs/voice_v5/)
"""
import csv
import difflib
import json
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pyloudnorm
import pyworld
import soundfile as sf
from scipy.stats import wasserstein_distance

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "outputs/voice_v5"
sys.path.insert(0, str(ROOT / "mimvox/engine/src"))
sys.path.insert(0, str(HERE.parent / "analysis"))
from analyze import embedding  # noqa: E402
from mimvox_engine import vi_post as post  # noqa: E402
from mimvox_engine import vi_prosody as vp  # noqa: E402

SR = 44100
ENGINE_PY = r"E:\mimvox_data\runtime\engine\.venv\Scripts\python.exe"
ROOM_TONE_DB = -12.0  # relative to V4's bed
CFG = post.PostConfig()
TMP = Path(tempfile.mkdtemp())
SCRIPT = vp.prepare_text((ROOT / "sample_file/van_ban_doc.txt").read_text(encoding="utf-8").strip())


def load(p, sr=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def transcribe(named):
    """{name: audio} -> {name: [(word, start, end)]} with the engine's Whisper."""
    args = []
    for name, x in named.items():
        sf.write(TMP / f"{name}.wav", x, SR, subtype="FLOAT")
        args += [str(TMP / f"{name}.wav"), str(TMP / f"{name}.json")]
    subprocess.run([ENGINE_PY, "-I", str(HERE.parent / "analysis/words.py"), *args], check=True, capture_output=True)
    return {n: [(w["w"], w["start"], w["end"]) for w in
                json.loads((TMP / f"{n}.json").read_text(encoding="utf-8"))["words"]] for n in named}


def tokens(text):
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


def word_errors(words):
    ref, hyp = tokens(SCRIPT), tokens(" ".join(w for w, _, _ in words))
    ops = difflib.SequenceMatcher(None, ref, hyp, autojunk=False).get_opcodes()
    miss = sum(max(i2 - i1 - (j2 - j1), 0) for t, i1, i2, j1, j2 in ops if t != "equal")
    extra = sum(max(j2 - j1 - (i2 - i1), 0) for t, i1, i2, j1, j2 in ops if t != "equal")
    changed = sum(min(i2 - i1, j2 - j1) for t, i1, i2, j1, j2 in ops if t == "replace")
    return {"missing": miss, "extra": extra, "changed": changed,
            "diffs": [f"{' '.join(ref[i1:i2])}→{' '.join(hyp[j1:j2])}" for t, i1, i2, j1, j2 in ops if t != "equal"]}


def punctuation(words):
    """The script's punctuation after each transcribed word."""
    script = SCRIPT.split()
    a = [" ".join(tokens(w)) for w in script]
    b = [" ".join(tokens(w)) for w, _, _ in words]
    marks = [""] * len(words)
    for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            marks[block.b + k] = script[block.a + k][-1] if script[block.a + k][-1] in ".,?!;:" else ""
    return marks


def around(words, a, b):
    """Index of the last word before the pause (a, b)."""
    mid = (a + b) / 2
    return max((i for i, (_, s, e) in enumerate(words) if (s + e) / 2 < mid), default=0)


def kinds_of(pauses, words):
    marks, out = punctuation(words), []
    for a, b in pauses:
        i = around(words, a, b)
        nxt = " ".join(tokens(" ".join(w for w, _, _ in words[i + 1:i + 3])))
        kind = {".": "sentence", "?": "question", "!": "exclamation", ",": "comma", ";": "comma",
                ":": "comma", "": "phrase"}[marks[i]]
        if marks[i] and nxt.startswith(("nhưng", "xong rồi", "còn ", "cho nên", "thế nên")):
            kind = "transition"
        out.append(kind)
    return out


def quiet_spans(x, min_ms=150):
    return post.find_pauses(x, SR, post.PostConfig(min_pause_ms=min_ms))


def level(x, a, b):
    part = x[int(a * SR):int(b * SR)].astype(np.float64)
    return float(20 * np.log10(np.sqrt(np.mean(part ** 2)) + 1e-12))


def chunk_files(folder):
    return [sf.read(p, dtype="float32")[0] for p in sorted(folder.glob("chunk*.wav"))]


def at_sr(folder):
    out = []
    for p in sorted(folder.glob("chunk*.wav")):
        out.append(load(p))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mau = load(ROOT / "sample_file/mau.mp3")
    v4 = load(ROOT / "sample_file/clone_output_v4.mp3")
    meter = pyloudnorm.Meter(SR)
    lufs = meter.integrated_loudness(v4.astype(np.float64))
    render = json.loads((HERE / "render.json").read_text(encoding="utf-8"))

    def levelled(x):
        gain = 10 ** ((lufs - meter.integrated_loudness(x.astype(np.float64))) / 20)
        return (x * min(gain, 0.89 / np.abs(x).max())).astype(np.float32)

    sources = {"d": at_sr(HERE.parent / "v3/chunks_d")}
    for most in render["configs"]:
        sources[most] = at_sr(HERE / f"chunks_{most}")
    bases = {k: post.concatenate(v, SR, CFG) for k, v in sources.items()}
    bases = {k: (levelled(x), joins) for k, (x, joins) in bases.items()}
    words = transcribe({**{k: x for k, (x, _) in bases.items()}, "v4": v4, "mau": mau})

    def build(key, attenuate_breath, crossfade):
        t0 = time.perf_counter()
        x, joins = bases[key]
        cfg = post.PostConfig(crossfade_ms=10 if crossfade else 0)
        breaths = []
        if attenuate_breath:  # first, so the pauses are shaped on the quieter signal
            breaths = post.find_breaths(x, SR, cfg)
            x = post.attenuate(x, SR, breaths, cfg)
        pauses = post.find_pauses(x, SR, cfg, joins)
        y, log = post.shape_pauses(x, SR, kinds_of(pauses, words[key]), joins, cfg)
        y = vp.add_room_tone(y, SR, mau, gain_db=ROOM_TONE_DB)
        return y, log, breaths, time.perf_counter() - t0

    # chunk-size study: the same processing on each size
    study = {}
    for most, info in render["configs"].items():
        y, log, breaths, _ = build(most, True, True)
        w = transcribe({"tmp": y})["tmp"]
        err = word_errors(w)
        spans = [(b - a) * 1000 for a, b in quiet_spans(y)]
        study[most] = {"chunks": len(info["chunks"]), "render_s": info["render_s"], "rtf": info["rtf"],
                       "peak_ram_gb": info["peak_ram_gb"], **{k: err[k] for k in ("missing", "extra", "changed")},
                       "speaker_cosine": round(float(embedding(load_16k(y)) @ embedding(load_16k(mau))), 3),
                       "pause_distance_ms": round(float(wasserstein_distance(
                           spans, [(b - a) * 1000 for a, b in quiet_spans(mau)])), 1)}
        print("chunk", most, study[most])
    # fewest word errors first, then closest voice and pauses
    best_size = min(study, key=lambda k: (study[k]["missing"] + study[k]["extra"], study[k]["changed"],
                                          -study[k]["speaker_cosine"] + study[k]["pause_distance_ms"] / 2000))

    variants = {"A": build("d", False, False), "B": build("d", True, True), "C": build(best_size, True, True)}
    for name, (y, *_rest) in variants.items():
        sf.write(OUT / f"clone_output_v5_{name}.wav", y, SR, subtype="PCM_16")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / f"clone_output_v5_{name}.wav"),
                        "-b:a", "192k", str(OUT / f"clone_output_v5_{name}.mp3")], check=True)
    files = {"Original": mau, "V4": v4, **{f"V5-{k}": load(OUT / f"clone_output_v5_{k}.wav") for k in "ABC"}}
    wf = {"Original": words["mau"], "V4": words["v4"],
          **transcribe({f"V5-{k}": files[f"V5-{k}"] for k in "ABC"})}

    metrics, f0s = {}, {}
    mau_emb = embedding(load_16k(mau))
    breath_rows = []
    for name, x in files.items():
        w = wf[name]
        spans = quiet_spans(x)
        ms = [round((b - a) * 1000) for a, b in spans]
        dur = len(x) / SR
        silent = sum(ms) / 1000
        x16 = load_16k(x)
        f0, t = pyworld.harvest(x16, 16000, f0_floor=75, f0_ceil=600, frame_period=10)
        v = f0[f0 > 0]
        med = float(np.median(v))
        f0s[name] = (t, np.where(f0 > 0, f0, np.nan), med)
        marks = punctuation(w) if name != "Original" else [m[-1] if m[-1] in ".?!" else "" for m, _, _ in w]
        ends = []
        for a, b in spans:
            if marks[around(w, a, b)] in (".", "?", "!"):
                tail = f0[(t > a - 0.35) & (t <= a) & (f0 > 0)]
                if len(tail) > 6:
                    ends.append(12 * np.log2(np.median(tail[-4:]) / np.median(tail[:4])))
        breaths = post.find_breaths(x, SR, CFG)
        breath_rows += [{"version": name, **{k: round(v, 3) if isinstance(v, float) else v for k, v in b.items()}}
                        for b in breaths]
        high = [b for b in breaths if b["confidence"] == "high"]
        err = word_errors(w) if name != "Original" else None
        metrics[name] = {
            "duration_s": round(dur, 2), "speaking_rate_syl_s": round(len(w) / dur, 2),
            "articulation_rate_syl_s": round(len(w) / (dur - silent), 2), "pause_count": len(ms),
            "mean_pause_ms": round(float(np.mean(ms))), "median_pause_ms": round(float(np.median(ms))),
            "p90_pause_ms": round(float(np.percentile(ms, 90))), "p95_pause_ms": round(float(np.percentile(ms, 95))),
            "max_pause_ms": max(ms), "pauses_over_420": sum(m > 420 for m in ms),
            "pauses_over_550": sum(m > 550 for m in ms), "silence_ratio": round(silent / dur, 3),
            "breaths_high_confidence": len(high), "breaths_all_candidates": len(breaths),
            "breath_mean_s": round(float(np.mean([b["end"] - b["start"] for b in high])), 2) if high else None,
            "breath_mean_db": round(float(np.mean([b["level_db"] for b in high])), 1) if high else None,
            "f0_median_hz": round(med), "f0_std_semitones": round(float(np.std(12 * np.log2(v / med))), 2),
            "f0_p10_hz": round(float(np.percentile(v, 10))), "f0_p90_hz": round(float(np.percentile(v, 90))),
            "sentence_end_slope_semitones": round(float(np.median(ends)), 2) if ends else None,
            "lufs": round(float(meter.integrated_loudness(x.astype(np.float64))), 1),
            "peak": round(float(np.abs(x).max()), 3),
            "max_sample_step": round(float(np.abs(np.diff(x)).max()), 3),
            "speaker_cosine": round(float(embedding(x16) @ mau_emb), 3),
            "word_errors": err,
        }
    post_s = {k: round(v[3], 1) for k, v in variants.items()}
    base_render = 818.2  # server log: the V3-D render that V4, V5-A and V5-B reuse
    for k in "ABC":
        info = render["configs"][best_size] if k == "C" else None
        metrics[f"V5-{k}"].update(
            render_s=info["render_s"] if info else base_render, rtf=info["rtf"] if info else round(base_render / 45.2, 1),
            peak_ram_gb=info["peak_ram_gb"] if info else 6.75, post_s=post_s[k])

    # pauses: V4 against the engine's own output (V3-D) and V5-B, matched by the preceding word
    raw_d = np.concatenate(at_sr(HERE.parent / "v3/chunks_d"))
    wd = transcribe({"raw": raw_d})["raw"]

    def by_word(x, w):
        out = {}
        for a, b in quiet_spans(x):
            i = around(w, a, b)
            out[" ".join(tokens(" ".join(q for q, _, _ in w[max(0, i - 2):i + 1])))] = (a, b)
        return out

    engine, five = by_word(raw_d, wd), by_word(files["V5-B"], wf["V5-B"])
    ms = lambda s: round((s[1] - s[0]) * 1000) if s else ""
    with (OUT / "pause_analysis_v4.csv").open("w", newline="", encoding="utf-8-sig") as f:
        c = csv.writer(f)
        c.writerow(["start_s", "end_s", "v4_ms", "words_before", "engine_output_ms", "v5b_ms",
                    "v4_level_db", "engine_level_db"])
        for key, s in by_word(v4, words["v4"]).items():
            e = engine.get(key)
            c.writerow([round(s[0], 2), round(s[1], 2), ms(s), key, ms(e), ms(five.get(key)),
                        round(level(v4, *s), 1), round(level(raw_d, *e), 1) if e else ""])
    with (OUT / "pause_analysis_v5.csv").open("w", newline="", encoding="utf-8-sig") as f:
        c = csv.writer(f)
        c.writerow(["version", "start_s", "end_s", "kind", "chunk_join", "before_ms", "target_ms", "after_ms"])
        for k, (_, log, _, _) in variants.items():
            c.writerows([[f"V5-{k}", r["start"], r["end"], r["kind"], r["join"], r["before_ms"], r["target_ms"],
                          r["after_ms"]] for r in log])
    with (OUT / "breath_analysis.csv").open("w", newline="", encoding="utf-8-sig") as f:
        c = csv.DictWriter(f, ["version", "start", "end", "level_db", "centroid_hz", "confidence"])
        c.writeheader()
        c.writerows(breath_rows)
    with (OUT / "chunk_boundary_analysis.csv").open("w", newline="", encoding="utf-8-sig") as f:
        c = csv.writer(f)
        c.writerow(["source", "join", "trailing_quiet_ms", "inserted_zeros_ms", "leading_quiet_ms", "total_ms"])
        for source, folder in (("V2", HERE.parent / "v3/chunks_v2"), ("V3-D_used_by_V4", HERE.parent / "v3/chunks_d"),
                               (f"V5-C_{best_size}", HERE / f"chunks_{best_size}")):
            parts = at_sr(folder)
            for i, (p, q) in enumerate(zip(parts, parts[1:]), 1):
                zeros = len(p) - (np.flatnonzero(p)[-1] + 1)
                zeros = next((SR * m // 1000 for m in (480, 200) if zeros >= SR * m // 1000 - 50), 0)
                body = p[:len(p) - zeros]
                loud_p = np.flatnonzero(post.frame_db(body, SR) >= CFG.silence_db)
                loud_q = np.flatnonzero(post.frame_db(q, SR) >= CFG.silence_db)
                tail, lead = len(body) * 1000 // SR - (loud_p[-1] + 1) * 10, loud_q[0] * 10
                ins = zeros * 1000 // SR
                c.writerow([source, i, int(tail), int(ins), int(lead), int(tail + ins + lead)])

    positions = [3.5, 9.5, 15.5, 24.5, 32.9, 35.5]
    breath_check = []
    for p in positions:
        s = next((s for s in quiet_spans(v4) if s[0] - 0.2 <= p <= s[1] + 0.2), None)
        key = next((k for k, v in by_word(v4, words["v4"]).items() if v == s), None)
        e = engine.get(key)
        breath_check.append({"at_s": p, "v4_pause_ms": ms(s), "v4_level_db": round(level(v4, *s), 1) if s else None,
                             "engine_level_db": round(level(raw_d, *e), 1) if e else None,
                             "detected_breath_in_v4": any(r["version"] == "V4" and r["start"] - 0.2 <= p <= r["end"] + 0.2
                                                          for r in breath_rows)})

    (OUT / "audio_metrics.json").write_text(json.dumps(
        {"metrics": metrics, "chunk_study": study, "chosen_chunk_syllables": int(best_size),
         "v4_reported_breath_positions": breath_check}, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "voice_profile_v5.json").write_text(json.dumps(
        {"post": asdict(CFG), "room_tone_db_vs_v4": ROOM_TONE_DB, "chunk_syllables": int(best_size),
         "speed": 1.0}, indent=1), encoding="utf-8")

    fig, ax = plt.subplots(len(files), 1, figsize=(18, 2 * len(files)), sharex=True, sharey=True)
    for a, (name, x) in zip(ax, files.items()):
        a.plot(np.arange(0, len(x), 20) / SR, x[::20], lw=0.3)
        for s, e in quiet_spans(x):
            a.axvspan(s, e, color="red", alpha=0.3)
            a.text(s, a.get_ylim()[1] * 0.6, f"{(e - s) * 1000:.0f}", fontsize=6)
        a.set_title(f"{name} (red: <-34 dBFS for >=150 ms)", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "waveform_comparison.png", dpi=110)
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.hist([[min((b - a) * 1000, 899) for a, b in quiet_spans(x)] for x in files.values()],
            bins=range(150, 901, 75), label=list(files))
    ax.set_xlabel("pause (ms)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "pause_distribution.png", dpi=110)
    fig, ax = plt.subplots(len(f0s), 1, figsize=(18, 1.8 * len(f0s)), sharex=True, sharey=True)
    for a, (name, (t, f0, med)) in zip(ax, f0s.items()):
        a.plot(t, 12 * np.log2(f0 / med), lw=0.8)
        a.set_title(f"{name}: semitones re median {med:.0f} Hz", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "pitch_comparison.png", dpi=110)
    print(json.dumps(metrics, ensure_ascii=False))
    print("best chunk", best_size, "\nbreath positions", breath_check)


def load_16k(x):
    return np.interp(np.arange(0, len(x) / SR, 1 / 16000), np.arange(len(x)) / SR, x).astype(np.float64)


if __name__ == "__main__":
    main()
