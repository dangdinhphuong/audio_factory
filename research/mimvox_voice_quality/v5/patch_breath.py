from pathlib import Path
def edit(path, pairs):
    p = Path(path); s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, a
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8", newline="\n")
m = "mimvox/engine/src/mimvox_engine/vi_post.py"
s = Path(m).read_text(encoding="utf-8")
a = s.index("def find_breaths("); b = s.index("def attenuate(")
s = s[:a] + '''def find_breaths(x: np.ndarray, sr: int, cfg: PostConfig) -> list[dict]:
    """Unvoiced, mid-level sound in the core of a pause (``guard_ms`` in from both edges, so no onset or final is
    touched). Word timestamps are not used: a recogniser stretches words over pauses. ``high`` confidence needs a
    spectrum below the hiss of s and x."""
    db = frame_db(x, sr)
    hop, size, guard = sr // 100, sr * 30 // 1000, cfg.guard_ms // 10
    found = []
    for p, q in find_pauses(x, sr, cfg):
        first, last = round(p * 100) + guard, round(q * 100) - guard
        mask = np.zeros(max(0, last - first), bool)
        for i in range(first, last):
            frame = x[i * hop : i * hop + size].astype(np.float64)
            if db[i] > cfg.removable_db - 4 and len(frame) == size and _voiced(frame, sr) < 0.35:
                mask[i - first] = True
        for a, b in _spans(mask):
            if b - a < 8:
                continue
            part = x[(first + a) * hop : (first + b) * hop].astype(np.float64)
            power = np.abs(np.fft.rfft(part * np.hanning(len(part)))) ** 2 + 1e-12
            centroid = float((np.fft.rfftfreq(len(part), 1 / sr) * power).sum() / power.sum())
            found.append(
                {
                    "start": (first + a) / 100,
                    "end": (first + b) / 100,
                    "level_db": float(20 * np.log10(np.sqrt(np.mean(part**2)) + 1e-12)),
                    "centroid_hz": centroid,
                    "confidence": "high" if centroid < 4500 else "low",
                }
            )
    return found


''' + s[b:]
Path(m).write_text(s, encoding="utf-8", newline="\n")
t = "mimvox/engine/tests/test_vi_post.py"
u = Path(t).read_text(encoding="utf-8")
a = u.index("def test_breath_outside_words")
u = u[:a] + '''def test_sound_in_a_pause_is_lowered_and_speech_is_not_touched():
    x = np.concatenate([tone(0.5), noise(0.25, 0.008), tone(0.5)])
    cfg = post.PostConfig(min_pause_ms=150)
    found = post.find_breaths(x, SR, cfg)
    assert len(found) == 1 and 0.52 <= found[0]["start"] and found[0]["end"] <= 0.73
    y = post.attenuate(x, SR, [{**found[0], "confidence": "high"}], cfg)
    assert np.array_equal(y[:8000], x[:8000]) and np.array_equal(y[12000:], x[12000:])
    assert np.std(y[9200:10800]) / np.std(x[9200:10800]) == pytest.approx(10 ** (-4 / 20), abs=0.02)
    assert post.find_breaths(tone(1.0), SR, cfg) == []
'''
Path(t).write_text(u, encoding="utf-8", newline="\n")
edit("research/mimvox_voice_quality/v5/build_v5.py", [
    ('''        pauses = post.find_pauses(x, SR, cfg, joins)
        y, log = post.shape_pauses(x, SR, kinds_of(pauses, words[key]), joins, cfg)
        breaths = []
        if attenuate_breath:
            spans = [(s, e) for _, s, e in transcribe({"tmp": y})["tmp"]]
            breaths = post.find_breaths(y, SR, spans, cfg)
            y = post.attenuate(y, SR, breaths, cfg)
''', '''        breaths = []
        if attenuate_breath:  # first, so the pauses are shaped on the quieter signal
            breaths = post.find_breaths(x, SR, cfg)
            x = post.attenuate(x, SR, breaths, cfg)
        pauses = post.find_pauses(x, SR, cfg, joins)
        y, log = post.shape_pauses(x, SR, kinds_of(pauses, words[key]), joins, cfg)
'''),
    ("breaths = post.find_breaths(x, SR, [(s, e) for _, s, e in w], CFG)", "breaths = post.find_breaths(x, SR, CFG)"),
    ('["version", "start", "end", "level_db", "centroid_hz", "word_overlap", "confidence"]',
     '["version", "start", "end", "level_db", "centroid_hz", "confidence"]'),
])
