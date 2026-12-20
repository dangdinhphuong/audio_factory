"""Live engine path on the saved chunks, and word check of the outputs. Engine venv python."""
import json
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
import whisper

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "mimvox/engine/src"))
from mimvox_engine import tts, vi_prosody as vp  # noqa: E402

paced = vp.reference_pauses(r"E:\mimvox_data\voices\mau-vi\reference_vi.wav")
files = sorted((HERE / "chunks_d").glob("chunk*.wav"))
with tempfile.TemporaryDirectory() as tmp:
    parts = []
    for i, f in enumerate(files):
        x, sr = sf.read(f, dtype="float32")
        if i < len(files) - 1:  # drop the engine's appended zeros to get the model's own output back
            x = x[: np.flatnonzero(x)[-1] + 1]
        src = Path(tmp) / f"in{i}.wav"
        sf.write(src, x, sr, subtype="PCM_16")
        parts.append(tts._chunk_from(src, i, i == len(files) - 1, 200, Path(tmp), paced)[0])
    y = np.concatenate(parts)
sf.write(HERE / "V3-live.wav", y, 44100, subtype="PCM_16")
print("V3-live", round(len(y) / 44100, 2), "s, pauses", vp.silences_ms(y, 44100))

model = whisper.load_model(r"E:\mimvox_data\runtime\models\whisper\large-v3-turbo.pt", device="cpu")
words = {}
for name in ("V2", "V3-C", "V3-D", "V3-Final", "V3-live"):
    text = model.transcribe(str(HERE / f"{name}.wav"), language="vi", fp16=False, condition_on_previous_text=False)["text"]
    words[name] = re.sub(r"[^\w\s]", " ", text.lower()).split()


def diff(a, b):
    r = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, r[0] = r[0], i
        for j, y in enumerate(b, 1):
            p, r[j] = r[j], min(r[j] + 1, r[j - 1] + 1, p + (x != y))
    return r[-1]


res = {f"{a} vs {b}": {"word_edits": diff(words[a], words[b]), "words": [len(words[a]), len(words[b])]}
       for a, b in (("V2", "V3-C"), ("V3-D", "V3-Final"), ("V3-D", "V3-live"))}
(HERE / "word_check.json").write_text(json.dumps({"diff": res, "text": words}, ensure_ascii=False), encoding="utf-8")
print(res)
