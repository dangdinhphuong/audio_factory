# So sánh audio: giọng mẫu và MimVox 0.13.2

Công cụ: Praat (Parselmouth), pyworld (F0 Harvest), librosa, Silero VAD, WeSpeaker ResNet34-LM, Whisper large-v3-turbo.
Số liệu: `audio_metrics.json` (mẫu và A0 bản đầy đủ), `ab/audio_metrics.json` (A/B). Âm lượng chuẩn hóa -23 LUFS trước khi đo.

## 1. Mẫu (`mau.mp3`, 43,8 s) và clone hiện tại (`clone_output.mp3`, 45,5 s)

| Chỉ số | Mẫu | Clone |
|---|---:|---:|
| Speaker cosine với mẫu | 1,000 (hai nửa của mẫu: 0,942) | 0,914 |
| Khoảng cách phổ trung bình dài hạn (dB) | 0 | 1,97 |
| F0 trung vị (Hz) | 301 | 306 |
| F0 độ lệch chuẩn (semitone) | 3,90 | 3,54 |
| F1 / F2 / F3 (Hz) | 688 / 1698 / 2796 | 667 / 1736 / 2790 |
| HNR (dB) | 12,5 | 14,6 |
| Jitter / Shimmer | 0,0166 / 0,133 | 0,0132 / 0,092 |
| Spectral centroid trung vị (Hz) | 1409 | 1487 |
| Tốc độ đọc (âm tiết/s) | 4,87 | 4,49 |
| Độ lệch chuẩn tốc độ, cửa sổ 3 s | 0,98 | 0,71 |
| Khoảng nghỉ ≥0,1 s mỗi phút | 13,7 | 7,9 |
| Khoảng nghỉ trung bình / độ lệch chuẩn (s) | 0,29 / 0,14 | 0,42 / 0,03 |
| Dải năng lượng P95-P5 (dB) | 28,3 | 32,7 |

Nhận xét:
- Màu giọng khá gần mẫu (cosine 0,914 so với trần tự so sánh 0,942; formant lệch dưới 3%).
- Khác rõ nhất là nhịp: khoảng nghỉ của clone đều gần tuyệt đối và tốc độ ít thay đổi hơn.
- HNR cao hơn, jitter/shimmer thấp hơn: clone "sạch" và đều hơn. Một phần do mẫu có tạp âm, nên không kết luận đây là mất tự nhiên.
- Dải năng lượng của clone lớn hơn chủ yếu vì khoảng lặng của clone là im lặng tuyệt đối.

Biểu đồ: `pitch_comparison.png`, `energy_comparison.png`, `pause_distribution.png`, `waveform_comparison.png`.

## 2. A/B trên cùng 6 câu, cùng giọng, seed 1234, CPU

| Bản | Nội dung | Cosine | F0 std (st) | Âm tiết/s | Std tốc độ | Nghỉ TB / std (s) | WER* | Thời gian tạo (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Mẫu | | 1,000 | 3,90 | 4,87 | 0,98 | 0,29 / 0,14 | | |
| A0 | hiện tại | 0,863 | 3,34 | 3,82 | 0,47 | 0,68 / 0,02 | 1,5% | 564 |
| A1 | + sửa bản chép lời mẫu | 0,852 | 4,15 | 3,80 | 0,45 | 0,73 / 0,06 | 3,0% | 569 |
| A2 | + thêm dấu câu, gộp dòng | 0,887 | 4,21 | 4,24 | 0,64 | 0,55 / 0,17 | 1,5% | 421 |
| A3 | A2 + khoảng nghỉ theo mẫu | 0,884 | 4,26 | 4,37 | 0,66 | 0,35 / 0,05 | 3,0% | 421 |
| F16 | A2, 16 bước | 0,882 | 3,61 | 4,24 | 0,59 | 0,59 / 0,11 | 4,5% | 212 |

*WER đo bằng Whisper, gồm cả lỗi của Whisper, nên chỉ dùng để phát hiện mất từ. Không bản nào mất câu.

Kết luận:
- **A2 tốt nhất theo số đo**: nhịp, tốc độ và độ biến thiên khoảng nghỉ gần mẫu hơn A0, nhanh hơn 25%.
- A1 chưa chứng minh được lợi ích: F0 đa dạng hơn nhưng cosine không tăng. Bản sửa chép lời chưa được người nghe xác nhận.
- A3 kéo độ dài nghỉ trung bình gần mẫu nhưng làm nghỉ đều hơn. Không khuyên bật.
- F16 nhanh gấp 2,0 lần A2 (2,7 lần A0), đổi lại F0 ít biến thiên hơn và WER cao hơn.

## 3. Giới hạn của phép đo
- Mỗi biến thể chỉ một seed, một đoạn ngắn (khoảng 16 s). Chênh lệch nhỏ có thể là ngẫu nhiên.
- Cosine trên đoạn 16 s không so trực tiếp được với con số 0,914 của bản 45 s.
- Hai audio khác nội dung nên chỉ so thống kê tổng thể, không so từng âm tiết. Không chạy forced alignment riêng; mốc từ lấy từ Whisper.
- Chưa đo riêng biến thiên cao độ do thanh điệu và do ngữ điệu.
- **Chưa có nghe thử mù**, nên không chấm điểm thang 10 cho bất kỳ hạng mục nào.
