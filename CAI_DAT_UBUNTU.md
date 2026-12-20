# Cài đặt công cụ đọc kịch bản trên Ubuntu (không có sudo)

Tài liệu này dành cho Claude Code chạy trên máy Ubuntu vừa clone repo. Làm lần lượt các bước, kiểm tra từng bước trước khi sang bước sau, rồi báo lại kết quả cho người dùng.

## 0. Ràng buộc

- **Không có sudo.** Không dùng `sudo`, `apt`, `snap`. Mọi thứ cài vào thư mục repo hoặc `$HOME`. Nếu một bước bắt buộc cần quyền root, dừng lại và báo người dùng.
- Không sửa trọng số model. Không tự train. Không dùng dịch vụ đọc giọng trên cloud.
- Chỉ cần thư mục `quan_ao_nu/`. **Không chạy `setup.sh` của MimVox** và không cần clone MimVox: phần engine cần dùng đã nằm trong `quan_ao_nu/cong_cu/engine/`.
- `research/`, `outputs/`, `sample_file/` là tài liệu thử nghiệm, không cần cho việc chạy.
- **Chưa từng chạy trên Linux.** Công cụ mới được chạy thử trên Windows 11, CPU. Gặp lỗi thì đọc thông báo, sửa ở phần cài đặt hoặc cấu hình, và ghi lại đã sửa gì.

## File ghi âm không có trên git

Mọi file `.mp3`, `.wav` bị để ngoài repo. Sau khi clone, cần người dùng chép tay hai file sau từ máy Windows (`E:\\audio_factory\\quan_ao_nu\\giong\\nu_ugc_01\\`) vào `quan_ao_nu/giong/nu_ugc_01/`, ví dụ bằng `scp`:

- `mau.wav` (đoạn giọng mẫu)
- `goc.mp3` (bản ghi gốc, lấy tiếng nền phòng)

Thiếu chúng thì `chay.sh` báo `Thiếu file giọng mẫu`. Vẫn cài được bước 2-4. Không tự thay bằng giọng khác.

## 1. Công cụ này làm gì

Đọc các file kịch bản `.txt` bằng giọng nhân bản từ một đoạn mẫu (model OmniVoice, tiếng Việt), lưu `.mp3` cạnh file `.txt`.

```
quan_ao_nu/
  chay.sh              lệnh chạy trên Linux (chay.bat là của Windows)
  cau_hinh.json        cấu hình chung (có trên git)
  cau_hinh.may.json    cấu hình riêng của máy, ghi đè cau_hinh.json (không lên git, tùy chọn)
  yeu_cau.txt          gói Python cần cài
  yeu_cau_khoa.txt     phiên bản khóa (dùng làm constraints)
  cong_cu/render.py    chương trình chính
  giong/<tên>/         giọng đọc: giong.json, mau.wav, bản ghi gốc
  kich_ban/            thư mục kịch bản mặc định
  models/omnivoice/    model, tải ở bước 4 (không lên git)
  QUY_TAC_KICH_BAN.md  cách viết kịch bản
  README.md            giải thích các thông số
```

## 2. Kiểm tra máy

```bash
uname -m                 # cần x86_64
ldd --version | head -1  # glibc 2.28 trở lên (Ubuntu 20.04+)
df -h "$HOME" .          # trống khoảng 10 GB (CPU) hoặc 20 GB (GPU)
free -g                  # nên có 12 GB RAM trở lên; lúc chạy dùng khoảng 6 GB
nvidia-smi               # có GPU NVIDIA hay không (lỗi "not found" là không có)
```

Máy không đạt mục nào thì báo người dùng trước khi tải.

## 3. Python và thư viện

Cài `uv` vào `~/.local/bin` (bỏ qua nếu `uv --version` đã chạy được):

```bash
curl -LsSf https://astral.sh/uv/0.13.13/install.sh | sh
# không có curl: wget -qO- https://astral.sh/uv/0.13.13/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

Tạo môi trường trong `quan_ao_nu/.venv` (uv tự tải Python, không cần root):

```bash
cd <repo>/quan_ao_nu
uv venv .venv --python 3.14
```

Cài PyTorch. Chọn **một** trong hai:

```bash
# Không có GPU
uv pip install --python .venv torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu
# Có GPU NVIDIA, driver đủ mới cho CUDA 12.8 (chưa thử)
uv pip install --python .venv torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
```

Cài phần còn lại và ffmpeg (bản tĩnh đi kèm gói `imageio-ffmpeg`):

```bash
uv pip install --python .venv -r yeu_cau.txt -c yeu_cau_khoa.txt
ln -sf "$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" .venv/bin/ffmpeg
```

Kiểm tra:

```bash
.venv/bin/ffmpeg -hide_banner -encoders | grep libmp3lame
.venv/bin/python -c "import torch, omnivoice, soundfile, num2words; print(torch.__version__, torch.cuda.is_available())"
```

## 4. Tải model (khoảng 3,1 GB)

```bash
HF_HUB_DISABLE_XET=1 .venv/bin/hf download k2-fsa/OmniVoice --local-dir models/omnivoice
ls -l models/omnivoice/model.safetensors models/omnivoice/audio_tokenizer/model.safetensors
```

Bị đứt thì chạy lại lệnh, nó tải tiếp.

Model Whisper `large-v3-turbo` (khoảng 1,6 GB) chỉ dùng khi **thêm giọng mới**, và tự tải vào `~/.cache/whisper` ở lần thêm đầu tiên.

## 5. Cấu hình cho máy này

Mặc định không cần sửa gì: `model_dir` là `models/omnivoice`, chạy bằng CPU.

Chỉ tạo `cau_hinh.may.json` khi cần khác mặc định. Ví dụ có GPU:

```json
{ "thiet_bi": "cuda:0" }
```

`thu_muc_kich_ban`, `file_kich_ban`, `giong` nằm trong `cau_hinh.json`. Nếu trong đó còn đường dẫn Windows (`D:/...`) thì ghi đè trong `cau_hinh.may.json` bằng đường dẫn Linux.

## 6. Chạy thử

```bash
bash chay.sh kiem-tra      # chỉ đọc kịch bản, không nạp model
```

Phải thấy dòng `Giọng: ... | kịch bản: ...` và danh sách các đoạn.

Sau đó thử tạo audio thật bằng một câu ngắn, không đụng vào kịch bản của người dùng:

```bash
mkdir -p /tmp/thu_$USER && echo "Xin chào, đây là câu chạy thử." > /tmp/thu_$USER/thu.txt
```

Thêm tạm `"thu_muc_kich_ban": "/tmp/thu_<user>"` vào `cau_hinh.may.json` (giữ các khóa đang có), chạy `bash chay.sh`, rồi bỏ khóa đó đi.

Đạt khi: in `Xong: /tmp/thu_.../thu.mp3`, file dài vài giây và không rỗng. Ghi lại thời gian tạo để báo người dùng. Claude không nghe được audio, nên nhờ người dùng nghe để xác nhận chất lượng.

## 7. Dùng hằng ngày

```bash
bash chay.sh               # đọc kịch bản theo cau_hinh.json
bash chay.sh kiem-tra      # kiểm tra cú pháp
bash chay.sh them-giong nu_02 /duong/dan/ghi_am.mp3
```

- Màn hình hiện % và số phút còn lại (ước lượng).
- Trên CPU i5-10400: khoảng 15-20 giây máy cho mỗi giây audio. Chạy lâu thì dùng `nohup bash chay.sh > chay.log 2>&1 &` hoặc `tmux`.
- Sau `them-giong`: nhờ người dùng nghe `giong/<tên>/mau.wav` và sửa `loi` trong `giong.json` cho đúng từng chữ.

## 8. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Chưa cài. Xem CAI_DAT_UBUNTU.md` | chưa có `.venv`, làm bước 3 |
| `No such file or directory: 'ffmpeg'` | làm lại lệnh `ln -sf` ở bước 3 |
| Lỗi thiếu file trong `models/omnivoice` | làm lại bước 4 |
| Tiến trình bị `Killed` | hết RAM; đóng bớt chương trình hoặc đặt `"am_tiet_moi_doan": 40` |
| `CUDA out of memory` | đặt `"thiet_bi": "cpu"` |
| Một gói không cài được trên Python 3.14 | tạo lại `.venv` bằng `--python 3.12`, bỏ `-c yeu_cau_khoa.txt`, và báo người dùng |

## 9. Điều phải nhắc người dùng

- MimVox và trọng số OmniVoice chỉ cho dùng **phi thương mại**. Audio dùng cho video bán hàng là dùng thương mại.
- Chỉ nhân bản giọng của người đã đồng ý. Giọng `nu_ugc_01` lấy từ một video TikTok và chưa ghi nhận sự đồng ý.
