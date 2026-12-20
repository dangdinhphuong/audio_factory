from pathlib import Path
p = Path("mimvox/engine/src/mimvox_engine/vi_prosody.py"); s = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
old = '    idx = np.flatnonzero(db > max(np.percentile(db, 95) - 35, -70))\n    if not len(idx):\n        return []\n'
assert s.count(old) == 1
s = s.replace(old, '''    # 35 dB under the loud frames, raised above the noise floor of a recording (never closer than 25 dB to speech)
    loud, floor = np.percentile(db, 95), np.percentile(db, 2)
    idx = np.flatnonzero(db > max(loud - 35, min(floor + 10, loud - 25), -70))
    if not len(idx):
        return []
''')
p.write_bytes(s.encode("utf-8"))
t = Path("mimvox/engine/tests/test_vi_prosody.py"); u = t.read_bytes().decode("utf-8").replace("\r\n", "\n")
u += '''

def test_pauses_are_found_over_a_noise_floor():
    x = clip(0.3) + np.random.default_rng(0).normal(0, 0.004, len(clip(0.3)))  # about -36 dB under the tone
    assert vi_prosody.silences_ms(x, 16000) == pytest.approx([300], abs=20)
'''
t.write_bytes(u.encode("utf-8"))
