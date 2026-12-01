"""
Giao diện dùng chung cho mọi trang - hỗ trợ 2 theme: Dark "High-Tech" (nền đen + Neon) và Light (nền sáng + xanh dương).

API cũ giữ nguyên:
    inject_css(theme=None)       CSS toàn cục (theme=None -> đọc theme đang chọn trong st.session_state)
    hero / banner / section_title / feature_cards / feature_cards_clickable / info_cards /
    illustration / card_head / metric_row / panel / html_table / definition_list /
    status_list / alert_box / ok_box / narrative / plot

API MỚI cho theme:
    theme_selector()             st.radio ở sidebar (🌙 Tối / ☀️ Sáng), lưu vào st.session_state["ui_theme"]
    get_theme()                  "light" | "dark" (mặc định "light")
    apply_theme_to_fig(fig, t)   đổi nền/chữ/lưới của MỌI biểu đồ Plotly theo theme
    colors(theme)                dict màu (accent, up, down, ink, muted, card, grid, palette) cho code trang
    heatmap_scales(theme)        thang màu heatmap theo theme
    row_colors(theme)            màu nền/chữ cho hàng cảnh báo / hàng tốt trong bảng pandas Styler

Cơ chế: toàn bộ màu nằm ở biến CSS trên :root (sinh theo theme). Cấu trúc HTML các component không đổi.
Ô metric: tone ("ok" | "warn" | "danger") giờ gắn thẳng lên chính ô (class vr-metric--ok ...),
không còn phụ thuộc :has() nên nền ô đổi màu ổn định.

NÊN tạo .streamlit/config.toml với [theme] base = "light" (xem hướng dẫn) để các widget gốc
của Streamlit (st.dataframe vẽ bằng canvas...) khớp với theme mặc định.
"""
import base64
import html
import random
import re
import unicodedata
from contextlib import contextmanager

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ----------------------------------------------------------------------------
# BỘ MÀU CHO 2 THEME
# ----------------------------------------------------------------------------
DEFAULT_THEME = "light"
THEME_LABELS = {"dark": "🌙 Tối (Dark)", "light": "☀️ Sáng (Light)"}
_LABEL_TO_KEY = {v: k for k, v in THEME_LABELS.items()}

_FONT = "Inter, Roboto, 'Segoe UI', Arial, sans-serif"

_DARK_CSS = {
    "bg": "#0A0B10", "card": "#15171E", "card-2": "#1B1E27", "line": "#2A2D35", "line-strong": "#3A3E49",
    "accent": "#00FFB2", "accent-dim": "#00C98E", "accent-rgb": "0,255,178", "accent-2": "#00FFB2",
    "up": "#00FFB2", "up-rgb": "0,255,178", "red": "#FF3B5C", "red-rgb": "255,59,92",
    "amber": "#FFB020", "amber-rgb": "255,176,32",
    "text": "#F4F6FA", "text-2": "#C3C9D4", "muted": "#8A93A3", "strong": "#FFFFFF",
    "on-accent": "#04110C", "sidebar-bg": "#0D0F15", "tag-bg": "#15171E",
    "hero-bg": "radial-gradient(760px 380px at 50% -25%, rgba(0,255,178,0.22), transparent 65%),"
               "radial-gradient(520px 300px at 100% 110%, rgba(0,255,178,0.08), transparent 70%),"
               "linear-gradient(180deg, #11141B 0%, #0C0E14 100%)",
    "banner-bg": "radial-gradient(620px 240px at 50% -40%, rgba(0,255,178,0.20), transparent 70%),"
                 "linear-gradient(180deg, #12151C 0%, #0E1016 100%)",
    "card-grad": "linear-gradient(180deg, #181B23 0%, #15171E 100%)",
    "illus-bg": "radial-gradient(520px 220px at 50% -20%, rgba(0,255,178,0.14), transparent 70%), #15171E",
    "hero-grid": "rgba(255,255,255,0.03)", "hero-art-bg": "rgba(21,23,30,0.75)",
    "shadow-sm": "0 1px 2px rgba(0,0,0,0.5)", "shadow-card": "0 10px 24px rgba(0,0,0,0.28)",
    "shadow-hero": "0 0 0 1px rgba(0,255,178,0.10), 0 0 60px rgba(0,255,178,0.10), 0 12px 40px rgba(0,0,0,0.6)",
    "shadow-banner": "0 0 0 1px rgba(0,255,178,0.08), 0 0 36px rgba(0,255,178,0.12), 0 8px 28px rgba(0,0,0,0.5)",
    "glow": "0 0 0 1px rgba(0,255,178,0.35), 0 0 24px rgba(0,255,178,0.18)",
    "accent-glow": "rgba(0,255,178,0.22)", "text-glow-up": "0 0 10px rgba(0,255,178,0.45)",
    "text-glow-down": "0 0 10px rgba(255,59,92,0.45)",
    "table-head-bg": "#000000", "table-head-fg": "#FFFFFF", "table-odd": "#15171E", "table-even": "#1B1E27",
    "img-filter": "brightness(0.78) saturate(1.1) contrast(1.05)",
    "img-overlay": "radial-gradient(circle at 85% 0%, rgba(0,255,178,0.22), transparent 55%),"
                   "linear-gradient(180deg, rgba(10,11,16,0.10) 0%, rgba(10,11,16,0.70) 100%)",
    # tone của ô metric
    "ok-bg": "#2E1A47", "ok-line": "#A78BFA", "ok-text": "#E9D5FF", "ok-label": "#C4B5FD",
    "danger-bg": "#3B131B", "danger-line": "#FF3B5C", "danger-text": "#FFD1D9", "danger-label": "#FFA3B1",
    "warn-bg": "#3A2A0A", "warn-line": "#FFB020", "warn-text": "#FFE7B3", "warn-label": "#FFD27A",
    "color-scheme": "dark",
}

_LIGHT_CSS = {
    "bg": "#F4F7FB", "card": "#FFFFFF", "card-2": "#EEF3FA", "line": "#D6E2F3", "line-strong": "#B8CBE6",
    "accent": "#1F5FBF", "accent-dim": "#0E2F73", "accent-rgb": "31,95,191", "accent-2": "#0E2F73",
    "up": "#00A878", "up-rgb": "0,168,120", "red": "#D92D4E", "red-rgb": "217,45,78",
    "amber": "#E09A00", "amber-rgb": "224,154,0",
    "text": "#0F1E3A", "text-2": "#3B4B66", "muted": "#64748F", "strong": "#0F1E3A",
    "on-accent": "#FFFFFF", "sidebar-bg": "#EBF1F9", "tag-bg": "#E8F0FC",
    "hero-bg": "radial-gradient(760px 380px at 50% -25%, rgba(31,95,191,0.16), transparent 65%),"
               "radial-gradient(520px 300px at 100% 110%, rgba(0,168,120,0.08), transparent 70%),"
               "linear-gradient(180deg, #FFFFFF 0%, #F1F6FD 100%)",
    "banner-bg": "radial-gradient(620px 240px at 50% -40%, rgba(31,95,191,0.14), transparent 70%),"
                 "linear-gradient(180deg, #FFFFFF 0%, #F5F9FE 100%)",
    "card-grad": "linear-gradient(180deg, #FFFFFF 0%, #F7FAFE 100%)",
    "illus-bg": "radial-gradient(520px 220px at 50% -20%, rgba(31,95,191,0.10), transparent 70%), #FFFFFF",
    "hero-grid": "rgba(15,30,58,0.045)", "hero-art-bg": "rgba(255,255,255,0.85)",
    "shadow-sm": "0 1px 2px rgba(15,30,58,0.06)", "shadow-card": "0 6px 18px rgba(15,30,58,0.07)",
    "shadow-hero": "0 0 0 1px rgba(31,95,191,0.10), 0 8px 32px rgba(31,95,191,0.12), 0 2px 8px rgba(15,30,58,0.06)",
    "shadow-banner": "0 0 0 1px rgba(31,95,191,0.08), 0 6px 22px rgba(31,95,191,0.10)",
    "glow": "0 0 0 1px rgba(31,95,191,0.30), 0 6px 20px rgba(31,95,191,0.14)",
    "accent-glow": "rgba(31,95,191,0.18)", "text-glow-up": "none", "text-glow-down": "none",
    "table-head-bg": "#0E2F73", "table-head-fg": "#FFFFFF", "table-odd": "#FFFFFF", "table-even": "#F3F7FC",
    "img-filter": "none",
    "img-overlay": "radial-gradient(circle at 85% 0%, rgba(31,95,191,0.14), transparent 55%),"
                   "linear-gradient(180deg, rgba(255,255,255,0) 0%, rgba(14,47,115,0.18) 100%)",
    "ok-bg": "#EFE8FC", "ok-line": "#7C5CD6", "ok-text": "#3B1D75", "ok-label": "#5B3FA8",
    "danger-bg": "#FDEBEE", "danger-line": "#D92D4E", "danger-text": "#8A1328", "danger-label": "#B3263F",
    "warn-bg": "#FFF4DC", "warn-line": "#E09A00", "warn-text": "#6B4700", "warn-label": "#8F6100",
    "color-scheme": "light",
}

_DARK_CHART = dict(
    paper="rgba(0,0,0,0)", ink="#F4F6FA", ink2="#C3C9D4", muted="#8A93A3", grid="#22252D", line="#2A2D35",
    hover_bg="#1B1E27", accent="#00FFB2", up="#00FFB2", down="#FF3B5C", card="#15171E",
    palette=["#00FFB2", "#38BDF8", "#FACC15", "#FF3B5C", "#A78BFA", "#FB923C"],
    sc_high=[[0.0, "#15171E"], [0.5, "#0B7A5C"], [1.0, "#00FFB2"]],
    sc_low=[[0.0, "#00FFB2"], [0.5, "#0B7A5C"], [1.0, "#15171E"]],
    sc_div=[[0.0, "#FF3B5C"], [0.5, "#15171E"], [1.0, "#00FFB2"]],
    row_alert=("#2D1219", "#FFE8EC"), row_good=("#0B2B25", "#E8FFF7"),
    svg=dict(grid="#FFFFFF", text="#C3C9D4", muted="#8A93A3", label="#FFFFFF", up="#00FFB2",
             down="#FF3B5C", ma="#FFFFFF", gop=1.0),
)
_LIGHT_CHART = dict(
    paper="#FFFFFF", ink="#0F1E3A", ink2="#3B4B66", muted="#64748F", grid="#E3EBF6", line="#D6E2F3",
    hover_bg="#FFFFFF", accent="#1F5FBF", up="#00A878", down="#D92D4E", card="#FFFFFF",
    palette=["#1F5FBF", "#00A878", "#E09A00", "#D92D4E", "#7C5CD6", "#0E7FC0"],
    sc_high=[[0.0, "#FFFFFF"], [0.5, "#9DBFEF"], [1.0, "#1F5FBF"]],
    sc_low=[[0.0, "#1F5FBF"], [0.5, "#9DBFEF"], [1.0, "#FFFFFF"]],
    sc_div=[[0.0, "#D92D4E"], [0.5, "#FFFFFF"], [1.0, "#00A878"]],
    row_alert=("#FDE8EC", "#7A1020"), row_good=("#E3F6EE", "#0B5A41"),
    svg=dict(grid="#0F1E3A", text="#3B4B66", muted="#64748F", label="#0F1E3A", up="#00A878",
             down="#D92D4E", ma="#0E2F73", gop=0.9),
)

PALETTES = {"dark": dict(css=_DARK_CSS, chart=_DARK_CHART), "light": dict(css=_LIGHT_CSS, chart=_LIGHT_CHART)}

# Hằng số tương thích ngược (màu của Dark Mode)
BG, CARD, LINE, GRID = "#0A0B10", "#15171E", "#2A2D35", "#22252D"
NEON, NEON_RED = "#00FFB2", "#FF3B5C"
INK, INK_2, MUTED = "#F4F6FA", "#C3C9D4", "#8A93A3"
NAVY, BLUE = INK, NEON
PALETTE = _DARK_CHART["palette"]
HEATMAP_SCALES = {"high": _DARK_CHART["sc_high"], "low": _DARK_CHART["sc_low"], "div": _DARK_CHART["sc_div"]}

# Khi trang cũ truyền màu Neon cố định (vd. SPARK_SPECS trong app.py), tự đổi sang màu hợp theme sáng
_LIGHT_REMAP = {"#00FFB2": "#1F5FBF", "#FF3B5C": "#D92D4E", "#38BDF8": "#0E7FC0",
                "#FACC15": "#E09A00", "#FB923C": "#E07A1F", "#A78BFA": "#7C5CD6"}


# ----------------------------------------------------------------------------
# CƠ CHẾ CHUYỂN THEME (lưu trong st.session_state để không reset khi đổi trang)
# ----------------------------------------------------------------------------
def get_theme() -> str:
    t = st.session_state.get("ui_theme", DEFAULT_THEME)
    return t if t in PALETTES else DEFAULT_THEME


def _query_theme():
    """Đọc ?theme=dark|light trên URL (giữ theme khi F5)."""
    try:
        v = st.query_params.get("theme")
        if isinstance(v, (list, tuple)):
            v = v[0] if v else None
        return v if v in PALETTES else None
    except Exception:
        return None


def theme_selector() -> str:
    """Toggle Sáng/Tối cố định ở góc trên bên phải (mọi trang).
    - Nguồn sự thật duy nhất: st.session_state["ui_theme"].
    - KHÔNG bao giờ gán lại st.session_state["_ui_theme_toggle"] sau khi widget được tạo;
      chỉ khởi tạo nó khi key chưa tồn tại (trước khi st.toggle chạy).
    - Gọi lần thứ 2 trong cùng một lượt chạy (vd. trang con gọi lại) sẽ bị bỏ qua êm, không lỗi."""
    if "ui_theme" not in st.session_state:
        st.session_state["ui_theme"] = _query_theme() or DEFAULT_THEME

    # Chỉ khởi tạo khi key chưa có (Streamlit xoá state của widget nếu một lượt chạy không vẽ nó)
    if "_ui_theme_toggle" not in st.session_state:
        st.session_state["_ui_theme_toggle"] = (st.session_state["ui_theme"] == "dark")

    def _on_change():
        new = "dark" if st.session_state.get("_ui_theme_toggle") else "light"
        st.session_state["ui_theme"] = new
        try:
            st.query_params["theme"] = new
        except Exception:
            pass

    try:
        with st.container(key="theme-switch"):
            st.toggle("🌙 Tối", key="_ui_theme_toggle", on_change=_on_change,
                      help="Bật: giao diện tối (Dark). Tắt: giao diện sáng (Light). Áp dụng cho mọi trang.")
    except st.errors.StreamlitAPIException:
        # Toggle đã được vẽ trong lượt chạy này (gọi trùng) -> bỏ qua
        pass
    return get_theme()

def setup_theme() -> str:
    """Một lệnh cho app.py: vẽ toggle + chèn CSS theo theme đang chọn. Trả về theme."""
    theme = theme_selector()
    inject_css(theme)
    return theme


def colors(theme=None) -> dict:
    """Màu cho code trang: accent, up, down, ink, ink2, muted, card, grid, palette."""
    return dict(PALETTES[theme or get_theme()]["chart"])


def heatmap_scales(theme=None) -> dict:
    c = PALETTES[theme or get_theme()]["chart"]
    return {"high": c["sc_high"], "low": c["sc_low"], "div": c["sc_div"]}


def row_colors(theme=None) -> dict:
    """{'alert': (nền, chữ), 'good': (nền, chữ)} cho pandas Styler."""
    c = PALETTES[theme or get_theme()]["chart"]
    return {"alert": c["row_alert"], "good": c["row_good"]}


def _themed(color: str, theme=None) -> str:
    theme = theme or get_theme()
    if theme == "light":
        return _LIGHT_REMAP.get(str(color).upper(), color)
    return color


# ----------------------------------------------------------------------------
# CSS (dùng biến; phần :root được sinh theo theme)
# ----------------------------------------------------------------------------
CSS_BASE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Roboto:wght@400;500;700&display=swap');
/*VARS*/
:root {
    --s-1: 4px; --s-2: 8px; --s-3: 12px; --s-4: 16px; --s-5: 24px; --s-6: 32px; --s-7: 48px;
    --radius-lg: 16px; --radius-md: 12px; --radius-sm: 8px; --radius-btn: 8px;
    --font: 'Inter', 'Roboto', 'Segoe UI', Arial, sans-serif;
}

/* ---------- Nền trang & typography ---------- */
.stApp { background: var(--bg); color: var(--text); color-scheme: var(--color-scheme); }
.stApp [data-testid="stHeader"] { background: transparent; }
.stApp [data-testid="stHeader"] * { color: var(--text-2); }
.stApp, .stApp p, .stApp label, .stApp li, .stApp a, .stApp button, .stApp input,
.stApp textarea, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp [data-baseweb="tab"], .stApp [data-baseweb="select"] { font-family: var(--font); }
.stApp p, .stApp li { font-size: 0.9375rem; line-height: 1.6; color: var(--text-2); }
.stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: var(--text); font-weight: 700; letter-spacing: -0.01em; line-height: 1.3; }
.stApp h2 { font-size: 1.35rem; }
.stApp h3 { font-size: 1.15rem; padding: var(--s-2) 0 var(--s-1); }
.stApp h4 { font-size: 1rem; padding: var(--s-1) 0; }
.stApp a { color: var(--accent); }
.stApp code { color: var(--accent); background: var(--card-2); border-radius: 4px; }
.stApp .katex { color: var(--text); }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p { color: var(--muted); font-size: 0.8125rem; line-height: 1.5; }
.stApp hr { border-color: var(--line); margin: var(--s-5) 0; }
.stApp [data-testid="stMainBlockContainer"], .stApp .block-container { padding-top: 4.5rem; padding-bottom: var(--s-7); max-width: 1320px; }
.stApp [data-testid="stAppDeployButton"], .stApp .stDeployButton { display: none; }
.stApp ::selection { background: var(--accent); color: var(--on-accent); }
.stApp ::-webkit-scrollbar { width: 10px; height: 10px; }
.stApp ::-webkit-scrollbar-track { background: var(--bg); }
.stApp ::-webkit-scrollbar-thumb { background: var(--line-strong); border-radius: 6px; }
.stApp ::-webkit-scrollbar-thumb:hover { background: var(--accent-dim); }

/* ---------- Hero ---------- */
.vr-hero {
    position: relative; overflow: hidden; display: grid;
    grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: var(--s-6); align-items: center;
    padding: 56px 56px; margin: 0 0 var(--s-6); border-radius: 20px; color: var(--text);
    background: var(--hero-bg); background-size: cover; background-position: center;
    border: 1px solid var(--line); box-shadow: var(--shadow-hero);
}
.vr-hero::before {
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background-image: linear-gradient(var(--hero-grid) 1px, transparent 1px), linear-gradient(90deg, var(--hero-grid) 1px, transparent 1px);
    background-size: 44px 44px;
    -webkit-mask-image: radial-gradient(ellipse at 50% 0%, #000 20%, transparent 75%);
            mask-image: radial-gradient(ellipse at 50% 0%, #000 20%, transparent 75%);
}
.vr-hero > * { position: relative; }
.vr-eyebrow { display: inline-block; font-size: 0.78rem; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: var(--accent); }
.vr-hero__title { margin: var(--s-3) 0 var(--s-3); font-size: clamp(2rem, 3.6vw, 3.1rem); font-weight: 800; line-height: 1.12; letter-spacing: -0.02em; color: var(--strong); }
.vr-hero__lead { max-width: 52ch; font-size: 1.08rem; line-height: 1.6; color: var(--muted); }
.vr-chips { display: flex; flex-wrap: wrap; gap: var(--s-2); margin-top: var(--s-4); }
.vr-chip { padding: 5px 12px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; color: var(--accent); background: rgba(var(--accent-rgb), 0.08); border: 1px solid rgba(var(--accent-rgb), 0.28); }
.vr-hero__stats { 
    display: grid; 
    grid-template-columns: repeat(3, 1fr); /* Chia làm 3 cột bằng nhau */
    gap: var(--s-4); 
    margin-top: var(--s-5); 
    padding-top: var(--s-4); 
    border-top: 1px solid var(--line); 
}
.vr-hero__stat-v { font-size: 1.7rem; font-weight: 800; letter-spacing: -0.01em; color: var(--strong); }
.vr-hero__stat-k { 
    margin-top: 4px; 
    font-size: 0.85rem; 
    line-height: 1.35; 
    color: var(--muted); 
    /* Bỏ max-width và nowrap, để chữ tự xuống dòng nếu cần */
}
.vr-hero__art { padding: var(--s-3); border-radius: var(--radius-lg); background: var(--hero-art-bg); border: 1px solid var(--line); box-shadow: var(--shadow-card); }
.vr-hero__art img { display: block; width: 100%; height: auto; border-radius: var(--radius-md); }
@media (max-width: 960px) { .vr-hero { grid-template-columns: 1fr; padding: 32px 24px; } .vr-hero__art { display: none; } }

/* ---------- Banner gọn ---------- */
.vr-banner {
    position: relative; overflow: hidden; padding: 28px 36px; margin: 0 0 var(--s-5);
    border-radius: var(--radius-lg); color: var(--text); border: 1px solid var(--line);
    background: var(--banner-bg); box-shadow: var(--shadow-banner);
}
.vr-banner::after { content: ""; position: absolute; left: 12%; right: 12%; top: 0; height: 1px; pointer-events: none; background: linear-gradient(90deg, transparent, rgba(var(--accent-rgb), 0.7), transparent); }
.vr-banner__title { margin: 0; font-size: clamp(1.4rem, 2.4vw, 1.85rem); font-weight: 800; letter-spacing: -0.015em; line-height: 1.2; color: var(--strong); }
.vr-banner__sub { margin-top: var(--s-2); max-width: 80ch; font-size: 0.95rem; color: var(--muted); }
.vr-banner .vr-eyebrow { margin-bottom: var(--s-1); }

/* ---------- Tiêu đề khu vực ---------- */
.vr-section { margin: var(--s-6) 0 var(--s-4); }
.vr-section__title { font-size: 1.4rem; font-weight: 800; letter-spacing: -0.01em; color: var(--text); }
.vr-section__title::after { content: ""; display: block; width: 44px; height: 3px; margin-top: var(--s-2); border-radius: 2px; background: var(--accent); box-shadow: 0 0 12px var(--accent-glow); }
.vr-section__sub { margin-top: var(--s-2); font-size: 0.95rem; color: var(--muted); max-width: 80ch; }

/* ---------- Thẻ tính năng ---------- */
.vr-features { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: var(--s-4); margin: 0 0 var(--s-5); }
.vr-feature { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-lg); padding: var(--s-5); box-shadow: var(--shadow-sm); transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease; }
.vr-feature:hover { transform: translateY(-3px); box-shadow: var(--glow); border-color: rgba(var(--accent-rgb), 0.5); }
.vr-icon { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 48px; height: 48px; border-radius: var(--radius-md); background: rgba(var(--accent-rgb), 0.08); border: 1px solid rgba(var(--accent-rgb), 0.25); }
.vr-icon img { width: 24px; height: 24px; display: block; }
.vr-icon--emoji { font-size: 1.5rem; line-height: 1; }
.vr-feature .vr-icon { margin-bottom: var(--s-4); }
.vr-feature__title { font-size: 1.05rem; font-weight: 700; color: var(--text); margin-bottom: var(--s-2); }
.vr-feature__desc { font-size: 0.9rem; line-height: 1.6; color: var(--muted); }

.stApp [class*="st-key-fcard-"] {
    position: relative; overflow: hidden; display: flex; flex-direction: column;
    justify-content: space-between; gap: var(--s-4); min-height: 21.5rem;
    padding: var(--s-5); border-radius: var(--radius-lg); border: 1px solid var(--line);
    background: var(--card-grad); box-shadow: var(--shadow-sm), var(--shadow-card);
    transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
.stApp [class*="st-key-fcard-"]::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 2px; pointer-events: none; background: linear-gradient(90deg, transparent, var(--accent), transparent); opacity: 0; transition: opacity 0.18s ease; }
.stApp [class*="st-key-fcard-"]:hover { transform: translateY(-3px); box-shadow: var(--glow), var(--shadow-card); border-color: rgba(var(--accent-rgb), 0.5); }
.stApp [class*="st-key-fcard-"]:hover::before { opacity: 1; }
.vr-fc .vr-icon { margin-bottom: var(--s-4); }
.vr-fc .vr-feature__title { margin-bottom: var(--s-2); }
.stApp [class*="st-key-fbtn-"], .stApp [class*="st-key-fbtn-"] .stButton { width: 100% !important; }
.stApp [class*="st-key-fbtn-"] button { width: 100%; min-height: 40px; padding: 8px 16px; border-radius: var(--radius-btn); background: transparent; border: 1px solid var(--accent); color: var(--accent); box-shadow: none; transition: background-color 0.15s ease, box-shadow 0.15s ease; }
.stApp [class*="st-key-fbtn-"] button p { color: inherit; font-size: 0.88rem; font-weight: 700; }
.stApp [class*="st-key-fbtn-"] button:hover { background: rgba(var(--accent-rgb), 0.08); border-color: var(--accent); color: var(--accent); box-shadow: 0 0 18px var(--accent-glow); }

/* ---------- Sparkline ---------- */
.vr-spark { margin-top: var(--s-4); padding-top: var(--s-3); border-top: 1px solid var(--line); }
.vr-spark img { display: block; width: 100%; height: auto; }
.vr-spark__cap { display: flex; justify-content: space-between; gap: var(--s-2); margin-top: var(--s-1); font-size: 0.75rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.vr-spark__val { color: var(--text-2); font-weight: 600; }

/* ---------- Thẻ thông tin lớn ---------- */
.vr-info { display: grid; grid-template-columns: repeat(var(--cols, 2), minmax(0, 1fr)); gap: var(--s-4); margin: 0 0 var(--s-4); }
.vr-info-card { position: relative; overflow: hidden; display: flex; gap: var(--s-4); align-items: flex-start; padding: var(--s-5); border-radius: var(--radius-lg); border: 1px solid var(--line); background: var(--card-grad); box-shadow: var(--shadow-sm), var(--shadow-card); transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease; }
.vr-info-card::before { content: ""; position: absolute; left: 0; top: 18px; bottom: 18px; width: 3px; pointer-events: none; border-radius: 0 3px 3px 0; background: var(--accent); box-shadow: 0 0 12px var(--accent-glow); opacity: 0.5; transition: opacity 0.18s ease; }
.vr-info-card:hover { transform: translateY(-3px); border-color: rgba(var(--accent-rgb), 0.55); box-shadow: var(--glow), var(--shadow-card); }
.vr-info-card:hover::before { opacity: 1; }
.vr-info-card__title { font-size: 1.1rem; font-weight: 700; color: var(--text); }
.vr-info-card__text { margin-top: var(--s-2); font-size: 0.92rem; line-height: 1.6; color: var(--text-2); }
.vr-info-card .vr-chips { margin-top: var(--s-3); }
@media (max-width: 640px) { .vr-info { grid-template-columns: 1fr; } }

/* ---------- Khung ảnh minh hoạ ---------- */
.stApp .st-key-illus-frame { position: relative; overflow: hidden; padding: var(--s-3); border-radius: var(--radius-lg); border: 1px solid var(--line); background: var(--illus-bg); box-shadow: var(--shadow-banner); transition: box-shadow 0.2s ease, border-color 0.2s ease; }
.stApp .st-key-illus-frame:hover { border-color: rgba(var(--accent-rgb), 0.5); box-shadow: var(--glow); }
.stApp .st-key-illus-frame [data-testid="stImage"] { position: relative; overflow: hidden; border-radius: var(--radius-md); }
.stApp .st-key-illus-frame [data-testid="stImage"] img { border-radius: var(--radius-md); filter: var(--img-filter); }
.stApp .st-key-illus-frame [data-testid="stImage"]::after { content: ""; position: absolute; inset: 0; pointer-events: none; border-radius: var(--radius-md); background: var(--img-overlay); }
.vr-illus img { display: block; width: 100%; height: auto; border-radius: var(--radius-md); }
.vr-illus__cap { margin-top: var(--s-2); font-size: 0.8rem; line-height: 1.5; color: var(--muted); }

@media (prefers-reduced-motion: reduce) {
    .vr-info-card, .vr-feature, .vr-metric, .stApp [class*="st-key-fcard-"], .stApp .st-key-illus-frame { transition: none; }
    .vr-info-card:hover, .vr-feature:hover, .vr-metric:hover, .stApp [class*="st-key-fcard-"]:hover { transform: none; }
}

.vr-cardhead { display: flex; gap: var(--s-4); align-items: flex-start; }
.vr-cardhead__title { font-size: 1.1rem; font-weight: 700; color: var(--text); }
.vr-cardhead__desc { margin-top: var(--s-1); font-size: 0.9rem; line-height: 1.55; color: var(--muted); }

/* ---------- Ô metric ---------- */
.vr-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: var(--s-4); margin: 0 0 var(--s-5); }
.vr-metric { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-md); padding: var(--s-4) var(--s-5); box-shadow: var(--shadow-sm); min-width: 0; transition: box-shadow 0.18s ease, border-color 0.18s ease, transform 0.18s ease; }
.vr-metric:hover { box-shadow: var(--glow); border-color: rgba(var(--accent-rgb), 0.5); transform: translateY(-2px); }
.vr-metric__label { font-size: 0.8rem; font-weight: 600; color: var(--muted); }
.vr-metric__value { margin-top: var(--s-2); font-size: clamp(1.4rem, 2vw, 1.8rem); font-weight: 800; line-height: 1.15; letter-spacing: -0.015em; color: var(--strong); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.vr-metric__delta { margin-top: var(--s-2); font-size: 0.8rem; font-weight: 600; color: var(--muted); font-variant-numeric: tabular-nums; }
.vr-delta-up { color: var(--up); text-shadow: var(--text-glow-up); }
.vr-delta-down { color: var(--red); text-shadow: var(--text-glow-down); }

/* Tone của ô: class nằm trên CHÍNH ô .vr-metric nên đổi được nền + viền (không dùng :has) */
.stApp .vr-metric.vr-metric--ok { background: var(--ok-bg) !important; border-color: var(--ok-line) !important; }
.stApp .vr-metric.vr-metric--ok .vr-metric__value { color: var(--ok-text) !important; }
.stApp .vr-metric.vr-metric--ok .vr-metric__label, .stApp .vr-metric.vr-metric--ok .vr-metric__delta { color: var(--ok-label); }
.stApp .vr-metric.vr-metric--ok:hover { box-shadow: 0 0 0 1px var(--ok-line), 0 4px 18px rgba(124, 92, 214, 0.25); }
.stApp .vr-metric.vr-metric--danger { background: var(--danger-bg) !important; border-color: var(--danger-line) !important; }
.stApp .vr-metric.vr-metric--danger .vr-metric__value { color: var(--danger-text) !important; }
.stApp .vr-metric.vr-metric--danger .vr-metric__label, .stApp .vr-metric.vr-metric--danger .vr-metric__delta { color: var(--danger-label); }
.stApp .vr-metric.vr-metric--danger:hover { box-shadow: 0 0 0 1px var(--danger-line), 0 4px 18px rgba(var(--red-rgb), 0.28); }
.stApp .vr-metric.vr-metric--warn { background: var(--warn-bg) !important; border-color: var(--warn-line) !important; }
.stApp .vr-metric.vr-metric--warn .vr-metric__value { color: var(--warn-text) !important; }
.stApp .vr-metric.vr-metric--warn .vr-metric__label, .stApp .vr-metric.vr-metric--warn .vr-metric__delta { color: var(--warn-label); }
.stApp .vr-metric.vr-metric--warn:hover { box-shadow: 0 0 0 1px var(--warn-line), 0 4px 18px rgba(var(--amber-rgb), 0.28); }

.stApp [data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-md); padding: var(--s-4) var(--s-5); transition: box-shadow 0.18s ease, border-color 0.18s ease; }
.stApp [data-testid="stMetric"]:hover { box-shadow: var(--glow); border-color: rgba(var(--accent-rgb), 0.5); }
.stApp [data-testid="stMetricLabel"] p { color: var(--muted); font-weight: 600; font-size: 0.8rem; }
.stApp [data-testid="stMetricValue"] { color: var(--strong); font-weight: 800; }

/* ---------- Panel ---------- */
.stApp [class*="st-key-panel-"] { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-lg); box-shadow: var(--shadow-sm); padding: var(--s-5); transition: box-shadow 0.2s ease, border-color 0.2s ease; }
.stApp [class*="st-key-panel-"]:hover { box-shadow: var(--glow); border-color: rgba(var(--accent-rgb), 0.4); }
.stApp [data-testid="stVerticalBlockBorderWrapper"] { background: var(--card); border-color: var(--line); border-radius: var(--radius-lg); }
.vr-panel__title { font-size: 1.05rem; font-weight: 700; color: var(--text); }
.vr-panel__sub { margin-top: 2px; font-size: 0.85rem; color: var(--muted); }
.stApp [data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: var(--radius-md); overflow: hidden; box-shadow: none; background: var(--card); }

/* ---------- Bảng HTML ---------- */
.vr-table-wrap { overflow: auto; max-height: 560px; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--card); }
.vr-table { width: 100%; border-collapse: collapse; font-size: 0.875rem; font-variant-numeric: tabular-nums; }
.vr-table thead th { position: sticky; top: 0; z-index: 1; padding: 11px 14px; text-align: left; white-space: nowrap; background: var(--table-head-bg); color: var(--table-head-fg); font-weight: 700; font-size: 0.8rem; letter-spacing: 0.02em; border-bottom: 1px solid var(--accent-dim); }
.vr-table tbody td { padding: 9px 14px; color: var(--text-2); border-top: 1px solid var(--line); white-space: nowrap; }
.vr-table tbody tr:nth-child(odd) td { background: var(--table-odd); }
.vr-table tbody tr:nth-child(even) td { background: var(--table-even); }
.vr-table tbody tr:hover td { background: rgba(var(--accent-rgb), 0.08); color: var(--strong); }
.vr-table .num { text-align: right; }
.vr-table .pos { color: var(--up); }
.vr-table .neg { color: var(--red); }

/* ---------- Ghi chú, danh sách, trạng thái ---------- */
.vr-note { margin: var(--s-3) 0 var(--s-2); padding: var(--s-3) var(--s-4); border: 1px solid var(--line); border-left: 3px solid var(--amber); border-radius: var(--radius-sm); background: rgba(var(--amber-rgb), 0.10); font-size: 0.875rem; line-height: 1.6; color: var(--text-2); }
.vr-def { margin: 0; }
.vr-def__row { display: grid; grid-template-columns: minmax(6rem, 8rem) 1fr; gap: var(--s-4); padding: var(--s-3) 0; border-top: 1px solid var(--line); }
.vr-def__row:first-child { border-top: 0; padding-top: 0; }
.vr-def__k { font-size: 0.85rem; font-weight: 700; color: var(--accent); }
.vr-def__v { font-size: 0.9375rem; line-height: 1.6; color: var(--text-2); }
@media (max-width: 640px) { .vr-def__row { grid-template-columns: 1fr; gap: var(--s-1); } }

.vr-status { margin: var(--s-2) 0; padding: var(--s-1) var(--s-4); border-radius: var(--radius-sm); border: 1px solid var(--line); border-left: 4px solid var(--accent); background: rgba(var(--accent-rgb), 0.06); }
.vr-status--alert { border-color: rgba(var(--red-rgb), 0.35); border-left-color: var(--red); background: rgba(var(--red-rgb), 0.10); }
.vr-status--ok { border-color: rgba(var(--accent-rgb), 0.30); border-left-color: var(--accent); background: rgba(var(--accent-rgb), 0.08); }
.vr-status__row { padding: var(--s-2) 0; font-size: 0.9rem; line-height: 1.5; color: var(--text); }
.vr-status__row + .vr-status__row { border-top: 1px solid var(--line); }

.stApp [data-testid="stAlert"] { border-radius: var(--radius-sm); border: 1px solid var(--line); border-left: 4px solid var(--accent); background: rgba(var(--accent-rgb), 0.06); color: var(--text); }
.stApp [data-testid="stAlert"] [data-baseweb="notification"] { background: transparent !important; border-radius: 0 !important; border: 0 !important; }
.stApp [data-testid="stAlert"] p { color: var(--text); font-size: 0.9rem; }
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentError"]) { border-color: rgba(var(--red-rgb), 0.35); border-left-color: var(--red); background: rgba(var(--red-rgb), 0.10); }
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) { border-color: rgba(var(--amber-rgb), 0.35); border-left-color: var(--amber); background: rgba(var(--amber-rgb), 0.10); }
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) { border-color: rgba(var(--up-rgb), 0.30); border-left-color: var(--up); background: rgba(var(--up-rgb), 0.08); }

/* ---------- Tab ---------- */
.stApp [data-testid="stTabs"] [role="tablist"], .stApp [data-baseweb="tab-list"] { gap: var(--s-5); padding: 0 var(--s-4); background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-md); box-shadow: var(--shadow-sm); margin-bottom: var(--s-4); }
.stApp button[role="tab"], .stApp button[data-baseweb="tab"] { padding: 14px 2px; background: transparent; color: var(--muted); border-radius: 0; font-family: var(--font); }
.stApp button[role="tab"] p, .stApp button[data-baseweb="tab"] p { font-size: 0.92rem; font-weight: 600; color: inherit; }
.stApp button[role="tab"]:hover { color: var(--strong); }
.stApp button[role="tab"][aria-selected="true"] { color: var(--accent); box-shadow: inset 0 -3px 0 var(--accent); }
.stApp button[role="tab"][aria-selected="true"] p { font-weight: 700; }
.stApp [data-baseweb="tab-highlight"], .stApp [data-baseweb="tab-border"] { display: none; }

/* ---------- Điều khiển ---------- */
.stApp [data-testid="stWidgetLabel"] p { font-size: 0.8125rem; font-weight: 600; color: var(--text-2); }
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="textarea"], .stApp .stButton > button, .stApp [data-testid="stFileUploaderDropzone"] { border-radius: var(--radius-sm); }
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="textarea"], .stApp [data-baseweb="select"] > div { background: var(--card-2) !important; border-color: var(--line) !important; color: var(--text) !important; }
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea, .stApp [data-baseweb="select"] input, .stApp [data-baseweb="select"] div { color: var(--text); -webkit-text-fill-color: var(--text); }
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="textarea"]:focus-within, .stApp [data-baseweb="select"] > div:focus-within { border-color: var(--accent) !important; box-shadow: 0 0 0 1px var(--accent), 0 0 14px var(--accent-glow); }
.stApp [data-baseweb="select"] svg, .stApp [data-baseweb="input"] svg { fill: var(--muted); }
div[data-baseweb="popover"] [data-baseweb="menu"], div[data-baseweb="popover"] ul { background: var(--card-2) !important; border: 1px solid var(--line); }
div[data-baseweb="popover"] li { color: var(--text) !important; background: transparent; }
div[data-baseweb="popover"] li:hover, div[data-baseweb="popover"] li[aria-selected="true"] { background: rgba(var(--accent-rgb), 0.10) !important; color: var(--accent) !important; }

.stApp [data-baseweb="tag"], .stApp span[data-baseweb="tag"] { background: var(--tag-bg) !important; background-color: var(--tag-bg) !important; border: 1px solid var(--accent) !important; border-radius: 6px !important; color: var(--accent) !important; -webkit-text-fill-color: var(--accent) !important; box-shadow: none; transition: box-shadow 0.15s ease; }
.stApp [data-baseweb="tag"] *, .stApp [data-baseweb="tag"] span, .stApp [data-baseweb="tag"] div, .stApp [data-baseweb="tag"] p { background: transparent !important; color: var(--accent) !important; -webkit-text-fill-color: var(--accent) !important; font-weight: 600; }
.stApp [data-baseweb="tag"] svg, .stApp [data-baseweb="tag"] svg * { fill: var(--accent) !important; color: var(--accent) !important; }
.stApp [data-baseweb="tag"]:hover { box-shadow: 0 0 12px var(--accent-glow); }

.stApp [data-testid="stFileUploaderDropzone"] { background: var(--card-2); border: 1px dashed var(--line-strong); }
.stApp [data-testid="stFileUploaderDropzone"] * { color: var(--text-2); }
.stApp [data-testid="stSlider"] [role="slider"] { background: var(--accent); box-shadow: 0 0 12px var(--accent-glow); }
.stApp [data-testid="stSlider"] [data-testid="stTickBarMin"], .stApp [data-testid="stSlider"] [data-testid="stTickBarMax"] { color: var(--muted); }
.stApp [data-baseweb="checkbox"] > span:first-child, .stApp [data-baseweb="radio"] > div:first-child { border-color: var(--line-strong); }
.stApp [data-baseweb="checkbox"] input:checked + div, .stApp [data-baseweb="checkbox"] [aria-checked="true"] > span:first-child { background: var(--accent) !important; border-color: var(--accent) !important; }
.stApp [data-testid="stExpander"] details { border-radius: var(--radius-md); border-color: var(--line); background: var(--card); }
.stApp [data-testid="stExpander"] summary p { color: var(--text); font-weight: 600; }

.stApp .stButton > button { font-size: 0.875rem; font-weight: 600; border: 1px solid var(--line-strong); box-shadow: none; background: var(--card-2); color: var(--text); }
.stApp .stButton > button:hover { border-color: var(--accent); color: var(--accent); box-shadow: 0 0 14px var(--accent-glow); }

/* ---------- Nút hành động (key= btn-run / btn-stop / btn-reset / btn-update) ---------- */
.stApp [class*="st-key-btn-"] button { min-height: 42px; padding: 8px 16px; border-radius: var(--radius-btn); border: 1px solid transparent; color: var(--on-accent); box-shadow: var(--shadow-sm); transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease, transform 0.1s ease; }
.stApp [class*="st-key-btn-"] button p { color: inherit; font-size: 0.9rem; font-weight: 700; }
.stApp [class*="st-key-btn-"] button:hover:not(:disabled) { transform: translateY(-1px); }
.stApp [class*="st-key-btn-"] button:active:not(:disabled) { transform: none; }
.stApp .st-key-btn-run button { background: var(--accent); border-color: var(--accent); color: var(--on-accent); }
.stApp .st-key-btn-run button:hover:not(:disabled) { background: var(--accent-dim); border-color: var(--accent-dim); color: var(--on-accent); box-shadow: 0 0 22px rgba(var(--accent-rgb), 0.45); }
.stApp .st-key-btn-stop button { background: var(--red); border-color: var(--red); color: #FFFFFF; }
.stApp .st-key-btn-stop button:hover:not(:disabled) { background: var(--red); filter: brightness(1.12); color: #FFFFFF; box-shadow: 0 0 22px rgba(var(--red-rgb), 0.45); }
.stApp .st-key-btn-reset button { background: transparent; border-color: var(--line-strong); color: var(--text-2); }
.stApp .st-key-btn-reset button:hover:not(:disabled) { border-color: var(--text-2); color: var(--strong); box-shadow: 0 0 14px var(--accent-glow); }
.stApp .st-key-btn-update button { background: transparent; border-color: var(--accent); color: var(--accent); }
.stApp .st-key-btn-update button:hover:not(:disabled) { background: rgba(var(--accent-rgb), 0.08); color: var(--accent); box-shadow: 0 0 18px var(--accent-glow); }
.stApp [class*="st-key-btn-"] button:disabled { background: var(--card-2) !important; border-color: var(--line) !important; color: var(--muted) !important; opacity: 0.7; box-shadow: none; cursor: not-allowed; }

/* ---------- Menu điều hướng ---------- */
.stApp [data-testid="stSidebarNav"] { padding-top: var(--s-2); }
.stApp [data-testid="stSidebarNavLink"] { margin: 2px var(--s-2); padding: 9px var(--s-3); border-radius: var(--radius-sm); color: var(--text-2); }
.stApp [data-testid="stSidebarNavLink"] span { font-family: var(--font); font-size: 0.95rem; font-weight: 600; color: inherit; }
.stApp [data-testid="stSidebarNavLink"]:hover { background: var(--card-2); color: var(--strong); }
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] { background: rgba(var(--accent-rgb), 0.10); color: var(--accent); box-shadow: inset 3px 0 0 var(--accent); }
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] span { font-weight: 700; }

.stApp .st-key-panel-home-about, .stApp .st-key-panel-home-data { min-height: 17rem; }
.stApp [data-testid="stPageLink"] { margin-top: var(--s-3); }
.stApp [data-testid="stPageLink"] a, .stApp [data-testid="stPageLink-NavLink"] { display: inline-flex; width: auto; padding: 8px 18px; border-radius: var(--radius-sm); background: transparent; border: 1px solid var(--accent); box-shadow: none; }
.stApp [data-testid="stPageLink"] a:hover, .stApp [data-testid="stPageLink-NavLink"]:hover { background: rgba(var(--accent-rgb), 0.08); box-shadow: 0 0 18px var(--accent-glow); }
.stApp [data-testid="stPageLink"] a p, .stApp [data-testid="stPageLink-NavLink"] p { font-size: 0.9rem; font-weight: 600; color: var(--accent); }

/* ---------- Footer ---------- */
.vr-footer-spacer { height: var(--s-7); }
.vr-footer { margin-top: var(--s-4); padding: var(--s-5) var(--s-4) var(--s-4); border-top: 1px solid var(--line); text-align: center; clear: both; position: relative; }
.vr-footer::before { content: ""; position: absolute; left: 50%; top: -1px; width: 120px; height: 2px; transform: translateX(-50%); background: linear-gradient(90deg, transparent, var(--accent), transparent); box-shadow: 0 0 12px var(--accent-glow); }
.vr-footer__title { font-size: 1.02rem; font-weight: 700; color: var(--text); }
.vr-footer__info { margin-top: var(--s-2); font-size: 0.92rem; color: var(--text-2); }
.vr-footer__info b { color: var(--strong); font-weight: 600; }
.vr-footer__note { max-width: 90ch; margin: var(--s-3) auto 0; font-size: 0.78rem; font-style: italic; line-height: 1.55; color: var(--muted); }

/* ---------- Toggle theme: cố định góc trên bên phải ---------- */
.stApp .st-key-theme-switch {
    position: fixed; top: 0.6rem; right: 4.5rem; z-index: 999990; width: auto !important;
    padding: 2px 14px; border-radius: 999px; background: var(--card); border: 1px solid var(--line);
    box-shadow: var(--shadow-sm), 0 0 14px var(--accent-glow);
}
.stApp .st-key-theme-switch [data-testid="stElementContainer"], .stApp .st-key-theme-switch .stToggle { margin: 0; }
.stApp .st-key-theme-switch p { font-size: 0.82rem; font-weight: 600; color: var(--text-2); white-space: nowrap; margin: 0; }
@media (max-width: 640px) { .stApp .st-key-theme-switch { right: 3.2rem; } }

/* ---------- Sidebar ---------- */
.stApp [data-testid="stSidebar"] { background: var(--sidebar-bg); border-right: 1px solid var(--line); }
.stApp [data-testid="stSidebar"] h3 { font-size: 0.8125rem; font-weight: 700; color: var(--accent); letter-spacing: 0.04em; text-transform: uppercase; margin: var(--s-4) 0 var(--s-2); padding: 0; }

/* ---------- Hộp thoại ---------- */
[data-testid="stDialog"] div[role="dialog"] { background: var(--card); border: 1px solid var(--line-strong); border-radius: var(--radius-lg); box-shadow: var(--glow), 0 24px 60px rgba(0, 0, 0, 0.35); }
[data-testid="stDialog"] div[role="dialog"] h1, [data-testid="stDialog"] div[role="dialog"] h2 { color: var(--text); }

/* ---------- Diễn giải tự động ---------- */
.vr-narrative { margin: var(--s-3) 0 var(--s-2); padding: var(--s-3) var(--s-4); border: 1px solid rgba(var(--accent-rgb), 0.22); border-left: 4px solid var(--accent); border-radius: var(--radius-sm); background: rgba(var(--accent-rgb), 0.06); }
.vr-narrative__label { margin-bottom: var(--s-1); font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: var(--accent); }
.vr-narrative__text { font-size: 0.9375rem; line-height: 1.65; color: var(--text-2); }
.vr-narrative__text + .vr-narrative__text { margin-top: var(--s-2); }
.vr-narrative__text b { color: var(--strong); }
/* ---------- Khung thông báo: nền tối, viền neon, chữ sáng (cả trong dialog) ---------- */
[data-testid="stAlert"], [data-testid="stDialog"] [data-testid="stAlert"] {
    background: var(--card) !important; border: 1px solid var(--line) !important;
    border-left: 4px solid var(--accent) !important; border-radius: var(--radius-sm) !important;
    box-shadow: 0 0 14px var(--accent-glow);
}
[data-testid="stAlert"] [data-testid="stAlertContainer"],
[data-testid="stAlert"] [data-testid="stAlertContent"],
[data-testid="stAlert"] [data-baseweb="notification"] { background: transparent !important; border: 0 !important; }
[data-testid="stAlert"] *, [data-testid="stAlert"] p, [data-testid="stAlert"] span,
[data-testid="stAlert"] li, [data-testid="stAlert"] code { color: var(--text) !important; -webkit-text-fill-color: var(--text) !important; }
[data-testid="stAlert"] strong, [data-testid="stAlert"] b { color: var(--strong) !important; -webkit-text-fill-color: var(--strong) !important; }
[data-testid="stAlert"] svg { fill: var(--accent) !important; color: var(--accent) !important; }

/* Nội dung bên trong hộp thoại (Phân tích sổ lệnh, ...) */
[data-testid="stDialog"] p, [data-testid="stDialog"] li, [data-testid="stDialog"] label,
[data-testid="stDialog"] .katex { color: var(--text-2); }
[data-testid="stDialog"] strong { color: var(--strong); }
[data-testid="stDialog"] button[role="tab"] { color: var(--muted); }
[data-testid="stDialog"] button[role="tab"][aria-selected="true"] { color: var(--accent); box-shadow: inset 0 -3px 0 var(--accent); }
[data-testid="stDialog"] [data-baseweb="tab-highlight"], [data-testid="stDialog"] [data-baseweb="tab-border"] { display: none; }

/* ---------- Sidebar nav nâng cấp ---------- */
.stApp [data-testid="stSidebarNav"] { padding-top: var(--s-3); }
.stApp [data-testid="stSidebarNavLink"] {
    position: relative; margin: 4px var(--s-2); padding: 11px var(--s-4); border-radius: 12px;
    border: 1px solid transparent; color: var(--text-2);
    transition: background-color .15s ease, transform .15s ease, border-color .15s ease, box-shadow .15s ease;
}
.stApp [data-testid="stSidebarNavLink"] span { font-size: 1rem; font-weight: 600; letter-spacing: 0.01em; }
.stApp [data-testid="stSidebarNavLink"]:hover {
    background: rgba(var(--accent-rgb), 0.07); border-color: var(--line-strong);
    color: var(--strong); transform: translateX(4px);
}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] {
    background: linear-gradient(90deg, rgba(var(--accent-rgb), 0.20), rgba(var(--accent-rgb), 0.04));
    border-color: rgba(var(--accent-rgb), 0.45); color: var(--accent);
    box-shadow: inset 4px 0 0 var(--accent), 0 0 18px var(--accent-glow);
}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] span { font-weight: 800; }
/* ---------- Sidebar nav nâng cấp ---------- */
.stApp [data-testid="stSidebarNav"] { padding-top: var(--s-3); }
.stApp [data-testid="stSidebarNavLink"] {
    position: relative; margin: 4px var(--s-2); padding: 11px var(--s-4); border-radius: 12px;
    border: 1px solid transparent; color: var(--text-2);
    transition: background-color .15s ease, transform .15s ease, border-color .15s ease, box-shadow .15s ease;
}
.stApp [data-testid="stSidebarNavLink"] span { font-size: 1rem; font-weight: 600; letter-spacing: 0.01em; }
.stApp [data-testid="stSidebarNavLink"]:hover {
    background: rgba(var(--accent-rgb), 0.07); border-color: var(--line-strong);
    color: var(--strong); transform: translateX(4px);
}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] {
    background: linear-gradient(90deg, rgba(var(--accent-rgb), 0.20), rgba(var(--accent-rgb), 0.04));
    border-color: rgba(var(--accent-rgb), 0.45); color: var(--accent);
    box-shadow: inset 4px 0 0 var(--accent), 0 0 18px var(--accent-glow);
}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] span { font-weight: 800; }

</style>
"""


def build_css(theme: str) -> str:
    vars_ = ";".join(f"--{k}:{v}" for k, v in PALETTES[theme]["css"].items())
    return CSS_BASE.replace("/*VARS*/", f":root{{{vars_}}}")


# ----------------------------------------------------------------------------
# PLOTLY: mỗi theme một template + apply_theme_to_fig
# ----------------------------------------------------------------------------
def _build_template(theme: str) -> go.layout.Template:
    c = PALETTES[theme]["chart"]
    axis_title = dict(font=dict(size=12, color=c["muted"]))
    return go.layout.Template(layout=go.Layout(
        font=dict(family=_FONT, size=12, color=c["ink2"]),
        colorway=c["palette"],
        paper_bgcolor=c["paper"], plot_bgcolor=c["paper"],
        title=dict(font=dict(family=_FONT, size=15, color=c["ink"]), x=0, xanchor="left"),
        margin=dict(l=16, r=16, t=56, b=16),
        xaxis=dict(showgrid=False, zeroline=False, linecolor=c["line"], ticks="outside", tickcolor=c["line"],
                   ticklen=4, title=axis_title, automargin=True, tickfont=dict(color=c["muted"])),
        yaxis=dict(gridcolor=c["grid"], zeroline=False, showline=False, ticks="", title=axis_title,
                   automargin=True, tickfont=dict(color=c["muted"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    font=dict(size=12, color=c["ink2"]), title=dict(font=dict(size=12, color=c["muted"]))),
        hoverlabel=dict(font=dict(family=_FONT, size=12, color=c["ink"]), bgcolor=c["hover_bg"], bordercolor=c["accent"]),
        polar=dict(bgcolor="rgba(0,0,0,0)",
                   radialaxis=dict(gridcolor=c["grid"], linecolor=c["grid"], tickfont=dict(size=10, color=c["muted"])),
                   angularaxis=dict(gridcolor=c["grid"], linecolor=c["line"], tickfont=dict(size=12, color=c["ink2"]))),
        colorscale=dict(sequential=c["sc_high"], diverging=c["sc_div"]),
    ))


_TEMPLATES = {t: _build_template(t) for t in PALETTES}
for _t, _tpl in _TEMPLATES.items():
    pio.templates[f"vr_{_t}"] = _tpl
pio.templates["vr"] = _TEMPLATES["dark"]  # tên cũ
pio.templates.default = f"vr_{DEFAULT_THEME}"


def apply_theme_to_fig(fig, theme=None):
    """Áp theme cho một figure Plotly (nền, chữ, lưới, tiêu đề phụ). Trả về chính fig để gọi nối tiếp."""
    theme = theme or get_theme()
    c = PALETTES[theme]["chart"]
    fig.update_layout(template=_TEMPLATES[theme], paper_bgcolor=c["paper"], plot_bgcolor=c["paper"],
                      font=dict(family=_FONT, color=c["ink2"]))
    fig.update_annotations(font_color=c["ink2"])  # tiêu đề subplot
    return fig


def plot(fig, **kwargs) -> None:
    """Hiển thị biểu đồ Plotly đã áp theme hiện tại (theme=None để Streamlit không ghi đè template)."""
    apply_theme_to_fig(fig)
    try:
        st.plotly_chart(fig, width="stretch", theme=None, **kwargs)
    except Exception:
        st.plotly_chart(fig, use_container_width=True, theme=None, **kwargs)


# ----------------------------------------------------------------------------
# ICON & HÌNH MINH HOẠ (SVG data URI)
# ----------------------------------------------------------------------------
_ICON_PATHS = {
    "orderbook": '<path d="M4 6h8M4 10h14M4 14h10M4 18h16"/>',
    "shield": '<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6l7-3z"/><path d="M12 8v5M12 16.5v.01"/>',
    "gauge": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/><circle cx="12" cy="17" r="1.2"/>',
    "radar": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "chart": '<path d="M4 19V5M4 19h16"/><path d="M8 15l3-4 3 3 5-7"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="0.8"/>'
              '<path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/>'
             '<circle cx="17" cy="9" r="2.4"/><path d="M16 14.2c2.9.3 5 2.6 5 5.8"/>',
}


def _data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _icon_img(name: str, color=None) -> str:
    color = color or PALETTES[get_theme()]["chart"]["accent"]
    body = _ICON_PATHS.get(name, _ICON_PATHS["chart"])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    return f'<img alt="" src="{_data_uri(svg)}">'


def _icon_html(icon) -> str:
    s = str(icon or "").strip() or "chart"
    if s in _ICON_PATHS:
        return f'<span class="vr-icon">{_icon_img(s)}</span>'
    if s.lower().startswith("<svg"):
        return f'<span class="vr-icon"><img alt="" src="{_data_uri(s)}"></span>'
    return f'<span class="vr-icon vr-icon--emoji">{html.escape(s)}</span>'


def _sparkline_svg(values, color: str = NEON, w: int = 240, h: int = 48) -> str:
    vals = [float(v) for v in values]
    n = len(vals)
    if n < 2:
        return ""
    color = _themed(color)
    guide = PALETTES[get_theme()]["chart"]["svg"]["grid"]
    vmin, vmax = min(vals), max(vals)
    rng = (vmax - vmin) or 1.0
    pad = 5

    def X(i):
        return pad + (w - 2 * pad) * i / (n - 1)

    def Y(v):
        return h - pad - (v - vmin) / rng * (h - 2 * pad)

    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
    area = f"{X(0):.1f},{h} {pts} {X(n - 1):.1f},{h}"
    mid_y = h / 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
            '<defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{color}" stop-opacity="0.30"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
            f'<line x1="{pad}" y1="{mid_y}" x2="{w - pad}" y2="{mid_y}" stroke="{guide}" '
            'stroke-opacity="0.10" stroke-dasharray="3 4"/>'
            f'<polygon points="{area}" fill="url(#s)"/>'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2" '
            'stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{X(n - 1):.1f}" cy="{Y(vals[-1]):.1f}" r="3" fill="{color}"/></svg>')


def _orderbook_svg(w: int = 520, h: int = 360, n: int = 10, seed: int = 7, theme=None) -> str:
    """Biểu đồ độ sâu sổ lệnh minh hoạ (dữ liệu giả lập), màu theo theme."""
    p = PALETTES[theme or get_theme()]["chart"]["svg"]
    up, dn = p["up"], p["down"]
    rnd = random.Random(seed)
    mid = w / 2
    x_lo, x_hi, y0, y1 = 24, w - 24, 56, h - 46
    dx = (mid - x_lo) / n

    def cumulative(scale):
        out, c = [], 0.0
        for k in range(n):
            c += rnd.uniform(0.6, 1.6) * (1 + 0.14 * k) * scale
            out.append(c)
        return out

    bid_c, ask_c = cumulative(1.0), cumulative(0.9)
    top = max(bid_c[-1], ask_c[-1])

    def Y(v):
        return y1 - v / top * (y1 - y0)

    def side(c, sign):
        pts = [(mid, y1), (mid, Y(c[0]))]
        for k in range(1, n + 1):
            x = mid + sign * k * dx
            pts.append((x, Y(c[k - 1])))
            if k < n:
                pts.append((x, Y(c[k])))
        pts.append((mid + sign * n * dx, y1))
        return pts

    def poly(pts):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    bid, ask = side(bid_c, -1), side(ask_c, 1)
    g = p["grid"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><defs>'
             '<linearGradient id="gb" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{up}" stop-opacity="0.32"/><stop offset="1" stop-color="{up}" stop-opacity="0"/></linearGradient>'
             '<linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{dn}" stop-opacity="0.32"/><stop offset="1" stop-color="{dn}" stop-opacity="0"/></linearGradient>'
             '<filter id="gl" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="3"/></filter></defs>']
    for k in range(5):
        y = y0 + (y1 - y0) * k / 4
        parts.append(f'<line x1="{x_lo}" y1="{y:.1f}" x2="{x_hi}" y2="{y:.1f}" stroke="{g}" stroke-opacity="0.08"/>')
    for k in range(0, 2 * n + 1, 2):
        x = x_lo + k * dx
        parts.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y1}" stroke="{g}" stroke-opacity="0.05"/>')
    parts.append(f'<polygon points="{poly(bid)}" fill="url(#gb)"/>')
    parts.append(f'<polygon points="{poly(ask)}" fill="url(#ga)"/>')
    for pts, col in ((bid[1:-1], up), (ask[1:-1], dn)):
        parts.append(f'<polyline points="{poly(pts)}" fill="none" stroke="{col}" stroke-width="4" stroke-opacity="0.45" filter="url(#gl)"/>')
        parts.append(f'<polyline points="{poly(pts)}" fill="none" stroke="{col}" stroke-width="2" stroke-linejoin="round"/>')
    parts.append(f'<line x1="{mid}" y1="{y0 - 14}" x2="{mid}" y2="{y1}" stroke="{g}" stroke-opacity="0.4" stroke-dasharray="4 4"/>')
    parts.append(f'<text x="{mid}" y="{y0 - 20}" text-anchor="middle" font-family="Arial" font-size="11" fill="{p["label"]}" fill-opacity="0.7">Giá giữa</text>')
    parts.append(f'<circle cx="{x_lo + 4}" cy="22" r="4" fill="{up}"/>'
                 f'<text x="{x_lo + 14}" y="26" font-family="Arial" font-size="12" fill="{p["text"]}">Bên mua (Bid)</text>')
    parts.append(f'<circle cx="{x_hi - 4}" cy="22" r="4" fill="{dn}"/>'
                 f'<text x="{x_hi - 14}" y="26" text-anchor="end" font-family="Arial" font-size="12" fill="{p["text"]}">Bên bán (Ask)</text>')
    for k in (1, 3, 5, 7, 9):
        pb, pa = 60.0 - 0.1 * (k - 1), 60.1 + 0.1 * (k - 1)
        parts.append(f'<text x="{mid - (k - 0.5) * dx:.1f}" y="{y1 + 16}" text-anchor="middle" font-family="Arial" font-size="10" fill="{p["muted"]}">{pb:.1f}</text>')
        parts.append(f'<text x="{mid + (k - 0.5) * dx:.1f}" y="{y1 + 16}" text-anchor="middle" font-family="Arial" font-size="10" fill="{p["muted"]}">{pa:.1f}</text>')
    parts.append(f'<text x="{x_hi}" y="{h - 8}" text-anchor="end" font-family="Arial" font-size="11" fill="{p["label"]}" fill-opacity="0.45">Minh hoạ</text></svg>')
    return "".join(parts)


def _candles_svg(w: int = 560, h: int = 320, n: int = 26, seed: int = 11, theme=None) -> str:
    """Biểu đồ nến minh hoạ (dữ liệu giả lập), màu theo theme."""
    p = PALETTES[theme or get_theme()]["chart"]["svg"]
    up, dn, g = p["up"], p["down"], p["grid"]
    rnd = random.Random(seed)
    price, data = 100.0, []
    for _ in range(n):
        o = price
        c = o + rnd.gauss(0.7, 3.2)
        hi = max(o, c) + abs(rnd.gauss(0, 1.6))
        lo = min(o, c) - abs(rnd.gauss(0, 1.6))
        data.append((o, hi, lo, c))
        price = c
    vmin, vmax = min(d[2] for d in data), max(d[1] for d in data)
    x0, x1, y0, y1 = 28, w - 28, 30, h - 34
    step = (x1 - x0) / n
    bw = step * 0.56

    def Y(v):
        return y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)

    def X(i):
        return x0 + step * (i + 0.5)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">',
             '<defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{up}" stop-opacity="0.25"/><stop offset="1" stop-color="{up}" stop-opacity="0"/></linearGradient></defs>']
    for k in range(5):
        y = y0 + (y1 - y0) * k / 4
        parts.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="{g}" stroke-opacity="0.10"/>')
    area = " ".join(f"{X(i):.1f},{Y(d[3]):.1f}" for i, d in enumerate(data))
    parts.append(f'<polygon points="{X(0):.1f},{y1} {area} {X(n - 1):.1f},{y1}" fill="url(#a)"/>')
    for i, (o, hi, lo, c) in enumerate(data):
        col = up if c >= o else dn
        parts.append(f'<line x1="{X(i):.1f}" y1="{Y(hi):.1f}" x2="{X(i):.1f}" y2="{Y(lo):.1f}" stroke="{col}" stroke-width="1.6"/>')
        top, bot = Y(max(o, c)), Y(min(o, c))
        parts.append(f'<rect x="{X(i) - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{max(bot - top, 1.5):.1f}" rx="1.5" fill="{col}"/>')
    closes = [d[3] for d in data]
    ma = [sum(closes[max(0, i - 4):i + 1]) / len(closes[max(0, i - 4):i + 1]) for i in range(n)]
    line = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ma))
    parts.append(f'<polyline points="{line}" fill="none" stroke="{p["ma"]}" stroke-opacity="0.85" stroke-width="2"/>')
    parts.append(f'<text x="{x1}" y="{h - 10}" text-anchor="end" font-family="Arial" font-size="11" fill="{p["label"]}" fill-opacity="0.45">Minh hoạ</text></svg>')
    return "".join(parts)


# ----------------------------------------------------------------------------
# THÀNH PHẦN GIAO DIỆN
# ----------------------------------------------------------------------------
def inject_css(theme=None) -> None:
    """Chèn CSS theo theme. theme=None -> lấy từ st.session_state (get_theme())."""
    theme = theme if theme in PALETTES else get_theme()
    pio.templates.default = f"vr_{theme}"  # để px.* tạo figure đã đúng màu ngay từ đầu
    st.markdown(build_css(theme), unsafe_allow_html=True)


def hero(title: str, subtitle: str = "", eyebrow: str = "", tags=None, stats=None, image_url: str = "") -> None:
    eb = f'<span class="vr-eyebrow">{html.escape(eyebrow)}</span>' if eyebrow else ""
    lead = f'<div class="vr-hero__lead">{html.escape(subtitle)}</div>' if subtitle else ""
    chips = ""
    if tags:
        chips = '<div class="vr-chips">' + "".join(f'<span class="vr-chip">{html.escape(t)}</span>' for t in tags) + "</div>"
    stat_html = ""
    if stats:
        stat_html = '<div class="vr-hero__stats">' + "".join(
            f'<div><div class="vr-hero__stat-v">{html.escape(str(v))}</div>'
            f'<div class="vr-hero__stat-k">{html.escape(str(k))}</div></div>' for v, k in stats) + "</div>"
    style = ""
    art = f'<div class="vr-hero__art"><img alt="Biểu đồ nến minh hoạ" src="{_data_uri(_candles_svg())}"></div>'
    if image_url:
        safe = html.escape(image_url, quote=True)
        ov = ("rgba(10,11,16,.94),rgba(10,11,16,.78)" if get_theme() == "dark" else "rgba(244,247,251,.94),rgba(244,247,251,.78)")
        style = f' style="background-image:linear-gradient(120deg,{ov}),url(\'{safe}\')"'
        art = "<div></div>"
    st.markdown(
        f'<section class="vr-hero"{style}><div>{eb}'
        f'<div class="vr-hero__title" role="heading" aria-level="1">{html.escape(title)}</div>'
        f'{lead}{chips}{stat_html}</div>{art}</section>', unsafe_allow_html=True)


def banner(title: str, subtitle: str = "", eyebrow: str = "") -> None:
    eb = f'<div class="vr-eyebrow">{html.escape(eyebrow)}</div>' if eyebrow else ""
    sub = f'<div class="vr-banner__sub">{html.escape(subtitle).replace(chr(10), "<br>")}</div>' if subtitle else ""
    st.markdown(
        f'<section class="vr-banner">{eb}<div class="vr-banner__title" role="heading" aria-level="1">'
        f'{html.escape(title)}</div>{sub}</section>', unsafe_allow_html=True)


def section_title(title: str, subtitle: str = "") -> None:
    sub = f'<div class="vr-section__sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="vr-section"><div class="vr-section__title">{html.escape(title)}</div>{sub}</div>',
                unsafe_allow_html=True)


def feature_cards(items) -> None:
    cards = "".join(
        f'<div class="vr-feature"><div class="vr-icon">{_icon_img(icon)}</div>'
        f'<div class="vr-feature__title">{html.escape(title)}</div>'
        f'<div class="vr-feature__desc">{html.escape(desc)}</div></div>' for icon, title, desc in items)
    st.markdown(f'<div class="vr-features">{cards}</div>', unsafe_allow_html=True)


def _normalize_feature(item):
    if isinstance(item, dict):
        title = item.get("title", "")
        return (item.get("icon", ""), title, item.get("desc", item.get("description", "")),
                item.get("key", item.get("id", title)), item.get("spark"))
    it = tuple(item)
    if len(it) < 4:
        raise ValueError("Mỗi thẻ cần ít nhất 4 phần tử: (icon, title, desc, key)")
    spark = it[4] if len(it) > 4 else None
    if str(it[1]) in _ICON_PATHS:
        key, icon, title, desc = it[:4]
    else:
        icon, title, desc, key = it[:4]
    return icon, title, desc, key, spark


def _fmt_spark_value(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}"
    if a >= 10:
        return f"{v:,.1f}"
    return f"{v:,.2f}"


def _spark_html(spark) -> str:
    if not spark:
        return ""
    if not isinstance(spark, dict):
        spark = {"values": list(spark)}
    vals = []
    for v in spark.get("values") or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f:
            vals.append(f)
    if len(vals) < 2:
        return ""
    svg = _sparkline_svg(vals, spark.get("color") or NEON)
    demo = bool(spark.get("demo"))
    label = str(spark.get("label") or "")
    if demo:
        label = f"{label} · minh hoạ" if label else "Minh hoạ xu hướng"
    value = "" if demo else _fmt_spark_value(vals[-1])
    return (f'<div class="vr-spark"><img alt="" src="{_data_uri(svg)}">'
            f'<div class="vr-spark__cap"><span>{html.escape(label)}</span>'
            f'<span class="vr-spark__val">{html.escape(value)}</span></div></div>')


def feature_cards_clickable(items, on_click=None, per_row: int = 4):
    cards = [_normalize_feature(i) for i in items]
    if not cards:
        return None
    per_row = max(1, min(per_row, len(cards)))
    clicked = None
    for start in range(0, len(cards), per_row):
        cols = st.columns(per_row)
        for col, (icon, title, desc, key, spark) in zip(cols, cards[start:start + per_row]):
            slug = _slug(str(key))
            with col:
                try:
                    box = st.container(key=f"fcard-{slug}")
                except TypeError:
                    box = st.container(border=True)
                with box:
                    st.markdown(
                        f'<div class="vr-fc">{_icon_html(icon)}'
                        f'<div class="vr-feature__title">{html.escape(str(title))}</div>'
                        f'<div class="vr-feature__desc">{html.escape(str(desc))}</div>'
                        f'{_spark_html(spark)}</div>', unsafe_allow_html=True)
                    if st.button("Xem chi tiết", key=f"fbtn-{slug}"):
                        clicked = key
    if clicked is not None and on_click is not None:
        on_click(clicked)
    return clicked


def card_head(icon: str, title: str, desc: str = "") -> None:
    d = f'<div class="vr-cardhead__desc">{html.escape(desc)}</div>' if desc else ""
    st.markdown(
        f'<div class="vr-cardhead"><span class="vr-icon">{_icon_img(icon)}</span><div>'
        f'<div class="vr-cardhead__title">{html.escape(title)}</div>{d}</div></div>', unsafe_allow_html=True)


def info_cards(items, columns: int = 2) -> None:
    cards = []
    for it in items:
        icon, title, text = it[0], it[1], it[2]
        pts = it[3] if len(it) > 3 and it[3] else []
        chips = ""
        if pts:
            chips = '<div class="vr-chips">' + "".join(f'<span class="vr-chip">{html.escape(str(p))}</span>' for p in pts) + "</div>"
        cards.append(
            f'<div class="vr-info-card">{_icon_html(icon)}<div>'
            f'<div class="vr-info-card__title">{html.escape(str(title))}</div>'
            f'<div class="vr-info-card__text">{html.escape(str(text))}</div>{chips}</div></div>')
    st.markdown(f'<div class="vr-info" style="--cols:{max(1, int(columns))}">{"".join(cards)}</div>', unsafe_allow_html=True)


def _show_image(src: str) -> None:
    try:
        st.image(src, width="stretch")
    except Exception:
        st.image(src, use_container_width=True)


def illustration(src: str = "", caption: str = "") -> None:
    try:
        box = st.container(key="illus-frame")
    except TypeError:
        box = st.container(border=True)
    with box:
        shown = False
        if src:
            try:
                _show_image(str(src))
                shown = True
            except Exception:
                shown = False
        if not shown:
            st.markdown(f'<div class="vr-illus"><img alt="Minh hoạ độ sâu sổ lệnh" src="{_data_uri(_orderbook_svg())}"></div>',
                        unsafe_allow_html=True)
        if caption:
            st.markdown(f'<div class="vr-illus__cap">{html.escape(caption)}</div>', unsafe_allow_html=True)


_TONES = ("ok", "warn", "danger")


def metric_row(items) -> None:
    """items: (nhãn, giá trị[, delta[, tone[, gợi ý]]]); tone ∈ ok | warn | danger.
    Tone được gắn lên chính ô (vr-metric--<tone>) nên đổi cả nền, viền và chữ ở cả 2 theme."""
    cells = []
    for it in items:
        label, value = it[0], it[1]
        delta = it[2] if len(it) > 2 else None
        tone = it[3] if len(it) > 3 else None
        tip = it[4] if len(it) > 4 else None
        title = f' title="{html.escape(str(tip), quote=True)}"' if tip else ""
        tone_cls = f" vr-metric--{tone}" if tone in _TONES else ""
        d_html = ""
        if delta not in (None, ""):
            s = str(delta).strip()
            cls, arrow = "", ""
            if s.startswith("+"):
                cls, arrow = " vr-delta-up", "▲ "
            elif s.startswith("-") or s.startswith("−"):
                cls, arrow = " vr-delta-down", "▼ "
            d_html = f'<div class="vr-metric__delta{cls}">{arrow}{html.escape(s)}</div>'
        cells.append(
            f'<div class="vr-metric{tone_cls}"{title}><div class="vr-metric__label">{html.escape(str(label))}</div>'
            f'<div class="vr-metric__value">{html.escape(str(value))}</div>{d_html}</div>')
    st.markdown(f'<div class="vr-metrics">{"".join(cells)}</div>', unsafe_allow_html=True)


def _slug(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()[:40] or "x"


@contextmanager
def panel(title: str = "", subtitle: str = "", key: str = ""):
    k = "panel-" + _slug(key or title)
    try:
        box = st.container(key=k)
    except TypeError:
        box = st.container(border=True)
    with box:
        if title:
            sub = f'<div class="vr-panel__sub">{html.escape(subtitle)}</div>' if subtitle else ""
            st.markdown(f'<div><div class="vr-panel__title">{html.escape(title)}</div>{sub}</div>', unsafe_allow_html=True)
        yield


def definition_list(items) -> None:
    rows = "".join(
        f'<div class="vr-def__row"><span class="vr-def__k">{html.escape(str(k))}</span>'
        f'<span class="vr-def__v">{html.escape(str(v))}</span></div>' for k, v in items)
    st.markdown(f'<div class="vr-def">{rows}</div>', unsafe_allow_html=True)


def status_list(items, kind: str = "alert") -> None:
    rows = "".join(f'<div class="vr-status__row">{html.escape(str(t))}</div>' for t in items)
    st.markdown(f'<div class="vr-status vr-status--{kind}">{rows}</div>', unsafe_allow_html=True)


def alert_box(text: str) -> None:
    status_list([text], "alert")


def ok_box(text: str) -> None:
    status_list([text], "ok")


_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def narrative(text, label: str = "Diễn giải tự động") -> None:
    paras = [text] if isinstance(text, str) else list(text)
    body = ""
    for p in paras:
        safe = _BOLD_RE.sub(r"<b>\1</b>", html.escape(str(p)))
        body += f'<div class="vr-narrative__text">{safe}</div>'
    st.markdown(f'<div class="vr-narrative"><div class="vr-narrative__label">{html.escape(label)}</div>{body}</div>',
                unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# FOOTER (sửa 3 hằng số dưới đây bằng thông tin của bạn)
# ----------------------------------------------------------------------------
FOOTER_COURSE = "Đồ án môn học: Gói phần mềm ứng dụng cho tài chính 1"
FOOTER_NAME = "Nguyễn Thị Hải Yến"
FOOTER_STUDENT_ID = "K244141707"
FOOTER_CLASS = "K24414H"
FOOTER_DISCLAIMER = ("Công cụ này chỉ phục vụ mục đích học thuật và nghiên cứu. Không phải là khuyến nghị đầu tư. "
                     "Không khuyến khích giao dịch thật dựa trên kết quả của mô hình.")


def footer(spacer: bool = True) -> None:
    """Footer cuối trang: tên đồ án, thông tin sinh viên, disclaimer. Gọi ở dòng cuối của mỗi trang."""
    sp = '<div class="vr-footer-spacer"></div>' if spacer else ""
    st.markdown(
        f'{sp}<footer class="vr-footer">'
        f'<div class="vr-footer__title">{html.escape(FOOTER_COURSE)}</div>'
        f'<div class="vr-footer__info"><b>Họ tên:</b> {html.escape(FOOTER_NAME)} - '
        f'<b>MSSV:</b> {html.escape(FOOTER_STUDENT_ID)} - <b>Lớp:</b> {html.escape(FOOTER_CLASS)}</div>'
        f'<div class="vr-footer__note">{html.escape(FOOTER_DISCLAIMER)}</div></footer>',
        unsafe_allow_html=True)


def html_table(df, max_rows: int = 500, decimals: int = 2, signed: bool = True) -> None:
    import numbers

    d = df.head(max_rows)
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in d.columns)
    columns = [d.iloc[:, i].tolist() for i in range(d.shape[1])]
    rows = []
    for vals in zip(*columns):
        tds = []
        for v in vals:
            if v is None:
                tds.append('<td class="num">-</td>')
                continue
            if isinstance(v, numbers.Number) and not isinstance(v, bool):
                if v != v:
                    tds.append('<td class="num">-</td>')
                    continue
                txt = f"{v:,.{decimals}f}" if isinstance(v, float) else f"{v:,}"
                cls = ""
                if signed:
                    cls = " pos" if v > 0 else (" neg" if v < 0 else "")
                tds.append(f'<td class="num{cls}">{html.escape(txt)}</td>')
            else:
                tds.append(f"<td>{html.escape(str(v))}</td>")
        rows.append("<tr>" + "".join(tds) + "</tr>")
    st.markdown(
        f'<div class="vr-table-wrap"><table class="vr-table"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>', unsafe_allow_html=True)

# ============================================================================
# KHỐI "BẢN TIN" (v2) - dùng cho pages/3_📰_Bản_tin.py
# Dùng lại: html, st, get_theme đã có sẵn ở đầu ui.py.
# Hàm: inject_news_css, news_header, news_section, news_highlights, news_commentary,
#      news_metric, news_list.  Mọi màu lấy từ biến CSS nên chạy cả 2 theme Sáng/Tối.
# ============================================================================

NEWS_CSS = """
<style>
/* ---------- Tông màu dùng chung: --nc = màu chủ đạo của thẻ ---------- */
.news-card--good, .nt-good { --nc:var(--up);    --nc-rgb:var(--up-rgb); }
.news-card--bad,  .nt-bad  { --nc:var(--red);   --nc-rgb:var(--red-rgb); }
.news-card--warn, .nt-warn { --nc:var(--amber); --nc-rgb:var(--amber-rgb); }

/* ---------- Header bản tin ---------- */
.news-header { display:flex; align-items:center; justify-content:space-between; gap:var(--s-4); flex-wrap:wrap;
    padding:26px 34px; margin:0 0 var(--s-5); border-radius:var(--radius-lg); color:#FFFFFF;
    border:1px solid rgba(255,255,255,0.14); box-shadow:var(--shadow-banner); position:relative; overflow:hidden; }
.news-header::after { content:""; position:absolute; right:-60px; top:-80px; width:260px; height:260px; border-radius:50%;
    background:radial-gradient(circle, rgba(255,255,255,0.14), transparent 70%); pointer-events:none; }
.news-header__left { display:flex; align-items:center; gap:var(--s-4); position:relative; z-index:1; }
.news-header__logo { display:inline-flex; align-items:center; justify-content:center; width:58px; height:58px; font-size:1.9rem;
    border-radius:14px; background:rgba(255,255,255,0.14); border:1px solid rgba(255,255,255,0.28); }
.news-header__title { font-size:clamp(1.35rem,2.6vw,2rem); font-weight:800; letter-spacing:0.03em; line-height:1.15; color:#FFFFFF; text-transform:uppercase; }
.news-header__sub { margin-top:4px; font-size:0.88rem; color:rgba(255,255,255,0.78); }
.news-header__right { position:relative; z-index:1; text-align:right; }
.news-header__date { display:inline-block; padding:7px 16px; border-radius:999px; font-size:0.95rem; font-weight:700; color:#FFFFFF;
    background:rgba(255,255,255,0.14); border:1px solid rgba(255,255,255,0.3); }
.news-header__src { margin-top:6px; font-size:0.78rem; color:rgba(255,255,255,0.7); }
@media (max-width:640px) { .news-header { padding:20px; } .news-header__right { text-align:left; } }

/* ---------- Tiêu đề khu vực ---------- */
.news-section { display:flex; align-items:center; gap:var(--s-2); margin:var(--s-5) 0 var(--s-3); font-size:1.2rem; font-weight:800; color:var(--text); }
.news-section::after { content:""; flex:1; height:1px; background:var(--line); margin-left:var(--s-3); }

/* ---------- Thẻ điểm nhấn (có lý giải) ---------- */
.news-cards { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:var(--s-4); margin:0 0 var(--s-4); }
.news-cards--stack { grid-template-columns:1fr; }
.news-card { position:relative; overflow:hidden; padding:var(--s-5); border-radius:var(--radius-lg); border:1px solid var(--line);
    background-image:linear-gradient(180deg, rgba(var(--nc-rgb),0.10), transparent 60%), var(--card-grad);
    box-shadow:var(--shadow-sm), var(--shadow-card); transition:transform .18s ease, box-shadow .18s ease; }
.news-card::before { content:""; position:absolute; left:0; right:0; top:0; height:4px; background:var(--nc); }
.news-card:hover { transform:translateY(-3px); box-shadow:0 0 0 1px var(--nc), var(--shadow-card); }
.news-card__top { display:flex; align-items:center; gap:var(--s-3); }
.news-card__rank { display:inline-flex; align-items:center; justify-content:center; flex:none; width:36px; height:36px; border-radius:50%;
    font-weight:800; font-size:1rem; color:#FFFFFF; background:var(--nc); box-shadow:0 0 0 4px rgba(var(--nc-rgb),0.2); }
.news-card__label { font-size:0.82rem; font-weight:700; letter-spacing:0.05em; text-transform:uppercase; color:var(--nc); }
.news-card__main { display:flex; align-items:center; gap:var(--s-4); flex-wrap:wrap; margin-top:var(--s-3); }
.news-card__symbol { font-size:2.1rem; font-weight:800; line-height:1.1; letter-spacing:-0.02em; color:var(--strong); }
.news-card__detail { margin-top:var(--s-2); font-size:0.95rem; color:var(--text-2); }
.news-card__detail b { color:var(--strong); font-weight:800; }
.news-card__explain { margin-top:var(--s-3); font-size:0.95rem; line-height:1.75; color:var(--text-2); }
.news-card__explain b { color:var(--strong); font-weight:700; }
.news-card__icon { position:absolute; right:var(--s-4); top:var(--s-3); font-size:2.4rem; opacity:0.14; pointer-events:none; }
@media (max-width:900px) { .news-cards { grid-template-columns:1fr; } }

/* chip chỉ số */
.news-chips { display:flex; flex-wrap:wrap; gap:6px; }
.news-chip { padding:3px 11px; border-radius:999px; font-size:0.78rem; font-weight:700; font-variant-numeric:tabular-nums;
    color:var(--text-2); background:var(--card-2); border:1px solid var(--line); }
.news-chip--good { color:var(--up);  background:rgba(var(--up-rgb),0.10);  border-color:rgba(var(--up-rgb),0.40); }
.news-chip--bad  { color:var(--red); background:rgba(var(--red-rgb),0.10); border-color:rgba(var(--red-rgb),0.40); }

/* khung bối cảnh tin tức */
.news-ctx { margin-top:var(--s-3); padding:var(--s-3) var(--s-4); border-radius:var(--radius-sm);
    border-left:3px solid var(--nc, var(--accent)); background:rgba(var(--accent-rgb),0.06); }
.news-ctx__label { font-size:0.74rem; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); }
.news-ctx__row { margin-top:6px; font-size:0.9rem; line-height:1.5; color:var(--text-2); }
.news-ctx__row a { color:var(--news-link); font-weight:600; text-decoration:none; }
.news-ctx__row a:hover { text-decoration:underline; }
.news-ctx__src { display:block; font-size:0.74rem; color:var(--muted); }
.news-ctx__empty { margin-top:6px; font-size:0.86rem; color:var(--muted); }

/* ---------- Nhận định thị trường ---------- */
.news-comment { position:relative; padding:var(--s-5); border-radius:var(--radius-lg); border:1px solid var(--line);
    border-left:5px solid var(--nc); background:var(--card-grad); box-shadow:var(--shadow-sm), var(--shadow-card);
    transition:transform .18s ease, box-shadow .18s ease; }
.news-comment:hover { transform:translateY(-2px); box-shadow:0 0 0 1px var(--nc), var(--shadow-card); }
.news-comment__head { display:flex; align-items:center; justify-content:space-between; gap:var(--s-3); flex-wrap:wrap; }
.news-comment__title { font-size:1.1rem; font-weight:800; color:var(--text); }
.news-badge { display:inline-block; padding:3px 12px; border-radius:999px; font-size:0.78rem; font-weight:700; color:var(--nc);
    background:rgba(var(--nc-rgb),0.12); border:1px solid rgba(var(--nc-rgb),0.40); }
.news-comment__p { margin-top:var(--s-3); font-size:0.97rem; line-height:1.75; color:var(--text-2); }
.news-comment__p b { color:var(--strong); font-weight:700; }
.news-comment__foot { margin-top:var(--s-3); font-size:0.76rem; line-height:1.5; font-style:italic; color:var(--muted); }

/* ---------- Ô metric tổng quan ---------- */
.news-metric { display:flex; align-items:center; gap:var(--s-4); padding:var(--s-4) var(--s-5); border-radius:var(--radius-md);
    border:1px solid var(--line); background:var(--card); box-shadow:var(--shadow-sm); transition:box-shadow .18s ease, border-color .18s ease; }
.news-metric:hover { box-shadow:var(--glow); border-color:rgba(var(--accent-rgb),0.5); }
.news-metric__icon { display:inline-flex; align-items:center; justify-content:center; flex:none; width:46px; height:46px; font-size:1.4rem;
    border-radius:var(--radius-md); background:rgba(var(--accent-rgb),0.10); border:1px solid rgba(var(--accent-rgb),0.25); }
.news-metric__label { font-size:0.8rem; font-weight:600; color:var(--muted); }
.news-metric__value { font-size:clamp(1.4rem,2vw,1.9rem); font-weight:800; line-height:1.15; letter-spacing:-0.015em; color:var(--strong); font-variant-numeric:tabular-nums; }
.news-metric__hint { font-size:0.76rem; color:var(--muted); }

/* ---------- Tin tức ---------- */
.news-list { padding:var(--s-2) var(--s-5); border-radius:var(--radius-lg); border:1px solid var(--line); background:var(--card); box-shadow:var(--shadow-sm); }
.news-item { padding:var(--s-3) 0; border-bottom:1px solid var(--line); }
.news-item:last-child { border-bottom:none; }
.news-item__title { font-size:0.95rem; line-height:1.45; }
.news-item__title a { color:var(--news-link); font-weight:700; text-decoration:none; }
.news-item__title a:hover { text-decoration:underline; }
.news-item__pin { margin-right:6px; }
.news-item__meta { margin-top:3px; font-size:0.76rem; color:var(--muted); }
.news-item--lead { padding:var(--s-4) 0; }
.news-item--lead .news-item__title { font-size:1.12rem; line-height:1.4; }
.news-item--lead .news-item__title a { font-weight:800; }
.news-empty { padding:var(--s-4) 0; color:var(--muted); font-size:0.9rem; }
</style>
"""


def _nesc(x) -> str:
    """Escape HTML và vô hiệu ký tự $ (tránh Streamlit hiểu nhầm là công thức LaTeX)."""
    return html.escape(str(x)).replace("$", "&#36;")


def _news_link_color() -> str:
    return "#6CB2FF" if get_theme() == "dark" else "#1F5FBF"


def _news_when(ts) -> str:
    try:
        return ts.strftime("%d/%m %H:%M") if ts else ""
    except Exception:
        return ""


def inject_news_css() -> None:
    """Gọi MỘT lần ở đầu trang Bản tin (sau inject_css)."""
    st.markdown(NEWS_CSS, unsafe_allow_html=True)


def news_header(title: str, date_text: str = "", subtitle: str = "", source: str = "", icon: str = "📰") -> None:
    grad = ("linear-gradient(120deg,#0B1220 0%,#172138 55%,#1F2D4D 100%)" if get_theme() == "dark"
            else "linear-gradient(120deg,#0E2F73 0%,#1F5FBF 100%)")
    sub = f'<div class="news-header__sub">{_nesc(subtitle)}</div>' if subtitle else ""
    date = f'<div class="news-header__date">📅 {_nesc(date_text)}</div>' if date_text else ""
    src = f'<div class="news-header__src">{_nesc(source)}</div>' if source else ""
    st.markdown(
        f'<section class="news-header" style="background:{grad}">'
        f'<div class="news-header__left"><span class="news-header__logo">{_nesc(icon)}</span>'
        f'<div><div class="news-header__title" role="heading" aria-level="1">{_nesc(title)}</div>{sub}</div></div>'
        f'<div class="news-header__right">{date}{src}</div></section>', unsafe_allow_html=True)


def news_section(title: str) -> None:
    st.markdown(f'<div class="news-section">{_nesc(title)}</div>', unsafe_allow_html=True)


def _news_ctx_html(ctx) -> str:
    """ctx: dict(label, items=[dict(title, link, src, ts)]). Tiêu đề tin luôn được escape."""
    if not ctx:
        return ""
    rows = []
    for x in ctx.get("items") or []:
        meta = " · ".join(p for p in (x.get("src", ""), _news_when(x.get("ts"))) if p)
        rows.append(f'<div class="news-ctx__row">📌 <a href="{html.escape(x["link"], quote=True)}" target="_blank" '
                    f'rel="noopener noreferrer">{_nesc(x["title"])}</a><span class="news-ctx__src">{_nesc(meta)}</span></div>')
    body = "".join(rows) or '<div class="news-ctx__empty">Chưa có tin phù hợp trong RSS gần đây.</div>'
    return f'<div class="news-ctx"><div class="news-ctx__label">🗞️ {_nesc(ctx.get("label", "Bối cảnh tham khảo"))}</div>{body}</div>'


def news_highlights(cards, stacked: bool = False) -> None:
    """cards: list dict(rank, tone['good'|'bad'|'warn'], label, symbol, icon,
                       detail=html tin cậy (tuỳ chọn), chips=[(text, 'good'|'bad'|'')],
                       explain=html tin cậy do trang tạo (đã escape), context=dict(label, items)).
    stacked=True: xếp dọc (dùng khi đặt trong cột hẹp)."""
    out = []
    for c in cards:
        tone = c.get("tone") if c.get("tone") in ("good", "bad", "warn") else "good"
        chips = "".join(f'<span class="news-chip{" news-chip--" + t if t in ("good", "bad") else ""}">{_nesc(txt)}</span>'
                        for txt, t in (c.get("chips") or []))
        chips = f'<div class="news-chips">{chips}</div>' if chips else ""
        detail = f'<div class="news-card__detail">{c["detail"]}</div>' if c.get("detail") else ""
        explain = f'<div class="news-card__explain">{c["explain"]}</div>' if c.get("explain") else ""
        out.append(
            f'<div class="news-card news-card--{tone}">'
            f'<div class="news-card__top"><span class="news-card__rank">{_nesc(c.get("rank", ""))}</span>'
            f'<span class="news-card__label">{_nesc(c.get("label", ""))}</span></div>'
            f'<div class="news-card__main"><span class="news-card__symbol">{_nesc(c.get("symbol", "—"))}</span>{chips}</div>'
            f'{detail}{explain}{_news_ctx_html(c.get("context"))}'
            f'<span class="news-card__icon">{_nesc(c.get("icon", ""))}</span></div>')
    cls = "news-cards news-cards--stack" if stacked else "news-cards"
    st.markdown(f'<div class="{cls}" style="--news-link:{_news_link_color()}">{"".join(out)}</div>', unsafe_allow_html=True)


def news_commentary(title: str, paragraphs, badge: str = "", tone: str = "warn", context=None,
                    footnote: str = "", icon: str = "💡") -> None:
    """Khung nhận định. paragraphs: list HTML tin cậy (do trang tạo, đã escape)."""
    tone = tone if tone in ("good", "bad", "warn") else "warn"
    b = f'<span class="news-badge">{_nesc(badge)}</span>' if badge else ""
    paras = "".join(f'<div class="news-comment__p">{p}</div>' for p in ([paragraphs] if isinstance(paragraphs, str) else paragraphs))
    foot = f'<div class="news-comment__foot">{_nesc(footnote)}</div>' if footnote else ""
    st.markdown(
        f'<div class="news-comment nt-{tone}" style="--news-link:{_news_link_color()}">'
        f'<div class="news-comment__head"><span class="news-comment__title">{_nesc(icon)} {_nesc(title)}</span>{b}</div>'
        f'{paras}{_news_ctx_html(context)}{foot}</div>', unsafe_allow_html=True)


def news_metric(label: str, value: str, hint: str = "", icon: str = "📊") -> None:
    h = f'<div class="news-metric__hint">{_nesc(hint)}</div>' if hint else ""
    st.markdown(
        f'<div class="news-metric"><span class="news-metric__icon">{_nesc(icon)}</span><div>'
        f'<div class="news-metric__label">{_nesc(label)}</div>'
        f'<div class="news-metric__value">{_nesc(value)}</div>{h}</div></div>', unsafe_allow_html=True)


def news_list(items, empty_text: str = "Không tải được tin tức.") -> None:
    """items: list dict(title, link, src, ts). Tin đầu tiên được làm nổi bật (to hơn)."""
    style = f'style="--news-link:{_news_link_color()}"'
    if not items:
        st.markdown(f'<div class="news-list" {style}><div class="news-empty">{_nesc(empty_text)}</div></div>',
                    unsafe_allow_html=True)
        return
    rows = []
    for i, x in enumerate(items):
        meta = " · ".join(p for p in (x.get("src", ""), _news_when(x.get("ts"))) if p)
        lead = " news-item--lead" if i == 0 else ""
        rows.append(
            f'<div class="news-item{lead}"><div class="news-item__title"><span class="news-item__pin">📌</span>'
            f'<a href="{html.escape(x["link"], quote=True)}" target="_blank" rel="noopener noreferrer">{_nesc(x["title"])}</a></div>'
            f'<div class="news-item__meta">{_nesc(meta)}</div></div>')
    st.markdown(f'<div class="news-list" {style}>{"".join(rows)}</div>', unsafe_allow_html=True)


# ============================================================================
# KHỐI "XUẤT PDF" (v1) - DÁN NGUYÊN KHỐI NÀY VÀO CUỐI ui.py
# Cần:  pip install fpdf2
# Dùng lại từ ui.py: html, re, FOOTER_COURSE, FOOTER_NAME, FOOTER_DISCLAIMER (đã có sẵn).
# Hàm công khai: generate_pdf_brief(df, news, asof_date, cards=None, commentary=None, ...) -> bytes
# fpdf2 chỉ được import BÊN TRONG hàm, nên chưa cài fpdf2 thì ui.py và các trang khác vẫn chạy bình thường.
# ============================================================================
from datetime import datetime as _dt
from pathlib import Path as _Path

PDF_DATA_SOURCE = "SSI FastConnect API"
PDF_NEWS_SOURCES = "RSS CafeF, VnExpress"
PDF_NEWS_MAX = 10                           # số tin tối đa đưa vào PDF
PDF_LOGO_NAMES = ("logo.png", "logo.jpg", "logo.jpeg")   # đặt trong assets/ nếu có (không bắt buộc)
_PDF_WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]
_PDF_C = dict(navy=(14, 47, 115), blue=(31, 95, 191), ink=(15, 30, 58), ink2=(59, 75, 102), muted=(100, 116, 143),
              line=(214, 226, 243), soft=(243, 247, 252), good=(0, 168, 120), bad=(217, 45, 78), warn=(224, 154, 0))
_PDF_TONE = {"good": _PDF_C["good"], "bad": _PDF_C["bad"], "warn": _PDF_C["warn"]}
# emoji / ký hiệu hình ảnh: Roboto không có glyph -> bỏ để PDF không bị ô vuông
_PDF_EMOJI_RE = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE00-\uFE0F\u200d]")


def _pdf_text(s, markdown: bool = False) -> str:
    """HTML tin cậy của trang (<b>…</b>, &#36;) -> văn bản thuần (hoặc **đậm** nếu markdown=True) cho fpdf2."""
    s = str(s or "")
    s = re.sub(r"<\s*/?\s*b\s*>", "**" if markdown else "", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = _PDF_EMOJI_RE.sub("", s)
    if markdown:
        s = s.replace("--", "–").replace("__", "_")   # '--' và '__' là cú pháp gạch chân/nghiêng của markdown fpdf2
    else:
        s = s.replace("**", "")
    return re.sub(r"[ \t]+", " ", s).strip()


def _pdf_font_dirs():
    here = _Path(__file__).resolve().parent
    return [here / "assets" / "fonts", here / "assets", here.parent / "assets", here.parent / "assets" / "fonts",
            _Path.cwd() / "assets", _Path.cwd() / "assets" / "fonts"]


def _find_pdf_fonts():
    """(đường dẫn Regular, đường dẫn Bold). Ưu tiên Roboto trong assets/, rồi font hệ thống có tiếng Việt."""
    for d in _pdf_font_dirs():
        for reg, bold in (("Roboto-Regular.ttf", "Roboto-Bold.ttf"), ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf")):
            if (d / reg).is_file() and (d / bold).is_file():
                return str(d / reg), str(d / bold)
    system = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in system:
        if _Path(reg).is_file() and _Path(bold).is_file():
            return reg, bold
    return None


def _pdf_logo():
    for d in _pdf_font_dirs():
        base = d.parent if d.name == "fonts" else d
        for n in PDF_LOGO_NAMES:
            if (base / n).is_file():
                return str(base / n)
    return None


def _pdf_pick(df, *keys):
    """Cột số khớp từ khoá, tên ngắn nhất thắng (giống _col của trang Bản tin)."""
    import pandas as pd
    cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    for k in keys:
        hits = [c for c in cols if k in str(c).lower()]
        if hits:
            return min(hits, key=lambda c: len(str(c)))
    return None


def _pdf_fmt(col, kind: str, v) -> str:
    try:
        if v is None or v != v:
            return "—"
        c = str(col).lower()
        if kind == "spread":
            return f"{v:,.1f}" + (" bps" if "bps" in c else "")
        if kind == "depth":
            return f"{v:,.1f}" + (" tỷ" if "bn" in c else "")
        return f"{v:,.1f}"
    except Exception:
        return "—"


def generate_pdf_brief(df, news, asof_date=None, cards=None, commentary=None, *, source=None,
                       news_window: str = "", is_sample: bool = False) -> bytes:
    """Tạo PDF bản tin thanh khoản VN30 (A4, 4 phần) và trả về bytes cho st.download_button.

    df          : DataFrame ĐÃ LỌC theo phiên (mỗi mã một dòng) - dùng cho bảng xếp hạng Composite.
    news        : list dict(title, link, src, ts) ĐÃ LỌC theo ngày (rỗng -> ghi "Tin tức không khả dụng cho phiên này").
    asof_date   : ngày phiên (datetime / pandas.Timestamp / None).
    cards       : list thẻ điểm nhấn đúng định dạng news_highlights (rank, tone, label, symbol, chips, explain, context).
                  None -> tự dựng 3 thẻ tối giản từ df (không có phần lý giải).
    commentary  : dict đúng định dạng news_commentary (title, paragraphs, badge, tone, context, footnote) hoặc None.
    Ném ImportError (chưa cài fpdf2) hoặc FileNotFoundError (thiếu font) kèm hướng dẫn; trang gọi nên bắt và báo người dùng.
    """
    try:
        from fpdf import FPDF
        from fpdf.enums import XPos, YPos
    except ImportError as e:
        raise ImportError("Chưa cài thư viện fpdf2. Chạy: pip install fpdf2") from e
    import pandas as pd

    fonts = _find_pdf_fonts()
    if not fonts:
        raise FileNotFoundError(
            "Không tìm thấy font Unicode cho tiếng Việt. Tải Roboto-Regular.ttf và Roboto-Bold.ttf "
            "(Google Fonts -> Roboto -> thư mục static/) rồi đặt vào thư mục assets/ cạnh ui.py.")
    f_reg, f_bold = fonts
    C = _PDF_C

    try:
        asof = pd.Timestamp(asof_date) if asof_date is not None else None
        if asof is not None and pd.isna(asof):
            asof = None
    except Exception:
        asof = None
    session = (f"Phiên {_PDF_WEEKDAYS[asof.weekday()]} · {asof:%d/%m/%Y}" if asof is not None else "Phiên mới nhất")
    data_src = _pdf_text(source) if source else PDF_DATA_SOURCE
    foot_src = f"Nguồn dữ liệu: {PDF_DATA_SOURCE} (số liệu thanh khoản); tin tức: {PDF_NEWS_SOURCES}."

    class BriefPDF(FPDF):
        def header(self):
            if self.page_no() == 1:
                return
            self.set_font("VN", "", 8)
            self.set_text_color(*C["muted"])
            self.set_xy(15, 9)
            self.cell(100, 5, "BẢN TIN THANH KHOẢN VN30", new_x=XPos.RIGHT, new_y=YPos.TOP)
            self.cell(80, 5, session, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.set_draw_color(*C["line"])
            self.line(15, 15, 195, 15)
            self.set_y(21)

        def footer(self):
            if self.page_no() == 1:
                return
            self.set_y(-18)
            self.set_draw_color(*C["line"])
            self.line(15, self.get_y(), 195, self.get_y())
            self.set_font("VN", "", 7)
            self.set_text_color(*C["muted"])
            self.set_xy(15, self.get_y() + 1.5)
            self.multi_cell(160, 3.5, _pdf_text(foot_src + " " + FOOTER_DISCLAIMER),
                            new_x=XPos.LEFT, new_y=YPos.TOP)
            self.set_xy(175, self.h - 16.5)
            self.cell(20, 4, f"Trang {self.page_no()}", align="R")

    pdf = BriefPDF(format="A4", unit="mm")
    pdf.add_font("VN", "", f_reg)
    pdf.add_font("VN", "B", f_bold)
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, margin=22)
    pdf.set_title("Bản tin thanh khoản VN30 - " + session)
    pdf.set_creator("VN30 Liquidity Radar")
    W = 180  # bề rộng vùng nội dung

    def font(style="", size=10, color=None):
        pdf.set_font("VN", style, size)
        pdf.set_text_color(*(color or C["ink"]))

    def mc(w, h, txt, **kw):
        """multi_cell luôn quay về lề trái + xuống dòng (mặc định của fpdf2 mới là dịch sang phải)."""
        pdf.multi_cell(w, h, txt, new_x=XPos.LMARGIN, new_y=YPos.NEXT, **kw)

    def need(h):
        if pdf.get_y() + h > pdf.page_break_trigger:
            pdf.add_page()

    def section(num, title):
        need(30)
        y = pdf.get_y()
        pdf.set_fill_color(*C["navy"])
        pdf.rect(15, y, W, 9, "F")
        pdf.set_fill_color(*C["good"])
        pdf.rect(15, y, 2.5, 9, "F")
        pdf.set_xy(20, y)
        font("B", 11, (255, 255, 255))
        pdf.cell(W - 8, 9, f"{num}. {title}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_y(y + 13)

    def bullets(items, label):
        items = [x for x in (items or []) if x.get("title")]
        if not items:
            return
        font("B", 8, C["muted"])
        pdf.set_x(23)
        mc(W - 16, 4.2, _pdf_text(label).upper())
        font("", 8.5, C["ink2"])
        for x in items[:3]:
            meta = " · ".join(p for p in (x.get("src", ""), _pdf_when(x.get("ts"))) if p)
            pdf.set_x(23)
            mc(W - 16, 4.4, "• " + _pdf_text(x["title"]) + (f"  ({_pdf_text(meta)})" if meta else ""))

    def _pdf_when(ts):
        try:
            return ts.strftime("%d/%m/%Y %H:%M") if ts else ""
        except Exception:
            return ""

    # ------------------------------------------------------------------ TRANG 1: BÌA
    pdf.add_page()
    pdf.set_fill_color(*C["navy"])
    pdf.rect(0, 0, 210, 297, "F")
    pdf.set_fill_color(*C["blue"])
    pdf.rect(0, 0, 210, 12, "F")
    logo = _pdf_logo()
    if logo:
        try:
            pdf.image(logo, x=20, y=28, h=22)
        except Exception:
            pass
    pdf.set_fill_color(*C["good"])
    pdf.rect(20, 98, 32, 2.4, "F")
    pdf.set_xy(20, 106)
    font("B", 38, (255, 255, 255))
    mc(170, 17, "BẢN TIN\nTHANH KHOẢN VN30")
    pdf.set_xy(20, pdf.get_y() + 4)
    font("", 12, (200, 215, 240))
    mc(165, 7, "Lý giải thanh khoản từng mã · Nhận định rổ VN30 · Bối cảnh tin tức")
    y = pdf.get_y() + 12
    pdf.set_fill_color(*C["blue"])
    pdf.rect(20, y, 112, 13, "F")
    pdf.set_xy(20, y)
    font("B", 14, (255, 255, 255))
    pdf.cell(112, 13, session, align="C")
    pdf.set_xy(20, 250)
    font("", 9, (200, 215, 240))
    mc(170, 5, f"Tạo lúc {_dt.now():%d/%m/%Y %H:%M}  ·  Nguồn dữ liệu: {data_src}")
    if is_sample:
        pdf.set_x(20)
        font("B", 9, (255, 210, 120))
        mc(170, 5, "Dữ liệu mẫu minh hoạ - số liệu chỉ để tham khảo giao diện.")
    pdf.set_x(20)
    font("", 9, (200, 215, 240))
    mc(170, 5, f"{_pdf_text(FOOTER_COURSE)}  ·  {_pdf_text(FOOTER_NAME)}")

    # ------------------------------------------------------------------ TRANG 2: ĐIỂM NHẤN + NHẬN ĐỊNH
    pdf.add_page()

    # cards tối giản nếu trang không truyền vào
    if cards is None and df is not None and len(df):
        comp_c, sym_c = _pdf_pick(df, "composite", "score"), next(
            (c for c in df.columns if str(c).lower() in ("symbol", "ticker", "ma", "code")), None)
        spr_c = _pdf_pick(df, "spread")
        if comp_c and sym_c:
            cards = []
            picks = [("good", "Mã dẫn đầu", df[comp_c].idxmax()), ("bad", "Mã rủi ro", df[comp_c].idxmin())]
            if spr_c:
                picks.append(("warn", "Spread cao nhất", df[spr_c].idxmax()))
            for n, (tone, label, i) in enumerate(picks, 1):
                chips = [(f"Composite {_pdf_fmt(comp_c, 'comp', df.at[i, comp_c])}", "")]
                if spr_c:
                    chips.append((f"Spread {_pdf_fmt(spr_c, 'spread', df.at[i, spr_c])}", ""))
                cards.append({"rank": n, "tone": tone, "label": label, "symbol": df.at[i, sym_c],
                              "chips": chips, "explain": "", "context": None})

    section(1, "Điểm nhấn thanh khoản")
    if not cards:
        font("", 10, C["muted"])
        mc(W, 6, "Không đủ dữ liệu để dựng điểm nhấn thanh khoản cho phiên này.")
    for c in cards or []:
        col = _PDF_TONE.get(c.get("tone"), C["blue"])
        need(64)
        x0, y0, page0 = 15, pdf.get_y(), pdf.page_no()
        # hàng tiêu đề thẻ: vòng số hạng + nhãn + mã
        pdf.set_fill_color(*col)
        pdf.ellipse(x0 + 7, y0 + 3.5, 9, 9, style="F")
        pdf.set_xy(x0 + 7, y0 + 3.5)
        font("B", 10, (255, 255, 255))
        pdf.cell(9, 9, _pdf_text(c.get("rank", "")), align="C")
        pdf.set_xy(x0 + 20, y0 + 3.5)
        font("B", 8.5, col)
        pdf.cell(52, 9, _pdf_text(c.get("label", "")).upper())
        font("B", 20, C["ink"])
        pdf.cell(0, 9, _pdf_text(c.get("symbol", "—")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        # chỉ số (Composite / Spread / Độ sâu)
        chips = "   ·   ".join(_pdf_text(t) for t, _ in (c.get("chips") or []))
        pdf.set_xy(x0 + 8, y0 + 14.5)
        if chips:
            font("B", 9, C["ink2"])
            mc(W - 16, 5, chips)
        # đoạn giải thích
        if c.get("explain"):
            pdf.set_x(x0 + 8)
            pdf.set_y(pdf.get_y() + 1)
            pdf.set_x(x0 + 8)
            font("", 9.5, C["ink2"])
            mc(W - 16, 5.2, _pdf_text(c["explain"], markdown=True), markdown=True)
        # bối cảnh tin
        ctxc = c.get("context") or {}
        if ctxc.get("items"):
            pdf.set_y(pdf.get_y() + 1.5)
            bullets(ctxc["items"], ctxc.get("label", "Bối cảnh tin"))
        y1 = pdf.get_y() + 3
        if pdf.page_no() == page0:          # thẻ nằm gọn trong một trang -> vẽ khung + vạch màu
            pdf.set_draw_color(*C["line"])
            pdf.set_line_width(0.3)
            pdf.rect(x0, y0, W, y1 - y0)
            pdf.set_fill_color(*col)
            pdf.rect(x0, y0, 2.4, y1 - y0, "F")
        pdf.set_y(y1 + 5)

    # ---- Nhận định thị trường
    if commentary:
        section(2, _pdf_text(commentary.get("title") or "Nhận định thị trường"))
        tone_col = _PDF_TONE.get(commentary.get("tone"), C["warn"])
        if commentary.get("badge"):
            font("B", 10.5, tone_col)
            pdf.cell(0, 6, "Đánh giá: " + _pdf_text(commentary["badge"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_y(pdf.get_y() + 1)
        paras = commentary.get("paragraphs") or []
        for p in ([paras] if isinstance(paras, str) else paras):
            need(24)
            font("", 10, C["ink2"])
            mc(W, 5.6, _pdf_text(p, markdown=True), markdown=True)
            pdf.set_y(pdf.get_y() + 2)
        if commentary.get("footnote"):
            font("", 8, C["muted"])
            mc(W, 4.2, _pdf_text(commentary["footnote"]))
        pdf.set_y(pdf.get_y() + 4)

    # ---- Bảng xếp hạng Composite (dùng df đã lọc theo phiên)
    try:
        sym_c = next((c for c in df.columns if str(c).lower() in ("symbol", "ticker", "ma", "code")), None)
        comp_c = _pdf_pick(df, "composite", "score")
        if sym_c and comp_c and len(df):
            spr_c, dep_c = _pdf_pick(df, "spread"), _pdf_pick(df, "depth")
            d = df.dropna(subset=[comp_c]).sort_values(comp_c, ascending=False).reset_index(drop=True)
            n = len(d)
            rows = [("Top", i) for i in range(min(5, n))]
            rows += [("Cuối", i) for i in range(max(5, n - 5), n)] if n > 5 else []
            heads = [("Nhóm", 26, "L"), ("Hạng", 20, "C"), ("Mã", 30, "L"), ("Composite", 34, "R")]
            if spr_c:
                heads.append(("Spread", 36, "R"))
            if dep_c:
                heads.append(("Độ sâu 3 mức", 34, "R"))
            scale = W / sum(w for _, w, _ in heads)
            heads = [(h, w * scale, a) for h, w, a in heads]
            section(3, "Bảng xếp hạng Composite (phiên đang chọn)")
            need(10 * 6 + 12)
            pdf.set_fill_color(*C["navy"])
            font("B", 9, (255, 255, 255))
            for h, w, a in heads:
                pdf.cell(w, 7, h, fill=True, align=a, new_x=XPos.RIGHT, new_y=YPos.TOP)
            pdf.ln(7)
            for k, (grp, i) in enumerate(rows):
                r = d.iloc[i]
                pdf.set_fill_color(*(C["soft"] if k % 2 == 0 else (255, 255, 255)))
                tone = C["good"] if grp == "Top" else C["bad"]
                vals = [(grp, tone, "B"), (str(i + 1) + "/" + str(n), C["ink2"], ""), (_pdf_text(r[sym_c]), C["ink"], "B"),
                        (_pdf_fmt(comp_c, "comp", r[comp_c]), C["ink"], "")]
                if spr_c:
                    vals.append((_pdf_fmt(spr_c, "spread", r[spr_c]), C["ink2"], ""))
                if dep_c:
                    vals.append((_pdf_fmt(dep_c, "depth", r[dep_c]), C["ink2"], ""))
                for (txt, colr, st_), (_, w, a) in zip(vals, heads):
                    font(st_, 9, colr)
                    pdf.cell(w, 6.2, txt, fill=True, align=a, new_x=XPos.RIGHT, new_y=YPos.TOP)
                pdf.ln(6.2)
            pdf.set_y(pdf.get_y() + 2)
            font("", 8, C["muted"])
            mc(W, 4, "Hạng 1 = Composite cao nhất trong rổ của phiên. Bảng chỉ liệt kê 5 mã đầu và 5 mã cuối.")
    except Exception:
        pass   # bảng chỉ là phần bổ sung; lỗi cấu trúc cột không được làm hỏng cả PDF

    # ------------------------------------------------------------------ TRANG 3: TIN TỨC
    pdf.add_page()
    section(4, "Tin tức tham khảo")
    if news_window:
        font("", 8.5, C["muted"])
        mc(W, 4.5, _pdf_text(news_window))
        pdf.set_y(pdf.get_y() + 2)
    items = [x for x in (news or []) if x.get("title")][:PDF_NEWS_MAX]
    if not items:
        y = pdf.get_y()
        pdf.set_fill_color(*C["soft"])
        pdf.set_draw_color(*C["line"])
        pdf.rect(15, y, W, 18, "DF")
        pdf.set_xy(15, y)
        font("B", 11, C["muted"])
        pdf.cell(W, 18, "Tin tức không khả dụng cho phiên này.", align="C")
        pdf.set_y(y + 22)
    else:
        for n, x in enumerate(items, 1):
            need(24)
            y = pdf.get_y()
            font("B", 10, C["blue"])
            pdf.set_xy(15, y)
            pdf.cell(8, 5.6, f"{n}.")
            pdf.set_xy(23, y)
            font("B", 10, C["ink"])
            mc(W - 8, 5.6, _pdf_text(x["title"]))
            meta = " · ".join(p for p in (x.get("src", ""), _pdf_when(x.get("ts"))) if p)
            pdf.set_x(23)
            font("", 8.5, C["muted"])
            pdf.cell(pdf.get_string_width(meta) + 4, 4.6, _pdf_text(meta), new_x=XPos.RIGHT, new_y=YPos.TOP)
            if str(x.get("link", "")).startswith("http"):
                font("", 8.5, C["blue"])
                pdf.cell(0, 4.6, "Đọc bài gốc →", link=x["link"], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            else:
                pdf.ln(4.6)
            pdf.set_draw_color(*C["line"])
            pdf.line(23, pdf.get_y() + 2.2, 195, pdf.get_y() + 2.2)
            pdf.set_y(pdf.get_y() + 5)
    pdf.set_y(pdf.get_y() + 4)
    font("", 8.5, C["muted"])
    mc(W, 4.4, "Tin tức chỉ là bối cảnh cùng thời điểm, không chứng minh quan hệ nhân quả với diễn biến thanh khoản. "
               "Chỉ tin đăng từ ngày hôm trước đến hết ngày giao dịch của phiên được đưa vào bản tin.")

    return bytes(pdf.output())
# ============================================================================
# KHỐI "REALTIME + THẺ ĐIỀU HƯỚNG" (v3) - DÁN NGUYÊN KHỐI NÀY VÀO CUỐI ui.py
# Dùng lại từ ui.py: html, st, get_theme, PALETTES, _sparkline_svg, _data_uri, _icon_img, _ICON_PATHS.
# Hàm công khai: inject_extra_css, live_badge, note_box, stock_cards, nav_card
# Mọi màu lấy từ biến CSS / PALETTES nên chạy cả 2 theme Sáng/Tối.
# ============================================================================

# Thêm icon "news" cho thẻ Bản tin (không đụng tới các icon cũ)
_ICON_PATHS["news"] = ('<path d="M5 4h11a2 2 0 0 1 2 2v13H7a2 2 0 0 1-2-2V4z"/>'
                       '<path d="M18 8h2v9a2 2 0 0 1-2 2M8 8h7M8 12h7M8 16h4"/>')

# Màu riêng của từng trang: (màu chính, rgb, màu chữ trên nền màu chính)
_NAV_TONES = {
    "dark": {"radar": ("#00FFB2", "0,255,178", "#04110C"),
             "realtime": ("#FF8A1F", "255,138,31", "#1A0E00"),
             "brief": ("#A78BFA", "167,139,250", "#150B33")},
    "light": {"radar": ("#00A878", "0,168,120", "#FFFFFF"),
              "realtime": ("#E8710A", "232,113,10", "#FFFFFF"),
              "brief": ("#7C5CD6", "124,92,214", "#FFFFFF")},
}

EXTRA_CSS = """
<style>
/* ======================= NÚT ĐIỀU KHIỂN DẠNG PILL (key= btn-run / btn-stop / btn-reset) ======================= */
.stApp div[class*="st-key-btn-"] button {
    min-height: 50px; padding: 10px 22px; border-radius: 999px; border: 1px solid transparent;
    transition: transform .16s ease, box-shadow .16s ease, filter .16s ease, background-color .16s ease;
}
.stApp div[class*="st-key-btn-"] button p { font-size: 0.98rem; font-weight: 700; letter-spacing: 0.01em; }
.stApp div[class*="st-key-btn-"] button:hover:not(:disabled) { transform: translateY(-3px) scale(1.02); }
.stApp div[class*="st-key-btn-"] button:active:not(:disabled) { transform: translateY(0) scale(0.98); }
.stApp div[class*="st-key-btn-"] button:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.stApp div.st-key-btn-run button {
    background: linear-gradient(135deg, var(--accent) 0%, var(--accent-dim) 100%);
    color: var(--on-accent); box-shadow: 0 6px 18px rgba(var(--accent-rgb), 0.35);
}
.stApp div.st-key-btn-run button:hover:not(:disabled) { box-shadow: 0 10px 28px rgba(var(--accent-rgb), 0.55); filter: brightness(1.06); }
.stApp div.st-key-btn-stop button {
    background: linear-gradient(135deg, var(--red) 0%, #B3203B 100%);
    color: #FFFFFF; box-shadow: 0 6px 18px rgba(var(--red-rgb), 0.35);
}
.stApp div.st-key-btn-stop button:hover:not(:disabled) { box-shadow: 0 10px 28px rgba(var(--red-rgb), 0.55); filter: brightness(1.1); }
.stApp div.st-key-btn-reset button { background: var(--card-2); color: var(--text); border: 1.5px solid var(--line-strong); box-shadow: none; }
.stApp div.st-key-btn-reset button:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); box-shadow: 0 0 20px var(--accent-glow); }
.stApp div[class*="st-key-btn-"] button:disabled { opacity: 0.45; filter: grayscale(0.4); }

/* ======================= BADGE TRẠNG THÁI ======================= */
.vr-live { display: inline-flex; align-items: center; gap: 10px; padding: 8px 16px; border-radius: 999px;
    font-size: 0.88rem; font-weight: 700; color: var(--text-2); background: var(--card-2); border: 1px solid var(--line); }
.vr-live__dot { width: 10px; height: 10px; border-radius: 50%; background: var(--muted); }
.vr-live--on { color: var(--up); border-color: rgba(var(--up-rgb), 0.45); background: rgba(var(--up-rgb), 0.10); }
.vr-live--on .vr-live__dot { background: var(--up); animation: vr-pulse 1.4s ease-out infinite; }
.vr-live__meta { font-weight: 500; color: var(--muted); font-variant-numeric: tabular-nums; }
@keyframes vr-pulse { 0% { box-shadow: 0 0 0 0 rgba(var(--up-rgb), 0.55); } 100% { box-shadow: 0 0 0 10px rgba(var(--up-rgb), 0); } }

/* ======================= GHI CHÚ MÔ PHỎNG ======================= */
.vr-simnote { display: flex; gap: var(--s-3); align-items: flex-start; margin: 0 0 var(--s-5); padding: var(--s-4) var(--s-5);
    border-radius: var(--radius-md); border: 1px solid rgba(var(--amber-rgb), 0.45); border-left: 5px solid var(--amber);
    background: rgba(var(--amber-rgb), 0.10); }
.vr-simnote__icon { flex: none; font-size: 1.4rem; line-height: 1.3; }
.vr-simnote__text { font-size: 0.95rem; line-height: 1.65; color: var(--text); }
.vr-simnote__text b { color: var(--strong); }

/* ======================= THẺ CỔ PHIẾU ======================= */
.vr-stocks { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: var(--s-4); margin: 0 0 var(--s-5); }
.vr-stock { position: relative; overflow: hidden; padding: var(--s-5); border-radius: 20px; border: 1px solid var(--line);
    background-image: linear-gradient(180deg, rgba(var(--sc-rgb), 0.10), transparent 55%), var(--card-grad);
    box-shadow: var(--shadow-sm), var(--shadow-card); transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; }
.vr-stock::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 4px; background: var(--sc); }
.vr-stock:hover { transform: translateY(-6px); border-color: var(--sc); box-shadow: 0 16px 36px rgba(var(--sc-rgb), 0.28), var(--shadow-card); }
.vr-stock__top { display: flex; align-items: center; gap: var(--s-3); }
.vr-stock__logo { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 46px; height: 46px; font-size: 1.5rem;
    border-radius: 14px; background: rgba(var(--sc-rgb), 0.14); border: 1px solid rgba(var(--sc-rgb), 0.35); }
.vr-stock__id { min-width: 0; flex: 1; }
.vr-stock__sym { font-size: 1.15rem; font-weight: 800; letter-spacing: -0.01em; color: var(--strong); line-height: 1.15; }
.vr-stock__sector { font-size: 0.78rem; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.vr-stock__badge { flex: none; padding: 3px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; color: var(--sc);
    background: rgba(var(--sc-rgb), 0.14); border: 1px solid rgba(var(--sc-rgb), 0.4); font-variant-numeric: tabular-nums; }
.vr-stock__price { margin-top: var(--s-4); font-size: clamp(1.7rem, 2.2vw, 2.1rem); font-weight: 800; letter-spacing: -0.02em;
    color: var(--strong); font-variant-numeric: tabular-nums; line-height: 1.1; }
.vr-stock__delta { margin-top: 4px; font-size: 0.85rem; font-weight: 700; color: var(--sc); font-variant-numeric: tabular-nums; }
.vr-stock__spark { margin-top: var(--s-3); }
.vr-stock__spark img { display: block; width: 100%; height: auto; }
.vr-stock__foot { display: flex; justify-content: space-between; gap: var(--s-2); margin-top: var(--s-3); padding-top: var(--s-3);
    border-top: 1px solid var(--line); font-size: 0.76rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.vr-stock__foot b { color: var(--text-2); font-weight: 600; }

/* ======================= THẺ ĐIỀU HƯỚNG (trang Tổng quan) ======================= */
.stApp [class*="st-key-navcard-"] {
    position: relative; overflow: hidden; display: flex; flex-direction: column; justify-content: space-between; gap: var(--s-4);
    min-height: 19.5rem; padding: 28px; border-radius: 22px; border: 1px solid var(--line);
    background-image: linear-gradient(180deg, rgba(var(--pc-rgb), 0.12), transparent 52%), var(--card-grad);
    box-shadow: var(--shadow-sm), var(--shadow-card);
    transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
}
.stApp [class*="st-key-navcard-"]::before { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 4px; background: var(--pc); }
.stApp [class*="st-key-navcard-"]::after { content: ""; position: absolute; right: -50px; top: -50px; width: 170px; height: 170px; border-radius: 50%;
    background: radial-gradient(circle, rgba(var(--pc-rgb), 0.22), transparent 70%); pointer-events: none; transition: transform .3s ease; }
.stApp [class*="st-key-navcard-"]:hover { transform: translateY(-8px); border-color: var(--pc);
    box-shadow: 0 20px 44px rgba(var(--pc-rgb), 0.30), var(--shadow-card); }
.stApp [class*="st-key-navcard-"]:hover::after { transform: scale(1.35); }
.vr-nav { position: relative; z-index: 1; }
.vr-nav__head { display: flex; align-items: center; justify-content: space-between; gap: var(--s-3); }
.vr-navicon { display: inline-flex; align-items: center; justify-content: center; width: 68px; height: 68px; border-radius: 20px;
    background: linear-gradient(135deg, rgba(var(--pc-rgb), 0.26), rgba(var(--pc-rgb), 0.08)); border: 1px solid rgba(var(--pc-rgb), 0.5);
    box-shadow: 0 8px 22px rgba(var(--pc-rgb), 0.22); }
.vr-navicon img { width: 34px; height: 34px; display: block; }
.vr-nav__badge { padding: 4px 12px; border-radius: 999px; font-size: 0.76rem; font-weight: 700; color: var(--pc);
    background: rgba(var(--pc-rgb), 0.12); border: 1px solid rgba(var(--pc-rgb), 0.4); }
.vr-nav__title { margin-top: var(--s-4); font-size: 1.3rem; font-weight: 800; letter-spacing: -0.01em; color: var(--strong); }
.vr-nav__tag { margin-top: 4px; font-size: 0.88rem; font-weight: 600; color: var(--pc); }
.vr-nav__desc { margin-top: var(--s-3); font-size: 0.92rem; line-height: 1.6; color: var(--text-2); }

.stApp [class*="st-key-navcard-"] [data-testid="stPageLink"] { margin-top: 0; width: 100%; position: relative; z-index: 1; }
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink"] a,
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"] {
    display: flex; width: 100%; justify-content: center; padding: 11px 20px; border-radius: 999px;
    background: rgba(var(--pc-rgb), 0.12); border: 1.5px solid var(--pc); box-shadow: none;
    transition: background-color .18s ease, box-shadow .18s ease, transform .18s ease;
}
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"] p {
    color: var(--pc) !important; font-size: 0.95rem; font-weight: 700; transition: color .18s ease;
}
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"] p::after {
    content: "\\2192"; display: inline-block; margin-left: 10px; transition: transform .2s ease;
}
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"]:hover {
    background: var(--pc); box-shadow: 0 8px 24px rgba(var(--pc-rgb), 0.45);
}
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"]:hover p { color: var(--pc-on) !important; }
.stApp [class*="st-key-navcard-"] [data-testid="stPageLink-NavLink"]:hover p::after { transform: translateX(6px); }
/*NAV*/

@media (prefers-reduced-motion: reduce) {
    .vr-stock, .stApp [class*="st-key-navcard-"], .stApp div[class*="st-key-btn-"] button { transition: none; }
    .vr-stock:hover, .stApp [class*="st-key-navcard-"]:hover, .stApp div[class*="st-key-btn-"] button:hover:not(:disabled) { transform: none; }
    .vr-live--on .vr-live__dot { animation: none; }
}
</style>
"""


def _extra_css(theme: str) -> str:
    rules = "".join(
        f".stApp .st-key-navcard-{k}{{--pc:{c};--pc-rgb:{rgb};--pc-on:{on};}}"
        for k, (c, rgb, on) in _NAV_TONES[theme].items())
    return EXTRA_CSS.replace("/*NAV*/", rules)


def inject_extra_css() -> None:
    """Gọi MỘT lần ở đầu mỗi trang dùng các thành phần v3 (sau setup_theme/inject_css của app.py)."""
    theme = get_theme()
    st.markdown(_extra_css(theme), unsafe_allow_html=True)


def live_badge(running: bool, meta: str = "") -> None:
    """Badge 'Đang chạy' (chấm xanh nhấp nháy) / 'Đã dừng'."""
    cls = " vr-live--on" if running else ""
    txt = "Đang chạy trực tiếp" if running else "Đã dừng"
    m = f'<span class="vr-live__meta">{html.escape(meta)}</span>' if meta else ""
    st.markdown(f'<span class="vr-live{cls}"><span class="vr-live__dot"></span>{txt}{m}</span>',
                unsafe_allow_html=True)


def note_box(text: str, icon: str = "ℹ️") -> None:
    """Hộp ghi chú nổi bật (viền cam). Hỗ trợ **đậm**."""
    safe = _BOLD_RE.sub(r"<b>\1</b>", html.escape(str(text)))
    st.markdown(f'<div class="vr-simnote"><span class="vr-simnote__icon">{html.escape(icon)}</span>'
                f'<div class="vr-simnote__text">{safe}</div></div>', unsafe_allow_html=True)


def stock_cards(items) -> None:
    """items: list dict(symbol, name, sector, emoji, price (str), delta, pct, since, values, hi, lo).
    Xanh/đỏ/xám theo delta; sparkline vẽ từ values."""
    theme = get_theme()
    css, ch = PALETTES[theme]["css"], PALETTES[theme]["chart"]
    tones = {"up": (ch["up"], css["up-rgb"], "▲"),
             "down": (ch["down"], css["red-rgb"], "▼"),
             "flat": (ch["muted"], "138,147,163", "■")}
    out = []
    for it in items:
        d = float(it.get("delta", 0) or 0)
        kind = "up" if d > 1e-9 else ("down" if d < -1e-9 else "flat")
        color, rgb, arrow = tones[kind]
        vals = [float(v) for v in (it.get("values") or [])]
        spark = ""
        if len(vals) >= 2:
            spark = (f'<div class="vr-stock__spark"><img alt="" '
                     f'src="{_data_uri(_sparkline_svg(vals, color, w=240, h=56))}"></div>')
        since = float(it.get("since", 0) or 0)
        out.append(
            f'<div class="vr-stock vr-stock--{kind}" style="--sc:{color};--sc-rgb:{rgb}">'
            f'<div class="vr-stock__top"><span class="vr-stock__logo">{html.escape(str(it.get("emoji", "📈")))}</span>'
            f'<div class="vr-stock__id"><div class="vr-stock__sym">{html.escape(str(it["symbol"]))}</div>'
            f'<div class="vr-stock__sector">{html.escape(str(it.get("sector", "")))}</div></div>'
            f'<span class="vr-stock__badge">{arrow} {it.get("pct", 0):+.2f}%</span></div>'
            f'<div class="vr-stock__price">{html.escape(str(it["price"]))}</div>'
            f'<div class="vr-stock__delta">{d:+.2f} so với lần cập nhật trước</div>'
            f'{spark}'
            f'<div class="vr-stock__foot"><span>Cao <b>{it.get("hi", 0):.2f}</b></span>'
            f'<span>Thấp <b>{it.get("lo", 0):.2f}</b></span><span>Gốc <b>{since:+.2f}%</b></span></div></div>')
    st.markdown(f'<div class="vr-stocks">{"".join(out)}</div>', unsafe_allow_html=True)


def nav_card(tone: str, icon: str, title: str, tagline: str, desc: str, page, label: str, badge: str = "") -> None:
    """Thẻ điều hướng lớn. tone ∈ radar | realtime | brief (quyết định màu riêng của thẻ).
    page: đối tượng st.Page (hoặc đường dẫn) truyền cho st.page_link; label: chữ trên nút (mũi tên → thêm bằng CSS)."""
    tone = tone if tone in _NAV_TONES["light"] else "radar"
    color = _NAV_TONES[get_theme()][tone][0]
    b = f'<span class="vr-nav__badge">{html.escape(badge)}</span>' if badge else ""
    try:
        box = st.container(key=f"navcard-{tone}")
    except TypeError:
        box = st.container(border=True)
    with box:
        st.markdown(
            f'<div class="vr-nav"><div class="vr-nav__head"><span class="vr-navicon">{_icon_img(icon, color)}</span>{b}</div>'
            f'<div class="vr-nav__title">{html.escape(title)}</div>'
            f'<div class="vr-nav__tag">{html.escape(tagline)}</div>'
            f'<div class="vr-nav__desc">{html.escape(desc)}</div></div>', unsafe_allow_html=True)
        st.page_link(page, label=label)