# MIMVOX-VOICE-NATURALNESS-V5: báo cáo kiểm thử

**Kết quả: PARTIAL PASS.** Khoảng nghỉ đã ngắn lại theo số đo. **Chưa ai nghe các bản V5**, nên độ tự nhiên, độ rõ chữ, thanh điệu và tiếng thở chưa được xác nhận. Người viết báo cáo không nghe được audio và không chấm điểm cảm nhận.

## 1. Nguyên nhân khoảng nghỉ 600 ms
Đo tại điểm nối của đầu ra engine mà V4 sử dụng (`chunk_boundary_analysis.csv`):

| Điểm nối | Đuôi lặng model | Engine chèn | Đầu lặng model | Tổng (ms) |
|---:|---:|---:|---:|---:|
| 1 | 300 | 200 | 140 | 640 |
| 2 | 350 | 200 | 150 | 700 |
| 3 | 270 | 200 | 480 | 950 |
| 4 | 300 | 200 | 420 | 920 |
| 5 | 310 | 200 | 440 | 950 |

Cộng dồn đúng như giả thuyết. V4 rút còn 540-600 ms nhưng chưa đủ. Riêng 32,48 s nằm giữa đoạn, là khoảng nghỉ model tự tạo (580 ms).

| Vị trí V4 (s) | Engine | V4 | V5-B |
|---|---:|---:|---:|
| 15,07 | 950 | 600 | 450 |
| 24,13 | 920 | 600 | 310 |
| 32,48 | 580 | 580 | 400 |
| 35,08 | 950 | 600 | 370 |

## 2. Hơi thở
- Sáu vị trí được báo (3,5 · 9,5 · 15,5 · 24,5 · 32,9 · 35,5 s) đều là khoảng nghỉ, mức -39 đến -44 dBFS.
- Âm đó đã có trong đầu ra gốc của model (-41 đến -48 dBFS; số của bản gốc tính cả silence chèn thêm nên thấp hơn). Lớp nhiễu nền của V4 chỉ góp phần nhỏ.
- So theo âm lượng chung: vùng thở của V4 (khoảng -23 dB so với LUFS) không to hơn của giọng mẫu (khoảng -20 dB). V5-B khoảng -25 dB.
- Phát hiện dựa trên "âm không thanh trong khoảng nghỉ", không phân loại được chắc chắn hơi thở với đuôi âm. Chưa xem spectrogram.

## 3. So sánh
"Nghỉ" = dưới -34 dBFS từ 150 ms, khung 10 ms. Mẫu ở -24,4 LUFS, các bản clone ở -19,8, nên với mẫu ngưỡng này khắt khe hơn một chút.

| Metric | Original | V4 | V5-A | V5-B | V5-C |
|---|---:|---:|---:|---:|---:|
| Duration (s) | 43,76 | 43,47 | 42,60 | 42,30 | 42,58 |
| Speaking rate (âm tiết/s) | 4,87 | 4,69 | 4,79 | 4,82 | 4,79 |
| Articulation rate | 5,80 | 5,57 | 5,53 | 5,54 | 5,60 |
| Pause count | 22 | 20 | 18 | 18 | 22 |
| Mean pause (ms) | 318 | 341 | 319 | 302 | 279 |
| Median pause (ms) | 300 | 300 | 300 | 300 | 270 |
| P90 pause (ms) | 538 | 600 | 450 | 379 | 358 |
| P95 pause (ms) | 588 | 600 | 456 | 407 | 483 |
| Max pause (ms) | 710 | 600 | 490 | 450 | 560 |
| Pause > 420 ms | 5 | 4 | 3 | 1 | 2 |
| Pause > 550 ms | 2 | 4 | 0 | 0 | 1 |
| Silence ratio | 0,160 | 0,157 | 0,135 | 0,129 | 0,144 |
| Vùng thở phát hiện | 13 | 23 | 18 | 16 | 14 |
| Mức vùng thở (dBFS) | -44,2 | -42,6 | -41,9 | -44,6 | -44,4 |
| F0 median (Hz) | 302 | 324 | 324 | 324 | 310 |
| F0 deviation (semitone) | 4,18 | 3,95 | 3,68 | 3,70 | 3,75 |
| LUFS | -24,4 | -19,8 | -19,8 | -19,8 | -19,8 |
| Speaker similarity | 1,000 | 0,905 | 0,908 | 0,908 | 0,910 |
| Từ thiếu / khác (Whisper) | N/A | 1 / 4 | 1 / 4 | 1 / 5 | 1 / 6 |
| Render time (s) | N/A | 818 | 818 | 818 | 677 |
| Real-time factor | N/A | 18,1 | 18,1 | 18,1 | 15,4 |
| Peak RAM (GB) | N/A | 6,75 | 6,75 | 6,75 | 6,75 |

Render của V4, A, B là cùng một lần suy luận (thời gian đo ở server). Hậu xử lý dưới 1 s. RAM lấy từ lần chạy bằng script cùng model, không đo trên server.

## 4. Cỡ chunk (cùng seed 1234)
| Âm tiết tối đa | Số đoạn | Render (s) | RTF | Từ thiếu / thừa / khác | Similarity | Lệch phân bố nghỉ (ms) |
|---:|---:|---:|---:|---|---:|---:|
| 25 | 10 | 1181 | 26,4 | 2 / 0 / 5 | 0,913 | 41 |
| 40 | 6 | 841 | 19,0 | 2 / 0 / 3 | 0,908 | 62 |
| 60 | 4 | 677 | 15,4 | 1 / 0 / 6 | 0,910 | 47 |

- Chênh lệch chất lượng quá nhỏ để kết luận. Hai lần chấm liên tiếp chọn hai cỡ khác nhau (40 rồi 60) vì Whisper chép hơi khác. Về tốc độ, 60 nhanh nhất.
- V5-C dùng cỡ 60.

## 5. Bản tốt nhất: V5-B
- V5-B ít khoảng nghỉ dài nhất (1 lần trên 420 ms, tối đa 450).
- V5-C còn khoảng 560 ms và có nhiều từ chép khác hơn (len→lên, đó→đâu, màu→mộ), có thể là phát âm kém rõ.
- A và B cùng nguồn, khác nhau ở giảm hơi thở và crossfade.

## 6. Tiêu chí nghiệm thu
| Tiêu chí | Kết quả |
|---|---|
| Không còn nghỉ gần 600 ms do ghép | Đạt ở B (tối đa 450) |
| Nghỉ thường ≤ 420 ms | **Chưa đạt hẳn**: còn 1 chỗ 450-460 ms; cắt thêm phải lấn vào âm trên -46 dBFS |
| Không cắt âm đầu, âm cuối | Chỉ cắt dưới -46 dBFS; chưa xác nhận bằng tai |
| Không thêm lỗi bỏ/lặp từ | Đạt theo Whisper (cùng 1 từ thiếu như V4) |
| Similarity không giảm | Đạt |
| Không click, pop, clipping | Đỉnh 0,80; bước mẫu lớn nhất bằng V4; chưa nghe |
| Hơi thở nhẹ hơn | Mức đo giảm khoảng 2 dB so với V4; chưa nghe |
| Chuyển câu tự nhiên hơn, không dồn chữ | Chưa nghe |
| Thanh điệu | Chưa kiểm tra riêng |

## 7. Chưa thực hiện
- Không đổi tốc độ đọc: V4 không nhanh hơn mẫu (4,69 so với 4,87 âm tiết/s).
- Không can thiệp ngữ điệu: OmniVoice không có conditioning cho việc này. F0 của bản clone ít biến thiên hơn mẫu.
- Chưa phân loại phụ âm vô thanh, chưa đo độ cao cuối câu của mẫu.

## 8. Chạy lại
```
<python engine>  research/mimvox_voice_quality/v5/render_chunks.py 25 40 60
<python analysis> research/mimvox_voice_quality/v5/build_v5.py
```
