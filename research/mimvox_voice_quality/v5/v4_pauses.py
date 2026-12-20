import difflib, json, re, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "v3"))
from pauses import ROOT, SR, load

def low(x, thr=-34.0, min_ms=200):
    hop = SR // 100; n = len(x) // hop
    db = 20*np.log10(np.sqrt(np.mean(x[:n*hop].reshape(n, hop).astype(np.float64)**2, axis=1))+1e-12)
    q = np.concatenate([[False], db < thr, [False]]); d = np.diff(q.astype(int))
    return [(a/100, b/100) for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)) if (b-a)*10 >= min_ms and a > 0 and b < n]

if __name__ == "__main__":
    x = load(ROOT/"sample_file/clone_output_v4.mp3")
    w = json.loads(Path("words_v4.json").read_text(encoding="utf-8"))["words"]
    for a, b in low(x):
        before = [q["w"] for q in w if q["end"] <= a+0.12][-3:]; after = [q["w"] for q in w if q["start"] >= b-0.12][:2]
        print(f"{a:6.2f}-{b:6.2f} {round((b-a)*1000):4d}  {' '.join(before)} | {' '.join(after)}")
    for name, p in (("mau", "mau.mp3"), ("v4", "clone_output_v4.mp3")):
        y = load(ROOT/"sample_file"/p); words = json.loads((Path("../analysis/words_mau.json") if name=="mau" else Path("words_v4.json")).read_text(encoding="utf-8"))["words"]
        ps = low(y); dur = len(y)/SR; pt = sum(b-a for a,b in ps)
        print(name, "syl", len(words), "rate", round(len(words)/dur,2), "artic", round(len(words)/(dur-pt),2), "pauses>=200", len(ps))
        for s in (0,13,20,33,36):
            e=s+2; k=sum(s<=q["start"]<e for q in words); print("   window",s,e,k/2, end="")
        print()
