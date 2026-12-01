"""
Trang 4 - Bản tin Thanh khoản VN30 (file: pages/3_📰_Bản_tin.py).  Bản v3: chọn ngày + tin tức không look-ahead.

- KHÔNG gọi st.set_page_config (app.py đã gọi một lần).
- Dữ liệu: file tải lên ở trang Radar -> out/metrics_symbol_day.csv -> dữ liệu mẫu nhúng sẵn.
- v3 so với v2:
    1) Có bộ chọn ngày (sidebar): toàn bộ bản tin (điểm nhấn, tổng quan, nhận định) tính theo phiên được chọn;
       "phiên trước" để so sánh là phiên hợp lệ liền trước phiên được chọn.
    2) Tin RSS chỉ lấy trong khoảng [target_date - 1 ngày 00:00, target_date 23:59:59] (giờ Việt Nam).
       Tin không có pubDate bị loại (không kiểm chứng được thời điểm -> có thể gây look-ahead bias).
    3) _parse_day: sửa nhầm dd/mm <-> mm/dd (vd. 05/11/2026 bị đọc thành 11/05), đọc chắc chắn yyyy-mm-dd, dd/mm/yyyy,
       yyyymmdd và epoch; ngày ngoài 2000..hôm nay+2 (vd. 1970) -> NaT, không bao giờ hiện "01/01/1970".
- v3.1: nút "Tải xuống PDF" (ui.generate_pdf_brief, cần `pip install fpdf2` + font Roboto trong assets/). PDF dùng đúng dữ liệu
  đã lọc theo phiên và tin đã lọc theo ngày đang hiển thị trên trang.
- Phần lý giải/nhận định được SINH BẰNG QUY TẮC từ số liệu của phiên đang chọn. Tin RSS chỉ làm "bối cảnh cùng thời điểm",
  KHÔNG khẳng định quan hệ nhân quả.
- Cần ui.py đã có khối "BẢN TIN (v2)" (file ui.py kèm theo).
"""
import html
import importlib
import math
import random
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from datetime import time as dtime
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui import (inject_css, inject_news_css, news_commentary, news_header, news_highlights,  # noqa: E402
                news_list, news_metric, news_section)

try:    # chỉ cần khi dùng nút PDF; ui.py chưa có hàm này thì trang vẫn chạy bình thường
    from ui import generate_pdf_brief  # noqa: E402
except ImportError:
    generate_pdf_brief = None

# ----------------------------------------------------------------------------
# CẤU HÌNH
# ----------------------------------------------------------------------------
BRIEF_MODULES = ("brief", "news_brief", "liquidity_brief", "bulletin", "compute_metrics")
RSS_FEEDS = [
    ("CafeF", "https://cafef.vn/thi-truong-chung-khoan.rss"),
    ("VnExpress", "https://vnexpress.net/rss/kinh-doanh.rss"),
]
NEWS_LIMIT = 10
RSS_FETCH_LIMIT = 200           # lấy nhiều tin từ feed rồi mới lọc theo ngày
MACRO_SOURCE = "CafeF"          # nguồn ưu tiên cho "bối cảnh vĩ mô"
VN_TZ = timezone(timedelta(hours=7))
NO_NEWS_MSG = "Không có tin tức nào được ghi nhận trong ngày giao dịch này."
RSS_FAIL_MSG = "Không tải được tin RSS (mạng hoặc nguồn tạm thời lỗi). Phần số liệu bên trái vẫn dùng bình thường."
DAY_KEY = "bantin_selected_day"
CSV_CANDIDATES = [ROOT.parent / "out" / "metrics_symbol_day.csv",
                  ROOT / "out" / "metrics_symbol_day.csv",
                  Path.cwd() / "out" / "metrics_symbol_day.csv"]

WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]

# Chỉ số dùng để giải thích: khoá -> (từ khoá tên cột, thấp là tốt?, tên hiển thị, (từ khi tốt, từ khi xấu), ý nghĩa tốt, ý nghĩa xấu)
METRICS = {
    "spread": (("spread",), True, "spread", ("hẹp", "rộng"),
               "chi phí mua–bán thấp", "chi phí mua–bán cao"),
    "depth": (("depth",), False, "độ sâu 3 mức", ("dày", "mỏng"),
              "sổ lệnh dày", "sổ lệnh mỏng"),
    "obi": (("obi",), True, "|OBI|", ("thấp", "cao"),
            "áp lực mua/bán cân bằng", "sổ lệnh lệch hẳn về một phía"),
    "amihud": (("amihud",), True, "Amihud", ("thấp", "cao"),
               "giá ít bị đẩy khi có lệnh", "giá dễ bị đẩy khi có lệnh"),
    "dtl": (("dtl", "days_to", "liquidate"), True, "Days to Liquidate", ("thấp", "cao"),
            "dễ thoát vị thế", "khó thoát vị thế"),
}
METRIC_ORDER = ["spread", "depth", "obi", "amihud", "dtl"]

# Nhóm ngành -> từ khoá trong tiêu đề tin (để tìm tin "liên quan" tới mã)
BANKS = {"ACB", "BID", "CTG", "HDB", "MBB", "SHB", "SSB", "STB", "TCB", "TPB", "VCB", "VIB", "VPB"}
SECTOR_KW = [
    (BANKS, ("ngân hàng", "lãi suất", "tín dụng", "nợ xấu")),
    ({"FPT"}, ("công nghệ", "chuyển đổi số", "trí tuệ nhân tạo")),
    ({"VHM", "VIC", "VRE", "BCM", "KDH", "NVL"}, ("bất động sản", "địa ốc", "nhà ở")),
    ({"GAS", "PLX", "POW"}, ("dầu khí", "giá dầu", "xăng", "điện lực", "năng lượng")),
    ({"HPG"}, ("thép", "hòa phát")),
    ({"MSN", "MWG", "SAB", "VNM"}, ("bán lẻ", "tiêu dùng")),
    ({"VJC"}, ("hàng không",)),
    ({"GVR"}, ("cao su", "khu công nghiệp")),
    ({"BVH"}, ("bảo hiểm",)),
    ({"SSI"}, ("công ty chứng khoán", "margin", "cho vay ký quỹ")),
]


def _e(x) -> str:
    """Escape HTML + vô hiệu ký tự $ (tránh bị hiểu là LaTeX)."""
    return html.escape(str(x)).replace("$", "&#36;")


def _b(x) -> str:
    return f"<b>{_e(x)}</b>"


# ----------------------------------------------------------------------------
# ĐỌC DỮ LIỆU
# ----------------------------------------------------------------------------
def _sample_df() -> pd.DataFrame:
    tickers = ["ACB", "BCM", "BID", "BVH", "CTG", "FPT", "GAS", "GVR", "HDB", "HPG", "MBB", "MSN", "MWG",
               "PLX", "POW", "SAB", "SHB", "SSB", "SSI", "STB", "TCB", "TPB", "VCB", "VHM", "VIB", "VIC",
               "VJC", "VNM", "VPB", "VRE"]
    rnd = random.Random(30)
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=10)
    rows = []
    for d in days:
        for t in tickers:
            rows.append({"day": d, "symbol": t,
                         "spread_bps": round(abs(rnd.gauss(12, 6)) + 2, 2),
                         "depth3_bn": round(abs(rnd.gauss(8, 4)) + 0.5, 2),
                         "obi": round(rnd.uniform(-0.8, 0.8), 3),
                         "amihud": round(abs(rnd.gauss(0.05, 0.03)), 4),
                         "composite": round(rnd.uniform(15, 95), 1)})
    return pd.DataFrame(rows)


def _load_df():
    """Trả về (df, nguồn mô tả, is_sample)."""
    up = st.session_state.get("shared_uploaded_file")
    if up is not None:
        try:
            up.seek(0)
            df = pd.read_csv(up)
            up.seek(0)
            return df, f"file tải lên ({getattr(up, 'name', 'csv')})", False
        except Exception:
            pass
    for c in CSV_CANDIDATES:
        if c.is_file():
            try:
                df = pd.read_csv(c)
                return df, f"{c.name} • cập nhật {datetime.fromtimestamp(c.stat().st_mtime):%d/%m/%Y %H:%M}", False
            except Exception:
                continue
    return _sample_df(), "dữ liệu mẫu nhúng sẵn", True


# ----------------------------------------------------------------------------
# NGÀY THÁNG  (chống "01/01/1970" và nhầm dd/mm <-> mm/dd)
# ----------------------------------------------------------------------------
def _nat_series(s: pd.Series) -> pd.Series:
    return pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")


def _ymd_to_dt(y: pd.Series, m: pd.Series, d: pd.Series) -> pd.Series:
    """Ghép 3 cột chuỗi (năm, tháng, ngày) thành datetime; dòng nào thiếu/sai -> NaT."""
    txt = y.astype("string") + "-" + m.astype("string").str.zfill(2) + "-" + d.astype("string").str.zfill(2)
    return pd.to_datetime(txt.astype(object), format="%Y-%m-%d", errors="coerce")


def _parse_text_day(s: pd.Series) -> pd.Series:
    """Đọc cột chuỗi. Thứ tự nhận diện (rõ ràng, KHÔNG đoán mò dayfirst):
    1) yyyymmdd  2) yyyy-mm-dd / yyyy/mm/dd (+ giờ tuỳ chọn)  3) dd/mm/yyyy, dd-mm-yyyy, dd.mm.yyyy (+ giờ tuỳ chọn)
    4) chuỗi có múi giờ (Z, +07:00) -> đổi sang giờ VN  5) còn lại: pandas tự đoán (month-first)."""
    t = s.astype(str).str.strip()
    if t.str.fullmatch(r"\d{8}").mean() >= 0.9:
        return pd.to_datetime(t, format="%Y%m%d", errors="coerce")

    has_tz = t.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})\s*$", regex=True)
    if has_tz.mean() < 0.5:                       # không có múi giờ -> lấy đúng ngày đã ghi
        iso = t.str.extract(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
        if iso.notna().all(axis=1).mean() >= 0.9:
            return _ymd_to_dt(iso[0], iso[1], iso[2])
        dmy = t.str.extract(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")
        if dmy.notna().all(axis=1).mean() >= 0.9:
            return _ymd_to_dt(dmy[2], dmy[1], dmy[0])   # NGÀY đứng trước: dd/mm/yyyy

    try:
        d = pd.to_datetime(t, errors="coerce", format="mixed", utc=bool(has_tz.mean() >= 0.5))
    except (TypeError, ValueError):
        d = pd.to_datetime(t, errors="coerce", utc=bool(has_tz.mean() >= 0.5))
    return d


def _parse_day(s: pd.Series) -> pd.Series:
    """Chuyển một cột về ngày (00:00, giờ Việt Nam). Hỗ trợ: datetime, chuỗi ISO / dd/mm/yyyy,
    số yyyymmdd (vd. 20261126), epoch giây / mili-giây / micro-giây / nano-giây.
    Ngày ngoài 2000..hôm nay+2 (vd. 01/01/1970) -> NaT."""
    try:
        epoch = False
        if pd.api.types.is_datetime64_any_dtype(s):
            d = pd.to_datetime(s, errors="coerce")
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            v = pd.to_numeric(s, errors="coerce")
            vv = v.dropna()
            if vv.empty:
                return _nat_series(s)
            if vv.min() >= 19000101 and vv.max() <= 21001231:
                d = pd.to_datetime(v.round().astype("Int64").astype(str), format="%Y%m%d", errors="coerce")
            else:
                mag = vv.abs().max()
                unit = "ns" if mag >= 1e17 else "us" if mag >= 1e14 else "ms" if mag >= 1e11 else "s" if mag >= 1e8 else None
                if unit is None:
                    return _nat_series(s)
                d, epoch = pd.to_datetime(v, unit=unit, errors="coerce"), True
        else:
            d = _parse_text_day(s)
        if getattr(d.dt, "tz", None) is not None:
            d = d.dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
        elif epoch:
            d = d + pd.Timedelta(hours=7)  # epoch là UTC; đổi sang giờ VN để không lệch ngày
        d = d.dt.normalize()
        ok = (d >= pd.Timestamp("2000-01-01")) & (d <= pd.Timestamp.today().normalize() + pd.Timedelta(days=2))
        return d.where(ok)
    except Exception:
        return _nat_series(s)


def _day_col(df: pd.DataFrame):
    """Cột ngày: ưu tiên tên 'day'/'date'..., rồi cột có tên chứa day/date/ngay/time; chỉ nhận cột đọc ra ngày được >= 50%."""
    low = {c: str(c).lower() for c in df.columns}
    exact = ("day", "date", "trade_date", "trading_date", "ngay", "session", "phien", "datetime", "timestamp", "time", "dt")
    cands = [c for c in df.columns if low[c] in exact]
    cands += [c for c in df.columns if c not in cands and any(k in low[c] for k in ("date", "day", "ngay", "time"))]
    for c in cands:
        if _parse_day(df[c]).notna().mean() >= 0.5:
            return c
    return None


# ----------------------------------------------------------------------------
# CHUẨN BỊ SỐ LIỆU: mỗi (ngày, mã) đúng một dòng; tách riêng bước "cắt theo phiên"
# ----------------------------------------------------------------------------
def _col(df, *keys):
    """Cột số khớp từ khoá; tên ngắn nhất thắng (vd. 'spread_bps' thắng 'spread_bps_p90')."""
    cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    for k in keys:
        hits = [c for c in cols if k in str(c).lower()]
        if hits:
            return min(hits, key=lambda c: len(str(c)))
    return None


def _prepare(df: pd.DataFrame):
    """Gộp dữ liệu theo (ngày, mã) và liệt kê các phiên hợp lệ. Chưa chọn phiên nào ở bước này."""
    sym = next((c for c in df.columns if str(c).lower() in ("symbol", "ticker", "ma", "code")), None)
    cols = {"comp": _col(df, "composite", "score")}
    for k, spec in METRICS.items():
        cols[k] = _col(df, *spec[0])
    cols = {k: v for k, v in cols.items() if v}
    if sym is None or "comp" not in cols:
        return None
    dcol = _day_col(df)
    work = df[list(dict.fromkeys([sym] + list(cols.values())))].copy()
    work[sym] = work[sym].astype(str).str.strip()
    for c in set(cols.values()):
        work[c] = pd.to_numeric(work[c], errors="coerce")
    if "obi" in cols:
        work[cols["obi"]] = work[cols["obi"]].abs()
    if dcol is not None:
        work["_day"] = _parse_day(df[dcol])
        work = work[work["_day"].notna()]
    else:
        work["_day"] = "all"
    if work.empty:
        return None
    g = work.groupby(["_day", sym], as_index=False).mean(numeric_only=True)
    has_date = dcol is not None
    days = sorted(pd.Timestamp(d) for d in g["_day"].unique()) if has_date else ["all"]
    comp_c = cols["comp"]
    # Ngày hợp lệ = có ít nhất 1 mã với Composite > 0 (ngày PARTIAL/thiếu dữ liệu không đưa vào danh sách chọn)
    valid = [d for d in days if (g.loc[g["_day"] == d, comp_c] > 0).any()]
    invalid = [d for d in days if d not in valid] if has_date else []
    return {"sym": sym, "cols": cols, "g": g, "has_date": has_date,
            "valid_days": valid, "invalid_days": invalid, "n_days": len(days)}


def _slice(P: dict, cur):
    """Cắt dữ liệu theo phiên `cur`; phiên trước = phiên hợp lệ liền trước `cur` (None nếu không có)."""
    g = P["g"]
    earlier = [d for d in P["valid_days"] if d < cur] if P["has_date"] else []
    latest = g[g["_day"] == cur].reset_index(drop=True)
    prev = g[g["_day"] == earlier[-1]].reset_index(drop=True) if earlier else None
    return {**P, "latest": latest, "prev": prev,
            "asof": cur if P["has_date"] else None,
            "prev_asof": earlier[-1] if earlier else None}


def _unit(key: str, col: str) -> str:
    c = col.lower()
    if key == "spread":
        return " bps" if "bps" in c else ""
    if key == "depth":
        return " tỷ" if "bn" in c else ""
    if key == "dtl":
        return " ngày"
    return ""


def _val(key: str, col: str, v: float) -> str:
    nd = {"spread": 1, "depth": 1, "obi": 2, "amihud": 3, "dtl": 1, "comp": 1}.get(key, 2)
    return f"{v:,.{nd}f}{_unit(key, col)}"


# ----------------------------------------------------------------------------
# LÝ GIẢI: tại sao mã này tốt / xấu?
# ----------------------------------------------------------------------------
class _Ctx:
    """Gói dữ liệu của phiên đang chọn + bảng xếp hạng từng chỉ số (hạng 1 = tốt nhất)."""

    def __init__(self, P):
        self.P, self.cols, self.sym = P, P["cols"], P["sym"]
        self.L = P["latest"].dropna(subset=[self.cols["comp"]]).reset_index(drop=True)
        self.n = len(self.L)
        self.ranks = {}
        for k, c in self.cols.items():
            low_good = METRICS[k][1] if k in METRICS else False
            self.ranks[k] = self.L[c].rank(ascending=low_good, method="min")
        self.prev = P["prev"].set_index(self.sym) if P["prev"] is not None else None

    def name(self, i):
        return str(self.L.at[i, self.sym])

    def value(self, k, i):
        v = self.L.at[i, self.cols[k]]
        return None if pd.isna(v) else float(v)

    def count(self, k):
        return int(self.L[self.cols[k]].notna().sum())

    def median(self, k):
        return float(self.L[self.cols[k]].median())

    def delta(self, k, i):
        """Thay đổi so với phiên trước của chính mã đó (None nếu không có)."""
        if self.prev is None:
            return None
        try:
            now, before = self.value(k, i), self.prev[self.cols[k]].get(self.name(i))
            if now is None or before is None or pd.isna(before):
                return None
            return now - float(before)
        except Exception:
            return None

    def tone(self, k, i):
        r, nn = self.ranks[k].at[i], self.count(k)
        if pd.isna(r) or nn < 5:
            return ""
        thr = max(3, math.ceil(0.3 * nn))
        return "good" if r <= thr else ("bad" if r >= nn - thr + 1 else "")

    def signals(self, i, good: bool, limit: int = 3):
        """Các chỉ số nổi trội (good=True) hoặc yếu (good=False) của mã i, mạnh nhất trước."""
        found = []
        for k in METRIC_ORDER:
            if k not in self.cols:
                continue
            r, nn = self.ranks[k].at[i], self.count(k)
            if pd.isna(r) or nn < 5:
                continue
            thr = max(3, math.ceil(0.3 * nn))
            if good and r <= thr:
                found.append((r, k))
            elif not good and r >= nn - thr + 1:
                found.append((nn - r + 1, k))
        found.sort()
        return [k for _, k in found[:limit]]

    def phrase(self, k, i, good: bool) -> str:
        nn, r = self.count(k), int(self.ranks[k].at[i])
        pos = r if good else nn - r + 1
        word = METRICS[k][3][0 if good else 1]
        c = self.cols[k]
        return (f"{METRICS[k][2]} {_b(_val(k, c, self.value(k, i)))} "
                f"({word} thứ {pos}/{nn}, trung vị rổ {_val(k, c, self.median(k))})")


def _delta_sentence(ctx: _Ctx, i, k="comp", label="Composite", nd=1) -> str:
    d = ctx.delta(k, i)
    if d is None or ctx.P["prev_asof"] is None:
        return ""
    when = f"{ctx.P['prev_asof']:%d/%m}"
    if abs(d) < 0.05 * (10 ** (1 - nd)):
        return f"{label} gần như không đổi so với phiên {when}."
    return f"{label} {'tăng' if d > 0 else 'giảm'} {abs(d):,.{nd}f} so với phiên {when}."


def _chips(ctx: _Ctx, i):
    chips = []
    for k, lab in (("comp", "Composite"), ("spread", "Spread"), ("depth", "Độ sâu")):
        if k in ctx.cols and ctx.value(k, i) is not None:
            chips.append((f"{lab} {_val(k, ctx.cols[k], ctx.value(k, i))}", ctx.tone(k, i)))
    return chips


def _explain_top(ctx: _Ctx, i) -> str:
    nn, sym = ctx.count("comp"), ctx.name(i)
    sig = ctx.signals(i, True)
    head = f"{_b(sym)} dẫn đầu rổ với Composite {_b(_val('comp', ctx.cols['comp'], ctx.value('comp', i)))} (hạng 1/{nn})"
    if sig:
        s1 = head + " nhờ " + "; ".join(ctx.phrase(k, i, True) for k in sig) + "."
        s2 = ("Điều này cho thấy " + ", ".join(METRICS[k][4] for k in sig[:3]) +
              ", thuận lợi hơn mặt bằng rổ khi vào/ra lệnh với khối lượng lớn.")
    else:
        s1 = head + ", dù không có chỉ số riêng lẻ nào vượt trội: điểm cao đến từ sự đồng đều của các thành phần."
        s2 = ""
    return " ".join(x for x in (s1, s2, _delta_sentence(ctx, i)) if x)


def _explain_risk(ctx: _Ctx, i) -> str:
    nn, sym = ctx.count("comp"), ctx.name(i)
    sig = ctx.signals(i, False)
    head = f"{_b(sym)} đứng cuối rổ với Composite {_b(_val('comp', ctx.cols['comp'], ctx.value('comp', i)))} (hạng {nn}/{nn})"
    if sig:
        s1 = head + " do " + "; ".join(ctx.phrase(k, i, False) for k in sig) + "."
        s2 = ("Điều này cho thấy " + ", ".join(METRICS[k][5] for k in sig[:3]) +
              ", nên lệnh lớn có nguy cơ chịu chi phí/trượt giá cao hơn mặt bằng rổ.")
    else:
        s1 = head + ", dù không có chỉ số riêng lẻ nào quá yếu: điểm thấp đến từ nhiều thành phần cùng ở mức dưới trung bình."
        s2 = ""
    return " ".join(x for x in (s1, s2, _delta_sentence(ctx, i)) if x)


def _explain_wide(ctx: _Ctx, i, risk_i) -> str:
    sym, c = ctx.name(i), ctx.cols["spread"]
    v, med = ctx.value("spread", i), ctx.median("spread")
    s1 = f"{_b(sym)} có spread rộng nhất rổ: {_b(_val('spread', c, v))}"
    if med > 0:
        s1 += f", gấp {_b(f'{v / med:.1f} lần')} trung vị rổ ({_val('spread', c, med)})"
    s1 += "."
    parts = []
    if "depth" in ctx.cols and ctx.value("depth", i) is not None:
        t = ctx.tone("depth", i)
        lvl = "thuộc nhóm mỏng" if t == "bad" else "thuộc nhóm dày" if t == "good" else "ở mức trung bình"
        dv = _val("depth", ctx.cols["depth"], ctx.value("depth", i))
        parts.append(f"độ sâu 3 mức {_b(dv)} {lvl} của rổ")
        s2 = ("Spread rộng đi cùng sổ lệnh mỏng là bất lợi kép: chi phí khớp cao và khó hấp thụ lệnh lớn."
              if t == "bad" else
              "Spread rộng nhưng sổ lệnh vẫn dày: chi phí khớp cao hơn mặt bằng, song lệnh lớn ít bị trượt giá hơn." if t == "good"
              else "Chi phí khớp cao hơn mặt bằng rổ; cần theo dõi thêm độ sâu để đánh giá khả năng hấp thụ lệnh.")
    else:
        s2 = "Chi phí khớp lệnh cao hơn mặt bằng rổ."
    if "comp" in ctx.cols:
        parts.append(f"Composite {_b(_val('comp', ctx.cols['comp'], ctx.value('comp', i)))} (hạng {int(ctx.ranks['comp'].at[i])}/{ctx.count('comp')})")
    mid = ("Cùng lúc, " + "; ".join(parts) + ".") if parts else ""
    dsp = _delta_sentence(ctx, i, "spread", "Spread", 1)
    same = "Đây cũng là mã rủi ro của phiên." if risk_i == i else ""
    return " ".join(x for x in (s1, mid, s2, dsp, same) if x)


# ----------------------------------------------------------------------------
# TIN TỨC (RSS) VÀ BỐI CẢNH  -- CHỐNG LOOK-AHEAD BIAS
# ----------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def _fetch_rss(url: str, limit: int = RSS_FETCH_LIMIT):
    """Tải feed (chưa lọc ngày). Kết quả được cache; việc lọc theo ngày làm ở _news để cache dùng chung cho mọi ngày."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (VN30-Liquidity-Radar)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        root = ET.fromstring(r.read())
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        ts = None
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate") or "")
            ts = ts.replace(tzinfo=VN_TZ) if ts.tzinfo is None else ts.astimezone(VN_TZ)   # luôn quy về giờ VN
        except Exception:
            ts = None
        items.append({"title": title, "link": link, "ts": ts})
        if len(items) >= limit:
            break
    return items


def _news_window(target_date):
    """[target_date - 1 ngày 00:00:00, target_date 23:59:59.999999] theo giờ Việt Nam."""
    d = pd.Timestamp(target_date).date()
    start = datetime.combine(d - timedelta(days=1), dtime.min, tzinfo=VN_TZ)
    end = datetime.combine(d, dtime.max, tzinfo=VN_TZ)
    return start, end


def _news(target_date=None):
    """Trả về (tin, nguồn lỗi, thông tin khung thời gian).

    target_date=None  -> không lọc (chỉ dùng khi dữ liệu không có cột ngày).
    target_date=ngày  -> chỉ giữ tin có pubDate trong [target_date - 1 ngày, target_date]. Tin không có pubDate bị loại.
    """
    items, failed, oldest = [], [], None
    start = end = None
    if target_date is not None:
        start, end = _news_window(target_date)
    for name, url in RSS_FEEDS:
        try:
            for x in _fetch_rss(url, RSS_FETCH_LIMIT):
                ts = x["ts"]
                if ts is not None and (oldest is None or ts < oldest):
                    oldest = ts
                if target_date is not None and (ts is None or not (start <= ts <= end)):
                    continue
                items.append({**x, "src": name})
        except Exception:
            failed.append(name)
    items.sort(key=lambda x: x["ts"].timestamp() if x["ts"] is not None else 0, reverse=True)
    return items[:NEWS_LIMIT * 2], failed, {"start": start, "end": end, "oldest": oldest}


def _related_news(sym: str, news):
    """Tin có nhắc đúng mã (VD 'FPT') hoặc từ khoá ngành của mã."""
    pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(sym)}(?![A-Za-z0-9])")
    kws = [k for group, ks in SECTOR_KW if sym in group for k in ks]
    return [x for x in news if pat.search(x["title"]) or any(k in x["title"].lower() for k in kws)]


def _card_context(sym: str, idx: int, news, macro):
    rel = _related_news(sym, news)[:2]
    if rel:
        return {"label": f"Tin có nhắc tới {sym} hoặc ngành của mã", "items": rel}
    g = macro[idx:idx + 1] or macro[:1]
    if g:
        return {"label": "Bối cảnh chung (chưa thấy tin riêng về mã/ngành)", "items": g}
    return {"label": NO_NEWS_MSG, "items": []}


# ----------------------------------------------------------------------------
# DỰNG THẺ ĐIỂM NHẤN + NHẬN ĐỊNH
# ----------------------------------------------------------------------------
def _build_cards(ctx: _Ctx, news, macro):
    comp = ctx.cols["comp"]
    top_i, risk_i = ctx.L[comp].idxmax(), ctx.L[comp].idxmin()
    cards = [
        {"rank": 1, "tone": "good", "label": "Mã dẫn đầu", "icon": "📈", "symbol": ctx.name(top_i),
         "chips": _chips(ctx, top_i), "explain": _explain_top(ctx, top_i),
         "context": _card_context(ctx.name(top_i), 0, news, macro)},
        {"rank": 2, "tone": "bad", "label": "Mã rủi ro", "icon": "⚠️", "symbol": ctx.name(risk_i),
         "chips": _chips(ctx, risk_i), "explain": _explain_risk(ctx, risk_i),
         "context": _card_context(ctx.name(risk_i), 1, news, macro)},
    ]
    if "spread" in ctx.cols and ctx.L[ctx.cols["spread"]].notna().any():
        wide_i = ctx.L[ctx.cols["spread"]].idxmax()
        cards.append({"rank": 3, "tone": "warn", "label": "Spread cao nhất", "icon": "📏", "symbol": ctx.name(wide_i),
                      "chips": _chips(ctx, wide_i), "explain": _explain_wide(ctx, wide_i, risk_i),
                      "context": _card_context(ctx.name(wide_i), 2, news, macro)})
    return cards


def _build_commentary(ctx: _Ctx, macro, asof, feeds_down: bool):
    comp, nn = ctx.cols["comp"], ctx.n
    s = ctx.L[comp]
    med_c, gap = float(s.median()), float(s.quantile(0.9) - s.quantile(0.1))
    if gap >= 45:
        verdict, tone = "Phân hoá mạnh", "bad"
    elif gap >= 25:
        verdict, tone = "Phân hoá vừa", "warn"
    else:
        verdict, tone = "Tương đối đồng đều", "good"

    when = f"phiên {asof:%d/%m/%Y}" if asof is not None else "phiên mới nhất"
    p1 = f"Trong {when}, Composite trung vị của {_b(nn)} mã là {_b(f'{med_c:.1f}')}"
    if ctx.prev is not None:
        pm = float(ctx.P["prev"][comp].median())
        p1 += f" ({'tăng' if med_c >= pm else 'giảm'} {abs(med_c - pm):.1f} điểm so với phiên trước)"
    if "spread" in ctx.cols:
        sc = ctx.cols["spread"]
        p1 += f", spread trung vị {_b(_val('spread', sc, ctx.median('spread')))}"
        if ctx.prev is not None:
            ps = float(ctx.P["prev"][sc].median())
            p1 += f" ({'giãn' if ctx.median('spread') >= ps else 'thu hẹp'} so với phiên trước)"
    p1 += f". Thanh khoản rổ VN30 đang {_b(verdict.lower())}: chênh lệch giữa nhóm tốt và nhóm yếu (phân vị 90 so với 10) là {_b(f'{gap:.0f}')} điểm Composite."

    k = max(3, nn // 3)
    top = ctx.L.nlargest(k, comp)
    bot = ctx.L.nsmallest(k, comp)
    tn = ", ".join(_b(x) for x in top[ctx.sym].head(4))
    bn = ", ".join(_b(x) for x in bot[ctx.sym].head(4))
    p2 = f"Nhóm thanh khoản tốt ({tn}…) so với nhóm yếu ({bn}…)"
    cmp_parts = []
    for key, lab in (("spread", "spread trung vị"), ("depth", "độ sâu 3 mức trung vị")):
        if key in ctx.cols:
            c = ctx.cols[key]
            cmp_parts.append(f"{lab} {_b(_val(key, c, float(top[c].median())))} so với {_b(_val(key, c, float(bot[c].median())))}")
    p2 += (": " + "; ".join(cmp_parts) + ".") if cmp_parts else "."
    p2 += " Hai nhóm chia theo điểm Composite của phiên, chưa phản ánh quy mô vốn hoá."

    paras = [p1, p2]
    if macro:
        paras.append("Về bối cảnh vĩ mô cùng thời điểm, các tin đăng từ ngày hôm trước đến hết ngày giao dịch (liệt kê bên dưới) "
                     "có thể liên quan tới tâm lý thị trường; bản tin chưa kiểm định mối liên hệ này với diễn biến thanh khoản.")
    elif feeds_down:
        paras.append("Chưa tải được tin RSS nên bản tin chưa có bối cảnh vĩ mô.")
    else:
        paras.append(NO_NEWS_MSG + " Bản tin chưa có bối cảnh vĩ mô cho phiên này.")
    foot = ("Nhận định được tạo tự động bằng quy tắc từ số liệu của phiên đang chọn. Mức phân hoá dựa trên chênh lệch Composite "
            "giữa phân vị 90 và 10 (≥45: mạnh; 25–45: vừa; <25: đồng đều) — ngưỡng quy ước của bản tin, không phải chuẩn thị trường.")
    ctx_block = {"label": "Bối cảnh vĩ mô (tin trong khung thời gian của phiên)", "items": macro[:3]}
    return dict(title="Nhận định thị trường", paragraphs=paras, badge=verdict, tone=tone,
                context=ctx_block, footnote=foot)


# ----------------------------------------------------------------------------
# generate_brief của dự án (tuỳ chọn, chỉ hiển thị thêm)
# ----------------------------------------------------------------------------
def _find_generate_brief():
    for name in BRIEF_MODULES:
        try:
            fn = getattr(importlib.import_module(name), "generate_brief", None)
            if callable(fn):
                return fn, name
        except Exception:
            continue
    return None, None


def _render_extra(brief) -> None:
    def show(x):
        if x is None or (isinstance(x, (list, tuple, str)) and len(x) == 0):
            return
        if isinstance(x, pd.DataFrame):
            st.dataframe(x, use_container_width=True, hide_index=True)
        elif isinstance(x, (list, tuple)):
            st.markdown("\n".join(f"- {i}" for i in x))
        elif isinstance(x, dict):
            st.markdown("\n".join(f"- **{k}**: {v}" for k, v in x.items()))
        else:
            st.markdown(str(x))
    for v in (brief.values() if isinstance(brief, dict) else brief if isinstance(brief, (tuple, list)) else [brief]):
        show(v)


# ----------------------------------------------------------------------------
# GIAO DIỆN
# ----------------------------------------------------------------------------
try:
    inject_css()
except Exception:
    pass
inject_news_css()

df, source, is_sample = _load_df()
P = _prepare(df)

# --- Bộ chọn ngày (sidebar) --------------------------------------------------
PS = None   # dữ liệu đã cắt theo phiên được chọn
if P is not None and P["valid_days"]:
    if P["has_date"]:
        options = P["valid_days"][::-1]                      # mới nhất trước
        if st.session_state.get(DAY_KEY) not in options:     # dữ liệu đổi -> bỏ lựa chọn cũ không còn tồn tại
            st.session_state.pop(DAY_KEY, None)
        with st.sidebar:
            st.markdown("#### 📅 Chọn phiên giao dịch")
            selected_day = st.selectbox(
                "Phiên", options, index=0, key=DAY_KEY,
                format_func=lambda d: f"{WEEKDAYS[d.weekday()]} · {d:%d/%m/%Y}",
                help="Số liệu, nhận định và tin tức trong bản tin đều tính theo phiên được chọn.")
            st.caption(f"Dữ liệu có {len(options)} phiên hợp lệ: {options[-1]:%d/%m/%Y} → {options[0]:%d/%m/%Y}.")
    else:
        selected_day = P["valid_days"][-1]
    PS = _slice(P, selected_day)

asof = PS["asof"] if PS else None

# --- Tin tức: CHỈ trong [asof - 1 ngày, asof] (không look-ahead) -------------
news, failed, win = _news(asof)
feeds_down = len(failed) >= len(RSS_FEEDS)
macro = [x for x in news if x["src"] == MACRO_SOURCE][:3] or news[:3]
news_empty_msg = RSS_FAIL_MSG if (feeds_down and not news) else NO_NEWS_MSG

date_text = f"Phiên {WEEKDAYS[asof.weekday()]} · {asof:%d/%m/%Y}" if asof is not None else "Chưa xác định ngày phiên"
news_header("Bản tin thanh khoản VN30", date_text=date_text,
            subtitle="Lý giải thanh khoản từng mã, nhận định rổ VN30 và bối cảnh tin tức",
            source=("Dữ liệu mẫu minh hoạ" if is_sample else f"Nguồn: {source}"))

if P is None:
    st.warning("Không tìm thấy cột mã (symbol) hoặc điểm Composite trong dữ liệu nên chưa tạo được bản tin.")
    news_list(news[:NEWS_LIMIT], news_empty_msg)
    st.stop()
if not P["has_date"]:
    st.warning("Không đọc được cột ngày trong dữ liệu (cần cột như `day` hoặc `date`): bản tin đang gộp toàn bộ dữ liệu, "
               "không phải một phiên cụ thể, và tin tức không được lọc theo ngày.")
if PS is None:
    st.warning("Không có phiên nào trong dữ liệu có điểm Composite hợp lệ (> 0) nên chưa tạo được bản tin.")
    st.stop()
if P["invalid_days"]:
    st.info("Phiên " + ", ".join(f"{d:%d/%m/%Y}" for d in P["invalid_days"]) +
            " thiếu dữ liệu Composite (có thể là phiên chưa đầy đủ) nên không có trong danh sách chọn ngày.")

ctx = _Ctx(PS)
if ctx.n == 0:
    st.warning("Phiên được chọn không có mã nào có điểm Composite hợp lệ nên chưa tạo được bản tin.")
    st.stop()

# Dựng thẻ + nhận định MỘT lần, dùng chung cho giao diện và PDF (hai nơi luôn khớp nhau)
cards = _build_cards(ctx, news, macro)
commentary = _build_commentary(ctx, macro, asof, feeds_down)


def _pdf_download_row() -> None:
    """Nút 'Tải xuống PDF' ngay dưới header, căn phải. Lỗi (thiếu fpdf2 / thiếu font) -> báo rõ, không làm sập trang."""
    if generate_pdf_brief is None:
        st.caption("📄 Xuất PDF chưa khả dụng: ui.py chưa có hàm generate_pdf_brief (dán khối ui_pdf_block.py vào cuối ui.py).")
        return
    window = ""
    if win["start"] is not None:
        window = f"Tin đăng từ {win['start']:%d/%m %H:%M} đến {win['end']:%d/%m %H:%M} (giờ VN)."
    pdf_bytes, err = None, None
    try:
        pdf_bytes = generate_pdf_brief(ctx.L, news[:NEWS_LIMIT], asof, cards=cards, commentary=commentary,
                                       source=None if is_sample else source, news_window=window, is_sample=is_sample)
    except ImportError as e:
        err = str(e)
    except FileNotFoundError as e:
        err = str(e)
    except Exception as e:  # noqa: BLE001
        err = f"Không tạo được PDF ({type(e).__name__}): {e}"
    c_text, c_btn = st.columns([3, 1], gap="small")
    with c_text:
        st.caption("📄 Xuất bản tin dạng PDF (bìa, điểm nhấn, nhận định, bảng xếp hạng, tin tức) cho đúng phiên đang chọn.")
    with c_btn:
        if pdf_bytes:
            name = f"ban_tin_thanh_khoan_vn30_{asof:%Y%m%d}.pdf" if asof is not None else "ban_tin_thanh_khoan_vn30.pdf"
            kw = dict(label="📄 Tải xuống PDF", data=pdf_bytes, file_name=name, mime="application/pdf", key="dl_pdf_bantin")
            try:
                st.download_button(width="stretch", **kw)
            except TypeError:
                st.download_button(use_container_width=True, **kw)
        else:
            st.button("📄 Tải xuống PDF", disabled=True, key="dl_pdf_bantin_off")
    if err:
        st.warning(err)


_pdf_download_row()

left, right = st.columns([2, 1], gap="large")

with left:
    news_section("📈 Điểm nhấn thanh khoản")
    news_highlights(cards, stacked=True)

    news_section("🌐 Tổng quan thị trường")
    m1, m2, m3 = st.columns(3, gap="small")
    comp = ctx.cols["comp"]
    pm = float(PS["prev"][comp].median()) if PS["prev"] is not None else None
    with m1:
        if "spread" in ctx.cols:
            sc = ctx.cols["spread"]
            ps = float(PS["prev"][sc].median()) if PS["prev"] is not None else None
            hint = "Trung vị toàn rổ" + (f" · {ctx.median('spread') - ps:+.2f} so với phiên trước" if ps is not None else "")
            news_metric("Spread TB", _val("spread", sc, ctx.median("spread")), hint, "↔️")
        else:
            news_metric("Spread TB", "—", "Không có cột spread", "↔️")
    with m2:
        hint = "Trung vị toàn rổ (0–100)" + (f" · {ctx.median('comp') - pm:+.1f} so với phiên trước" if pm is not None else "")
        news_metric("Composite TB", f"{ctx.median('comp'):.1f}", hint, "🎯")
    with m3:
        news_metric("Số mã", f"{ctx.n}", "Mã có dữ liệu trong phiên", "📦")

    news_section("💡 Nhận định thị trường")
    news_commentary(**commentary)

with right:
    news_section("📰 Tin tức tham khảo")
    news_list(news[:8], news_empty_msg)
    if win["start"] is not None:
        st.caption(f"Khung thời gian tin: {win['start']:%d/%m %H:%M} → {win['end']:%d/%m %H:%M} (giờ VN), "
                   "chỉ tin đăng trước thời điểm kết thúc phiên được chọn.")
        if not news and not feeds_down and win["oldest"] is not None and win["oldest"] > win["end"]:
            st.caption(f"RSS chỉ lưu các tin gần đây (cũ nhất hiện có: {win['oldest']:%d/%m/%Y %H:%M}) "
                       "nên không có tin cho phiên này. Muốn xem tin của các phiên cũ, cần lưu tin RSS vào file/CSDL theo thời gian.")
    if failed and news:
        st.caption("Nguồn tạm thời lỗi: " + ", ".join(failed))

fn, fn_module = _find_generate_brief()
if fn is not None:
    try:
        with st.expander("📋 Nhận định chi tiết từ generate_brief", expanded=False):
            _render_extra(fn(df))
            st.caption(f"Tạo bởi {fn_module}.generate_brief (tính trên toàn bộ dữ liệu, không phụ thuộc phiên đã chọn).")
    except Exception as e:
        st.caption(f"generate_brief gặp lỗi ({type(e).__name__}); bỏ qua phần nhận định chi tiết.")

notes = f"Dữ liệu: {source}."
if is_sample:
    notes += " Chưa thấy out/metrics_symbol_day.csv nên đang dùng dữ liệu mẫu: số liệu chỉ để minh hoạ."
st.caption(notes)
st.info("Bản tin do công cụ tự động tạo từ dữ liệu đã tính sẵn; tin RSS lấy từ nguồn bên ngoài và chỉ là bối cảnh cùng thời điểm, "
        "không chứng minh quan hệ nhân quả. Chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.")