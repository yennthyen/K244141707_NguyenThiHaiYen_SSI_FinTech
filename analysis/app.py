"""
Điểm vào của ứng dụng đa trang (điều hướng bằng st.navigation).
Chạy:  streamlit run analysis/app.py   (hoặc  streamlit run app.py  nếu đang đứng trong thư mục analysis)

Các trang con nằm trong thư mục pages/ và được tìm theo tiền tố tên file ("1_", "2_"),
nên đổi tên file (thêm emoji, tiếng Việt...) không làm hỏng menu.
Có 4 trang: Tổng quan (hàm home), 1_ Radar, 2_ Realtime, 3_ Bản tin.
Khi dùng st.navigation, Streamlit KHÔNG tự liệt kê pages/ nữa - menu chỉ gồm các trang khai báo ở đây.

ẢNH MINH HOẠ TRANG TỔNG QUAN (khối "Mục tiêu và đối tượng"):
  - Cách 1: đặt file ảnh vào  analysis/assets/hero.png  (hoặc .jpg / .jpeg / .webp) - tự được nhận.
  - Cách 2: gán đường dẫn file hoặc URL ảnh (Unsplash/Pexels...) cho HERO_IMAGE bên dưới.
  - Không có ảnh: dùng sẵn biểu đồ độ sâu sổ lệnh vẽ bằng SVG (tông tối + xanh Neon).
"""
import random
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from ui import (NEON, NEON_RED, PALETTE, card_head, feature_cards_clickable, hero, html_table,
                illustration, info_cards, panel, section_title, setup_theme, footer, nav_card, inject_extra_css)

# set_page_config chỉ gọi MỘT lần ở đây; các trang con không gọi lại.
st.set_page_config(page_title="VN30 Liquidity Radar", page_icon="📡", layout="wide")

theme = setup_theme()   # vẽ nút Sáng/Tối + chèn CSS; chỉ gọi MỘT lần ở đây
if "shared_uploaded_file" not in st.session_state:
    st.session_state.shared_uploaded_file = None

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"


def _find_pages_dir() -> Path:
    """Tìm thư mục chứa các trang con (1_*.py, 2_*.py...). Chịu được cả trường hợp lồng pages/pages."""
    candidates = [
        BASE_DIR / "pages",
        BASE_DIR / "pages" / "pages",
        BASE_DIR.parent / "pages",
        BASE_DIR.parent / "analysis" / "pages",
        Path.cwd() / "pages",
        Path.cwd() / "analysis" / "pages",
    ]
    if BASE_DIR.name == "pages":        # app.py lỡ nằm trong pages/
        candidates.insert(0, BASE_DIR)
    for d in candidates:
        if d.is_dir() and any(d.glob("[0-9]_*.py")):
            return d.resolve()
    return BASE_DIR / "pages"


PAGES_DIR = _find_pages_dir()
# Trang Radar đọc out/ ở thư mục gốc dự án (cha của analysis/); app.py nằm trong analysis/ nên thử cả hai vị trí.
CSV_CANDIDATES = [BASE_DIR.parent / "out" / "metrics_symbol_day.csv",
                  BASE_DIR / "out" / "metrics_symbol_day.csv",
                  Path.cwd() / "out" / "metrics_symbol_day.csv"]

# Ảnh minh hoạ: đường dẫn file hoặc URL (vd. "https://images.unsplash.com/photo-...?w=1200").
# Để trống: tự tìm assets/hero.*; không có thì dùng minh hoạ SVG vẽ sẵn.
HERO_IMAGE = ""

# Sparkline trên thẻ tính năng: số phiên gần nhất được vẽ và cách dò cột trong CSV.
SPARK_POINTS = 30
# Nếu tự dò cột chưa đúng, ép tên cột cụ thể, ví dụ {"orderbook": "spread_bps", "score": "composite"}.
SPARK_COLUMNS: dict = {}
SPARK_SPECS = {
    # key thẻ: keys = từ khoá tìm trong tên cột (ưu tiên từ trái sang phải), abs = lấy |giá trị|
    "orderbook": dict(keys=("spread",), abs=False, color=NEON),
    "alerts": dict(keys=("n_alert", "alert", "canh_bao", "amihud"), abs=False, color=NEON_RED),
    "score": dict(keys=("composite", "score"), abs=False, color=NEON),
    # obi3_mean đứng trước: tránh chọn nhầm obi3_std (tên ngắn hơn)
    "views": dict(keys=("obi3_mean", "obi"), abs=True, color=PALETTE[1]),
}


def _page_file(prefix: str) -> str:
    """Tìm file trang theo tiền tố (vd. '1_' khớp '1_📡_Radar_thanh_khoan.py'). Trả về đường dẫn tuyệt đối."""
    matches = sorted(PAGES_DIR.glob(f"{prefix}*.py"))
    if not matches:
        st.error(f"Không tìm thấy file trang bắt đầu bằng '{prefix}' trong {PAGES_DIR}.")
        st.stop()
    return str(matches[0])


# ----------------------------------------------------------------------------
# HỘP THOẠI GIẢI THÍCH (st.dialog; tự lùi về expander nếu Streamlit quá cũ)
# ----------------------------------------------------------------------------
_dialog = getattr(st, "dialog", None) or getattr(st, "experimental_dialog", None)


def _show(title: str, body) -> None:
    if _dialog is not None:
        try:
            _dialog(title, width="large")(body)()
            return
        except TypeError:  # bản cũ chưa có tham số width
            _dialog(title)(body)()
            return
    with st.expander(title, expanded=True):
        body()


def _note(text: str) -> None:
    st.markdown(f'<div class="vr-note">{text}</div>', unsafe_allow_html=True)


def _body_orderbook() -> None:
    # Sổ lệnh giả định (giá: nghìn đồng, khối lượng: cổ phiếu) để minh hoạ công thức
    bids = [(60.0, 50_000), (59.9, 80_000), (59.8, 120_000)]
    asks = [(60.1, 30_000), (60.2, 40_000), (60.3, 60_000)]
    bid1, ask1 = bids[0][0], asks[0][0]
    mid = (bid1 + ask1) / 2
    spread = ask1 - bid1
    spread_bps = spread / mid * 1e4
    tick = 0.1  # bước giá HOSE với giá từ 50.000 đồng trở lên: 100 đồng
    sum_bid, sum_ask = sum(v for _, v in bids), sum(v for _, v in asks)
    obi = (sum_bid - sum_ask) / (sum_bid + sum_ask)
    val_bid = sum(p * 1000 * v for p, v in bids) / 1e9
    val_ask = sum(p * 1000 * v for p, v in asks) / 1e9

    st.markdown("Ví dụ minh hoạ với một sổ lệnh giả định (giá tính bằng nghìn đồng):")
    html_table(pd.DataFrame({
        "Mức": ["1 (tốt nhất)", "2", "3"],
        "Giá mua": [b[0] for b in bids], "KL mua": [b[1] for b in bids],
        "Giá bán": [a[0] for a in asks], "KL bán": [a[1] for a in asks],
    }), decimals=1, signed=False)

    t1, t2, t3 = st.tabs(["Spread", "OBI (mất cân bằng)", "Độ sâu 3 mức"])
    with t1:
        st.markdown("**Spread** là chênh lệch giữa giá bán tốt nhất và giá mua tốt nhất, "
                    "phản ánh chi phí mua rồi bán ngay lập tức. Càng thấp càng tốt.")
        st.latex(r"\text{Spread (bps)}=\frac{Ask_1-Bid_1}{(Ask_1+Bid_1)/2}\times 10{,}000")
        st.latex(r"\text{Spread (bước giá)}=\frac{Ask_1-Bid_1}{\text{bước giá}}")
        st.markdown(f"Ví dụ: Mid = ({ask1} + {bid1}) / 2 = **{mid:.2f}**; "
                    f"Spread = {spread:.1f} / {mid:.2f} × 10.000 = **{spread_bps:.2f} bps**, "
                    f"tức **{spread / tick:.0f} bước giá**.")
    with t2:
        st.markdown("**OBI** (Order Book Imbalance) so sánh khối lượng chờ mua và chờ bán ở 3 mức giá tốt nhất. "
                    "Dương: áp lực mua; âm: áp lực bán; luôn nằm trong [−1, 1].")
        st.latex(r"OBI=\frac{\sum Bid-\sum Ask}{\sum Bid+\sum Ask}")
        st.markdown(f"Ví dụ: ΣBid = {sum_bid:,}; ΣAsk = {sum_ask:,}; "
                    f"OBI = ({sum_bid:,} − {sum_ask:,}) / ({sum_bid:,} + {sum_ask:,}) = **{obi:.3f}**, "
                    "sổ lệnh nghiêng về phía mua.")
        _note("Radar dùng |OBI|: càng gần 0 càng cân bằng. Cột “tỷ lệ thời gian |OBI| > 0.5” cho biết "
              "mã mất cân bằng mạnh trong bao lâu.")
    with t3:
        st.markdown("**Độ sâu** là tổng giá trị đang chờ khớp ở 3 mức giá tốt nhất. "
                    "Càng cao thì sổ lệnh càng chịu được lệnh lớn mà ít bị trượt giá.")
        st.latex(r"Depth_3=\sum_{i=1}^{3}\left(Gia_i\times KL_i\right)\ \text{(mua và bán)}")
        st.markdown(f"Ví dụ: bên mua = **{val_bid:.3f} tỷ**, bên bán = **{val_ask:.3f} tỷ**, "
                    f"tổng độ sâu 3 mức = **{val_bid + val_ask:.3f} tỷ đồng**.")
    _note("Số liệu trong ví dụ là giả định để minh hoạ. Định nghĩa chính xác nằm trong compute_metrics.py.")


def _body_alerts() -> None:
    st.markdown("Một mã bị gắn cảnh báo khi chỉ số của nó rơi vào nhóm **cực trị khoảng 10%** của chính "
                "dữ liệu đã thu thập (phân vị p90 hoặc p10).")
    html_table(pd.DataFrame({
        "Chỉ số": ["Spread", "Độ sâu 3 mức", "Amihud (5 phút)", "Days to Liquidate", "|OBI|"],
        "Điều kiện cảnh báo": ["> p90", "< p10", "> p90", "> p90", "> p90"],
        "Ý nghĩa": ["Chi phí mua-bán cao bất thường", "Sổ lệnh mỏng bất thường",
                    "Giá dễ bị đẩy khi có lệnh", "Khó thoát vị thế", "Mất cân bằng mua/bán mạnh"],
    }), signed=False)

    t1, t2 = st.tabs(["Amihud", "Days to Liquidate"])
    with t1:
        st.latex(r"\text{Amihud}=\frac{1}{N}\sum_{t}\frac{|r_t|}{V_t}")
        st.markdown("Với r là lợi suất mỗi thanh 5 phút, V là giá trị giao dịch của thanh đó, "
                    "N là số thanh có giao dịch. Chỉ số cho biết giá dịch chuyển bao nhiêu trên mỗi đồng giao dịch.")
        a, b = 0.2 / 10, 0.2 / 40
        st.markdown(f"Ví dụ (đơn vị minh hoạ): cùng r = 0,2%, mã A giao dịch 10 tỷ → **{a:.3f}**; "
                    f"mã B giao dịch 40 tỷ → **{b:.3f}**. Mã B hấp thụ lệnh tốt hơn.")
    with t2:
        st.latex(r"DTL=\frac{\text{Vị thế giả định}}{ADV\times \text{tỷ lệ tham gia}}")
        pos, adv, part = 50, 100, 0.10
        st.markdown(f"Ví dụ: vị thế {pos} tỷ, ADV {adv} tỷ/ngày, tham gia {part:.0%} khối lượng ngày → "
                    f"**{pos / (adv * part):.0f} ngày** để thoát hết vị thế.")
    _note("Ngưỡng p90/p10 tính trên chính mẫu hiện có. Khi dữ liệu dưới 5 phiên (cờ pool<5_ngay), "
          "ngưỡng chưa ổn định nên hãy xem cảnh báo như tham khảo.")


def _body_score() -> None:
    st.markdown("**Composite (0–100)** gộp nhiều chỉ số thanh khoản thành một điểm: "
                "**càng cao càng thanh khoản**. Số thành phần có dữ liệu của từng mã ghi ở cột `n_components`.")
    st.markdown("Mỗi chỉ số được đổi thành điểm theo **phân vị** trong dữ liệu, và đảo chiều với chỉ số "
                "“thấp là tốt” (spread, Amihud, DTL…):")
    st.latex(r"\text{điểm}=\begin{cases}pct & \text{chỉ số cao là tốt}\\ 100-pct+\dfrac{100}{N} & \text{chỉ số thấp là tốt}\end{cases}")
    n, rank = 30, 6
    pct = rank / n * 100
    st.markdown(f"Ví dụ: spread của mã A thấp thứ {rank} trong {n} quan sát → pct = {pct:.0f}; "
                f"điểm = 100 − {pct:.0f} + 100/{n} = **{100 - pct + 100 / n:.1f}**.")
    html_table(pd.DataFrame({
        "Cách đọc": ["Hạng", "Nền xanh", "Nền đỏ"],
        "Ý nghĩa": ["Xếp theo Composite giảm dần trong ngày (hạng 1 = thanh khoản tốt nhất)",
                    "Không có cảnh báo và Composite thuộc top 25% của ngày",
                    "Mã đang có ít nhất một cảnh báo"],
    }), signed=False)
    _note("Cách gộp các thành phần và trọng số xem trong compute_metrics.py. Điểm mang tính tương đối trong mẫu, "
          "không phải chuẩn tuyệt đối.")


def _body_views() -> None:
    html_table(pd.DataFrame({
        "Tab": ["Radar", "Heatmap", "Xu hướng"],
        "Cho bạn thấy": [
            "Mã so với rổ VN30 trên 7 chỉ số (điểm 0–100). Càng ra xa tâm càng tốt về thanh khoản.",
            "Một chỉ số theo mã và theo ngày. Màu xanh là tốt; ô trống là thiếu dữ liệu.",
            "Diễn biến một chỉ số qua các phiên, kèm đường trung bình toàn rổ để so sánh.",
        ],
        "Dùng khi": ["Tìm điểm mạnh/yếu của một mã", "Quét nhanh cả rổ, phát hiện mã bất thường",
                     "Xem thanh khoản đang cải thiện hay xấu đi"],
    }), signed=False)
    st.markdown("**7 chỉ số của Radar:** Spread, Độ sâu 3 mức, |OBI|, Amihud (5 phút), Days to Liquidate, "
                "|Z-score ngoại ròng|, Điểm tổng hợp.")
    _note("Xu hướng chỉ là mô tả trên số phiên hiện có. Dưới 10 phiên thì chỉ nên xem là sơ bộ, không phải dự báo.")


FEATURES = [
    # id, icon, tiêu đề, mô tả, tiêu đề hộp thoại, hàm nội dung
    ("orderbook", "orderbook", "Phân tích sổ lệnh",
     "Theo dõi spread, độ sâu 3 mức giá và mất cân bằng mua/bán (OBI) của từng mã.",
     "Phân tích sổ lệnh: Spread, OBI, Độ sâu", _body_orderbook),
    ("alerts", "shield", "Cảnh báo rủi ro",
     "Đánh dấu mã có spread, Amihud, Days to Liquidate hoặc |OBI| vượt p90, độ sâu dưới p10.",
     "Cảnh báo rủi ro thanh khoản", _body_alerts),
    ("score", "gauge", "Điểm thanh khoản",
     "Điểm tổng hợp Composite 0–100 để xếp hạng thanh khoản các mã trong rổ.",
     "Điểm thanh khoản Composite", _body_score),
    ("views", "radar", "Radar, Heatmap và xu hướng",
     "So sánh mã với rổ VN30 theo 7 chỉ số, theo mã và theo ngày.",
     "Radar, Heatmap và Xu hướng", _body_views),
]


def _data_caption() -> str:
    return "Nguồn: Dữ liệu thị trường VN30, tổng hợp từ SSI FastConnect (cập nhật theo phiên giao dịch ghi sẵn)."


# ----------------------------------------------------------------------------
# SPARKLINE CHO THẺ TÍNH NĂNG (chỉ đọc CSV để vẽ xu hướng; không đụng tới logic tính toán)
# Không tìm được cột/ngày phù hợp thì dùng đường minh hoạ cố định (có ghi chú "minh hoạ"),
# nên trang chủ không bao giờ bị lỗi vì phần này.
# ----------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _read_csv_cached(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(path)


def _load_home_df():
    """DataFrame dùng cho sparkline: ưu tiên file tải lên, sau đó file kết quả trên ổ cứng."""
    up = st.session_state.get("shared_uploaded_file")
    if up is not None:
        try:
            up.seek(0)
            df = pd.read_csv(up)
            up.seek(0)
            return df
        except Exception:
            pass
    for c in CSV_CANDIDATES:
        if c.is_file():
            try:
                return _read_csv_cached(str(c), c.stat().st_mtime)
            except Exception:
                return None
    return None


def _date_column(df):
    names = {c: str(c).lower() for c in df.columns}
    for c, n in names.items():
        if n in ("date", "trade_date", "trading_date", "ngay", "day", "session", "phien"):
            return c
    for c, n in names.items():
        if "date" in n or n.startswith("ngay"):
            return c
    for c, n in names.items():
        if n.endswith("_day"):
            return c
    return None


def _pick_column(df, keys, override=None, exclude=None):
    """Chọn cột số khớp từ khoá (từ khoá đứng trước được ưu tiên; trong cùng từ khoá, tên ngắn nhất thắng)."""
    if override and override in df.columns:
        return override
    cols = [c for c in df.columns
            if c != exclude and pd.api.types.is_numeric_dtype(df[c])]
    for k in keys:
        hits = [c for c in cols if k in str(c).lower()]
        if hits:
            return min(hits, key=lambda c: len(str(c)))
    return None


def _daily_series(df, col, date_col, use_abs):
    """Gộp theo phiên (trung vị toàn rổ; cột đúng/sai thì lấy tỷ lệ). Trả về (list giá trị, is_bool) hoặc None."""
    s = df[col]
    is_bool = s.dtype == bool
    s = s.astype(float) if is_bool else pd.to_numeric(s, errors="coerce")
    if use_abs:
        s = s.abs()
    d = pd.to_datetime(df[date_col], errors="coerce")
    key = d if d.notna().any() else df[date_col]
    g = pd.DataFrame({"d": key, "v": s}).dropna()
    if g.empty:
        return None
    agg = g.groupby("d")["v"].mean() if is_bool else g.groupby("d")["v"].median()
    agg = agg.sort_index().tail(SPARK_POINTS)
    if len(agg) < 3:
        return None
    return agg.tolist(), is_bool


def _demo_series(key: str, n: int = 24):
    rnd = random.Random("spark-" + key)
    v, out = 50.0, []
    for _ in range(n):
        v += rnd.gauss(0, 4)
        out.append(v)
    return out


def _spark_specs() -> dict:
    """{key thẻ: {values, label, color, demo}}. Không bao giờ ném lỗi."""
    try:
        df = _load_home_df()
        date_col = _date_column(df) if df is not None else None
    except Exception:
        df, date_col = None, None
    out = {}
    for key, spec in SPARK_SPECS.items():
        item = None
        if df is not None and date_col is not None:
            try:
                col = _pick_column(df, spec["keys"], SPARK_COLUMNS.get(key), date_col)
                res = _daily_series(df, col, date_col, spec["abs"]) if col is not None else None
                if res:
                    vals, is_bool = res
                    name = f"|{col}|" if spec["abs"] and "abs" not in str(col).lower() else str(col)
                    item = {"values": vals, "color": spec["color"], "demo": False,
                            "label": f"{name} · {'tỷ lệ' if is_bool else 'trung vị'}"}
            except Exception:
                item = None
        if item is None:
            item = {"values": _demo_series(key), "label": "", "color": spec["color"], "demo": True}
        out[key] = item
    return out


def _hero_image() -> str:
    """Ảnh minh hoạ: HERO_IMAGE, nếu trống thì assets/hero.(png|jpg|jpeg|webp); không có thì trả về ''."""
    if HERO_IMAGE:
        return HERO_IMAGE
    for ext in ("png", "jpg", "jpeg", "webp"):
        f = ASSETS_DIR / f"hero.{ext}"
        if f.is_file():
            return str(f)
    return ""


def home():
    """Trang chủ - Tổng quan."""

    hero("Radar thanh khoản và áp lực sổ lệnh VN30",
         "Giám sát thanh khoản, áp lực mua/bán và cảnh báo rủi ro thanh khoản cho rổ VN30",
         eyebrow="Hệ sinh thái dữ liệu tài chính",
         tags=["Spread & độ sâu sổ lệnh", "OBI", "Amihud", "Days to Liquidate"],
         stats=[("7", "Chỉ số thanh khoản trên Radar"), ("5", "Ngưỡng cảnh báo rủi ro"),
                ("0–100", "Điểm thanh khoản tổng hợp")])

    section_title("Tính năng chính",
                  "Bấm vào từng thẻ để xem công thức và ví dụ minh hoạ. "
                  "Đường nhỏ dưới mỗi thẻ là xu hướng theo phiên của một chỉ số liên quan.")
    sparks = _spark_specs()
    clicked = feature_cards_clickable(
        [(f[1], f[2], f[3], f[0], sparks.get(f[0])) for f in FEATURES])
    for fid, _icon, _t, _d, dlg_title, body in FEATURES:
        if clicked == fid:
            _show(dlg_title, body)

    section_title("Mục tiêu và đối tượng")
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        info_cards([
            ("target", "Mục tiêu",
             "Ước lượng chi phí giao dịch và rủi ro thanh khoản của từng mã, "
             "xếp hạng và cảnh báo mã có thanh khoản xấu bất thường.",
             ["Chi phí giao dịch", "Rủi ro thanh khoản", "Xếp hạng", "Cảnh báo"]),
            ("users", "Đối tượng",
             "Nhà đầu tư cá nhân/tổ chức; sinh viên và nhà nghiên cứu vi cấu trúc thị trường.",
             ["Nhà đầu tư", "Sinh viên", "Nhà nghiên cứu"]),
        ], columns=1)
    with right:
        img = _hero_image()
        illustration(img, caption="" if img else
                     "Minh hoạ độ sâu sổ lệnh: khối lượng chờ mua (xanh) và chờ bán (đỏ) quanh giá giữa.")

    inject_extra_css()  # CSS v3 (thẻ điều hướng). Có thể đặt ngay đầu home().

    section_title("Các trang", "Chọn một trang để bắt đầu khám phá.")
    p1, p2, p3 = st.columns(3, gap="large")
    with p1:
        nav_card("radar", "radar", "Radar thanh khoản",
                 "Xếp hạng, Radar 7 chỉ số, Heatmap",
                 "Xếp hạng, Radar 7 chỉ số, Heatmap, Xu hướng, Kiểm chứng, Phương pháp & giới hạn.",
                 radar_page, "Mở trang Radar", badge="Phân tích")
    with p2:
        nav_card("realtime", "clock", "Realtime demo",
                 "Giá nhảy từng giây",
                 "Demo giá cập nhật mỗi giây với thẻ cổ phiếu và sparkline (nguồn mô phỏng mặc định).",
                 realtime_page, "Mở trang Realtime", badge="Mô phỏng")
    with p3:
        nav_card("brief", "news", "Bản tin thanh khoản",
                 "Điểm nhấn trong phiên",
                 "Điểm nhấn thanh khoản, tổng quan thị trường và tin tức tham khảo (RSS).",
                 brief_page, "Mở trang Bản tin", badge="Tin tức")

    st.info("Ứng dụng chỉ đọc dữ liệu, **không gửi/sửa/hủy lệnh thật**. "
            "Công cụ phân tích, không phải khuyến nghị đầu tư.")
    st.caption(_data_caption())
    footer()


home_page = st.Page(home, title="Tổng quan", icon="🏠", default=True)
radar_page = st.Page(_page_file("1_"), title="Radar thanh khoản", icon="📡")
realtime_page = st.Page(_page_file("2_"), title="Realtime demo", icon="⏱️")
brief_page = st.Page(_page_file("3_"), title="Bản tin", icon="📰")
pg = st.navigation([home_page, radar_page, realtime_page, brief_page])
pg.run()