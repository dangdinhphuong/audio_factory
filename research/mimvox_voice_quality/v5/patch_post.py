from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_post.py"); s = p.read_text(encoding="utf-8")
def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (a, s.count(a))
    s = s.replace(a, b)
a = s.index("def find_pauses("); b = s.index("def trim_edges(")
s = s[:a] + '''def find_pauses(
    x: np.ndarray, sr: int, cfg: PostConfig, joins: list[float] | tuple = ()
) -> list[tuple[float, float]]:
    """(start, end) seconds of the pauses inside ``x``. A chunk join counts however short its silence is."""
    db = frame_db(x, sr)
    return [
        (a / 100, b / 100)
        for a, b in _spans(db < cfg.silence_db)
        if a > 0
        and b < len(db)
        and ((b - a) * 10 >= cfg.min_pause_ms or any(a / 100 - 0.05 <= t <= b / 100 + 0.05 for t in joins))
    ]


''' + s[b:]
sub('    pauses = find_pauses(x, sr, cfg)\n    if len(kinds)', '    pauses = find_pauses(x, sr, cfg, joins)\n    if len(kinds)')
p.write_text(s, encoding="utf-8", newline="\n")
