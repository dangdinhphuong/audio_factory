from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/tts.py"); s = p.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in s else "\n"
def sub(a, b):
    global s
    a, b = a.replace("\n", nl), b.replace("\n", nl)
    assert s.count(a) == 1, a
    s = s.replace(a, b)
sub("def _chunk_from(src: str | Path, i: int, last: bool, pause: int, jobdir: Path) -> tuple[np.ndarray, Path, float, int]:\n",
    "def _chunk_from(\n    src: str | Path, i: int, last: bool, pause: int, jobdir: Path, tight: bool = False\n) -> tuple[np.ndarray, Path, float, int]:\n")
sub("    x = au.resample(x, sr, au.OUT_SR)\n    spoken = len(x)\n",
    "    x = au.resample(x, sr, au.OUT_SR)\n    if tight:\n        x = vi_prosody.tighten(x, au.OUT_SR)\n        pause = 140  # with the 100 + 40 ms kept around speech: 280 ms between sentences\n    spoken = len(x)\n")
sub("aio.run_io(_chunk_from, src, i, last, pause, jobdir)",
    "aio.run_io(\n                    _chunk_from, src, i, last, pause, jobdir, vi_prosody.tight_enabled(lang)\n                )")
p.write_bytes(s.encode("utf-8"))
