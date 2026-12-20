from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_text(encoding="utf-8")
def sub(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)
sub("def add_room_tone(x: np.ndarray, sr: int, reference: np.ndarray, seed: int = 0) -> np.ndarray:",
    "def add_room_tone(\n    x: np.ndarray, sr: int, reference: np.ndarray, seed: int = 0, gain_db: float = 0.0\n) -> np.ndarray:")
sub("    return (x + bed).astype(x.dtype)", "    return (x + bed * 10 ** (gain_db / 20)).astype(x.dtype)")
p.write_text(s, encoding="utf-8", newline="\n")
