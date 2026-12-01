"""Backfill + cap nhat TANG DAN du lieu lich su vao SQLite (data/history.db). Chay lai bao nhieu lan cung duoc.

python update_history.py                      # lan dau: lay 90 ngay; cac lan sau: chi lay phan con thieu
python update_history.py --from 2026/06/01    # lan dau lay xa hon
python update_history.py --ohlc1m-days 5      # them nen 1 phut N ngay gan nhat (thu do sau lich su truoc)

Luu y: ngay hom nay chi duoc lay sau 15:00 (gio VN) de tranh luu du lieu chua day du.
"""
import argparse, asyncio, logging, sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from common import dumps, make_config, now, to_dict

log = logging.getLogger("history")
PAUSE = 0.4  # ~2.5 request/giay
FMTS = ("%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%Y%m%d")


def norm_date(s) -> str:
    """Chuan hoa ngay/gio ve ISO; neu khong doan duoc thi giu nguyen chuoi goc."""
    s = str(s).strip()
    for f in FMTS:
        try:
            d = datetime.strptime(s, f)
            return d.isoformat(sep=" ") if "H" in f else d.date().isoformat()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s).isoformat(sep=" ")
    except ValueError:
        return s


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        kind TEXT, symbol TEXT, trading_date TEXT, payload TEXT, fetched_at TEXT,
        PRIMARY KEY(kind, symbol, trading_date))""")
    return db


def save(db, kind, symbol, rows) -> int:
    n = 0
    for r in rows:
        d = to_dict(r)
        db.execute("INSERT OR REPLACE INTO history VALUES(?,?,?,?,?)",
                   (kind, symbol or d.get("symbol", "-"), norm_date(d.get("trading_date", "")), dumps(d), now().isoformat()))
        n += 1
    db.commit()
    return n


def last_date(db, kind) -> date | None:
    r = db.execute("SELECT MAX(substr(trading_date,1,10)) FROM history WHERE kind=?", (kind,)).fetchone()[0]
    try:
        return date.fromisoformat(r) if r else None
    except ValueError:
        return None


def windows(a: date, b: date, step=20):
    while a <= b:
        e = min(a + timedelta(days=step - 1), b)
        yield a, e
        a = e + timedelta(days=1)


def fmt(d: date) -> str:
    return d.strftime("%Y/%m/%d")


async def run(md, db, d_from: date | None, d_to: date, ohlc1m_days: int):
    info = await md.get_securities_info_by_index("VN30")
    symbols = sorted({i.symbol for i in info})
    log.info("VN30: %d ma", len(symbols))

    def start_for(kind):
        last = last_date(db, kind)
        s = (last - timedelta(days=2)) if last else (d_from or d_to - timedelta(days=90))
        if d_from and not last:
            s = d_from
        return s

    # 1) summary theo chi so VN30 (co khoi ngoai, room, tong mua/ban)
    for a, b in windows(start_for("summary"), d_to):
        rows = await md.get_securities_summary_by_index_historical("VN30", fmt(a), fmt(b))
        log.info("summary %s..%s: %d dong", fmt(a), fmt(b), save(db, "summary", None, rows)); await asyncio.sleep(PAUSE)

    # 2) nen ngay: chi so + 30 ma
    for s in ["VNINDEX", "VN30"] + symbols:
        a = start_for("ohlc1d")
        rows = await md.get_ohlc_1day_historical(s, f"{fmt(a)} 00:00:00", f"{fmt(d_to)} 00:00:00", page=1, size=1000)
        save(db, "ohlc1d", s, rows); await asyncio.sleep(PAUSE)
    log.info("ohlc1d xong")

    # 3) tong hop chi so VNINDEX (do rong: tang/giam/dung gia, khoi ngoai...) - moi ngay 1 lan goi
    d = start_for("index_summary")
    while d <= d_to:
        if d.weekday() < 5:
            rows = await md.get_index_summary_historical("VNINDEX", fmt(d))
            rows = rows if isinstance(rows, list) else [rows]
            for r in rows:
                if r is not None and not getattr(r, "trading_date", ""):
                    r.trading_date = d.isoformat()
            save(db, "index_summary", "VNINDEX", [r for r in rows if r is not None]); await asyncio.sleep(PAUSE)
        d += timedelta(days=1)
    log.info("index_summary xong")

    # 4) tuy chon: nen 1 phut N ngay gan nhat (thu: xem SSI tra ve xa toi dau)
    if ohlc1m_days:
        a = d_to - timedelta(days=ohlc1m_days)
        for s in symbols:
            page, tot = 1, 0
            while True:
                rows = await md.get_ohlc_1minute_historical(s, f"{fmt(a)} 00:00:00", f"{fmt(d_to)} 23:59:59", page=page, size=1000)
                tot += save(db, "ohlc1m", s, rows); await asyncio.sleep(PAUSE)
                if len(rows) < 1000:
                    break
                page += 1
            log.info("ohlc1m %s: %d nen", s, tot)


async def main(a):
    from ssi_sdk import AsyncAuth, AsyncData
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t = now()
    d_to = t.date() if (a.include_today or (t.weekday() < 5 and t.hour >= 15)) else t.date() - timedelta(days=1)
    d_from = datetime.strptime(a.date_from, "%Y/%m/%d").date() if a.date_from else None
    db = open_db(Path(a.db))
    async with AsyncAuth(make_config()) as auth:
        await auth.authenticate()
        async with AsyncData(auth) as data:
            await run(data.market_data, db, d_from, d_to, a.ohlc1m_days)
    for k, n, lo, hi in db.execute("SELECT kind,COUNT(*),MIN(substr(trading_date,1,10)),MAX(substr(trading_date,1,10)) FROM history GROUP BY kind"):
        print(f"{k:14s} {n:7d} dong  {lo} -> {hi}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="date_from", help="YYYY/MM/DD (chi dung lan dau)")
    ap.add_argument("--db", default="data/history.db")
    ap.add_argument("--ohlc1m-days", type=int, default=0)
    ap.add_argument("--include-today", action="store_true")
    asyncio.run(main(ap.parse_args()))
