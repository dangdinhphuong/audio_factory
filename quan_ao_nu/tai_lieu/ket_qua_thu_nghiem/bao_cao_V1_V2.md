# MIMVOX-VOICE-QUALITY-OPTIMIZATION-001: báo cáo nghiệm thu

**Kết luận: PARTIAL PASS.** Có mã cải tiến chạy được và đã kiểm thử, nhưng mức cải thiện trên bản đầy đủ là nhỏ, chưa có nghe thử, và phần lớn yêu cầu về biểu cảm, ngữ điệu và audio dài chưa thực hiện.

## 1. Trạng thái từng phase

| Phase | Trạng thái | Ghi chú |
|---|---|---|
| 01 Phân tích audio | PARTIAL PASS | Chưa tách thanh điệu khỏi ngữ điệu, chưa đo attack/decay, nhấn từ, forced alignment |
| 02 Phân tích mã nguồn | PASS | `reports/architecture_report.md` |
| 03 VoiceStyleProfile | PARTIAL PASS | Chỉ khoảng nghỉ và tỷ lệ có tiếng nói; chưa có pitch, năng lượng, tốc độ, hơi thở |
| 04 Phân tích ngữ nghĩa | PARTIAL PASS | Luật đơn giản về dấu câu và từ nối; không nhận cảm xúc, trọng tâm, lời thoại |
| 05 Prosody planner | BLOCKED phần lớn | OmniVoice không nhận pitch, energy, emotion |
| 06 Ngắt nghỉ | PARTIAL PASS | Cải thiện nhờ dấu câu; khoảng nghỉ theo mẫu chưa đạt |
| 07 Biểu cảm | BLOCKED | Model không có điều kiện cảm xúc |
| 08 Audio 30-60 phút | NOT EXECUTED | API giới hạn 4096 ký tự; chưa làm checkpoint, resume, retry |
| 09 Hiệu năng | PARTIAL PASS | Đo thời gian, RTF, RAM; chưa đo CPU%, chưa thử ONNX, OpenVINO, lượng tử hóa |
| 10 A/B | PARTIAL PASS | A0-A3 và F16, một seed; A5 không hỗ trợ; chưa nghe mù |

## 2. Đã triển khai (branch `feature/vi-voice-quality`, chưa commit)
1. **Sửa lỗi tách câu** (`engine/src/mimvox_engine/tts.py`, `_split_sentences`): mẫu chữ cái thiếu ơ, ư, ẹ, ộ… nên "đẹp.", "được." bị coi là viết tắt và không tách câu. Luôn bật.
2. **`vi_prosody.prepare_text`** (`MIMVOX_VI_PROSODY=1`, mặc định tắt): thêm dấu câu cho dòng chưa có, gộp dòng (tối đa 40 từ), bỏ dấu thừa đầu dòng. Không đổi từ nào.
3. **`VoiceStyleProfile` và khoảng nghỉ theo mẫu** (`MIMVOX_VI_PAUSES=1`, mặc định tắt). Không khuyên bật.
4. Test mới: `engine/tests/test_vi_prosody.py` (11 test).

Không sửa model weights, không sửa bản MimVox đã cài.

## 3. Kiểm thử
- Toàn bộ test engine: mã gốc 1409 pass / 6 fail; sau sửa 1420 pass / 6 fail. 6 lỗi giống hệt nhau, đều ở `test_setup_tool.py`. Sau lần chạy này có tách thêm cờ `MIMVOX_VI_PAUSES`; chỉ chạy lại 11 test mới (pass).
- Đầu-cuối qua `POST /v1/audio/speech` với `MIMVOX_ENGINE_SRC` trỏ vào branch: đạt, log cho thấy văn bản đã được thêm dấu câu.

## 4. Kết quả
Chi tiết: `reports/audio_comparison_report.md`.

Bản đầy đủ (`sample_file/clone_output.mp3` so với `sample_file/clone_output_v2.mp3`):

| Chỉ số | Mẫu | Trước | Sau (A2) |
|---|---:|---:|---:|
| Speaker cosine | 1,000 | 0,914 | 0,912 |
| F0 std (semitone) | 3,90 | 3,54 | 3,60 |
| Âm tiết/s | 4,87 | 4,49 | 4,36 |
| Std tốc độ | 0,98 | 0,71 | 0,72 |
| Khoảng nghỉ/phút | 13,7 | 7,9 | 10,2 |
| Nghỉ trung bình (s) | 0,29 | 0,42 | 0,54 |
| Nghỉ std (s) | 0,14 | 0,03 | 0,21 |
| Thời gian tạo (s) | | 903 | 927 (+2,7%) |

Khoảng nghỉ bớt đều và dày hơn, nhưng dài hơn mẫu. Các chỉ số khác gần như không đổi. Hai bản không cùng cách xuống dòng đầu vào và seed không cố định, nên đây không phải so sánh sạch.
Bản thử 6 câu (đầu vào mỗi câu một dòng) lợi hơn rõ: nhanh hơn 25% và nhịp gần mẫu hơn.

## 5. Hiệu năng (i5-10400, CPU, 6 luồng torch)
- Nạp model 13,5 s; RAM đỉnh 6,8 GB.
- RTF khoảng 20 cho bản dài, 27-33 cho đoạn ngắn. 30 phút audio cần khoảng 10 giờ; 60 phút khoảng 20 giờ.
- 16 bước: nhanh gấp đôi, F0 ít biến thiên hơn, WER cao hơn.

## 6. Giới hạn do model
OmniVoice chỉ nhận đoạn mẫu (audio và chép lời), văn bản và độ dài hoặc tốc độ. Không có đầu vào pitch, năng lượng hay cảm xúc. Muốn kể chuyện có biểu cảm cần thử model khác hoặc nhiều đoạn mẫu theo từng cảm xúc (đề xuất, chưa thử).

## 7. VoiceStyleProfile (`<reference>.style.json`)
```json
{"version": 1, "sig": ["mtime_ns", "size"], "duration_s": 43.755, "voice_activity_ratio": 0.934,
 "pause_count": 9, "pause_ms": {"clause": 120, "sentence": 120, "strong": 140, "paragraph": 162}}
```
Phép đo khoảng nghỉ dùng ngưỡng năng lượng, cho giá trị ngắn hơn Silero VAD (trung vị 0,26 s). Đây là lý do bản A3 chưa tốt.

## 8. Cách dùng
Đóng Mimvox, rồi chạy trong PowerShell:
```powershell
$env:MIMVOX_ENGINE_SRC = "E:\audio_factory\mimvox\engine\src"
$env:MIMVOX_VI_PROSODY = "1"
& "$env:LOCALAPPDATA\Programs\Mimvox\mimvox.exe"
```
Đã kiểm thử với `mimvox-server.exe`; chưa thử với giao diện `mimvox.exe`. Mở ứng dụng bình thường sẽ chạy bản gốc.

Chạy lại A/B: `experiments/ab_test.py` bằng Python của engine. Script phân tích: `analysis/analyze.py`.

## 9. Việc nên làm tiếp (theo thứ tự)
1. Nghe so sánh `clone_output.mp3` và `clone_output_v2.mp3`, cùng `audio_samples/A0-F16.wav`.
2. Thu đoạn mẫu sạch hơn, 10 s, chép lời đúng từng chữ; thử lại A1.
3. Sửa phép đo khoảng nghỉ của profile bằng VAD rồi đánh giá lại A3.
4. Checkpoint và resume cho kịch bản dài.
