from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
s = s[:s.index("def tight_enabled(")]
s += '''def tight_enabled(lang: str) -> bool:
    return lang == "vi" and os.environ.get("MIMVOX_VI_TIGHT", "") == "1"


LEAD_MS, TAIL_MS = 40, 100  # silence always kept before and after speech, so no sound is clipped
MIN_GAP_MS = 150  # shorter gaps are stop consonants, not pauses


def _speech_runs(x: np.ndarray, sr: int) -> list[tuple[int, int]]:
    """Sample spans of sound, split at gaps of at least MIN_GAP_MS. The threshold is relative to the clip's own
    level, low enough that breaths, fricatives and decaying finals count as sound."""
    hop = max(1, sr // 100)
    n = len(x) // hop
    if not n:
        return []
    rms = np.sqrt(np.mean(np.square(x[: n * hop].reshape(n, hop)), axis=1))
    db = 20 * np.log10(rms + 1e-9)
    idx = np.flatnonzero(db > max(np.percentile(db, 95) - 35, -70))
    if not len(idx):
        return []
    cuts = np.flatnonzero((np.diff(idx) - 1) * 10 >= MIN_GAP_MS)
    starts = [idx[0], *idx[cuts + 1]]
    ends = [*idx[cuts], idx[-1]]
    return [(int(a) * hop, (int(b) + 1) * hop) for a, b in zip(starts, ends, strict=True)]


def silences_ms(x: np.ndarray, sr: int) -> list[int]:
    """The pauses inside a clip."""
    runs = _speech_runs(x, sr)
    return [round((b[0] - a[1]) * 1000 / sr) for a, b in zip(runs, runs[1:])]


def pace_targets(existing: list[int], reference: list[int]) -> list[int]:
    """One target per pause, by rank: the k-th shortest gets the reference's value at the same quantile, so the
    result keeps the reference's variety instead of one fixed length. A pause is only ever shortened here."""
    if not existing or not reference:
        return list(existing)
    order = np.argsort(existing, kind="stable")
    wanted = np.quantile(reference, (np.arange(len(existing)) + 0.5) / len(existing))
    out = list(existing)
    for rank, i in enumerate(order):
        out[i] = min(existing[i], int(wanted[rank]))
    return out


def reshape_pauses(x: np.ndarray, sr: int, targets: list[int], fade_in_ms: int = 60, fade_out_ms: int = 120):
    """``x`` with its k-th pause cut to ``targets[k]`` ms (never below the kept margins), edges trimmed to the
    margins. Only the middle of a silence is removed; a pause already at its target is copied unchanged."""
    runs = _speech_runs(x, sr)
    if not runs:
        return x
    lead, tail = sr * LEAD_MS // 1000, sr * TAIL_MS // 1000

    def fade(part: np.ndarray, ms: int, out: bool) -> None:
        n = min(len(part), sr * ms // 1000)
        if n:
            ramp = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))).astype(part.dtype)
            if out:
                part[len(part) - n :] *= ramp[::-1]
            else:
                part[:n] *= ramp

    pieces: list[np.ndarray] = []
    at = max(0, runs[0][0] - lead)
    cut_before = True  # the start of the clip is a cut too
    for k, (a, b) in enumerate(zip(runs, runs[1:])):
        gap = b[0] - a[1]
        want = max(lead + tail, sr * targets[k] // 1000) if k < len(targets) else gap
        if want >= gap:
            continue
        part = np.array(x[at : a[1] + tail])
        if cut_before:
            fade(part, fade_in_ms, out=False)
        fade(part, fade_out_ms, out=True)
        pieces += [part, np.zeros(want - tail - lead, x.dtype)]
        at, cut_before = b[0] - lead, True
    part = np.array(x[at : min(len(x), runs[-1][1] + tail)])
    if cut_before:
        fade(part, fade_in_ms, out=False)
    fade(part, fade_out_ms, out=True)
    return np.concatenate([*pieces, part])


def join_pause_ms(target_ms: int) -> int:
    """Silence to insert between two reshaped chunks: max(0, target - what the margins already give)."""
    return max(0, target_ms - LEAD_MS - TAIL_MS)
'''
p.write_bytes(s.encode("utf-8"))

t = Path("mimvox/engine/tests/test_vi_prosody.py"); u = t.read_bytes().decode("utf-8").replace("\r\n", "\n")
a = u.index("def test_tighten_shortens")
b = u.index("def test_consecutive_lines")
u = u[:a] + '''def clip(*gaps, sr=16000):
    parts = [tone(0.5)]
    for g in gaps:
        parts += [np.zeros(int(g * sr)), tone(0.5)]
    return np.concatenate(parts)


def test_pauses_are_measured_and_stop_gaps_ignored():
    assert vi_prosody.silences_ms(clip(0.1, 0.3, 1.0), 16000) == pytest.approx([300, 1000], abs=20)


def test_reshape_hits_each_target_and_never_lengthens():
    y = vi_prosody.reshape_pauses(clip(0.3, 1.0, 0.2), 16000, [300, 400, 800])
    assert vi_prosody.silences_ms(y, 16000) == pytest.approx([300, 400, 200], abs=30)


def test_reshape_leaves_speech_and_short_gaps_untouched():
    x = clip(0.1)
    y = vi_prosody.reshape_pauses(x, 16000, [])
    assert np.array_equal(x[2000:-2000], y[2000:-2000])


def test_pace_targets_keep_the_references_variety():
    got = vi_prosody.pace_targets([900, 700, 800], [150, 300, 600])
    assert got[1] < got[2] < got[0] and len(set(got)) == 3
    assert vi_prosody.pace_targets([100], [500]) == [100]


def test_silence_only_audio_is_left_alone():
    x = np.zeros(16000)
    assert np.array_equal(vi_prosody.reshape_pauses(x, 16000, [100]), x)


''' + u[b:]
t.write_bytes(u.encode("utf-8"))

# engine hook: cap the pauses of each chunk and add only what is missing at the join
q = Path("mimvox/engine/src/mimvox_engine/tts.py"); v = q.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in v else "\n"
old = nl.join(["        x = vi_prosody.tighten(x, au.OUT_SR)",
               "        pause = 140  # with the 100 + 40 ms kept around speech: 280 ms between sentences"])
new = nl.join(["        inner = [min(p, vi_prosody.MAX_INNER_MS) for p in vi_prosody.silences_ms(x, au.OUT_SR)]",
               "        x = vi_prosody.reshape_pauses(x, au.OUT_SR, inner)",
               "        pause = vi_prosody.join_pause_ms(vi_prosody.JOIN_MS)"])
assert v.count(old) == 1
q.write_bytes(v.replace(old, new).encode("utf-8"))
s = p.read_bytes().decode("utf-8").replace('MIN_GAP_MS = 150  # shorter gaps are stop consonants, not pauses\n',
    'MIN_GAP_MS = 150  # shorter gaps are stop consonants, not pauses\nMAX_INNER_MS = 450  # live generation: cap inside a chunk\nJOIN_MS = 300  # live generation: total pause between chunks\n')
p.write_bytes(s.encode("utf-8"))
