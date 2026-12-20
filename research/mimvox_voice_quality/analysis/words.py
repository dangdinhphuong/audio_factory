"""Word timestamps with the engine's Whisper checkpoint. Run with the engine venv python."""
import json
import sys

import whisper

model = whisper.load_model(r"E:\mimvox_data\runtime\models\whisper\large-v3-turbo.pt", device="cpu")
for src, dst in zip(sys.argv[1::2], sys.argv[2::2]):
    r = model.transcribe(src, language="vi", word_timestamps=True, fp16=False,
                         condition_on_previous_text=False)
    words = [{"w": w["word"].strip(), "start": float(w["start"]), "end": float(w["end"])}
             for s in r["segments"] for w in s.get("words", [])]
    with open(dst, "w", encoding="utf-8") as f:
        json.dump({"text": r["text"].strip(), "words": words}, f, ensure_ascii=False, indent=1)
    print(dst, len(words))
