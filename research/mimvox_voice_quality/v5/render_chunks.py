"""Render the script at three chunk sizes: same model load, reference and seed. Engine venv python."""
import json, sys, time
from pathlib import Path
import numpy as np, psutil, soundfile as sf, torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "mimvox/engine/src"))
import importlib.util
_spec = importlib.util.spec_from_file_location("mimvox_text", ROOT / "mimvox/engine/src/mimvox_engine/backends/omnivoice_text.py")
omnivoice_text = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(omnivoice_text)
from mimvox_engine import tts, vi_prosody as vp  # noqa: E402
from omnivoice import OmniVoice  # noqa: E402

VOICE = Path(r"E:\mimvox_data\voices\mau-vi")
text = vp.prepare_text((ROOT / "sample_file/van_ban_doc.txt").read_text(encoding="utf-8").strip())
sentences = [s for par in text.split("\n\n") for s in tts._split_sentences(par)]
cached = json.loads((VOICE / "reference_vi.omnivoice.json").read_text(encoding="utf-8"))
wav, sr = sf.read(VOICE / "reference_vi.wav", dtype="float32", always_2d=True)
wav = torch.from_numpy(wav.mean(1)[int(cached["start"] * sr):int(cached["end"] * sr)])
proc = psutil.Process()
t0 = time.time()
model = OmniVoice.from_pretrained(r"E:\mimvox_data\runtime\models\omnivoice", device_map="cpu", dtype=torch.float32)
load_s = time.time() - t0
prompt = model.create_voice_clone_prompt((wav, sr), ref_text=cached["text"])
result = {"model_load_s": round(load_s, 1), "seed": 1234, "steps": 32, "configs": {}}
for most in (int(a) for a in sys.argv[1:]):
    out = HERE / f"chunks_{most}"
    out.mkdir(exist_ok=True)
    chunks = vp.chunk_text(sentences, most)
    t0 = time.time()
    seconds = 0.0
    for i, c in enumerate(chunks):
        torch.manual_seed(1234)
        y = model.generate(text=omnivoice_text.normalize(c, "vi"), language="vi", voice_clone_prompt=prompt, num_step=32)[0]
        y = np.asarray(y, np.float32).reshape(-1)
        seconds += len(y) / model.sampling_rate
        sf.write(out / f"chunk{i:03d}.wav", y, model.sampling_rate, subtype="FLOAT")
    took = time.time() - t0
    result["configs"][str(most)] = {"chunks": chunks, "syllables": [len(c.split()) for c in chunks],
                                    "render_s": round(took, 1), "audio_s": round(seconds, 2),
                                    "rtf": round(took / seconds, 2),
                                    "peak_ram_gb": round(proc.memory_info().peak_wset / 1e9, 2)}
    (HERE / "render.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(most, len(chunks), round(took), "s", flush=True)
