"""
Trang Demo Realtime - Mô phỏng giá cập nhật mỗi giây (giao diện thẻ cổ phiếu + sparkline).
Lưu ý: Không gọi st.set_page_config hay setup_theme() ở đây (app.py đã gọi).
Yêu cầu: ui.py đã dán khối ui_block_v3.py (inject_extra_css, live_badge, note_box, stock_cards).
"""
import random
import time
from datetime import datetime

import plotly.graph_objects as go
import streamlit as st

from ui import (apply_theme_to_fig, banner, footer, get_theme, inject_extra_css, live_badge,
                metric_row, note_box, panel, section_title, stock_cards)

theme = get_theme()
inject_extra_css()   # CSS cho nút pill, thẻ cổ phiếu, badge (app.py đã chèn CSS nền)

# --- CẤU HÌNH ---
USE_SSI = False  # Đổi thành True nếu có kết nối NEO API thật
SYMBOLS = ["FPT", "VCB", "HPG", "VIC", "MWG"]
BASE = {"FPT": 120.0, "VCB": 95.0, "HPG": 27.0, "VIC": 45.0, "MWG": 60.0}  # Giá giả định
# Icon đại diện theo ngành (không cần file logo)
INFO = {
    "FPT": ("💻", "Công nghệ"),
    "VCB": ("🏦", "Ngân hàng"),
    "HPG": ("🏭", "Thép - Vật liệu"),
    "VIC": ("🏙️", "Bất động sản"),
    "MWG": ("🛒", "Bán lẻ"),
}

# Khởi tạo session_state
if "hist" not in st.session_state:
    st.session_state.hist = {s: [BASE[s]] for s in SYMBOLS}
if "running" not in st.session_state:
    st.session_state.running = False
if "update_count" not in st.session_state:
    st.session_state.update_count = 0
if "start_time" not in st.session_state:
    st.session_state.start_time = datetime.now()


def get_price_ssi(symbol: str) -> float:
    raise NotImplementedError("Chưa kết nối SSI FastConnect API. Vui lòng dùng chế độ mô phỏng.")


def next_price(symbol: str) -> float:
    """Tạo giá mới (random walk nếu không dùng SSI)."""
    if USE_SSI:
        return get_price_ssi(symbol)
    last = st.session_state.hist[symbol][-1]
    return round(max(0.1, last * (1 + random.gauss(0, 0.001))), 2)


# --- HEADER ---
banner("Demo giá cập nhật mỗi giây",
       "Nguồn mô phỏng - minh hoạ cơ chế realtime, không phải giá thị trường thật",
       eyebrow="Hệ sinh thái dữ liệu tài chính")

note_box("**Đây là dữ liệu mô phỏng (random walk)** để minh hoạ cơ chế cập nhật realtime. "
         "Trong phiên bản chính thức, dữ liệu sẽ được lấy từ SSI FastConnect API.", icon="🧪")

# --- BẢNG ĐIỀU KHIỂN ---
with panel(key="controls"):
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        if st.button("▶️ Chạy", key="btn-run", use_container_width=True,
                     disabled=st.session_state.running):
            st.session_state.running = True
    with c2:
        if st.button("⏸️ Dừng", key="btn-stop", use_container_width=True,
                     disabled=not st.session_state.running):
            st.session_state.running = False
    with c3:
        if st.button("🔄 Đặt lại", key="btn-reset", use_container_width=True):
            st.session_state.hist = {s: [BASE[s]] for s in SYMBOLS}
            st.session_state.update_count = 0
            st.session_state.start_time = datetime.now()
            st.session_state.running = False
            st.rerun()

# --- CẬP NHẬT GIÁ ---
if st.session_state.running:
    for s in SYMBOLS:
        st.session_state.hist[s].append(next_price(s))
        st.session_state.hist[s] = st.session_state.hist[s][-120:]  # Giữ 120 điểm
    st.session_state.update_count += 1

# --- TRẠNG THÁI ---
section_title("Trạng thái")
elapsed = (datetime.now() - st.session_state.start_time).total_seconds()
live_badge(st.session_state.running, f"Cập nhật lúc {datetime.now():%H:%M:%S}")
metric_row([
    ("Trạng thái", "Đang chạy" if st.session_state.running else "Đã dừng", None,
     "ok" if st.session_state.running else "warn"),
    ("Số lần cập nhật", f"{st.session_state.update_count:,}"),
    ("Thời gian chạy", f"{int(elapsed // 60):02d}:{int(elapsed % 60):02d}"),
    ("Cập nhật lúc", datetime.now().strftime("%H:%M:%S")),
])

# --- THẺ GIÁ TỪNG MÃ ---
section_title("Giá hiện tại",
              "Màu xanh: tăng, đỏ: giảm so với lần cập nhật trước. Đường nhỏ là diễn biến gần nhất.")
items = []
for s in SYMBOLS:
    h = st.session_state.hist[s]
    last = h[-1]
    prev = h[-2] if len(h) > 1 else last
    delta = last - prev
    items.append(dict(
        symbol=s, emoji=INFO[s][0], sector=INFO[s][1],
        price=f"{last:.2f}", delta=delta, pct=(delta / prev * 100) if prev else 0.0,
        since=(last / BASE[s] - 1) * 100, values=h[-60:], hi=max(h), lo=min(h)))
stock_cards(items)

# --- BIỂU ĐỒ ---
with panel("Biểu đồ giá", "Chọn cách hiển thị: giá tuyệt đối hoặc % thay đổi so với giá gốc.", key="chart"):
    mode = st.radio("Hiển thị", ["Giá", "% so với giá gốc"], horizontal=True,
                    key="rt_chart_mode", label_visibility="collapsed")
    fig = go.Figure()
    for s in SYMBOLS:
        h = st.session_state.hist[s]
        y = h if mode == "Giá" else [(v / BASE[s] - 1) * 100 for v in h]
        fig.add_trace(go.Scatter(y=y, mode="lines", name=f"{INFO[s][0]} {s}", line=dict(width=2.4)))
    fig.update_layout(height=400, hovermode="x unified", margin=dict(l=16, r=16, t=32, b=16))
    apply_theme_to_fig(fig, theme)
    st.plotly_chart(fig, use_container_width=True)

st.caption("Nguồn: MÔ PHỎNG (không phải giá thị trường thật)" if not USE_SSI
           else "Nguồn: SSI FastConnect API (chỉ dữ liệu thị trường)")

# --- TỰ ĐỘNG CHẠY LẠI NẾU ĐANG BẬT ---
if st.session_state.running:
    time.sleep(1)
    st.rerun()

# --- FOOTER ---
footer()