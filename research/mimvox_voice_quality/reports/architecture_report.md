# Kiến trúc MimVox 0.13.2: đường TTS zero-shot OmniVoice, giọng tiếng Việt, chạy CPU

Phạm vi: `POST /v1/audio/speech`. Chỉ đọc mã nguồn, log và dữ liệu có sẵn. **Chưa chạy code, test hay benchmark mới.** Mục ghi "suy ra" là suy luận từ mã; "chưa kiểm chứng" là chưa có bằng chứng.

Ký hiệu đường dẫn:
- `ENG/` = `E:\audio_factory\mimvox\engine\src\mimvox_engine\`
- `OV/` = `E:\mimvox_data\runtime\engine\.venv\Lib\site-packages\omnivoice\`
- `API/` = `E:\audio_factory\mimvox\crates\api\src\`

## 0. Kết luận chính

1. Reference chỉ đi vào model dưới dạng **audio token + transcript** đặt làm tiền tố. Không có đầu vào pitch, energy, emotion hay pause.
2. Độ dài audio mỗi đoạn được **ấn định trước khi sinh**, theo tỉ lệ ký tự so với reference. Model không thể tự kéo dài để thêm khoảng nghỉ.
3. Transcript reference thực tế của giọng `mau-vi` **không có dấu câu** và có lỗi nhận dạng.
4. `_split_sentences` **có lỗi với tiếng Việt** (suy ra từ regex, mục 4.2).
5. Văn bản thiếu dấu câu bị cắt **giữa câu theo số từ** (thấy trong log).
6. CPU: RTF khoảng 20. Mỗi đoạn có chi phí cố định lớn, nên nhiều đoạn ngắn rất đắt.

## 1. Luồng xử lý

| Bước | Vị trí |
|---|---|
| Route | `API/lib.rs:111` |
| `speech()`: tối đa 4096 ký tự, tìm voice, language mặc định theo voice, chuyển `speed/quality/expressiveness/...` | `API/openai.rs` `speech` (từ ~155; `:27`, `:174`, `:196-216`) |
| Giữ lượt, gọi `tts.generate`, chờ `tts.done`, đọc file | `API/openai.rs` `run_job` |
| `tts_generate`: kẹp speed 0.8–1.3, expressiveness 0.1–1.5, quality best/fast; chia đoạn | `ENG/tts.py:560-642` (chia đoạn `:598`) |
| `_generate`: produce (synth) → consume (RVC/ZS nếu có → watermark → resample + pause) → nối | `ENG/tts.py:693-850` |
| `OmniVoiceBackend.synthesize` | `ENG/backends/omnivoice.py:357-390` |
| Worker `op_synth` → `_prompt` → `normalize` → `_generate` | `ENG/backends/omnivoice_worker.py:476-499, 433-444, 543-557` |
| `OmniVoice.generate` | `OV/models/omnivoice.py:583-727` |

Trên CPU, đường "fast" bị từ chối (`ENG/backends/omnivoice_fast.py:69-70`, chỉ CUDA), nên dùng vòng giải mã của thư viện.

## 2. Reference: chọn, cắt, lấy transcript

### 2.1 Chọn file
- `reference_for` ưu tiên `reference_<lang>.wav`, sau đó `reference.wav` (`omnivoice.py:449-452`). Với `vi` là `reference_vi.wav`.

### 2.2 File được tạo thế nào
- `reference.wav` khi import: ghi nguyên clip, không trim hay normalize ở bước này (`ENG/voices.py` `import_voice`, `_write_sample`).
- `reference_<lang>.wav` qua `voices.add_reference`: bỏ DC, trim im lặng, chuẩn hoá mức, fade; yêu cầu 3–40 s (`ENG/dataset/reference.py:297, 339-358`; `ENG/dataset/store.py:123-159`).

### 2.3 Worker `_reference` (`omnivoice_worker.py:372-415`)
- Có `ref_text` và clip ≤12 s: dùng luôn (`:378`). Đường API với accent `own` không truyền `ref_text` (`tts.py:731`).
- Ngược lại đọc sidecar `<stem>.omnivoice.json`; hợp lệ khi đúng `version=3`, `sig` (mtime, size), `asr` (`:383-387`).
- Không có cache thì chạy Whisper turbo, không ép ngôn ngữ, `condition_on_previous_text=False` (`:284-289`). Omnilingual chỉ dùng cho ngôn ngữ trong danh sách của nó (`:305-310`); grep không thấy `"vi"` trong `ENG/omniasr.py`.
- Clip >12 s: `_pick_window` chọn cửa sổ 7–12 s gần 10 s, phạt câu hỏi/cảm thán (`:350-369`). Không xét SNR hay độ biểu cảm.

### 2.4 Xử lý tiếp trong thư viện (`OV/models/omnivoice.py:729-832`)
- Nâng RMS lên 0.1 nếu nhỏ hơn (`:774-776`).
- `remove_silence(mid_sil=200, lead=100, trail=200)` (`:786-792`). Theo `OV/utils/audio.py:150-185` và `pydub/silence.py`, khoảng lặng trong reference dài hơn khoảng 400 ms bị **rút còn tối đa khoảng 400 ms** (suy ra; ngưỡng -50 dBFS).
- Encode bằng Higgs Audio v2, 24 kHz, hop 960 = 25 frame/s (`audio_tokenizer\preprocessor_config.json`), 8 codebook (`config.json` của model).
- Thêm dấu `.` cuối transcript nếu thiếu (`:825-826`; `OV/utils/text.py:213-225`).
- Cache prompt trong RAM, tối đa 3, khoá theo file + `ref_text` (`omnivoice_worker.py:433-444`; `omnivoice.py:27`).

### 2.5 Bằng chứng từ giọng `mau-vi` (`E:\mimvox_data\voices\mau-vi\`)
- `reference_vi.omnivoice.json`: 0.0–9.12 s; transcript không có dấu câu nào; có "cái chất lên là quý si", "Bản này ấy bữa".
- `reference.omnivoice.json`: 0.0–9.54 s; có "cái chất len là QC", "bị dù đúng". So với `E:\audio_factory\sample_file\loi_thoai.txt` ("bị dừ đó", "Bạn này") thì có sai lệch.
- Ảnh hưởng (suy ra): model căn chỉnh chữ–âm sai chỗ và không học được liên hệ dấu câu ↔ ngắt nghỉ. Mức ảnh hưởng tới chất lượng: **chưa kiểm chứng**.

## 3. Kiến trúc model và inference

### 3.1 Model
- Backbone `Qwen3` hidden 1024, 28 lớp, 16 head, attention toàn phần (không nhân quả) (`config.json`; `OV/models/omnivoice.py:284-321, 1329-1347`).
- "Text encoder" là tokenizer Qwen + embedding của chính LLM (`:470-490`). Không có speaker encoder hay prosody encoder riêng.
- Đầu ra: `audio_heads` cho 8 codebook × 1025 (`:310-314`).
- Giải mã kiểu **MaskGIT** (mask rồi mở dần), không tự hồi quy (`:1275-1427`).

### 3.2 Chuỗi đầu vào (`:1198-1273`)
`<|denoise|><|lang_start|>vi<|lang_end|><|instruct_start|>None<|instruct_end|>` + `<|text_start|>{ref_text} {text}<|text_end|>` + `ref_audio_tokens` + `N frame MASK`.

### 3.3 Ước lượng độ dài (`OV/utils/duration.py`, `estimate_duration`; `omnivoice.py:1169-1181`)
- `N = weight(text) / (weight(ref_text)/số_frame_ref)`, rồi chia `speed`.
- Trọng số: chữ Latin (kể cả tiếng Việt) 1.0, dấu câu 0.5, khoảng trắng 0.2, chữ số 3.5.
- Đoạn ước lượng dưới 50 frame (2 s) bị **kéo dài phi tuyến**: `50*(N/50)^(1/3)`. Ví dụ N=25 thành khoảng 40. Câu rất ngắn vì vậy dễ chậm hoặc thừa im lặng.
- Chỉ phụ thuộc số ký tự; không biết ngữ nghĩa, nhấn mạnh hay cảm xúc.

### 3.4 Sampling

| Tham số | Giá trị | Nguồn |
|---|---|---|
| `num_step` | best 32, fast 16; **đoạn đầu luôn 16** | `omnivoice.py:23-25, 362-364` |
| `guidance_scale` | 2.0, engine không truyền | `OV ...:178`; worker hỗ trợ `:490-492` |
| `position_temperature` | 5.0 × expressiveness/0.8 | `omnivoice.py:31-40` |
| `class_temperature` | max(0, e−0.8), mặc định 0 (greedy) | như trên |
| `t_shift` / `layer_penalty_factor` | 0.1 / 5.0 | `OV ...:179-180` |
| `speed` | 1/duration_factor, kẹp 0.5–2.0 | `omnivoice.py:365` |
| `duration` (giây) | worker nhận, **backend không gửi** | `omnivoice_worker.py:493-496` so với `omnivoice.py:367-379` |
| seed | không đặt cho OmniVoice (grep `manual_seed` chỉ thấy zonos và probe thiết bị), nên mỗi lần chạy khác nhau | |

Đoạn ước lượng >30 s được thư viện chia thêm khối 15 s, crossfade 0.3 s (`OV ...:186-187, 913-1022`; `utils/audio.py:301-343`); worker vá để cắt ở cuối câu (`omnivoice_worker.py:145-166`). Đường API gần như không chạm ngưỡng này vì đoạn ≤70 token.

### 3.5 Instruct, emotion, nonverbal
- Mark hiểu được: `[laugh] [sigh] [oh] [ah] [hmm] [slow] [fast]` (`omnivoice.py:154-168`). `[slow]`=0.75, `[fast]`=1.3 (`ENG/marks.py:13`).
- `[whisper] [shout] [sad] [happy] [angry]` **bị bỏ** (`marks.py:11`, `tts.py:597-598`), trả về trong `dropped_marks`.
- Tag phi ngôn ngữ của model: 13 loại kiểu Anh/Trung (`OV ...:1651-1655`). Hiệu quả với giọng Việt: chưa kiểm chứng.
- Instruct của model chỉ có gender, age, pitch, whisper, accent, dialect (`OV/utils/voice_design.py`). **Không có emotion.** `op_synth` không truyền `instruct`; thư viện cho phép kèm clone prompt (`:1222-1228`) nhưng tác dụng chưa kiểm chứng.

## 4. Chuẩn hoá văn bản và chia đoạn

### 4.1 Chuẩn hoá (chạy trong worker, **sau** chia đoạn)
- `omnivoice_text.normalize` (`ENG/backends/omnivoice_text.py:96-127`): NFC, số La Mã, số/ngày/giờ sang chữ qua `num2words` + mẫu `vi` (`omnivoice_numbers.py:110, 584, 623`).
- `_RANGE_WORDS` không có `vi` (`omnivoice_text.py:45-64`), nên khoảng "8–15" không được đọc thành "đến".
- Trong phần đã đọc không thấy từ điển viết tắt tiếng Việt (TP., QC, v.v.). Chất lượng đọc số tiếng Việt: chưa kiểm chứng.

### 4.2 Chia đoạn (`ENG/tts.py:177-346`)
- Ngân sách: đoạn đầu 40 token, sau tăng ×2.5 tới 70; `token = len/3` (`tts.py:46-52, 221-228`; `omnivoice.py:438-439`), tức tối đa khoảng 210 ký tự.
- Mọi `\n` đơn cũng tạo đoạn mới (`tts.py:209`).
- Cắt câu theo `.!?…` + khoảng trắng; câu dài cắt ở `,;:—–`; mệnh đề dài cắt **theo số từ** (`words_split`, `:230-247`). Quy tắc "không kết thúc bằng từ ≤3 ký tự" (`:240`) được viết cho giới từ; với âm tiết tiếng Việt (đa số ≤3 ký tự) sẽ đẩy nhiều từ sang đoạn sau một cách vô nghĩa (suy ra).
- **Lỗi (suy ra từ mã, chưa chạy):** `:181` dùng `[A-Za-zÀ-ž.]+$`. Ký tự U+1E00–U+1EFF (ẹ, ắ, ộ, ợ…) nằm ngoài dải. Với "đẹp.", `word` chỉ còn "p", khớp `[a-zč]` ở `:183`, nên **không tách câu**. Tương tự "đẹp", "một", "được", "lắm". `_ABBREV` (`:110-168`) cũng không có viết tắt tiếng Việt.
- Bằng chứng cắt sai (`E:\mimvox_data\logs\engine.log`, job-2): đoạn 5 kết thúc "…cũng đẹp lắm mọi người", đoạn 6 bắt đầu "ơi đây mà có chung…".

## 5. Hậu xử lý, nối, ngắt nghỉ

1. Thư viện: rút khoảng lặng giữa đoạn >500 ms còn tối đa khoảng 1000 ms; mép giữ 100 ms; trả lại mức RMS của reference; fade 0.1 s + đệm 0.1 s mỗi bên (`OV ...:874-911`).
2. Lưu PCM16 24 kHz (`omnivoice_worker.py:502-509`).
3. RVC/ZS nếu có (`tts.py:778-783`). Máy này không có RVC (log).
4. Watermark mọi đoạn (`tts.py:784`; `ENG/watermark.py`; cường độ `loudmark.py:18`).
5. Resample 44.1 kHz, thêm im lặng **200 ms** (giữa đoạn) hoặc **480 ms** (hết paragraph), đoạn cuối không thêm (`tts.py:44-45, 668-681`).
6. `np.concatenate`, không crossfade, không trim, không cân loudness (`tts.py:808-811`).

Suy ra: khoảng lặng nghe được giữa hai đoạn ≈ đuôi (~200 ms) + pause + đầu (~200 ms) ≈ 600 ms hoặc 880 ms, cộng im lặng model tự sinh. Không phân biệt `? ! …`. Chưa đo trên audio.

Đường audiobook (`book.py`, **không** dùng bởi `/v1/audio/speech`) đã có: trim -42 dB, bảng pause theo loại kết thúc, loudness -18 LUFS, `Judge` sinh lại đoạn lệch loudness/pitch/tốc độ (`ENG/narration.py:17-45, 157-169, 260-346`; `book.py:1185-1208, 1850-1905`). Đường này không chia theo ngữ nghĩa sâu hơn vì cũng gọi `segment_text` (`narration.py:124`).

## 6. Cache, retry, resume (đường API)

- Cache: sidecar transcript (đĩa), prompt token (RAM, 3 mục). **Không cache audio** theo đoạn.
- Retry: GPU→CPU khi thiếu VRAM hoặc lỗi thiết bị (`omnivoice.py:264-295`). Không sinh lại đoạn xấu. Retry trong `workerproc.py`: chưa kiểm chứng.
- Resume: không có. Lỗi một đoạn làm hỏng cả job (`tts.py:845-848`).
- Client ngắt kết nối thì job bị huỷ (mô tả ở `API/docs.rs:440`).
- Audio 30–60 phút: vướng giới hạn 4096 ký tự mỗi request; phải chia phía client hoặc dùng đường book.

## 7. Cái gì được clone, prosody có chuyển không

| Thuộc tính | Cơ chế | Điều khiển được? |
|---|---|---|
| Timbre, accent, điều kiện thu âm | token reference trong ngữ cảnh (`reflang.py:1-2` ghi model sao chép accent) | gián tiếp qua clip |
| Tốc độ trung bình | ước lượng độ dài theo reference | speed/duration |
| Phong cách chung | ngầm qua ngữ cảnh (`dataset/reference.py:1` ghi model sao chép tempo và manner) | chỉ qua chọn clip |
| Contour F0, nhấn, vị trí và độ dài pause theo ngữ nghĩa | không có đầu vào tường minh | không |
| Mức loudness | RMS reference (`OV ...:898-899`) | có |

Mức độ chuyển prosody thực tế: **chưa kiểm chứng**, cần đo F0/pause của reference và output.

### Vì sao output có thể thiếu biểu cảm và pause tự nhiên
1. Reference ~9 s là toàn bộ "bằng chứng" phong cách; pause dài trong đó bị rút.
2. Transcript không dấu câu và có lỗi (mục 2.5).
3. Độ dài cố định theo số ký tự.
4. `class_temperature=0` (greedy) ở mặc định; position temperature chỉ đổi thứ tự mở mask.
5. Mỗi đoạn sinh độc lập, không biết ngữ cảnh đoạn trước sau.
6. Chia đoạn sai (mục 4.2) phá ngữ điệu câu.
7. Pause giữa đoạn là hằng số.

Mức đóng góp của từng nguyên nhân chưa được đo.

## 8. Đòn bẩy, giới hạn và chi phí tốc độ

### 8.1 Số đo thực trên máy này (log job-2, không phải benchmark có kiểm soát)

| Đoạn | Audio (s) | Sinh (s) | Step |
|---|---|---|---|
| 0 | 2.20 | 50.5 | 16 |
| 1 | 3.64 | 116.2 | 32 |
| 2 | 9.80 | 173.4 | 32 |
| 3 | 5.68 | 124.7 | 32 |
| 4 | 7.24 | 145.1 | 32 |
| 5 | 7.36 | 138.0 | 32 |
| 6 | 8.36 | 154.6 | 32 |

Tổng 44.3 s audio, 903 s (RTF ≈ 20). Ước tính thô ở 32 step: thời gian ≈ 80 s + 9 × giây_audio. Phần cố định chủ yếu do reference và text nằm trong mọi lượt tính. Nạp model 4.8 s; Whisper lần đầu 31–34 s mỗi clip.

### 8.2 Đòn bẩy

| Đòn bẩy | Loại | Chi phí tốc độ (ước tính, chưa đo) |
|---|---|---|
| Sửa transcript reference, thêm dấu câu | tiền xử lý | ~0 |
| Chọn/cắt reference biểu cảm, sạch | tiền xử lý | tỉ lệ độ dài; ngắn hơn thì nhanh hơn |
| Chia đoạn theo ngữ nghĩa | tiền xử lý | ~0 nếu giữ số đoạn; mỗi đoạn thêm ≈ +80 s |
| Pause theo đoạn, trim mép | hậu xử lý | ~0 |
| `speed` / `duration` theo đoạn | tham số | theo số frame (chậm hơn thì tốn hơn) |
| `num_step` 32↔16 | tham số | gần tuyến tính, 16 ≈ nửa thời gian |
| `expressiveness` | tham số | ~0; >1.2 có thể nhịu (`omnivoice.py:29-30`) |
| `guidance_scale` | tham số | ~0; đặt 0 **không** bỏ lượt uncond trên đường thư viện (`OV ...:1320-1389`) |
| Sinh nhiều bản rồi chọn | mới | ×N |
| Uncond chỉ tính phần target trên CPU | tối ưu mới | có thể giảm đáng kể vì thư viện đệm uncond dài bằng cond (`:1320-1347`); chưa thử |

### 8.3 Giới hạn do weights/kiến trúc
- Không có điều khiển F0, energy, emotion, nhấn từ.
- Không có mark pause trong model; chèn lặng phải làm ngoài (cắt đoạn).
- Chất lượng thanh điệu và độ tự nhiên tiếng Việt do dữ liệu huấn luyện; chỉ biết `vi` nằm trong nhóm ≥ ~100 giờ (`omnivoice.py:49, 63`).
- Không nên pitch-shift hậu kỳ: dễ hỏng thanh điệu.
- Fine-tune cần huấn luyện (`OV/training/`), ngoài phạm vi.

## 9. Điểm tích hợp nhỏ nhất, bật/tắt được, tương thích ngược

Nguyên tắc: cờ mặc định **tắt**; chỉ tác động khi `lang == "vi"`.

### 9.0 Không cần sửa code
Sao lưu rồi sửa trường `text` trong `reference_vi.omnivoice.json` (giữ nguyên `sig/version`), sau đó khởi động lại engine vì prompt cache nằm trong RAM (`omnivoice_worker.py:383-387, 433-437`). Lưu ý: thay WAV hoặc đổi mtime sẽ làm Whisper ghi đè.

### 9a Tiền xử lý reference
- Chỗ chèn: `_reference()` (`omnivoice_worker.py:372-415`), giữa đọc file và trả `(cut, sr, text)`; chọn cửa sổ ở `_pick_window` (`:350-369`).
- Cờ: biến môi trường kiểu `MIMVOX_OMNIVOICE_REF_PREP=1`, theo mẫu `:79`. Nếu đổi logic chọn/cắt, phải đưa cờ vào khoá sidecar (`:386`) và khoá `_prompts` (`:434`).
- Cách ít xâm lấn hơn: công cụ offline tạo `reference_vi.wav` qua `voices.add_reference` (lưu ý nó tự trim và normalize).
- Muốn giữ pause dài của reference: `create_voice_clone_prompt(..., preprocess_prompt=False)` tại `:440`. Khi đó phải tự làm trim và thêm dấu câu.

### 9b Chia đoạn ngữ nghĩa tiếng Việt
- Sửa lỗi trước: `_split_sentences` (`tts.py:181`), dùng lớp chữ Unicode, ví dụ `(?:[^\W\d_]|\.)+$`. Đây là sửa lỗi nhỏ, có thể không cần cờ.
- Segmenter mới: hàm riêng trả `list[Segment]`, gọi thay `segment_text` tại `tts.py:598` khi bật cờ. Không đổi chữ ký hàm cũ.
- Cần giữ: marks (`marks.runs/keep`), đoạn đầu ngắn, ngân sách ≤70 token, gộp đoạn quá ngắn (kéo dài phi tuyến ở mục 3.3, chi phí ở 8.1).
- Văn bản thiếu dấu câu cần ngắt theo liên từ/tiểu từ ("nhưng", "nên", "mà", "nha", "ạ"). Đây là đề xuất, chưa kiểm chứng.

### 9c Pause và duration/speed theo đoạn
- Pause: đã có `Segment.pause` (`tts.py:195-199`), áp ở `_chunk_from` (`:674-675`). Segmenter mới chỉ cần đặt giá trị theo dấu kết đoạn (tham khảo `narration.PAUSES`, `_end_kind`).
- Để pause chính xác: khi bật cờ, gọi `narration.trim` trong `_chunk_from` và dùng `narration.gap`. Watermark đã áp lên file trước đó; ảnh hưởng của trim tới khả năng đọc watermark chưa kiểm chứng. Giữ `spoken` đúng cho `_timeline`.
- Speed: đã có `Segment.speed` → `duration_factor` (`tts.py:765`), hiện chỉ nhận `slow/fast` (`marks.SPEED`). Muốn giá trị liên tục thì thêm trường số tuỳ chọn.
- Duration tuyệt đối: thêm `duration: float | None = None` vào `SynthParams` (`backends/__init__.py:23-33`), gửi trong payload (`omnivoice.py:367-379`). Worker đã hỗ trợ (`:493-494`).
- Expressiveness theo đoạn: `temperature` đã truyền theo từng lần synth (`tts.py:763`).
- Bật từ API: thêm trường tuỳ chọn vào `SpeechRequest` và `extras` (`API/openai.rs:50-68, 207-214`), đọc ở `tts_generate`. Cần build lại Rust; dùng biến môi trường thì không.
- Seed tuỳ chọn cho A/B: `torch.manual_seed` trong `op_synth` trước `:498`.

## 10. Chạy test hiện có

- Thư mục `E:\audio_factory\mimvox\engine\tests`; cấu hình `pyproject.toml` `[tool.pytest.ini_options]` (`pythonpath=engine/src`).
- Lệnh từ gốc repo (`CONTRIBUTING.md:43`): `uv run --group test pytest`
- Liên quan trực tiếp: `uv run --group test pytest engine/tests/test_segments.py engine/tests/test_marks.py engine/tests/test_omnivoice_text.py engine/tests/test_cpu_speech.py`
- `requires-python = ">=3.14,<3.15"`. Có `uv`; repo chưa có `.venv`, nên lần chạy đầu sẽ tải gói (có thể cả Python).
- Lint: `uvx ruff@0.17.5 check .` và `format --check .`
- **Chưa chạy** trong đợt phân tích này.

## 11. Việc cần làm để kiểm chứng
1. Test đơn vị cho lỗi 4.2 với "đẹp.", "một.", "được.".
2. A/B (cố định seed): transcript gốc so với transcript có dấu câu.
3. Đo pause, F0, tốc độ của `mau.mp3` so với output.
4. Đo RTF theo độ dài reference và `num_step`.
