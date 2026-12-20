from pathlib import Path
def load(path):
    p = Path(path); return p, p.read_bytes().decode("utf-8")
p, s = load("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = s.replace("\r\n", "\n")
a = s.index("MAX_INNER_MS = 450"); b = s.index("\n", s.index("JOIN_MS = 300", a)) + 1
s = s[:a] + s[b:]
s += '''

def reference_pauses(ref: str | Path) -> list[int]:
    """The pauses of this voice's longest recording, the source of every live pause target."""
    ref = Path(ref)
    pool = ref.with_name("reference_media.wav")
    x, sr = sf.read(pool if pool.is_file() else ref, dtype="float32", always_2d=True)
    return silences_ms(x.mean(axis=1), sr)


def shape_chunk(x: np.ndarray, sr: int, reference: list[int]) -> tuple[np.ndarray, int]:
    """One generated chunk and the silence to append to it. Inner pauses are capped at the speaker's 90th
    percentile; the join gets only what the kept margins lack to reach the speaker's median."""
    if not reference:
        return x, -1
    cap = int(np.percentile(reference, 90))
    x = reshape_pauses(x, sr, [min(p, cap) for p in silences_ms(x, sr)])
    return x, join_pause_ms(int(np.median(reference)))
'''
p.write_bytes(s.encode("utf-8"))
p, s = load("mimvox/engine/src/mimvox_engine/tts.py")
nl = "\r\n" if "\r\n" in s else "\n"
def sub(a, b):
    global s
    a, b = a.replace("\n", nl), b.replace("\n", nl)
    assert s.count(a) == 1, a
    s = s.replace(a, b)
sub("jobdir: Path, tight: bool = False\n)", "jobdir: Path, paced: list[int] | None = None\n)")
a = s.index("    if tight:"); b = s.index("    spoken = len(x)", a)
s = s[:a] + nl.join(["    if paced:", "        x, join = vi_prosody.shape_chunk(x, au.OUT_SR, paced)", "        pause = join", ""]) + s[b:]
sub("_chunk_from, src, i, last, pause, jobdir, vi_prosody.tight_enabled(lang)", "_chunk_from, src, i, last, pause, jobdir, paced")
sub("        async def consume() -> None:\n", "        paced = await aio.run_io(vi_prosody.reference_pauses, ref) if vi_prosody.tight_enabled(lang) else None\n\n        async def consume() -> None:\n")
p.write_bytes(s.encode("utf-8"))
