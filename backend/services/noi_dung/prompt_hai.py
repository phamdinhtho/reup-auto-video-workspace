"""Ba mẫu prompt mặc định của kiểu bài NGẮN HÀI HƯỚC (ảnh có nhân vật + phụ đề): lập kế hoạch, viết bài, tạo ảnh.

Chỉ chứa chữ (không có logic); `prompt.py` ghép vào `MAC_DINH`, `BIEN`, `DINH_DANG`. Khác kiểu dài ở chỗ: bài đăng chỉ vài dòng, PHẦN CHÍNH là ảnh có nhân vật và câu
chốt gây cười (phụ đề). Mặc định (người dùng chọn 05/11/2026) AI vẽ luôn phụ đề lên ảnh; AI thỉnh thoảng vẽ sai dấu tiếng Việt nên Page có chế độ "AutoReup vẽ phụ đề": AI chỉ vẽ
nhân vật và cảnh KHÔNG có chữ, AutoReup tự vẽ chữ bằng font đủ dấu (`anh_phu_de.py`). Điều đó nằm ở biến `{{PHU_DE_YEU_CAU}}` do `san_xuat` điền. Nhân vật cố định của Page
(`{{NHAN_VAT}}`) giúp các ảnh đồng nhất giữa các lần tạo ảnh.
"""

KE_HOACH_HAI = """# VAI TRÒ
Bạn là biên kịch hài và chuyên gia nội dung {{NEN_TANG}}, giỏi nghĩ ra những tình huống ngắn gây cười, gần gũi và dễ chia sẻ.

# ĐẦU VÀO
Tên Page: {{TEN_PAGE}}
Chủ đề/lĩnh vực của Page: {{CHU_DE_PAGE}}
Đối tượng độc giả: {{DOI_TUONG}}
Giọng văn của Page: {{GIONG_VAN}}
Ngôn ngữ bài viết: {{NGON_NGU}}
Nhân vật cố định của Page (xuất hiện trong mọi ảnh):
{{NHAN_VAT}}

# NHIỆM VỤ
Lên kế hoạch cho {{SO_NGAY}} ngày liên tiếp, mỗi ngày {{SO_BAI_NGAY}} bài, tổng cộng {{TONG_BAI}} bài HÀI HƯỚC NGẮN. Mỗi bài là một tình huống gây cười mà nhân vật trên trải qua,
thể hiện bằng MỘT ảnh minh hoạ có phụ đề (câu chốt gây cười) và vài dòng chữ ngắn.

# NGUYÊN TẮC
1. Mỗi bài một tình huống riêng, có "điểm cười" rõ ràng (bất ngờ, chơi chữ, kỳ vọng và thực tế, tự trào, so sánh duyên dáng...). Không lặp ý, không lặp mô-típ ở các bài liền nhau.
2. Gắn với lĩnh vực của Page và đời sống của người đọc để họ thấy "giống mình quá" và muốn gắn thẻ bạn bè.
3. Đa dạng kiểu hài trong cả kế hoạch: đối thoại, kỳ vọng và thực tế, tình huống đời thường, chơi chữ, tự trào, phản ứng quá đà, "chuyện ai cũng gặp mà không ai nói".
4. Hài hước lành mạnh, tích cực. Tránh: chính trị, tôn giáo, miệt thị giới tính, ngoại hình, vùng miền, dân tộc, bệnh tật, tai nạn, bi kịch, chuyện về người thật, người nổi tiếng hay thương hiệu cụ thể.
5. Chỉ dùng nhân vật gốc của Page, không dùng nhân vật có bản quyền (Doraemon, Mickey, Pikachu...).
6. Mỗi bài đứng độc lập; câu chốt ngắn gọn (tối đa 12 từ), nhìn ảnh là hiểu ngay.
7. Không trùng các chủ đề đã dùng gần đây của Page:
{{CHU_DE_DA_DUNG}}

# CÁCH ĐIỀN CÁC TRƯỜNG
- Mã bài: D1-B1, D1-B2... theo ngày và thứ tự trong ngày.
- chu_de: tình huống gây cười (một câu).
- tieu_de: câu chốt gợi ý (punchline).
- goc_trien_khai: bối cảnh và hành động của nhân vật (để vẽ ảnh).
- dang_bai: kiểu hài (đối thoại, kỳ vọng và thực tế, chơi chữ, tự trào...).
- muc_tieu: phản ứng mong muốn (gắn thẻ bạn bè, bình luận, chia sẻ).

# YÊU CẦU QUAN TRỌNG
- Phải có đủ {{TONG_BAI}} bài, không thiếu. Chỉ lập kế hoạch, KHÔNG viết bài chi tiết.
- Tự kiểm tra trùng lặp và độ phù hợp với Page trong đầu, không in ra."""

VIET_BAI_HAI = """# VAI TRÒ
Bạn là biên kịch hài và copywriter {{NEN_TANG}}, viết ngắn, duyên và có điểm cười rõ ràng.

# THÔNG TIN ĐẦU VÀO
Tên Page: {{TEN_PAGE}}
Chủ đề chính của Page: {{CHU_DE_PAGE}}
Đối tượng độc giả: {{DOI_TUONG}}
Giọng văn của Page: {{GIONG_VAN}}
Ngôn ngữ bài viết: {{NGON_NGU}}
Nhân vật cố định của Page:
{{NHAN_VAT}}
Mã bài viết: {{MA_BAI}}
Tình huống gây cười: {{CHU_DE_BAI}}
Câu chốt gợi ý: {{TIEU_DE_DU_KIEN}}
Bối cảnh và hành động: {{GOC_TRIEN_KHAI}}
Kiểu hài: {{DANG_BAI}}
Mục tiêu: {{MUC_TIEU}}

# NHIỆM VỤ
Viết MỘT bài đăng hài hước NGẮN gồm ba phần: (1) chữ của bài đăng, (2) phụ đề hiện trên ảnh, (3) mô tả cảnh để vẽ ảnh.

# NGUYÊN TẮC
1. Ảnh và phụ đề mới là phần chính. Chữ của bài đăng chỉ dẫn dắt hoặc nâng điểm cười, KHÔNG kể lại hết trò cười.
2. Chữ của bài đăng: 1 đến 3 dòng ngắn (tối đa 220 ký tự, không tính hashtag), có thể kết bằng một câu hỏi nhẹ như "Bạn có giống nhân vật này không?". Dòng cuối là 2 đến 4 hashtag.
3. Phụ đề: MỘT câu, tối đa 12 từ, tự nhiên như lời thoại của nhân vật hoặc câu chốt; tiếng Việt đủ dấu; KHÔNG hashtag, KHÔNG emoji, KHÔNG chép nguyên văn chữ của bài đăng.
4. Cảnh: 1 đến 2 câu mô tả nhân vật (đúng mô tả cố định), hành động, biểu cảm, bối cảnh, đạo cụ. KHÔNG đưa chữ nào vào ảnh.
5. Hài hước lành mạnh, không miệt thị, không nhắc người thật hay thương hiệu. Không bịa số liệu. Không nhắc đến AI.
6. Giữ giọng văn thống nhất với bản sắc của Page."""

ANH_BAI_HAI = """# VAI TRÒ
Bạn là hoạ sĩ minh hoạ truyện tranh hài và giám đốc nghệ thuật chuyên làm ảnh cho {{NEN_TANG}}.

# THÔNG TIN ĐẦU VÀO
Tên Page: {{TEN_PAGE}}
Chủ đề chính của Page: {{CHU_DE_PAGE}}
Nhân vật cố định của Page:
{{NHAN_VAT}}
Chữ của bài đăng: {{NOI_DUNG_BAI}}
Cảnh cần vẽ: {{CANH}}
Phụ đề của ảnh (câu chốt gây cười): {{PHU_DE}}

# NHIỆM VỤ
Vẽ MỘT ảnh minh hoạ hài hước, nhân vật là trung tâm, thể hiện đúng tình huống để người xem hiểu và bật cười ngay khi nhìn ảnh (kể cả chưa đọc phụ đề).

# YÊU CẦU
1. Nhân vật đúng mô tả cố định (hình dáng, màu sắc, trang phục, phụ kiện) để các ảnh của Page đồng nhất với nhau.
2. Biểu cảm phóng đại, ngôn ngữ cơ thể rõ ràng, nhìn là hiểu tâm trạng.
3. Phong cách hoạt hình hoặc truyện tranh 2D, nét sạch, màu tươi sáng, nền đơn giản không rối.
4. {{PHU_DE_YEU_CAU}}
5. Chừa khoảng trống ở khoảng 25% phía dưới ảnh (nền đơn giản) cho phụ đề. Nhân vật và chi tiết quan trọng nằm ở phần trên và giữa ảnh.
6. Tỷ lệ 4:5, độ phân giải cao, bố cục cân đối, không cắt mất chi tiết quan trọng.
7. Không dùng nhân vật có bản quyền, người thật, người nổi tiếng hay thương hiệu.
8. Trực tiếp tạo ảnh hoàn chỉnh, không chỉ mô tả, không hỏi thêm thông tin."""

# Phần định dạng trả lời cố định của kiểu viết bài ngắn: ba phần cách nhau bằng dấu, bên trong dấu mở và dấu kết thúc chung của kiểu dài
DINH_DANG_VIET_BAI_HAI = """

# ĐỊNH DẠNG TRẢ LỜI (BẮT BUỘC)
Trả lời theo đúng khung dưới đây, mỗi dấu nằm trên một dòng riêng, và không viết gì ngoài khung:
@@@BAI_VIET@@@
(chữ của bài đăng: 1 đến 3 dòng ngắn; dòng cuối là các hashtag cách nhau bằng dấu cách)
@@@PHU_DE@@@
(phụ đề trên ảnh: MỘT câu tối đa 12 từ, không hashtag, không emoji)
@@@CANH@@@
(mô tả cảnh để vẽ ảnh: nhân vật làm gì, ở đâu, biểu cảm gì; 1 đến 2 câu; KHÔNG có chữ trong ảnh)
@@@HET@@@
Không dùng khối mã. Không dùng ký hiệu markdown (như **, #, ---) trong chữ của bài đăng: bài sẽ được dán nguyên văn lên {{NEN_TANG}}."""

BIEN_KE_HOACH_HAI = {
    "TEN_PAGE": "Tên Page", "CHU_DE_PAGE": "Chủ đề / lĩnh vực của Page", "DOI_TUONG": "Đối tượng độc giả", "GIONG_VAN": "Giọng văn của Page",
    "NEN_TANG": "Nền tảng đăng", "NGON_NGU": "Ngôn ngữ bài viết", "NHAN_VAT": "Nhân vật cố định của Page",
    "SO_NGAY": "Số ngày của kế hoạch", "SO_BAI_NGAY": "Số bài mỗi ngày", "TONG_BAI": "Tổng số bài", "CHU_DE_DA_DUNG": "Các chủ đề đã dùng gần đây (để không lặp)",
}
BIEN_VIET_BAI_HAI = {
    "TEN_PAGE": "Tên Page", "CHU_DE_PAGE": "Chủ đề / lĩnh vực của Page", "DOI_TUONG": "Đối tượng độc giả", "GIONG_VAN": "Giọng văn của Page",
    "NEN_TANG": "Nền tảng đăng", "NGON_NGU": "Ngôn ngữ bài viết", "NHAN_VAT": "Nhân vật cố định của Page", "MA_BAI": "Mã bài (D1-B1...)",
    "CHU_DE_BAI": "Tình huống gây cười", "TIEU_DE_DU_KIEN": "Câu chốt gợi ý", "GOC_TRIEN_KHAI": "Bối cảnh và hành động", "DANG_BAI": "Kiểu hài", "MUC_TIEU": "Mục tiêu bài viết",
}
BIEN_ANH_BAI_HAI = {
    "TEN_PAGE": "Tên Page", "CHU_DE_PAGE": "Chủ đề / lĩnh vực của Page", "NEN_TANG": "Nền tảng đăng", "NHAN_VAT": "Nhân vật cố định của Page",
    "NOI_DUNG_BAI": "Chữ của bài đăng", "CANH": "Cảnh cần vẽ", "PHU_DE": "Phụ đề (câu chốt gây cười)", "TIEU_DE_BAI": "Tiêu đề / câu chốt của bài",
    "PHU_DE_YEU_CAU": "Yêu cầu về phụ đề (do AutoReup điền theo chế độ AI vẽ hoặc AutoReup vẽ)",
}
