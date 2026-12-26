# Tài liệu AutoReup

Mục lục tài liệu. Giới thiệu và cách chạy nhanh ở [../README.md](../README.md); quy ước và ràng buộc cho agent ở [../AGENTS.md](../AGENTS.md).

## Dùng và bảo trì

| File | Nội dung |
|---|---|
| [cai-dat.md](cai-dat.md) | Cài đặt và chạy, cấu hình biến môi trường, công cụ ngoài (ffmpeg, whisper, VieNeu...) |
| [tinh-nang.md](tinh-nang.md) | Mô tả chi tiết từng tính năng của giao diện và API tương ứng |
| [api.md](api.md) | Danh sách endpoint FastAPI (cấu trúc mã ở [../backend/AGENTS.md](../backend/AGENTS.md)) |
| [kien-truc-3-tang.md](kien-truc-3-tang.md) | Ba tầng AutoReup (Lưu trữ, Xử lý video, Studio) và cơ sở dữ liệu |
| [quy-trinh-chuan.md](quy-trinh-chuan.md) | Danh sách công đoạn dùng chung, phụ thuộc giữa các công đoạn, khi nào phải làm lại |
| [luu-giua-chung.md](luu-giua-chung.md) | Nguyên tắc "làm đến đâu lưu đến đó" cho việc dài |
| [chua-lam.md](chua-lam.md) | Việc đã cân nhắc nhưng chưa làm, kèm lý do và điều kiện để làm lại |

## Memory của project

[memory/](memory/): quyết định đã chốt với người dùng, giới hạn đã đo và bẫy, chia theo chủ đề. Mục lục ở [../MEMORY.md](../MEMORY.md).

## Quy ước viết tài liệu

- Tiếng Việt. Mỗi tên file, hàm, endpoint nhắc trong tài liệu phải còn tồn tại trong code; gỡ code thì sửa hoặc xoá phần tài liệu nhắc tới nó cùng lúc.
- Kế hoạch / lộ trình chỉ tồn tại khi còn việc. Làm xong thì chuyển phần giá trị lâu dài vào `memory/`, việc còn mở vào `chua-lam.md`, rồi xoá file kế hoạch.
- Quyết định gắn với một lần trao đổi với người dùng (ai chốt, ngày nào, lý do) ghi vào `memory/`, không ghi vào tài liệu tính năng.
