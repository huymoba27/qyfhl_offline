# Kế Hoạch Tiếp Theo — QYFHL Offline Server (Bám Gốc Chuẩn CSV & Proto)

## 1. Nguyên nhân đơ game khi mở khóa Yêu Linh (đã soi ra)
- Trong `save.json` đang sót 2 bản ghi Yêu linh rác từ lượt test tự động trước (`id: 20142, model_id: 5330016` và `id: 20143, model_id: 300001` — cả 2 đều **không tồn tại** trong `Wraiths_Wraiths.csv`).
- Khi bấm mở khóa Yêu linh thật (`5210000`), `server.py` xử lý `35073 WraithsActivateReq` xong bắn kèm `35082 WraithsListResp` chứa luôn 2 con rác kia + gán `star = 1` (gốc CSV bắt đầu từ `star = 0`), làm UI Yêu linh đọc `config == null` rồi kẹt/đơ màn hình.
- Ngoài ra `build_wraiths_list_resp()` đang hardcode `att_list` giả (`12M ATK / 85M HP`), chưa lấy từ `Wraiths_Wraiths.csv` & `WraithsUpgrade.csv`.

---

## 2. Cách dựng bám gốc chuẩn hơn (4 nguyên tắc cốt lõi)
Thay vì đoán tay từng packet rồi vá lỗi sau, chuyển toàn bộ server sang quy trình bám gốc:

1. **CSV-First 100% (`Pack_Config` là nguồn sự thật duy nhất)**
   - Mọi công thức chỉ số, mức sao khởi đầu (`star=0` hay `1`), giới hạn cấp tối đa, tỉ lệ tăng trưởng, và nguyên liệu tiêu hao (`cost`) đọc thẳng từ `vn_pack_config_orig.bin` (không hardcode số giả).
   - Bật chế độ **Validator tự động**: lọc bỏ hoặc từ chối mọi ID (`hero_no`, `beast_no`, `wraith_model_id`, `tip_no`, `stratagem_no`) không tồn tại trong `Pack_Config` hiện hành -> dứt điểm lỗi đơ UI do sai ID.
2. **Soi JS Client trước khi viết Handler**
   - Trước khi code hoặc sửa bất kỳ hệ thống nào, kiểm tra trực tiếp logic nhận gói trong H5 client (`window.__require('<Mgr>')`) để biết chính xác client mong đợi đúng gói nào, có tự cập nhật hay cần push phụ, tránh bắn thừa gói reset UI (như lỗi `258` ở Liên kết Hồn và `35082` ở Yêu linh).
3. **Tính Lực Chiến & Chỉ Số đồng nhất 1 chỗ (`stat_calc.py`)**
   - Gom toàn bộ nguồn cộng chỉ số (Tướng + Liên kết Hồn/Linh + Cẩm nang + Mưu lược + Thần thú + Yêu linh + Trang bị + Thần binh) vào `stat_calc.py` theo đúng trọng số `Attribute_Attribute.csv`, tự động đẩy `5122` + cập nhật `LineupInfoData.ce` và `profile.max_ce` mỗi khi nâng bất kỳ tính năng nào.
4. **Đối chiếu gói thật khi cần chuẩn 100%**
   - Với các tính năng phức tạp (Trang bị, Thần binh, PK Engine), dùng sẵn `core/cdp.py` đối chiếu trực tiếp với gói thật đã dump (12 trận replay + proto gốc) để khớp từng field.

---

## 3. Lộ trình triển khai (4 giai đoạn)

### P0 — Fix dứt điểm Yêu Linh + Chống rác Save (Ưu tiên số 1)
- Dọn sạch 2 Yêu linh rác (`5330016`, `300001`) khỏi `save.json`, thêm bộ lọc validate toàn bộ ID theo `Pack_Config` khi load save & xử lý Req.
- Sửa handler Yêu linh (`35073/35075/35077/35079/35083`):
  - Kiểm tra `pieces_no` / `model_id` hợp lệ từ `Wraiths_Wraiths.csv`.
  - Khởi tạo `star = 0` đúng gốc, chỉ trả đúng gói `35074` (không bắn thừa `35082` gây kẹt popup).
  - Tính `att_list` thật từ CSV thay vì số hardcode.
- Test sống trên Chrome H5: mở khóa Yêu linh mới -> nâng cấp -> nâng sao -> thức tỉnh -> đeo lên tướng -> 0 lỗi JS, không đơ UI.

### P1 — Chuẩn hóa Chỉ số gốc & Lực Chiến (CE) toàn hệ thống
- Nâng cấp `stat_calc.py` cộng đủ mọi hệ thống vào base stat tướng và tổng lực chiến:
  - Tướng: `origin_attr` + `attr_grow_up` + `star_up_attr` + `HeroProgression` + `HeroAwakening` + `HeroLingSkill` + kế thừa Liên kết Hồn/Linh.
  - Cẩm nang (`Tips_Tips` gắn trên từng tướng).
  - Mưu lược (`Stratagem` + giá sách `StratagemBookshelf`).
  - Thần thú (`Beast` + `BeastGrade` + quyển `scroll_lv/grade`).
  - Yêu linh (`Wraiths` + `WraithsUpgrade` gắn tướng & cộng toàn đội).
  - Trang bị & Thần binh (đọc bảng CSV tương ứng thay vì công thức ước lượng).
- Tự động đẩy lại `5122` + `1559` sau mọi thao tác nâng cấp để Lực Chiến trên thanh trên cùng và bảng tướng nhảy sống ngay lập tức.
- Viết contract test + test sống kiểm chứng từng hệ thống đều làm tăng chỉ số & CE.

### P2 — Bổ sung các tính năng build đội còn thiếu (theo chuẩn gốc)
- **Trang bị tướng** (mặc / tháo / cường hóa / mặc nhanh — đọc CSV `Equip`).
- **Thần binh / Chuyên vũ** (mở khóa / nâng cấp đúng CSV).
- **Trừ tài nguyên thật theo cột `cost` CSV** + công tắc `Sandbox Free-Cost` trên Web GM (`http://127.0.0.1:18889`) để bật/tắt tùy ý lúc test.
- Bơm đầy đủ rương/mảnh Trang bị & Thần binh hợp lệ của bản VN vào nút Buff Test.

### P3 — PK Sandbox bám gốc & Chuẩn bị đa profile (làm sau khi P0–P2 ổn)
- Web GM: chọn đội hình địch từ 4 đội top đã bắt gói + tùy chỉnh đội địch trực tiếp.
- `BattleEngine v0.3`: thêm `BuffManager` + `BuffChangeProto`, dựng bộ skill thực của 9–10 tướng meta đối chiếu với 12 replay thật trong `captures/`.
- *(Chỉ làm khi em yêu cầu)*: Tách `--mode vn` / `--mode cn` để sau này cắm client Tàu (`1.0.0.1527`) không đụng code bản VN.
