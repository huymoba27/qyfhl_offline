# Kế Hoạch Mega-Sprint (40 Phút — Bám Gốc 100% CSV & Replay, 0 Bịa)

Mục tiêu: chốt trọn **2 cục to giá trị nhất** (Full hệ thống tăng lực chiến còn lại + Battle Engine v0.3 bám sát 12 replay thật & Web GM chọn đội địch), giữ nguyên tắc **CSV-first 100%**, **soi JS client trước khi viết handler**, **mỗi cục xong test sống Chrome H5 + `git commit` mốc lưu**.

---

## Block 1 — Hoàn thiện nốt hệ thống Build Đội & Lực Chiến (CSV VN thật 100%)
1. **Ngọc Tỷ (`JadeSeal` / `EmperorSeal`)**
   - Nạp CSV: `EmperorSeal_seal`, `EmperorSeal_sealup`, `EmperorSeal_upstage`, `EmperorSeal_talent`.
   - Nối handler proto `JadeSeal*` / `EmperorSeal*`: xem, nâng cấp (`110241`), đột phá (`110242`), đeo/khắc ấn.
   - Cộng thẳng `wholeattr` & chỉ số ấn vào `stat_calc.py` + bắn `5125` nhảy LC sống.
2. **Đồ Giám Tướng (`HeroBook`) + Thức Tỉnh (`HeroLifeStarUp`) + Linh Kỹ (`HeroSoulSkillUp`)**
   - Nạp `handbook_attr` từ `Hero_HeroBase` cho mọi tướng đã sở hữu -> nối `HeroBookQuery / Award`.
   - Hoàn thiện `HeroLifeStarUpReq` / `HeroLifeStarResetReq` theo `Hero_HeroAwakening` (trừ đúng nguyên liệu CSV) + `318 HeroSoulSkillUpReq` theo `Hero_LingSkill`.
3. **Quan Chức (`Officia`) + Cổ Vật (`Antique`)**
   - Nạp `Officia_officia`, `Antique_Antique`, `Antique_Suit`.
   - Nối handler nâng bậc Quan chức & mặc Cổ vật lên tướng (`HeroBaseData.collection`), cộng đủ thuộc tính đơn + bộ 2/4 món vào `stat_calc.py`.
4. **Buff nguyên liệu VN chuẩn** (`110241`, `110242`, mảnh Cổ vật, đá Thức tỉnh) vào `save_manager.py`.
5. **Kiểm chứng & Checkpoint 1:** Contract test `test_mega_block1.py` + chạy lại toàn bộ test cũ + test sống Chrome H5 (`errs: []`, nhảy LC `5125`) + `git commit`.

---

## Block 2 — PK Sandbox v0.3 Bám Sát 12 Replay Thật + Web GM Chọn Đội Địch
1. **Web GM Enemy Preset Selector (`gm_ui.html` + `server.py`)**
   - Đọc 4 đội hình Top Server thật đã dump trong `captures/battle_*.json` làm preset chọn nhanh trên `http://127.0.0.1:18889`.
   - Cho phép tự chọn/sửa 6 tướng địch + cấp + Thần Thú + Mưu Lược ngay trên Web GM -> bấm 1 nút **Phát Trận PK Trong Game** đánh thẳng trên sàn 6v6 Chrome H5.
2. **BattleEngine v0.3 (`battle_engine.py`) — Đọc thẳng CSV Skill & Buff**
   - **Dùng chỉ số thật 100% từ `stat_calc.py`** (ATK, DEF, HP, SPD, Crit, CritDmg, Kháng bạo sau khi đã cộng đủ 12+ hệ thống).
   - **`BuffManager` + `BuffChangeProto` chuẩn replay thật**: hỗ trợ đầy đủ nhóm hiệu ứng đọc từ `Skill_SkillBuf.csv` & `Skill_SkillSpecial.csv` (Choáng/Đóng băng/Câm lặng, Khiên hấp thụ, Hồi máu, Buff/Debuff Công-Thủ-Tốc, Sát thương theo lượt Thiêu đốt/Trúng độc, Bất tử/Hồi sinh).
   - **Hệ thống Nộ khí & Skill thực từ `Skill_SkillTable.csv`**: đọc mục tiêu, hệ số sát thương, số hit, buff kèm theo của kỹ năng chủ động + bị động cho 10 tướng meta đầu bảng.
   - **Thần Thú (`Beast`) & Mưu Lược (`Stratagem`) tham chiến thật** trong hiệp đấu (đọc `Actionskills` / `skill_id` từ CSV, xuất `ActionItem` chuẩn `BattleResultResp`).
   - **Hiệu chỉnh bằng đối chiếu 12 trận replay thật** (`captures/battle_*_VideoHallGetDetailResp.json`): đảm bảo tỉ lệ sát thương, số hiệp, `StatisticsProto`, và 0 lỗi animation/đơ trên Chrome H5.
3. **Kiểm chứng & Checkpoint 2:** Contract test `test_battle_v3.py` (decode proto + kiểm tra `BuffChangeProto`, skill CSV, thống kê sát thương) + phát trận PK sống trên Chrome H5 0 lỗi JS + `git commit`.

---

## Block 3 (Tùy chọn nếu còn dư thời gian sau Block 1–2)
- Thêm cờ `--mode vn` / `--mode cn` vào `server.py` (tách `cn_MessageProto.proto` + `cn_pack_config.bin` + `save_cn.json` độc lập hoàn toàn với bản VN) để sau này cắm client Tàu (`1.0.0.1527`) không phải sửa code lõi.
