"""usage: tighten_file.py IN OUT REFERENCE. Reference-driven pause control (V3) on a finished audio file."""
import subprocess
import sys

import numpy as np

sys.path.insert(0, r"E:\audio_factory\mimvox\engine\src")
from mimvox_engine import vi_prosody as vp  # noqa: E402

SR = 44100


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


src, dst, ref = sys.argv[1:4]
x = load(src)
y = vp.reshape_pauses(x, SR, vp.pace_targets(vp.silences_ms(x, SR), vp.silences_ms(load(ref), SR)))
subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                "-b:a", "192k", dst], input=y.astype(np.float32).tobytes(), check=True)
print(f"{len(x) / SR:.2f}s -> {len(y) / SR:.2f}s")
