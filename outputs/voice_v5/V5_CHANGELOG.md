# V5: thay đổi

## Mã nguồn (branch `feature/vi-voice-quality`, chưa commit; diff: `mimvox_v5.diff`)
- Mới: `engine/src/mimvox_engine/vi_post.py`
  - `find_pauses`, `concatenate`: đo khoảng nghỉ trên âm thanh đã ghép, nên đuôi lặng và đầu lặng của model đều được tính.
  - `shape_pauses`: khoảng nghỉ theo loại (cụm từ, phẩy, câu, hỏi, cảm thán, chuyển ý, đoạn); chỉ cắt phần dưới -46 dBFS; chỉ chèn thêm tại điểm nối đoạn; crossfade 10 ms.
  - `find_breaths`, `attenuate`: giảm 4 dB âm không thanh trong lõi khoảng nghỉ, gain mềm 25 ms.
- `vi_prosody.chunk_text` và `MIMVOX_VI_CHUNK_SYLLABLES`: chia đoạn theo số âm tiết, giữ nguyên câu.
- `vi_prosody.add_room_tone`: thêm `gain_db`.
- Test: `engine/tests/test_vi_post.py` và các test mới trong `test_vi_prosody.py`.

## Cấu hình
`voice_profile_v5.json` được xuất từ `PostConfig` đang dùng khi dựng. Đổi thông số trong `PostConfig` rồi chạy lại `build_v5.py`; file JSON này chưa được đọc ngược lại.

## So với V4
| | V4 | V5 |
|---|---|---|
| Fade trước chỗ nghỉ | 220 ms (làm nhỏ âm cuối) | không fade âm cuối, chỉ crossfade 10 ms trong vùng lặng |
| Tiếng nền lót | mức của giọng mẫu | thấp hơn 12 dB |
| Hơi thở | không xử lý | -4 dB trong khoảng nghỉ (bản B, C) |

## Không thay đổi
Model, giọng tham chiếu, bản chép lời tham chiếu, tốc độ đọc (đo được V4 không nhanh hơn mẫu), ngữ điệu (model không nhận điều khiển), bản MimVox đã cài.

## Chưa nối vào engine
`vi_post` hiện chạy ở bước hậu kỳ (`research/mimvox_voice_quality/v5/build_v5.py`), chưa được gọi khi bấm Generate trong ứng dụng.
