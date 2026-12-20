"""Đọc kịch bản .txt trong thư mục đã cấu hình, lưu .mp3 vào chính thư mục đó.

  chay.bat                             tạo audio (đường dẫn và giọng lấy trong cau_hinh.json)
  chay.bat kiem-tra                    chỉ kiểm tra kịch bản, không tạo
  chay.bat them-giong <ten> <file>     tạo giọng mới từ một file ghi âm
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
# đường dẫn Windows dán thẳng vào JSON (D:\\video) được đổi sang dấu /


def read_config(name):
    path = ROOT / name
    return json.loads(path.read_text(encoding="utf-8-sig").replace("\\", "/")) if path.is_file() else {}


# cau_hinh.may.json: đường dẫn riêng của từng máy, không đưa lên git
BASE = {**read_config("cau_hinh.json"), **read_config("cau_hinh.may.json")}
ENGINE = (ROOT / BASE["engine_src"]).resolve()
sys.path.insert(0, str(ENGINE))
from mimvox_engine import vi_post as post  # noqa: E402
from mimvox_engine import vi_prosody as vp  # noqa: E402

SOUNDS = {"cười": "laughter", "thở dài": "sigh", "ồ": "surprise-oh", "à": "surprise-ah",
          "hừm": "dissatisfaction-hnn"}
SPEEDS = ("chậm", "nhanh")
MARK = re.compile(r"\[([^\]]+)\]")


def parse(path):
    """-> (các khối, lỗi). Khối: {"text", "emotion", "speed", "emphasis"} hoặc {"pause": ms}."""
    blocks, errors, emotion = [], [], "thuong"
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = unicodedata.normalize("NFC", raw).strip()
        if not line or line.startswith("#"):
            continue
        speed, emphasis, words = None, False, []
        at = 0
        for m in MARK.finditer(line):
            words.append(line[at:m.start()])
            at = m.end()
            mark = m.group(1).strip().lower()
            pause = re.fullmatch(r"nghỉ\s+(\d+)", mark)
            if mark.startswith("cảm xúc:"):
                emotion = mark.split(":", 1)[1].strip()
            elif pause:
                before = "".join(words).strip()
                if before:
                    blocks.append({"text": before, "emotion": emotion, "speed": speed, "emphasis": emphasis})
                    words = []
                blocks.append({"pause": min(3000, int(pause.group(1)))})
            elif mark in SOUNDS:
                words.append(f" [{SOUNDS[mark]}] ")
            elif mark in SPEEDS:
                speed = mark
            elif mark == "nhấn":
                emphasis = True
            else:
                errors.append(f"{path.name} dòng {number}: không hỗ trợ [{m.group(1)}]")
        words.append(line[at:])
        text = re.sub(r"\s+", " ", "".join(words)).strip()
        if text:
            if text[-1] not in ".!?…,;:]":
                text += "."
            blocks.append({"text": text, "emotion": emotion, "speed": speed, "emphasis": emphasis})
    return blocks, errors


def group(blocks, most):
    """Gộp các dòng liền nhau cùng cảm xúc, tốc độ, độ nhấn thành một đoạn đọc (giữ ngữ cảnh, đỡ tốn thời gian)."""
    out = []
    for b in blocks:
        last = out[-1] if out else None
        if (last and "text" in b and "text" in last
                and all(last[k] == b[k] for k in ("emotion", "speed", "emphasis"))
                and len(last["text"].split()) + len(b["text"].split()) <= most):
            last["text"] += " " + b["text"]
        else:
            out.append(dict(b))
    return out


def voice(name):
    folder = ROOT / "giong" / name
    cfg = {**BASE, **json.loads((folder / "giong.json").read_text(encoding="utf-8"))}
    return folder, cfg


def read_audio(path, sr):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def cache_file(text, clip, transcript, speed, cfg, cache):
    """-> (file đoạn đã tạo, tham số tạo)."""
    kw = {"num_step": cfg["so_buoc"]}
    if speed:
        kw["speed"] = cfg["toc_do"][speed]
    stat = clip.stat()
    key = json.dumps([text, str(clip), stat.st_size, stat.st_mtime_ns, transcript, kw, cfg["seed"]])
    return cache / (hashlib.sha1(key.encode()).hexdigest()[:16] + ".wav"), kw


class Progress:
    """% và số phút còn lại. Model không báo tiến độ bên trong một đoạn nên ước lượng theo số âm tiết;
    tốc độ máy đo được sau mỗi đoạn được lưu lại cho lần sau."""

    OVERHEAD = 30  # mỗi đoạn tốn thêm chừng này "âm tiết" để xử lý giọng mẫu

    def __init__(self, total):
        self.file = ROOT / "dau_ra" / "toc_do_may.json"
        try:
            self.rate = float(json.loads(self.file.read_text())["giay_moi_don_vi"])
        except (OSError, ValueError, KeyError):
            self.rate = 2.0  # đo trên i5-10400, so_buoc 32
        self.total, self.done, self.units, self.started = total, 0.0, 0, 0.0
        self.spent, self.measured = 0.0, 0
        self.stop = threading.Event()

    @classmethod
    def cost(cls, text, cfg):
        return (len(MARK.sub("", text).split()) + cls.OVERHEAD) * cfg["so_buoc"] / 32

    def line(self):
        current = self.units * min((time.time() - self.started) / (self.units * self.rate), 0.95) if self.units else 0
        done = self.done + current
        left = (self.total - done) * self.rate
        wait = f"còn khoảng {round(left / 60)} phút" if left >= 90 else "còn dưới 2 phút" if left >= 1 else "hết"
        return f"{100 * done / self.total:3.0f}% | {wait}"

    def tick(self):
        while not self.stop.wait(5):
            if self.units:
                print(f"\r  {self.line():<60}", end="", flush=True)

    def begin(self, units):
        self.units, self.started = units, time.time()
        print(f"\r  {self.line():<60}", end="", flush=True)

    def end(self):
        self.spent += time.time() - self.started
        self.measured += self.units
        self.done += self.units
        self.units = 0
        self.rate = self.spent / self.measured
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"giay_moi_don_vi": round(self.rate, 3)}))


class Engine:
    """Nạp model một lần cho cả lượt chạy."""

    def __init__(self):
        import torch
        from omnivoice import OmniVoice
        from transformers.utils import logging as hf_logging

        hf_logging.disable_progress_bar()

        spec = importlib.util.spec_from_file_location("mimvox_text", ENGINE / "mimvox_engine/backends/omnivoice_text.py")
        self.norm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.norm)
        self.torch = torch
        print("Đang nạp model...", flush=True)
        self.model = OmniVoice.from_pretrained(str(ROOT / BASE["model_dir"]), device_map=BASE["thiet_bi"], dtype=torch.float32)
        self.sr = self.model.sampling_rate
        self.prompts = {}

    def prompt(self, clip, transcript):
        if clip not in self.prompts:
            x = self.torch.from_numpy(read_audio(clip, self.sr))
            self.prompts[clip] = self.model.create_voice_clone_prompt((x, self.sr), ref_text=transcript)
        return self.prompts[clip]

    def say(self, text, clip, transcript, speed, cfg, cache):
        out, kw = cache_file(text, clip, transcript, speed, cfg, cache)
        if out.is_file():  # chạy lại chỉ tạo đoạn đã sửa; bị ngắt giữa chừng thì chạy tiếp
            return sf.read(out, dtype="float32")[0], True
        self.torch.manual_seed(cfg["seed"])
        y = self.model.generate(text=self.norm.normalize(text, "vi"), language="vi",
                                voice_clone_prompt=self.prompt(clip, transcript), **kw)[0]
        y = np.asarray(y, np.float32).reshape(-1)
        tmp = out.with_suffix(".tmp.wav")
        sf.write(tmp, y, self.sr, subtype="FLOAT")
        tmp.replace(out)
        return y, False


def clip_for(folder, cfg, emotion, warnings):
    entry = cfg["giong_mau"].get(emotion)
    if not entry:
        warnings.add(f"Giọng chưa có đoạn mẫu cảm xúc '{emotion}', dùng giọng thường.")
        entry = cfg["giong_mau"]["thuong"]
    return folder / entry["file"], entry["loi"]


def assemble(parts, sr, cfg):
    """parts: danh sách mảng âm thanh và số (ms nghỉ do kịch bản yêu cầu)."""
    pc = post.PostConfig(**cfg["hau_ky"])
    done, run = [], []

    def flush():
        if not run:
            return
        x, joins = post.concatenate(run, sr, pc)
        if cfg["giam_tieng_tho"]:
            x = post.attenuate(x, sr, post.find_breaths(x, sr, pc), pc)
        kinds = ["sentence"] * len(post.find_pauses(x, sr, pc, joins))
        done.append(post.shape_pauses(x, sr, kinds, joins, pc)[0])
        run.clear()

    for p in parts:
        if isinstance(p, int):
            flush()
            done.append(np.zeros(sr * max(0, p - 120) // 1000, np.float32))  # hai mép đã lặng sẵn ~120 ms
        else:
            run.append(p)
    flush()
    return np.concatenate(done)


def plan(name, scripts):
    """Tổng khối lượng phải tạo; đoạn đã có trong .cache không tính."""
    folder, cfg = voice(name)
    total = 0
    for script in scripts:
        for b in group(parse(script)[0], cfg["am_tiet_moi_doan"]):
            if "pause" in b:
                continue
            clip, transcript = clip_for(folder, cfg, b["emotion"], set())
            out = cache_file(b["text"], clip, transcript, b["speed"], cfg, ROOT / "dau_ra" / name / ".cache")[0]
            if not out.is_file():
                total += Progress.cost(b["text"], cfg)
    return total


def render(engine, name, script, progress):
    folder, cfg = voice(name)
    blocks, errors = parse(script)
    if errors:
        raise SystemExit("\n".join(errors))
    blocks = group(blocks, cfg["am_tiet_moi_doan"])
    out = ROOT / "dau_ra" / name
    cache = out / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    parts, warnings, log, t0 = [], set(), [], time.time()
    for i, b in enumerate(blocks, 1):
        if "pause" in b:
            parts.append(b["pause"])
            continue
        clip, transcript = clip_for(folder, cfg, b["emotion"], warnings)
        new = not cache_file(b["text"], clip, transcript, b["speed"], cfg, cache)[0].is_file()
        if new:
            progress.begin(progress.cost(b["text"], cfg))
        y, cached = engine.say(b["text"], clip, transcript, b["speed"], cfg, cache)
        if new:
            progress.end()
        if b["emphasis"]:
            y = np.clip(y * 10 ** (cfg["nhan_them_db"] / 20), -0.98, 0.98)
        parts.append(y)
        log.append({**b, "cached": cached})
        status = progress.line() if progress.total else "100%"
        print(f"\r  {status} | xong đoạn {i}/{len(blocks)}{' (đã có)' if cached else ''}: {b['text'][:50]}", flush=True)
    x = assemble(parts, engine.sr, cfg)
    room = read_audio(folder / cfg["nguon_tieng_nen"], engine.sr)
    x = vp.add_room_tone(x, engine.sr, room, gain_db=cfg["tieng_nen_db"])
    wav = out / f"{script.stem}.wav"
    sf.write(wav, x, engine.sr, subtype="PCM_16")
    mp3 = script.with_suffix(".mp3")  # nằm cạnh kịch bản; chạy lại thì ghi đè
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-b:a", "192k", str(mp3)], check=True)
    info = {"giong": name, "kich_ban": script.name, "giay_audio": round(len(x) / engine.sr, 2),
            "giay_tao": round(time.time() - t0, 1), "canh_bao": sorted(warnings), "doan": log}
    (out / f"{script.stem}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    for w in sorted(warnings):
        print("  CẢNH BÁO:", w)
    print(f"Xong: {mp3} ({info['giay_audio']} s, tạo mất {info['giay_tao']} s)")


def add_voice(name, source):
    """Chọn đoạn 6-10 giây đầu tiên gồm trọn câu, chép lời bằng Whisper."""
    import whisper

    folder = ROOT / "giong" / name
    if folder.exists():
        raise SystemExit(f"Giọng '{name}' đã tồn tại.")
    model = whisper.load_model(BASE["whisper"], device="cpu")
    segs = model.transcribe(str(source), language="vi", fp16=False)["segments"]
    best = None
    for i in range(len(segs)):
        for j in range(i, len(segs)):
            span = segs[j]["end"] - segs[i]["start"]
            if 5 <= span <= 10 and (best is None or abs(span - 9) < abs(best[0] - 9)):
                best = (span, i, j)
    i, j = (best[1], best[2]) if best else (0, 0)
    start, end = segs[i]["start"], min(segs[j]["end"] + 0.15, segs[i]["start"] + 10)
    text = " ".join(s["text"].strip() for s in segs[i:j + 1])
    folder.mkdir(parents=True)
    shutil.copy(source, folder / f"goc{Path(source).suffix}")
    subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(source), "-ac", "1",
                    "-ar", "24000", str(folder / "mau.wav")], check=True)
    (folder / "giong.json").write_text(json.dumps(
        {"mo_ta": "", "dong_y_cua_chu_giong": False, "nguon_tieng_nen": f"goc{Path(source).suffix}",
         "giong_mau": {"thuong": {"file": "mau.wav", "loi": text}}}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã tạo {folder}\nHÃY NGHE mau.wav và sửa 'loi' trong giong.json cho đúng từng chữ:\n  {text}")


def scripts_from_config():
    folder = Path(BASE["thu_muc_kich_ban"])
    folder = folder if folder.is_absolute() else ROOT / folder
    if not folder.is_dir():
        raise SystemExit(f"Không thấy thư mục kịch bản: {folder}\nSửa 'thu_muc_kich_ban' trong cau_hinh.json.")
    one = BASE.get("file_kich_ban")
    scripts = [folder / one] if one else sorted(folder.glob("*.txt"))
    if not scripts or not all(s.is_file() for s in scripts):
        raise SystemExit(f"Không thấy file kịch bản {one or '*.txt'} trong {folder}")
    return scripts


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args[:1] == ["them-giong"] and len(args) == 3:
        return add_voice(args[1], Path(args[2]))
    if args not in ([], ["kiem-tra"]):
        raise SystemExit(__doc__)
    name = BASE["giong"]
    if not (ROOT / "giong" / name / "giong.json").is_file():
        raise SystemExit(f"Không có giọng '{name}' trong thư mục giong/. Sửa 'giong' trong cau_hinh.json.")
    folder, cfg = voice(name)
    scripts = scripts_from_config()
    errors = [e for s in scripts for e in parse(s)[1]]
    for entry in cfg["giong_mau"].values():
        if not (folder / entry["file"]).is_file():
            errors.append(f"Thiếu file giọng mẫu: {folder / entry['file']}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Giọng: {name} | kịch bản: {', '.join(str(s) for s in scripts)}", flush=True)
    if args:
        for s in scripts:
            for b in group(parse(s)[0], cfg["am_tiet_moi_doan"]):
                print(b)
        return None
    progress = Progress(plan(name, scripts))
    if progress.total:
        print(f"Dự kiến khoảng {max(1, round(progress.total * progress.rate / 60))} phút (ước lượng).", flush=True)
    engine = Engine()
    threading.Thread(target=progress.tick, daemon=True).start()
    for s in scripts:
        render(engine, name, s, progress)
    progress.stop.set()
    return None


if __name__ == "__main__":
    main()
