# api/

Chỉ có `index.py`: điểm vào cho Vercel, không chứa logic. Toàn bộ backend nằm ở [../backend/](../backend/) (xem [../backend/CLAUDE.md](../backend/CLAUDE.md)). Không thêm file Python khác vào đây vì Vercel sẽ coi mỗi file là một hàm riêng; không đổi tên biến `app` hay tên file (`vercel.json` rewrite `/api/*` → `/api/index`).
