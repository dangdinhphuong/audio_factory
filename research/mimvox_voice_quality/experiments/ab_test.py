"""A/B ablation on the installed OmniVoice, fixed seed, one model load. Run with the engine venv python.

A0  stock segmentation, the voice's cached (ASR) reference transcript
A1  A0 + hand-corrected reference transcript
A2  A1 + Vietnamese punctuation/line grouping + sentence-split fix
A3  A2 audio joined with the speaker's measured pauses (no new synthesis)
F16 A2 at 16 diffusion steps (speed lever)
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import psutil
import soundfile as sf
import torch

ROOT = Path(r"E:\audio_factory")
sys.path.insert(0, str(ROOT / "mimvox/engine/src"))
from mimvox_engine import tts, vi_prosody  # noqa: E402
from mimvox_engine.backends.omnivoice import OMNIVOICE  # noqa: E402
from omnivoice import OmniVoice  # noqa: E402

OUT = ROOT / "research/mimvox_voice_quality/audio_samples"
VOICE = Path(r"E:\mimvox_data\voices\mau-vi")
SEED = 1234

# Best correction of the ASR transcript from two Whisper passes; not checked by a human ear.
FIXED_REF = ("Màu đỏ này nó rất là vừa luôn và nó siêu siêu đẹp luôn mọi người ạ. Ê, cái chất len là QC nó "
             "đẹp sực sụ nha. Bạn này ấy bữa là rất là hot, cái màu yến mạch, hoặc là cái màu xanh.")

TEXT = "\n".join([
    "Mùa Tết sắp tới các bạn ơi",
    "Cái màu đỏ này nó siêu siêu đẹp luôn ý",
    "Nó không kiểu là chói quá hoặc là không bị sẫm quá",
    "Màu đỏ này nó rất là vừa luôn và nó siêu siêu đẹp luôn mọi người ạ",
    "Nhưng mà đây em là em mua màu đỏ luôn",
    "Bà nào mà chưa thử đó các bạn thử đi",
])

OLD = re.compile(r"[A-Za-zÀ-ž.]+$")


def old_split(par):
    """The shipped sentence splitter (v0.13.2), for A0 and A1."""
    out, start = [], 0
    for m in tts._SENT_END.finditer(par):
        head = par[start:m.start()] + m.group(1)
        last = OLD.findall(par[start:m.start()])
        word = last[0].lower().rstrip(".") if last else ""
        if m.group(1).startswith(".") and (word in tts._ABBREV or re.fullmatch("[a-zč]", word)):
            continue
        if m.group(1) == "." and not par[m.end():][:1].isupper() and tts._MAY_END.search(par, start, m.start()):
            continue
        out.append(head.strip())
        start = m.end()
    if par[start:].strip():
        out.append(par[start:].strip())
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    proc = psutil.Process()
    cached = json.loads((VOICE / "reference_vi.omnivoice.json").read_text(encoding="utf-8"))
    wav, sr = sf.read(VOICE / "reference_vi.wav", dtype="float32", always_2d=True)
    wav = torch.from_numpy(wav.mean(1)[int(cached["start"] * sr):int(cached["end"] * sr)])

    t0 = time.time()
    model = OmniVoice.from_pretrained(r"E:\mimvox_data\runtime\models\omnivoice", device_map="cpu",
                                      dtype=torch.float32)
    bench = {"model_load_s": round(time.time() - t0, 1), "torch_threads": torch.get_num_threads(), "variants": {}}
    sr_out = model.sampling_rate
    prompts = {k: model.create_voice_clone_prompt((wav, sr), ref_text=v)
               for k, v in (("asr", cached["text"]), ("fixed", FIXED_REF))}

    new_split = tts._split_sentences

    def segments(text, split):
        tts._split_sentences = split
        try:
            return tts.segment_text(text, OMNIVOICE.count_tokens, supported=OMNIVOICE.marks)
        finally:
            tts._split_sentences = new_split

    def join(name, segs, audio):
        parts = []
        for i, (s, a) in enumerate(zip(segs, audio, strict=True)):
            parts.append(a)
            if i < len(segs) - 1:
                parts.append(np.zeros(int(s.pause * sr_out / 1000), np.float32))
        x = np.concatenate(parts)
        sf.write(OUT / f"{name}.wav", x, sr_out, subtype="PCM_16")
        return len(x) / sr_out

    stock = segments(TEXT, old_split)
    planned = segments(vi_prosody.prepare_text(TEXT), new_split)
    runs = (("A0", stock, "asr", 32), ("A1", stock, "fixed", 32), ("A2", planned, "fixed", 32),
            ("F16", planned, "fixed", 16))
    for name, segs, prompt, steps in runs:
        t0, audio, first = time.time(), [], None
        for s in segs:
            torch.manual_seed(SEED)
            y = model.generate(text=s.text, language="vi", voice_clone_prompt=prompts[prompt], num_step=steps)[0]
            audio.append(np.asarray(y, np.float32).reshape(-1))
            first = first or time.time() - t0
        took = time.time() - t0
        dur = join(name, segs, audio)
        bench["variants"][name] = {
            "segments": [{"text": s.text, "pause_ms": s.pause} for s in segs], "steps": steps,
            "inference_s": round(took, 1), "audio_s": round(dur, 2), "rtf": round(took / dur, 2),
            "first_audio_s": round(first, 1),
            "peak_ram_gb": round(getattr(proc.memory_info(), "peak_wset", 0) / 1e9, 2)}
        if name == "A2":
            profile = vi_prosody.VoiceStyleProfile.load(VOICE / "reference_vi.wav")
            bench["profile"] = vars(profile)
            paced = vi_prosody.apply_pauses(segs, profile)
            bench["variants"]["A3"] = {"segments": [{"text": s.text, "pause_ms": s.pause} for s in paced],
                                       "audio_s": round(join("A3", paced, audio), 2), "extra_inference_s": 0}
        print(name, bench["variants"][name]["inference_s"], "s", flush=True)
        (OUT.parent / "benchmarks").mkdir(exist_ok=True)
        (OUT.parent / "benchmarks/bench.json").write_text(json.dumps(bench, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")


if __name__ == "__main__":
    main()
