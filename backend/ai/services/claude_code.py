"""Dịch và viết nội dung bằng Claude Code CLI chạy không tương tác (`claude -p`), tính vào HẠN MỨC GÓI Claude (Pro / Max: cửa sổ 5 giờ và cửa sổ tuần),
KHÔNG dùng API key.

Người dùng (26/11/2026, kèm ảnh khối "Đang dịch bằng"): "thêm claude desktop đứng đầu ... đang dùng gói claude max nên còn dư token quá nhiều muốn tận dụng (lưu ý sử
dụng limit tuần chứ không phải API)", rồi "nếu Claude CLI lỗi thì cần hiển báo lỗi và vẫn dùng các trình dịch web khác".
- Không điều khiển ứng dụng Claude Desktop hay trang claude.ai: Desktop không có cổng cho chương trình khác gọi, còn điều khiển giao diện claude.ai bằng công cụ tự động là trái
  điều khoản của Anthropic. `claude -p` là cách chính thức để một chương trình gọi Claude bằng tài khoản gói đã đăng nhập trong Claude Code (dùng chung hạn mức với Desktop,
  claude.ai và Claude Code). File `claude_web.py` (tab Nội dung, điều khiển claude.ai qua trình duyệt) là việc khác, không dùng ở đây.
- Chắc chắn KHÔNG tính tiền API: xoá các biến môi trường làm Claude Code dùng key hay nhà cung cấp khác (`_BIEN_BO`) khỏi tiến trình con, và đọc tin `system/init` đầu tiên:
  `apiKeySource` khác "none" (đang dùng key chứ không phải đăng nhập gói, ví dụ đăng nhập bằng tài khoản Console) thì GIẾT tiến trình và báo lỗi. Không dùng `--bare`
  (chế độ đó CHỈ nhận API key, không đọc đăng nhập gói).
- Cách ly: chạy trong một thư mục tạm trống, `--setting-sources ""` (không đọc cài đặt, hook, CLAUDE.md của người dùng hay dự án), `--strict-mcp-config` (không MCP),
  `--tools ""` (không công cụ nào: chỉ trả chữ), `--no-session-persistence` (không lưu phiên vào lịch sử Claude Code).
- Hạn mức: mỗi lần gọi CLI trả tin `rate_limit_event` có mức đã dùng (0..1) và giờ reset của từng cửa sổ (`five_hour`, `seven_day`...). Lưu lại để hiện ở khối "Đang dịch
  bằng". Một cửa sổ đã dùng tới `nguong()` (mặc định 90%) thì tự NGHỈ tới giờ reset của cửa sổ đó, chừa phần còn lại cho việc khác của người dùng (viết code bằng Claude
  Code...). Bị từ chối vì hết hạn mức thì cũng nghỉ tới giờ reset. Lỗi lúc đó mang `het_luot = True` để chuỗi AI chuyển AI kế ngay, không thử lại.
- Lỗi khác (không tìm thấy CLI, chưa đăng nhập, treo, CLI báo lỗi): ghi vào bảng lỗi AI web (nguồn "claude", trừ các loại bảng đó bỏ qua) và TẠM BỎ QUA Claude
  `TAM_NGHI_LOI` giây (`san_sang()` False), để các lô sau đi thẳng sang ChatGPT → DeepSeek → ... thay vì lô nào cũng thử Claude rồi mới chuyển. Nút Dịch thử vẫn gọi được
  trong lúc tạm bỏ qua, dịch thử được thì hết tạm bỏ qua. Lỗi "sai định dạng" không tạm bỏ qua (Claude vẫn chạy, chỉ trả lời lệch).
- Gửi kèm ẢNH (09/12/2026, cho bước Claude kiểm ảnh bìa `kiem_anh_bia`): `hoi(..., anh=[(bytes, "image/jpeg")])` chạy thêm `--input-format stream-json` và đưa
  MỘT tin người dùng dạng JSON (khối ảnh base64 + khối chữ) vào stdin thay cho chữ thuần. Công tắc riêng `kiem_anh_bia` (mặc định bật) trong cùng file cấu hình:
  chỉ có tác dụng khi Claude đã bật.
"""

import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time

from fastapi import HTTPException

from backend.ai.services import chat_web, loi_ai_web
from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

LABEL = "Claude"
CONFIG_FILE = THU_MUC_DU_LIEU / "claude_code.json"
MODEL_MAC_DINH = "opus"                         # Opus (người dùng chọn 26/11/2026 sau bảng so sánh): văn dịch và biên tập phụ đề tốt nhất, chỉ chậm hơn Sonnet ~25%
MODEL_HOP_LE = ("sonnet", "opus", "haiku")       # KHÔNG có Fable: người dùng dặn "không sử dụng Fable" (26/11/2026; chậm gấp đôi, hạn mức tuần riêng hết rất nhanh)
EFFORT = os.environ.get("CLAUDE_CODE_EFFORT") or "low"     # dịch không cần suy nghĩ dài: nghĩ ít thì trả lời nhanh hơn
HOI_TOI_DA = 900.0                              # giây chờ MỘT lần gọi (lô 500 dòng của dịch dài cần vài phút)
HOI_LAI_TOI_THIEU = 120.0                       # giây chờ tối thiểu của lần hỏi lại sau câu trả lời rỗng (phần còn lại của hạn chờ có thể đã gần hết)
NGUONG_MAC_DINH = 0.9                           # một cửa sổ hạn mức đã dùng tới mức này thì nghỉ tới giờ reset của nó
CANH_BAO_TRUOC = 0.1                            # hạn mức TUẦN còn cách ngưỡng tự nghỉ ít hơn chừng này thì báo ở Cần chú ý (ngưỡng 90% -> báo từ 80%)
TAM_NGHI_LOI = 600                              # giây tạm bỏ qua Claude sau một lỗi không phải sai định dạng
NGHI_KHI_KHONG_RO_GIO = 3600                    # bị từ chối vì hết hạn mức mà CLI không báo giờ reset
GOI_CUNG_LUC = 2                                # số lần gọi CLI chạy song song (các quy trình song song)
TIM_CLI_LAI = 60                                # giây giữ kết quả tìm CLI
LOAI_ANH = ("image/jpeg", "image/png", "image/webp", "image/gif")

# Biến môi trường làm Claude Code dùng API key / nhà cung cấp khác thay vì đăng nhập gói, hoặc làm nó tưởng đang chạy lồng trong một phiên Claude Code khác
_BIEN_BO = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "ANTHROPIC_CUSTOM_HEADERS",
            "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_OAUTH_TOKEN",
            "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")
_HE_THONG = ("You are a careful assistant used by a local video re-upload tool. Do exactly what the user's message asks and reply with only the requested "
             "output, in exactly the format it asks for, with no comment before or after it.")
_TEN_CUA_SO = {"five_hour": "5 giờ", "seven_day": "tuần", "seven_day_opus": "tuần (Opus)", "seven_day_sonnet": "tuần (Sonnet)"}
_HET_HAN_MUC_RE = re.compile(r"usage limit|hit your (?:usage )?limit|limit reached|limit will reset|out of (?:extra )?usage", re.I)
_CHUA_DANG_NHAP_RE = re.compile(r"/login|not logged in|log in|invalid api key|oauth|authenticat|unauthori[sz]ed|credential", re.I)

KHONG_CO_CLI = ("Không tìm thấy Claude Code trên máy: cài Claude Code (hoặc extension Claude Code của VS Code) và đăng nhập bằng tài khoản gói Claude, "
                "hoặc đặt biến môi trường CLAUDE_CODE_CLI là đường dẫn tới claude.exe.")

_cfg_khoa = threading.Lock()
_goi_khoa = threading.BoundedSemaphore(GOI_CUNG_LUC)
_cli = {"luc": 0.0, "duong": None}


class ClaudeCodeLoi(chat_web.WebChatError):
    """Lỗi khi gọi Claude Code CLI: cùng họ với lỗi DeepSeek / ChatGPT để các vòng thử lại và chuỗi AI (`dich_dai._retrying`, `_thu_lan_luot`) bắt được."""
    het_luot = False


class ClaudeCodeHetLuot(ClaudeCodeLoi):
    """Hạn mức gói đã tới ngưỡng tự nghỉ hoặc bị từ chối: chuyển AI kế ngay, không thử lại (bảng lỗi AI web bỏ qua lớp có chữ "hetluot")."""
    het_luot = True


class ClaudeTraLoiRong(ClaudeCodeLoi):
    """CLI báo xong (`subtype` success) mà câu trả lời rỗng. Lỗi AI web #113 (01/12/2026, gắn nhãn cảm xúc): một lần duy nhất, các lượt sau vẫn chạy, nhưng lỗi
    đó làm Claude bị tạm bỏ qua `TAM_NGHI_LOI` giây và bảng lỗi không cho biết vì sao rỗng. Nay `hoi` hỏi lại ngay MỘT lần; lỗi mang `chan_doan` (các trường
    của tin `result`: stop_reason, số lượt, số token ra...). `tu_choi`: Claude dừng vì từ chối (stop_reason "refusal"), hỏi lại cũng vậy nên không hỏi lại."""
    tu_choi = False


_TRUONG_CHAN_DOAN = ("stop_reason", "terminal_reason", "num_turns", "duration_ms", "duration_api_ms")


def _chan_doan_ket_qua(r: dict) -> str:
    """Các trường MÔ TẢ của tin `result` (không có chữ trả lời hay lời nhờ) cho dòng Chẩn đoán của bảng lỗi."""
    phan = [f"{k}={r[k]}" for k in _TRUONG_CHAN_DOAN if r.get(k) not in (None, "")]
    u = r.get("usage") if isinstance(r.get("usage"), dict) else {}
    phan += [f"{k}={u[k]}" for k in ("input_tokens", "output_tokens") if u.get(k) is not None]
    return ", ".join(phan) or "tin result không có trường mô tả nào"


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Claude Code")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    """Đọc lỗi thì ném ra chứ KHÔNG ghi: coi như trống rồi ghi đè sẽ mất công tắc bật, mô hình và ngưỡng người dùng đã chọn."""
    with _cfg_khoa:
        cfg = doc_json(CONFIG_FILE, "cấu hình Claude Code")
        cfg = cfg if isinstance(cfg, dict) else {}
        cfg.update(changes)
        ghi_json(CONFIG_FILE, cfg, "cấu hình Claude Code")


def _ghi_so(**changes) -> None:
    """Ghi số liệu phụ (lần gần nhất, tạm nghỉ). Không ghi được thì chỉ báo ở cửa sổ server: đừng vứt câu trả lời Claude đã cho (14/12/2026)."""
    try:
        _update_config(**changes)
    except HTTPException as e:
        print(f"Claude Code: {e.detail}")


def enabled() -> bool:
    """Mặc định TẮT: chỉ chạy khi người dùng bật (gọi CLI là tiêu hạn mức gói của họ; test chạy với dữ liệu tạm cũng không bao giờ gọi CLI thật)."""
    return _read_config().get("enabled") is True


def model() -> str:
    m = str(_read_config().get("model") or "").strip()
    return m if m in MODEL_HOP_LE else MODEL_MAC_DINH


def nguong() -> float:
    try:
        x = float(_read_config().get("nguong") or NGUONG_MAC_DINH)
    except (TypeError, ValueError):
        return NGUONG_MAC_DINH
    return min(1.0, max(0.1, x))


def kiem_anh_bia_bat() -> bool:
    """Công tắc "Claude kiểm ảnh bìa" (mặc định BẬT: chỉ chạy khi chính Claude đã bật, nên máy chưa bật Claude không gọi gì)."""
    return _read_config().get("kiem_anh_bia") is not False


def cap_nhat(enabled_: bool | None = None, model_: str | None = None, nguong_phan_tram: int | None = None, kiem_anh_bia: bool | None = None) -> dict:
    """Bật/tắt, đổi model (sonnet | opus | haiku; KHÔNG Fable), đổi ngưỡng tự nghỉ (phần trăm, 10..100), bật/tắt Claude kiểm ảnh bìa. Trả `status()`."""
    doi = {}
    if kiem_anh_bia is not None:
        doi["kiem_anh_bia"] = bool(kiem_anh_bia)
    if model_ is not None:
        m = str(model_).strip().lower()
        if m not in MODEL_HOP_LE:
            raise HTTPException(400, f"Model không hợp lệ: chọn một trong {', '.join(MODEL_HOP_LE)}.")
        doi["model"] = m
    if nguong_phan_tram is not None:
        if not 10 <= int(nguong_phan_tram) <= 100:
            raise HTTPException(400, "Ngưỡng tự nghỉ phải từ 10 đến 100 (%).")
        doi["nguong"] = int(nguong_phan_tram) / 100
    if enabled_ is not None:
        if enabled_ and not tim_cli():
            raise HTTPException(409, KHONG_CO_CLI)
        doi["enabled"] = bool(enabled_)
        if enabled_:
            doi.update(tam_nghi_den=None, tam_nghi_loi=None)      # bật lại: thử ngay, không chờ hết tạm bỏ qua
    if doi:
        _update_config(**doi)
    return status()


# ---------------------------------------------------------------- tìm CLI

def _phien_ban(p: Path) -> tuple:
    m = re.search(r"claude-code-(\d+(?:\.\d+)*)", str(p).replace("\\", "/"))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def _tim_cli() -> str | None:
    rieng = (os.environ.get("CLAUDE_CODE_CLI") or "").strip()
    if rieng:
        return rieng if Path(rieng).is_file() else None
    for ten in ("claude.exe", "claude"):
        p = shutil.which(ten)
        if p:
            return p
    nha = Path.home()
    for p in (nha / ".local" / "bin" / "claude.exe", nha / ".local" / "bin" / "claude"):
        if p.is_file():
            return str(p)
    # bản đi kèm extension Claude Code của VS Code (và các trình soạn thảo cùng họ): lấy bản mới nhất, thư mục bản cũ bị xoá khi extension cập nhật
    cac = []
    for goc in (".vscode", ".vscode-insiders", ".cursor", ".windsurf"):
        d = nha / goc / "extensions"
        if d.is_dir():
            cac += [p for p in d.glob("anthropic.claude-code-*/resources/native-binary/claude*") if p.is_file()]
    return str(max(cac, key=_phien_ban)) if cac else None


def tim_cli() -> str | None:
    """Đường dẫn Claude Code CLI, hoặc None. Thứ tự: biến môi trường CLAUDE_CODE_CLI, `claude` trên PATH, ~/.local/bin, bản đi kèm extension VS Code mới nhất."""
    bay_gio = time.time()
    if bay_gio - _cli["luc"] < TIM_CLI_LAI:
        return _cli["duong"]
    try:
        duong = _tim_cli()
    except OSError:
        duong = None
    _cli.update(luc=bay_gio, duong=duong)
    return duong


# ---------------------------------------------------------------- hạn mức, nghỉ, tạm bỏ qua

def _ten_cua_so(ma: str) -> str:
    return _TEN_CUA_SO.get(ma) or ma.replace("_", " ")


def _gio(epoch: float) -> str:
    return time.strftime("%H:%M %d/%m", time.localtime(epoch)) if epoch else "?"


def _ghi_han_muc(info: dict) -> None:
    """Lưu mức đã dùng từ `rate_limit_event.rate_limit_info`; cửa sổ nào tới ngưỡng hoặc bị từ chối thì đặt nghỉ tới giờ reset của nó."""
    cua_so = {}
    for ma, x in ((info.get("unifiedWindows") or {}).items()):
        if isinstance(x, dict) and isinstance(x.get("utilization"), (int, float)):
            cua_so[ma] = {"ti_le": float(x["utilization"]), "reset": float(x.get("resetsAt") or 0), "status": str(x.get("status") or "")}
    doi = {"han_muc": {"cua_so": cua_so, "luc": time.time()}}
    n, den, ly_do = nguong(), 0.0, ""
    for ma, x in cua_so.items():
        tu_choi = x["status"] not in ("", "allowed", "allowed_warning")
        if (tu_choi or x["ti_le"] >= n) and x["reset"] > den:
            den = x["reset"]
            ly_do = (f"hạn mức {_ten_cua_so(ma)} đã hết" if tu_choi
                     else f"hạn mức {_ten_cua_so(ma)} đã dùng {round(x['ti_le'] * 100)}% (ngưỡng tự nghỉ {round(n * 100)}%)")
    if not den and str(info.get("status") or "") == "rejected":
        den = float(info.get("resetsAt") or 0) or time.time() + NGHI_KHI_KHONG_RO_GIO
        ly_do = "hạn mức gói đã hết"
    if not den and info.get("isUsingOverage"):
        # đang tính vào "dùng thêm" (trả tiền theo mức dùng, như API): người dùng chỉ muốn dùng hạn mức gói, nên dừng tới giờ reset
        den = float(info.get("resetsAt") or 0) or time.time() + NGHI_KHI_KHONG_RO_GIO
        ly_do = "hạn mức gói đã hết, đang tính vào phần dùng thêm (trả tiền)"
    if den > time.time():
        doi.update(nghi_den=den, nghi_ly_do=ly_do)
    _update_config(**doi)


def con_nghi_giay() -> int:
    """Số giây còn nghỉ vì hạn mức (0 = không nghỉ)."""
    try:
        return max(0, int(float(_read_config().get("nghi_den") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def dang_het_luot() -> bool:
    return con_nghi_giay() > 0


def con_tam_nghi_giay() -> int:
    """Số giây còn tạm bỏ qua Claude sau một lỗi (0 = không)."""
    try:
        return max(0, int(float(_read_config().get("tam_nghi_den") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def _tam_nghi(loi: BaseException) -> None:
    _ghi_so(tam_nghi_den=time.time() + TAM_NGHI_LOI, tam_nghi_loi=str(loi)[:300])


def _het_tam_nghi() -> None:
    if _read_config().get("tam_nghi_den"):
        _ghi_so(tam_nghi_den=None, tam_nghi_loi=None)


def san_sang() -> bool:
    """Đã bật, có CLI, không đang nghỉ vì hạn mức, không đang tạm bỏ qua vì lỗi."""
    try:
        return enabled() and bool(tim_cli()) and not dang_het_luot() and not con_tam_nghi_giay()
    except Exception:
        return False


def _set_last(ok: bool, message: str = "", giay: float | None = None) -> None:
    _ghi_so(last={"ok": ok, "message": message[:300], "at": time.time(), "giay": round(giay, 1) if giay is not None else None})


def status() -> dict:
    cfg = _read_config()
    cli = tim_cli()
    return {"label": LABEL, "enabled": cfg.get("enabled") is True, "cli": cli or "", "model": model(), "nguong": round(nguong() * 100),
            "han_muc": cfg.get("han_muc") or {}, "nghi_con": con_nghi_giay(), "nghi_ly_do": str(cfg.get("nghi_ly_do") or ""),
            "tam_nghi_con": con_tam_nghi_giay(), "tam_nghi_loi": str(cfg.get("tam_nghi_loi") or ""), "last": cfg.get("last") or {},
            "kiem_anh_bia": cfg.get("kiem_anh_bia") is not False}


def canh_bao_han_muc(bay_gio: float | None = None) -> dict | None:
    """Cho Cần chú ý (28/11/2026): Claude đứng đầu chuỗi dịch, tới ngưỡng thì tự nghỉ và mọi bước dịch chuyển sang AI kế tiếp (có lúc AI đó đang bị Cloudflare
    chặn), nên báo TRƯỚC. {"kieu": "nghi", "ly_do", "den"} khi đang nghỉ vì hạn mức; {"kieu": "gan_het", "cua_so", "ti_le", "reset", "nguong"} khi một cửa sổ TUẦN
    đã dùng từ `nguong() - CANH_BAO_TRUOC` (số đo từ lần gọi gần nhất, cửa sổ đã qua giờ reset thì bỏ); None khi tắt hoặc chưa tới mức báo."""
    if not enabled():
        return None
    bay_gio = time.time() if bay_gio is None else bay_gio
    cfg = _read_config()
    try:
        den = float(cfg.get("nghi_den") or 0)
    except (TypeError, ValueError):
        den = 0.0
    if den > bay_gio:
        return {"kieu": "nghi", "ly_do": str(cfg.get("nghi_ly_do") or "hạn mức gói"), "den": den}
    muc = max(0.0, nguong() - CANH_BAO_TRUOC)
    cua_so = ((cfg.get("han_muc") or {}).get("cua_so") or {})
    tuan = [(ma, x) for ma, x in cua_so.items() if ma.startswith("seven_day") and isinstance(x, dict)
            and float(x.get("ti_le") or 0) >= muc and float(x.get("reset") or 0) > bay_gio]
    if not tuan:
        return None
    ma, x = max(tuan, key=lambda kv: float(kv[1].get("ti_le") or 0))
    return {"kieu": "gan_het", "cua_so": _ten_cua_so(ma), "ti_le": float(x["ti_le"]), "reset": float(x["reset"]), "nguong": nguong()}


def ghi_chu() -> str:
    """Một dòng cho khối "Đang dịch bằng": vì sao chưa dùng được, hoặc mức đã dùng của gói."""
    st = status()
    if not st["cli"]:
        return KHONG_CO_CLI
    if not st["enabled"]:
        return "Đang tắt. Bật thì Claude dịch trước tiên, tính vào hạn mức gói (không tính tiền API)."
    if st["nghi_con"]:
        cfg = _read_config()
        return f"Đang nghỉ tới {_gio(float(cfg.get('nghi_den') or 0))} vì {st['nghi_ly_do'] or 'hạn mức gói'}: các AI sau làm thay."
    if st["tam_nghi_con"]:
        return (f"Tạm bỏ qua khoảng {max(1, st['tam_nghi_con'] // 60)} phút vì vừa lỗi (xem dòng lỗi bên dưới): các AI sau làm thay. "
                "Bấm Dịch thử để thử lại ngay.")
    cua_so = (st["han_muc"] or {}).get("cua_so") or {}
    dung = [f"{_ten_cua_so(ma)} {round(x['ti_le'] * 100)}%" for ma, x in sorted(cua_so.items(), key=lambda kv: kv[0] != "seven_day")]
    if dung:
        return f"Hạn mức gói đã dùng: {', '.join(dung)} (tự nghỉ khi tới {st['nguong']}%). Model {st['model']}."
    return f"Tính vào hạn mức gói, không tính tiền API; tự nghỉ khi một hạn mức đã dùng tới {st['nguong']}%. Model {st['model']}."


# ---------------------------------------------------------------- gọi CLI

def _moi_truong() -> dict:
    return {k: v for k, v in os.environ.items() if k.upper() not in _BIEN_BO}


def _thu_muc_chay() -> str:
    d = Path(tempfile.gettempdir()) / "autoreup-claude-code"         # thư mục trống: không có CLAUDE.md hay cài đặt dự án nào để CLI đọc
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


def _lenh(cli: str, co_anh: bool = False) -> list:
    lenh = [cli, "-p", "--output-format", "stream-json", "--verbose", "--model", model(), "--effort", EFFORT,
            "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--disable-slash-commands",
            "--no-chrome", "--system-prompt", _HE_THONG]
    return lenh + ["--input-format", "stream-json"] if co_anh else lenh


def _dau_vao(prompt: str, anh: list | None) -> bytes:
    """Thứ ghi vào stdin: chữ thuần, hoặc (có ảnh) MỘT dòng JSON tin người dùng của `--input-format stream-json`: các khối ảnh base64 rồi khối chữ."""
    if not anh:
        return prompt.encode("utf-8")
    noi_dung = []
    for du_lieu, loai in anh:
        if loai not in LOAI_ANH:
            raise ClaudeCodeLoi(f"Loại ảnh không gửi được cho Claude: {loai}")
        noi_dung.append({"type": "image", "source": {"type": "base64", "media_type": loai, "data": base64.b64encode(du_lieu).decode("ascii")}})
    noi_dung.append({"type": "text", "text": prompt})
    return (json.dumps({"type": "user", "message": {"role": "user", "content": noi_dung}}, ensure_ascii=False) + "\n").encode("utf-8")


def _chay(prompt: str, timeout: float, anh: list | None = None) -> str:
    """Chạy CLI MỘT lần (lời nhờ qua stdin, không vướng giới hạn độ dài dòng lệnh của Windows), trả chữ trả lời. Lỗi là ClaudeCodeLoi / ClaudeCodeHetLuot.
    `anh`: [(bytes, loại MIME)] gửi kèm (xem `_dau_vao`)."""
    cli = tim_cli()
    if not cli:
        raise ClaudeCodeLoi(KHONG_CO_CLI)
    dau_vao = _dau_vao(prompt, anh)
    try:
        proc = subprocess.Popen(_lenh(cli, True) if anh else _lenh(cli), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=_thu_muc_chay(),
                                env=_moi_truong(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        _cli["luc"] = 0.0                                                  # tìm lại CLI ở lần sau (extension vừa cập nhật, thư mục cũ đã xoá)
        raise ClaudeCodeLoi(f"Không chạy được Claude Code ({cli}): {e}") from None
    kq = {"init": None, "result": None, "rate": None, "sai_nguon": None}

    def doc_ra():
        for dong in proc.stdout:
            try:
                o = json.loads(dong.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(o, dict):
                continue
            loai = o.get("type")
            if loai == "system" and o.get("subtype") == "init":
                kq["init"] = o
                if o.get("apiKeySource") != "none":                       # đang dùng key (tính tiền API) chứ không phải đăng nhập gói: dừng trước khi kịp hỏi
                    kq["sai_nguon"] = str(o.get("apiKeySource") or "không rõ")
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    return
            elif loai == "rate_limit_event":
                kq["rate"] = o.get("rate_limit_info") or {}
                try:
                    _ghi_han_muc(kq["rate"])
                except Exception:
                    pass
            elif loai == "result":
                kq["result"] = o

    loi_ra = []
    t_doc = threading.Thread(target=doc_ra, daemon=True)
    t_loi = threading.Thread(target=lambda: loi_ra.append(proc.stderr.read()), daemon=True)
    t_doc.start()
    t_loi.start()
    try:
        proc.stdin.write(dau_vao)
        proc.stdin.close()
    except OSError:
        pass                                                               # CLI đã thoát (bị giết vì sai nguồn đăng nhập...): xử lý ở dưới
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        raise ClaudeCodeLoi(f"Claude không trả lời sau {int(timeout)} giây (Claude Code bị treo hoặc máy chủ quá tải).") from None
    finally:
        t_doc.join(10)
        t_loi.join(2)
        for ong in (proc.stdin, proc.stdout, proc.stderr):
            try:
                ong.close()
            except OSError:
                pass

    if kq["sai_nguon"]:
        raise ClaudeCodeLoi(f"Claude Code đang dùng {kq['sai_nguon']} (tính tiền API) chứ không phải đăng nhập gói Claude, nên KHÔNG gọi. Mở Claude Code, gõ /login và chọn "
                            "tài khoản Claude có gói (Pro/Max).")
    r = kq["result"]
    if r is not None and kq["init"] is None:
        raise ClaudeCodeLoi("Claude Code không báo nguồn đăng nhập (thiếu tin init), không chắc đang dùng hạn mức gói nên không dùng kết quả. Có thể bản Claude Code "
                            "đã đổi cách báo: cần sửa claude_code.py.")
    if r is None:
        loi = " ".join(b"".join(loi_ra).decode("utf-8", "replace").split())[:200]
        raise ClaudeCodeLoi(f"Claude Code dừng mà không trả kết quả (mã thoát {proc.returncode})" + (f": {loi}" if loi else "."))
    if r.get("is_error") or r.get("subtype") != "success":
        chu = " ".join(str(r.get("result") or r.get("subtype") or "lỗi không rõ").split())[:200]
        rate = kq["rate"] or {}
        if str(rate.get("status") or "") == "rejected" or _HET_HAN_MUC_RE.search(chu):
            if not dang_het_luot():
                den = float(rate.get("resetsAt") or 0) or time.time() + NGHI_KHI_KHONG_RO_GIO
                _ghi_so(nghi_den=den, nghi_ly_do="hạn mức gói đã hết")
            raise ClaudeCodeHetLuot(f"Claude hết hạn mức gói, nghỉ tới {_gio(float(_read_config().get('nghi_den') or 0))}: {chu}")
        if _CHUA_DANG_NHAP_RE.search(chu):
            raise ClaudeCodeLoi(f"Claude Code chưa đăng nhập hoặc phiên đăng nhập đã hết hạn: mở Claude Code, gõ /login bằng tài khoản gói Claude ({chu}).")
        raise ClaudeCodeLoi(f"Claude Code báo lỗi: {chu}")
    tra_loi = str(r.get("result") or "")
    if not tra_loi.strip():
        tu_choi = str(r.get("stop_reason") or "") == "refusal"
        e = ClaudeTraLoiRong("Claude từ chối trả lời lời nhờ này (trả lời rỗng, stop_reason refusal)." if tu_choi else "Claude trả lời rỗng.")
        e.tu_choi, e.chan_doan = tu_choi, _chan_doan_ket_qua(r)
        raise e
    return tra_loi


def hoi(prompt: str, done=None, timeout: float | None = None, bo_qua_tam_nghi: bool = False, anh: list | None = None,
        thao_tac: str = "gọi Claude Code CLI (dịch / viết nội dung)") -> str:
    """Gửi MỘT lời nhờ (mỗi lần là một phiên mới, không giữ ngữ cảnh giữa các lần gọi), trả chữ trả lời.
    `done` (cùng quy ước với AI web chat) chỉ để giữ cùng chữ ký: CLI trả trọn câu trả lời một lần, người gọi tự đọc và tự hỏi lại phần thiếu.
    `anh`: [(bytes, loại MIME)] gửi kèm lời nhờ; `thao_tac`: tên việc ghi ở bảng lỗi AI web.
    Lỗi luôn là ClaudeCodeLoi (họ WebChatError); lỗi không phải hết hạn mức thì được ghi vào bảng lỗi AI web và Claude bị tạm bỏ qua `TAM_NGHI_LOI` giây."""
    if not enabled():
        raise ClaudeCodeLoi("Claude (Claude Code) đang tắt ở trang AI dịch.")
    if dang_het_luot():
        cfg = _read_config()
        raise ClaudeCodeHetLuot(f"Claude đang nghỉ tới {_gio(float(cfg.get('nghi_den') or 0))} vì {cfg.get('nghi_ly_do') or 'hạn mức gói'}.")
    if not bo_qua_tam_nghi and con_tam_nghi_giay():
        raise ClaudeCodeLoi(f"Claude đang tạm bỏ qua vì vừa lỗi: {_read_config().get('tam_nghi_loi') or 'không rõ'}")
    t0 = time.perf_counter()
    han = timeout or HOI_TOI_DA
    with _goi_khoa:
        try:
            try:
                tra_loi = _chay(prompt, han, anh)
            except ClaudeTraLoiRong as e:
                if e.tu_choi:
                    raise
                tra_loi = _chay(prompt, max(HOI_LAI_TOI_THIEU, han - (time.perf_counter() - t0)), anh)      # lỗi #113: rỗng một lần thì hỏi lại ngay một lần
        except ClaudeCodeLoi as e:
            _set_last(False, str(e), time.perf_counter() - t0)
            if not e.het_luot:
                _tam_nghi(e)
                loi_ai_web.ghi_loi("claude", thao_tac, e)
            raise
    _set_last(True, "", time.perf_counter() - t0)
    _het_tam_nghi()
    return tra_loi
