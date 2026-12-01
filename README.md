# Radar thanh khoản và áp lực sổ lệnh VN30

**Đồ án môn học:** Gói phần mềm ứng dụng cho tài chính 1

| | |
|---|---|
| Sinh viên | Nguyễn Thị Hải Yến |
| MSSV | K244141707 |
| Lớp | K24414H |

---

## Chạy nhanh (Windows PowerShell)

```powershell
# Tải code về máy
git clone https://github.com/yennthyen/K244141707_NguyenThiHaiYen_SSI_FinTech.git

# Di chuyển vào thư mục vừa tải
cd K244141707_NguyenThiHaiYen_SSI_FinTech

# Tạo và kích hoạt môi trường ảo
python -m venv .venv
.venv\Scripts\Activate.ps1

# Cài thư viện và chạy
pip install -r requirements.txt
python -m streamlit run analysis/app.py
```
Trình duyệt tự mở tại `http://localhost:8501`. Không cần tài khoản SSI, không cần file `.env` và không cần dữ liệu thô để chạy dashboard. Chi tiết và hướng dẫn cho macOS/Linux ở mục 3 và 4.

---

## 1. Giới thiệu

**VN30 Liquidity Radar** là dashboard (Streamlit) theo dõi thanh khoản và áp lực sổ lệnh của 30 cổ phiếu trong rổ VN30. Dữ liệu streaming được ghi từ SSI FastConnect (quote, trade, room khối ngoại), chuẩn hoá theo phút, sau đó tính 7 chỉ số thanh khoản cho từng cặp *mã × ngày*:

| Chỉ số | Ý nghĩa ngắn gọn |
|---|---|
| Spread (bps, ticks) | Chênh lệch giá mua/bán tốt nhất, càng thấp càng tốt |
| Độ sâu 3 mức (Depth3) | Giá trị chào mua/chào bán tại 3 mức giá đầu sổ lệnh |
| OBI | Mất cân bằng sổ lệnh giữa bên mua và bên bán |
| Amihud (5 phút) | Mức tác động giá trên mỗi đồng giá trị giao dịch |
| Days to Liquidate | Số ngày cần để thanh lý một vị thế giả định theo ADV |
| Z-score dòng tiền ngoại ròng | Mức bất thường của mua/bán ròng khối ngoại |
| Composite (0–100) | Điểm tổng hợp theo phân vị, cao = thanh khoản tốt (trọng số là giả định) |

Dashboard có 4 trang: **Tổng quan**, **Radar thanh khoản**, **Realtime demo** (mô phỏng) và **Bản tin**.

## 2. Yêu cầu hệ thống

- Python **3.10 trở lên**
- Các thư viện trong `requirements.txt`: `streamlit`, `pandas`, `numpy`, `plotly`, `scipy`, `fpdf2` (dashboard và phân tích); `ssi-sdk`, `python-dotenv`, `tzdata` (chỉ dùng cho các script thu thập dữ liệu)
- Trang **Bản tin** cần Internet để đọc tin RSS; các trang còn lại chạy offline

## 3. Cài đặt

```bash
git clone <đường-dẫn-repo> ssi-recorder
cd ssi-recorder

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# macOS/Linux:           source .venv/bin/activate

pip install -r requirements.txt
```

Nếu PowerShell báo "running scripts is disabled", chạy `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` rồi kích hoạt lại môi trường ảo.

> Nếu `pip` không cài được `ssi-sdk` và chỉ muốn chạy dashboard, cài riêng:
> `pip install streamlit pandas numpy plotly scipy fpdf2`

### Tạo file `.env` (không bắt buộc để chạy dashboard)

File `.env` chỉ dùng cho các script thu thập dữ liệu từ SSI (xem mục 8). Nếu cần:

```bash
# Windows: copy .env.example .env      macOS/Linux: cp .env.example .env
```

Rồi điền `SSI_CLIENT_ID`, `SSI_API_KEY`, `SSI_API_SECRET`. Không commit file `.env` (đã nằm trong `.gitignore`).

## 4. Chạy dashboard

Từ thư mục gốc `ssi-recorder`, sau khi đã kích hoạt môi trường ảo:

```bash
python -m streamlit run analysis/app.py
```

(Nếu máy nhận lệnh `streamlit`, có thể dùng `streamlit run analysis/app.py`.)

Trình duyệt mở tại `http://localhost:8501`. Trang Radar đọc `out/metrics_symbol_day.csv`; nếu không có file thì dùng dữ liệu mẫu nhúng sẵn (xem mục 6). Có thể tải một file CSV khác lên từ thanh bên của trang Radar.

### Chạy lại quy trình tính chỉ số (cần dữ liệu thô `data/raw/`, không kèm trong repo)

```bash
python analysis/make_vn30.py              # tạo vn30.txt từ dữ liệu ghi được
python analysis/build_intraday.py         # chuẩn hoá theo phút -> out/intraday_*.csv ...
python analysis/compute_metrics.py        # tính 7 chỉ số -> out/metrics_symbol_day.csv
python analysis/validate_control_group.py # kiểm chứng với nhóm đối chứng ngoài VN30
```

Thêm phiên mới: đặt dữ liệu vào `data/raw/<yyyy-mm-dd>/` rồi chạy lại `build_intraday.py` và `compute_metrics.py`.

## 5. Cấu trúc thư mục

```
ssi-recorder/
├── analysis/
│   ├── app.py                      Điểm vào dashboard, điều hướng nhiều trang (st.navigation), trang Tổng quan
│   ├── ui.py                       Giao diện dùng chung: theme sáng/tối, thẻ, bảng, footer, xuất PDF bản tin
│   ├── pages/
│   │   ├── 1_..._Radar_thanh_khoan.py   Xếp hạng, radar so với rổ, heatmap mã × ngày, xu hướng, nhóm đối chứng
│   │   ├── 2_..._Realtime_demo.py       Demo giá cập nhật mỗi giây (dữ liệu MÔ PHỎNG)
│   │   └── 3_..._Ban_tin.py             Bản tin thanh khoản theo ngày + tin RSS, xuất PDF
│   ├── common.py                   Hàm dùng chung: đường dẫn, đọc quote/trade/room theo phút
│   ├── make_vn30.py                Tạo vn30.txt từ dữ liệu đã ghi
│   ├── build_intraday.py           Chuẩn hoá dữ liệu theo phút (quote + trade + room)
│   ├── compute_metrics.py          Tính 7 chỉ số và Composite -> out/metrics_symbol_day.csv
│   ├── validate_control_group.py   Kiểm chứng: VN30 so với nhóm đối chứng
│   └── compare_quote.py            Đối chiếu dữ liệu quote giữa hai lần ghi độc lập
├── out/
│   ├── metrics_symbol_day.csv                  Kết quả chính (mỗi dòng = 1 mã × 1 ngày)
│   ├── validation_control_group.csv            Bảng so sánh VN30 và nhóm đối chứng
│   ├── validation_control_group_alerts.csv     Tỷ lệ kích hoạt cảnh báo
│   └── validation_control_group_symbols.csv    Chi tiết theo mã
├── .streamlit/config.toml          Theme mặc định của Streamlit
├── recorder.py                     Ghi dữ liệu streaming SSI FastConnect ra JSONL (script thu thập, xem mục 8)
├── eod_snapshot.py                 Lấy dữ liệu cuối ngày / lịch sử qua REST để đối chiếu (script thu thập)
├── update_history.py               Cập nhật dần dữ liệu lịch sử vào SQLite (script thu thập)
├── summarize.py                    Báo cáo chất lượng dữ liệu của một ngày
├── setup_windows.bat               Cấu hình Windows: không ngủ máy, đặt lịch chạy recorder
├── vn30.txt                        Danh sách 30 mã VN30 được ghi
├── requirements.txt                Thư viện cần cài
├── .env.example                    Mẫu biến môi trường (không chứa khoá thật)
└── .gitignore
```

Thư mục `data/` (dữ liệu thô `raw/`, `intraday/`, `_archive/`) và `logs/` được tạo khi ghi dữ liệu; chúng nằm trong `.gitignore` và **không** đi kèm repo.

## 6. Ghi chú về dữ liệu

- **`out/metrics_symbol_day.csv`**: 210 dòng = 30 mã × 7 ngày, gồm **6 phiên đầy đủ (FULL)**: 17, 19, 20, 23, 25, 26/11/2026 và 1 phiên **PARTIAL** (27/11/2026). Phiên PARTIAL vẫn có chỉ số trong ngày nhưng không được đưa vào phân vị của Composite. Cột `flags` ghi các cảnh báo (ví dụ `depth<p10`, `amihud>p90`, `dtl>p90`).
- **`out/validation_control_group*.csv`**: kết quả kiểm chứng bổ sung giữa nhóm VN30 và nhóm đối chứng ngoài VN30.
- **Dữ liệu mẫu nhúng sẵn**: trang Radar chứa bản sao của `metrics_symbol_day.csv` ngay trong mã nguồn (`EMBEDDED_CSV_DATA`). Nhờ đó dashboard vẫn hiển thị được khi không có file CSV trong `out/` và chưa tải file lên. Nếu tính lại chỉ số, cần cập nhật khối này nếu muốn đổi dữ liệu mẫu.
- **Dữ liệu thô không đi kèm** (dung lượng lớn, không đưa lên repo), vì vậy các bước `build_intraday.py` / `compute_metrics.py` chỉ chạy lại được khi có `data/raw/`. Dashboard chạy bình thường chỉ với file CSV kết quả.

## 7. Hạn chế

- **Chỉ có 6 phiên FULL** (cộng 1 phiên PARTIAL). Mẫu nhỏ nên phân vị, Z-score và Composite chưa ổn định; kết quả chỉ mang tính minh hoạ phương pháp, không đủ để kết luận thống kê mạnh.
- **Trang Realtime là mô phỏng**: giá được sinh theo bước ngẫu nhiên (random walk) để minh hoạ cơ chế cập nhật, không phải giá thị trường thật và chưa kết nối SSI FastConnect.
- Trọng số của Composite là giả định, chưa được hiệu chỉnh bằng dữ liệu dài hạn.
- Phạm vi dữ liệu: chỉ 30 mã VN30 trong một giai đoạn ngắn tháng 11/2026.
- Bản tin phụ thuộc nguồn tin RSS bên ngoài; khi mất mạng hoặc nguồn thay đổi, phần tin tức có thể trống.
- Các script thu thập dữ liệu (xem mục 8) không chạy độc lập trong repo này.

## 8. Ghi chú về các script thu thập dữ liệu

`recorder.py`, `eod_snapshot.py` và `update_history.py` là các script dùng trong quá trình làm đồ án để ghi dữ liệu từ SSI FastConnect. Chúng cần tài khoản SSI FastConnect cùng khoá API riêng, và hiện **không chạy độc lập được trong repo này** vì không kèm module cấu hình kết nối. Dashboard và các script trong `analysis/` không phụ thuộc vào chúng, nên việc này không ảnh hưởng tới việc chạy và đánh giá sản phẩm.

## 9. Disclaimer

Công cụ này chỉ phục vụ mục đích học thuật và nghiên cứu. **Không phải là khuyến nghị đầu tư.** Không khuyến khích giao dịch thật dựa trên kết quả của mô hình.
