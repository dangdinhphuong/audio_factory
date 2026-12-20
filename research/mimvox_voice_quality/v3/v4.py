"""V4 = V3-D over the reference's room tone, with the fade and pause length that Silero hears closest to the
reference. Analysis venv."""
import subprocess

import soundfile as sf
from scipy.stats import wasserstein_distance

from pauses import HERE, ROOT, SR, load, np, vad, vp

mau, d = load(ROOT / "sample_file/mau.mp3"), sf.read(HERE / "V3-D.wav", dtype="float32")[0]
goal = vp.pace_targets(vp.silences_ms(d, SR), vp.silences_ms(mau, SR))


def silero(x):
    s = vad(np.interp(np.arange(0, len(x) / SR, 1 / 16000), np.arange(len(x)) / SR, x))
    return [round((b[0] - a[1]) * 1000) for a, b in zip(s, s[1:]) if b[0] - a[1] >= 0.1]


want = silero(mau)
runs = []
for fade_in, fade_out in ((30, 90), (60, 100), (40, 150), (60, 220)):
    for scale in (1.0, 0.8, 0.6, 0.4):
        targets = [max(140, int(t * scale)) for t in goal]
        y = vp.add_room_tone(vp.reshape_pauses(d, SR, targets, fade_in, fade_out), SR, mau)
        got = silero(y)
        score = wasserstein_distance(got, want)
        runs.append((score, fade_in, fade_out, scale, got, y))
        print(f"in={fade_in} out={fade_out} scale={scale} median={np.median(got):.0f} max={max(got)} dist={score:.0f}")
score, fade_in, fade_out, scale, got, y = min(runs, key=lambda r: r[0])
sf.write(HERE / "clone_output_v4.wav", y, SR, subtype="PCM_16")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(HERE / "clone_output_v4.wav"), "-b:a", "192k",
                str(ROOT / "sample_file/clone_output_v4.mp3")], check=True)
print("chosen", fade_in, fade_out, scale)
for name, x in (("mau", mau), ("v3", load(ROOT / "sample_file/clone_output_v3.mp3")),
                ("v4", load(ROOT / "sample_file/clone_output_v4.mp3"))):
    ms = silero(x)
    print(name, len(ms), "pauses, median", int(np.median(ms)), "max", max(ms), "dist", round(wasserstein_distance(ms, want)), ms)
