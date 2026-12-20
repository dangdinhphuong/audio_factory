# Quy tắc viết kịch bản

File `.txt`, mã hóa UTF-8. Mỗi dòng là một câu hoặc một ý. Kiểm tra trước khi tạo:
```
.\chay.bat kiem-tra
```

## 1. Bảng dấu lệnh

| Viết | Tác dụng | Phạm vi | Mức tin cậy |
|---|---|---|---|
| `# ghi chú` | Không đọc | cả dòng | chắc chắn |
| dòng trống | Không tạo nghỉ, chỉ để dễ nhìn | | chắc chắn |
| `[nghỉ 400]` | Nghỉ khoảng 400 ms (tối đa 3000) | tại chỗ đặt | chính xác theo số |
| `[cười]` | Tiếng cười | tại chỗ đặt | model tạo, có lúc không rõ |
| `[thở dài]` | Tiếng thở dài | tại chỗ đặt | như trên |
| `[ồ]` `[à]` | Tiếng ngạc nhiên | tại chỗ đặt | như trên |
| `[hừm]` | Tiếng phân vân, chưa hài lòng | tại chỗ đặt | như trên |
| `[chậm]` `[nhanh]` | Đổi tốc độ (0,88 / 1,12) | cả dòng | rõ |
| `[nhấn]` | **Giả lập**: cả dòng to hơn 1,5 dB | cả dòng | nhẹ |
| `[cảm xúc: vui]` | Đổi sang đoạn giọng mẫu "vui" | từ đó đến khi đổi lại | xem mục 3 |

Dấu lệnh khác sẽ báo lỗi và không tạo audio.

## 2. Không làm được
- **Khóc, nức nở, hét, thì thầm:** model không hỗ trợ. Muốn có giọng buồn nghẹn, thử thu một đoạn mẫu giọng buồn (mục 3).
- **Nhấn riêng một từ:** không có. Muốn một cụm nổi bật: tách cụm đó thành dòng riêng và đặt `[nhấn]` hoặc `[chậm]`. Tách dòng ngắn làm câu kém liền mạch.

## 3. Cảm xúc
Model không có nút chỉnh cảm xúc. Nó bắt chước đoạn giọng mẫu, nên mỗi cảm xúc cần **một đoạn ghi âm riêng của cùng người đó** (6-10 giây, sạch, không nhạc):

1. Đặt file vào `giong/<tên>/cam_xuc/vui.wav`.
2. Thêm vào `giong.json`:
```json
"giong_mau": {
  "thuong": {"file": "mau.wav", "loi": "..."},
  "vui": {"file": "cam_xuc/vui.wav", "loi": "chép đúng từng chữ đoạn vui"}
}
```
Tên gợi ý: `vui`, `buon`, `ngac_nhien`, `tam_su`, `hao_hung`. Tên trong kịch bản phải trùng.
Chưa có đoạn mẫu thì dùng giọng thường và có cảnh báo. **Mức truyền cảm xúc qua đoạn mẫu chưa được thử nghiệm ở dự án này.**

## 4. Viết sao cho tự nhiên
- Viết như nói: "nè", "luôn á", "nha", "liền".
- Dấu phẩy là nghỉ ngắn, dấu chấm là nghỉ vừa. Mỗi câu nên 8-20 âm tiết.
- Số, giá tiền, tiếng Anh, tên hàng: viết theo cách đọc ("một trăm chín mươi chín nghìn", "phom", "sai M").
- Mỗi video dùng tối đa 2-3 tiếng động (`[cười]`, `[ồ]`...). Dùng nhiều nghe giả.
- Các dòng liền nhau cùng cảm xúc và tốc độ được gộp để đọc liền mạch.

## 5. Cấu trúc gợi ý cho video bán quần áo
1. **Móc** (1 câu): `[cảm xúc: vui]`, có thể `[ồ]`.
2. **Sản phẩm**: tên, màu; một dòng `[nhấn]`.
3. **Chất vải, phom**: giọng thường, chỗ cần nghe rõ dùng `[chậm]`.
4. **Trải nghiệm thật**: băn khoăn rồi hài lòng (`[hừm]`, `[cười]`).
5. **Phối đồ**.
6. **Kêu gọi**: `[cảm xúc: vui]`, dòng cuối `[nhấn]`.

Chỉ viết điều đúng về sản phẩm; không bịa trải nghiệm hay đánh giá.

Kịch bản mẫu: `kich_ban/mau_review_ao_len.txt`.
