from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
s += '''

def add_room_tone(x: np.ndarray, sr: int, reference: np.ndarray, seed: int = 0) -> np.ndarray:
    """``x`` over a steady noise bed with the level and spectrum of the quietest moments of ``reference`` (same
    sample rate), so a pause sounds like the room and not like the signal being switched off."""
    size = 1024
    frames = np.lib.stride_tricks.sliding_window_view(reference, size)[:: size // 2]
    rms = np.sqrt(np.mean(np.square(frames), axis=1))
    frames, rms = frames[rms > 1e-6], rms[rms > 1e-6]  # digital silence says nothing about the room
    if not len(rms):
        return x
    quiet = frames[rms <= np.percentile(rms, 5)]
    window = np.hanning(size)
    magnitude = np.sqrt(np.mean(np.square(np.abs(np.fft.rfft(quiet * window, axis=1))), axis=0))
    rng = np.random.default_rng(seed)  # seeded: the same file every run
    hop = size // 2
    bed = np.zeros(len(x) + size)
    for at in range(0, len(x), hop):
        phase = np.exp(2j * np.pi * rng.random(len(magnitude)))
        # sine window on both sides of the overlap keeps the noise power constant
        bed[at : at + size] += np.fft.irfft(magnitude * phase, size) * np.sin(np.pi * np.arange(size) / size)
    bed = bed[: len(x)]
    want = np.sqrt(np.mean(np.square(quiet)))
    bed *= want / (np.sqrt(np.mean(np.square(bed))) + 1e-12)
    # match the reference's loudness relation: its room relative to its speech, applied to x's speech
    bed *= np.percentile(np.abs(x), 99) / (np.percentile(np.abs(reference), 99) + 1e-12)
    return (x + bed).astype(x.dtype)
'''
p.write_bytes(s.encode("utf-8"))
t = Path("mimvox/engine/tests/test_vi_prosody.py"); u = t.read_bytes().decode("utf-8").replace("\r\n", "\n")
u += '''

def test_room_tone_fills_silence_without_touching_loud_speech():
    ref = clip(0.3) + np.random.default_rng(1).normal(0, 0.004, len(clip(0.3)))
    x = clip(0.5)
    y = vi_prosody.add_room_tone(x, 16000, ref)
    gap = slice(int(0.6 * 16000), int(0.9 * 16000))
    assert 0.002 < np.std(y[gap]) < 0.008
    assert np.abs(y - x).max() < 0.03
'''
t.write_bytes(u.encode("utf-8"))
