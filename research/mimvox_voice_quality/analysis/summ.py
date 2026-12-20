import json, re
d = json.load(open("../reports/ab/audio_metrics.json", encoding="utf-8"))
norm = lambda t: re.sub(r"[^\w\s]", " ", t.lower()).split()
ref = norm(" ".join(s["text"] for s in json.load(open("../benchmarks/bench.json", encoding="utf-8"))["variants"]["A0"]["segments"]))
def wer(h):
    r = list(range(len(h) + 1))
    for i, a in enumerate(ref, 1):
        p, r[0] = r[0], i
        for j, b in enumerate(h, 1):
            p, r[j] = r[j], min(r[j] + 1, r[j - 1] + 1, p + (a != b))
    return r[-1] / len(ref)
for k, m in d.items():
    w = "" if k == "mau" else f"wer={wer(norm(json.load(open(f'w_{k}.json', encoding='utf-8'))['text'])):.3f}"
    print(k, f"cos={m['speaker_cosine_to_reference']:.3f} ltas={m['ltas_distance_db']:.2f} f0med={m['f0_median_hz']:.0f} f0std_st={m['f0_semitones_re_median']['std']:.2f} range={m['energy_range_p95_p5_db']:.1f} syl/s={m.get('speaking_rate_syl_per_s',0):.2f} artic={m.get('articulation_rate_syl_per_s',0):.2f} rate_std={m['local_rate_3s_window']['std']:.2f} pauses/min={m['pause_per_min']:.1f} pmean={m['pause_s'].get('mean',0):.2f} pstd={m['pause_s'].get('std',0):.2f}", w)
for k in "A0 A1 A2 F16".split():
    print(k, json.load(open(f"w_{k}.json", encoding="utf-8"))["text"])
