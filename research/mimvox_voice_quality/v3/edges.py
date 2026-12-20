"""How each pause is entered and left: release/attack time and the level inside the pause."""
import sys

import numpy as np

from pauses import SR, load, vp

for path in sys.argv[1:]:
    x = load(path)
    hop = SR // 100
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-9)
    ref = np.percentile(db, 95)
    rows = []
    runs = vp._speech_runs(x, SR)
    for p, q in zip(runs, runs[1:]):
        i, j = p[1] // hop, q[0] // hop
        rel = next((k for k in range(1, 100) if db[i - k] > ref - 12), 100) * 10
        att = next((k for k in range(0, 100) if db[j + k] > ref - 12), 100) * 10
        rows.append((rel, att, float(np.median(db[i:j]) - ref)))
    r = np.array(rows)
    print(f"{path.split('/')[-1]}: pauses={len(r)} release_ms median={np.median(r[:,0]):.0f} "
          f"attack_ms median={np.median(r[:,1]):.0f} level_in_pause_dB median={np.median(r[:,2]):.0f}")
