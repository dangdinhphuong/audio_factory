# quan_ao_nu: đọc kịch bản bằng nhiều giọng

## Cấu trúc
```
quan_ao_nu/
  chay.bat               lệnh chạy
  cau_hinh.json          thông số chung cho mọi giọng
  QUY_TAC_KICH_BAN.md    cách viết kịch bản
  cong_cu/render.py      bộ đọc
  giong/<tên>/
    giong.json           lời đoạn mẫu, thông số riêng (ghi đè cau_hinh.json)
    mau.wav              đoạn mẫu 6-10 s
    goc.mp3              bản ghi gốc (lấy tiếng nền phòng)
    cam_xuc/             đoạn mẫu theo cảm xúc (tùy chọn)
  kich_ban/              thư mục kịch bản mặc định (.txt và .mp3)
  dau_ra/<giọng>/        .wav, .json (nhật ký), .cache/
  tai_lieu/              kết quả thử nghiệm V1-V5
  sample_file/           bản sao file gốc và các bản clone V1-V4
```

## Dùng
1. Mở `cau_hinh.json`, điền thư mục chứa kịch bản và tên giọng (dán đường dẫn Windows được):
   ```json
   "thu_muc_kich_ban": "D:\\video\\ao_len",
   "file_kich_ban": "",
   "giong": "nu_ugc_01",
   ```
   `file_kich_ban` để trống thì đọc mọi file `.txt` trong thư mục; ghi tên (vd `kich_ban.txt`) thì chỉ đọc file đó.
2. Chạy một lệnh (hoặc bấm đúp `chay.bat`):
   ```powershell
   E:\audio_factory\quan_ao_nu\chay.bat
   ```
`.mp3` được lưu cạnh file `.txt`, cùng tên; chạy lại thì ghi đè. File `.wav`, nhật ký và đoạn đã tạo nằm trong `dau_ra/<giọng>/`.
Chỉ kiểm tra cú pháp: `chay.bat kiem-tra`.
Khi chạy có hiện % và số phút còn lại. Đây là ước lượng theo số âm tiết và tốc độ máy đo được (`dau_ra/toc_do_may.json`); đoạn đã tạo trước đó không tính.

## Thêm giọng
```powershell
.\chay.bat them-giong nu_02 D:\ghi_am\nu_02.mp3
```
Sau đó **nghe `mau.wav` và sửa `loi`** cho đúng từng chữ, điền `mo_ta`, và đặt `dong_y_cua_chu_giong` thành `true` khi người đó đã đồng ý. Đoạn gốc nên sạch, một người nói, không nhạc, dài 30 giây trở lên.

## Thông số (`cau_hinh.json`, ghi đè được trong `giong.json`)
| Khóa | Ý nghĩa |
|---|---|
| `seed` | cùng seed và cùng đoạn thì ra cùng kết quả |
| `so_buoc` | 32; đặt 16 để nhanh gấp đôi, chất lượng giảm |
| `am_tiet_moi_doan` | 60 (nhanh nhất trong thử nghiệm V5) |
| `toc_do`, `nhan_them_db` | cho `[chậm]`, `[nhanh]`, `[nhấn]` |
| `giam_tieng_tho`, `tieng_nen_db` | hậu kỳ V5 |
| `hau_ky` | thông số khoảng nghỉ (`vi_post.PostConfig`) |

`so_buoc`, `seed`, `toc_do` đổi thì đoạn liên quan được tạo lại; thông số hậu kỳ đổi thì dùng lại đoạn đã có nên rất nhanh.

## Cần biết
- **Giấy phép:** MimVox và trọng số OmniVoice chỉ cho dùng **phi thương mại**. Video bán hàng là dùng thương mại: cần giấy phép phù hợp hoặc model khác trước khi đăng.
- **Giọng:** chỉ nhân bản giọng của người đã đồng ý. Giọng `nu_ugc_01` lấy từ một video TikTok, hiện chưa ghi nhận sự đồng ý.
- **Tốc độ:** khoảng 15-20 giây máy cho mỗi giây audio (i5-10400). Video 45 s mất khoảng 15 phút.
- Mã engine cần dùng nằm trong `cong_cu/engine/`. Đường dẫn model của từng máy ghi trong `cau_hinh.may.json` (không lên git).
- Cài trên Ubuntu: xem `../CAI_DAT_UBUNTU.md`.
- Hậu kỳ ở đây không có bước so dấu câu bằng Whisper như V5-B (mọi khoảng nghỉ xử lý như cuối câu), nên kết quả gần V5 nhưng không giống hệt.
