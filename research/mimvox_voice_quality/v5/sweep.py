"""How far the pause limit can be reached for each removable level (no synthesis, no transcription)."""
from build_v5 import CFG, HERE, SR, at_sr, np, post

x, joins = post.concatenate(at_sr(HERE.parent / "v3/chunks_d"), SR, CFG)
for level in (-50.0, -46.0, -43.0):
    cfg = post.PostConfig(removable_db=level)
    y = post.attenuate(x, SR, post.find_breaths(x, SR, cfg), cfg)
    n = len(post.find_pauses(y, SR, cfg, joins))
    z, log = post.shape_pauses(y, SR, ["sentence"] * n, joins, cfg)
    ms = [round((b - a) * 1000) for a, b in post.find_pauses(z, SR, cfg)]
    print(level, "max", max(ms), "over420", sum(m > 420 for m in ms), ms)
