# MIMVOX-V3: khoảng nghỉ và nhịp đọc

## 1. Nguyên nhân gốc rễ
**Double pause, cộng thêm một lỗi do bản V2 gây ra.**

Đo trên 8 đoạn âm thanh gốc của V2 (`chunks_v2/`):

| Điểm nối | Đuôi lặng model | Engine chèn | Đầu lặng model | Tổng (ms) |
|---:|---:|---:|---:|---:|
| 1 | 130 | 200 | 110 | 440 |
| 2 | 150 | 200 | 100 | 450 |
| 3 | 110 | 480 | 110 | 700 |
| 4 | 130 | 480 | 110 | 720 |
| 5 | 200 | 480 | 130 | 810 |
| 6 | 170 | 480 | 110 | 760 |
| 7 | 160 | 480 | 110 | 750 |

1. Model đã tự để khoảng 210-330 ms ở hai đầu ghép lại; engine vẫn chèn thêm.
2. Lỗi của V2 (`vi_prosody.prepare_text`): giữ `\n` giữa các nhóm dòng. Engine coi mỗi `\n` là hết đoạn văn và chèn 480 ms thay vì 200 ms. Đã sửa: chỉ dòng trống mới là đoạn văn.

## 2. Giọng mẫu (`mau.mp3`)
- 8 khoảng nghỉ ≥150 ms: 210, 180, 510, 170, 370, 330, 640, 440 (trung vị 350, độ lệch chuẩn 158).
- 11 lần/phút, tỷ lệ có tiếng nói 0,93 (Silero).
- Theo loại (phân loại thô từ mốc từ của Whisper): cuối câu 3 (trung vị 440 ms), giữa các từ 5 (330 ms), cụm từ 0. Mẫu quá nhỏ để kết luận riêng từng loại.
- Tốc độ đọc 4,87 âm tiết/s, phát âm 5,25 (đo ở phase trước). Không chạy forced alignment riêng.
- Khoảng 19 giây đầu gần như không nghỉ.

## 3. Cách sửa
- Ngưỡng im lặng tương đối: 35 dB dưới mức lời nói, tự nâng theo nền nhiễu (mẫu có nền khoảng -50 dB).
- Khoảng ngắn hơn 150 ms không bao giờ bị cắt. Luôn giữ 40 ms trước và 100 ms sau tiếng nói.
- Chỉ cắt phần giữa của khoảng lặng; giảm dần 120 ms trước chỗ cắt, tăng dần 60 ms sau.
- Mục tiêu theo phân vị của giọng mẫu (giữ thứ tự dài ngắn), chỉ rút ngắn, không kéo dài.
- Tại điểm nối khi tạo trực tiếp: `chèn = max(0, mục tiêu - lặng đã có)`.

## 4. A/B

| Bản | Mô tả | Dài (s) | Số nghỉ | TB (ms) | Lớn nhất | Std | Độ lệch so với mẫu* |
|---|---|---:|---:|---:|---:|---:|---:|
| Mẫu | | 43,8 | 8 | 356 | 640 | 158 | 0 |
| V1 | baseline | 45,5 | 6 | 475 | 520 | 30 | 149 |
| V2 | | 47,3 | 7 | 661 | 810 | 140 | 305 |
| V3-A | bỏ silence chèn thêm | 44,5 | 7 | 261 | 330 | 32 | 132 |
| V3-B | cắt theo trần P90 | 46,2 | 7 | 523 | 560 | 49 | 187 |
| V3-C | theo phân bố của mẫu | 45,0 | 7 | 354 | 580 | 138 | 33 |
| V3-D | chunk theo ngữ cảnh | 45,2 | 5 | 488 | 540 | 37 | 157 |
| **V3-Final** | D + C | 44,4 | 5 | 346 | 540 | 134 | **31** |

*Khoảng cách Wasserstein giữa hai phân bố khoảng nghỉ (ms).

- V3-A, B, C dùng đúng âm thanh của V2 (cùng một lần suy luận). V3-D và Final dùng một lần tạo mới, không cố định seed. V1 là lần tạo cũ, đầu vào nối bằng ". ".
- V3-C và Final gần như ngang nhau. Chọn Final vì ít điểm nối hơn; V3-C có số lần nghỉ/phút gần mẫu hơn (9,3 so với 6,8; mẫu 11).
- `V3-live.wav` là đường chạy trong engine (`MIMVOX_VI_TIGHT=1`), mô phỏng trên các đoạn của V3-D: nghỉ 320-360 ms. Kém đa dạng hơn Final.

## 5. Kiểm tra không mất âm
- Năng lượng giữ lại so với nguồn: 100% (làm tròn 4 chữ số).
- Whisper chép lời: 0 từ khác giữa V2 và V3-C, V3-D và Final, V3-D và live (`word_check.json`).
- Silero đo thời gian có tiếng nói giảm 0,12 s (C) và 0,35 s (Final), trong khi năng lượng và từ không đổi. Nhiều khả năng là phần đệm quanh chỗ cắt, nhưng **chưa xác nhận bằng tai**.
- Chưa kiểm tra riêng hơi thở và thanh điệu bằng tai. Âm thanh được giữ nguyên ngoài vùng giảm dần.

## 6. Hiệu năng
| | V2 | V3-D |
|---|---:|---:|
| Thời gian tạo (s) | 927 | 818 |
| Số đoạn | 8 | 6 |
| Đoạn đầu (s) | 46 | 51 |

Bộ điều khiển khoảng nghỉ: 0,011 s cho 45 s audio. Mỗi bản chỉ tạo một lần nên chênh lệch thời gian chỉ mang tính tham khảo.

## 7. Tiêu chí nghiệm thu
| Tiêu chí | Kết quả |
|---|---|
| Nhịp tự nhiên hơn V2 | Chưa nghe thử |
| Không còn khoảng lặng dài bất hợp lý | Đạt theo số đo (lớn nhất 540 ms, mẫu 640 ms) |
| Phân bố gần mẫu hơn | Đạt (305 → 31) |
| Không double pause | Đạt ở V3-Final (đo trên tổng khoảng nghỉ) |
| Không mất âm tiết | Đạt theo Whisper |
| Không mất hơi thở, không sai thanh điệu, không đổi chất giọng | Chưa nghe thử |
| Không tăng thời gian suy luận | Đạt |

## 8. File
- `clone_output_v3.wav`, `.mp3` (cũng có trong `sample_file/`)
- `pause_analysis.json`, `pause_timeline.csv`, `waveform_comparison.png`, `word_check.json`
- `mimvox_v3.diff`
- Chạy lại: `pauses.py` (môi trường `analysis/.venv`), `verify.py` (Python của engine)
- Áp cho file bất kỳ: `experiments/tighten_file.py vào ra giọng_mẫu`

`clone_output_v3.*` là V3-Final, tạo bằng bộ điều khiển chạy sau khi ghép. Muốn đúng bản này với văn bản mới: tạo bằng `MIMVOX_VI_PROSODY=1`, rồi chạy `tighten_file.py`.

## 9. V4: chuyển câu mềm hơn (sau phản hồi "ngắt phựt")
- Nguyên nhân: trong khoảng nghỉ, V3 ở -166 dB (im lặng kỹ thuật số), giọng mẫu ở -31 dB so với lời nói (tiếng nền phòng).
- Sửa (`v4.py`, `vi_prosody.add_room_tone`): lót tiếng nền nhân tạo có phổ và mức lấy từ giọng mẫu; fade ra 220 ms, fade vào 60 ms; mục tiêu khoảng nghỉ số còn 40% vì fade dài được nghe như một phần của khoảng nghỉ. Sau V4, mức trong khoảng nghỉ là -31 dB.
- Đo bằng Silero VAD (cách đo khác mục 4, không so trực tiếp số liệu):

| Bản | Số nghỉ | Trung vị (ms) | Lớn nhất (ms) | Độ lệch so với mẫu (ms) |
|---|---:|---:|---:|---:|
| Mẫu | 10 | 256 | 576 | 0 |
| V3 | 5 | 288 | 512 | 38 |
| V4 | 7 | 320 | 480 | 64 |

- V4 mềm hơn ở chỗ ngắt nhưng phân bố khoảng nghỉ lệch mẫu hơn V3 một chút. Cấu hình được chọn bằng chính phép đo này, nên con số có lợi cho nó.
- Fade ra 220 ms làm nhỏ dần khoảng 120 ms cuối của âm tiết trước chỗ nghỉ. Cần nghe để chắc không nuốt âm cuối. Whisper: 204/204 từ, 2 từ chép khác ("này/ấy", "queasy/qc").
- Vị trí ngắt vẫn khác mẫu: mẫu nói liền khoảng 19 s đầu, bản clone ngắt ở khoảng 2 s và 6 s (ranh giới đoạn tạo).
- V4 mới chỉ chạy dạng hậu kỳ, chưa nối vào đường tạo trực tiếp của engine.
