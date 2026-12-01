"""Ham dung chung. Chi dung thu vien chuan. Dat ngang hang thu muc data."""
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ARCHIVE = ROOT / "data" / "_archive"
OUT = ROOT / "out"
VN30_FILE = ROOT / "vn30.txt"
OUT.mkdir(exist_ok=True)

SYM_RE = re.compile(r'"symbol":"([A-Za-z0-9]+)"')


def load_vn30():
    if not VN30_FILE.exists():
        raise SystemExit("Thieu vn30.txt. Chay make_vn30.py truoc.")
    lines = VN30_FILE.read_text(encoding="utf-8").splitlines()
    return {s.strip().upper() for s in lines if s.strip() and not s.startswith("#")}


def tick(price):
    """Buoc gia HOSE (co phieu)."""
    return 10 if price < 10000 else 50 if price < 50000 else 100


def phase_of(hm):
    """hm = 'HH:MM' lay tu trading_time. 09:15 la khop lenh ATO nen tach rieng."""
    if hm == "09:15":
        return "ATO"
    if "09:16" <= hm < "11:30":
        return "AM"
    if "13:00" <= hm < "14:30":
        return "PM"
    if "14:30" <= hm <= "14:45":
        return "ATC"
    return "OTHER"


def files_of(day_dir, prefix):
    """quote*.jsonl, trade*.jsonl, room*.jsonl (vd room2.jsonl)."""
    return sorted(Path(day_dir).glob(prefix + "*.jsonl"))


def iter_records(files, symbols, stats):
    """Doc tung dong; chi json.loads dong thuoc ma can lay (nhanh hon nhieu)."""
    for fp in files:
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                m = SYM_RE.search(line)
                if m is None:
                    stats["dong_khong_co_symbol_hoac_loi"] += 1
                    continue
                if symbols is not None and m.group(1) not in symbols:
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    stats["loi_json"] += 1


def quote_minutes(files, symbols, stats=None):
    """Gop quote theo (ma, phut): snapshot hop le cuoi phut + spread trung binh phut.
    Chi giu phien lien tuc (AM/PM). So lenh hop le: ask > bid > 0."""
    stats = stats if stats is not None else defaultdict(int)
    agg = {}
    for r in iter_records(files, symbols, stats):
        try:
            hm = r["trading_time"][11:16]
            if phase_of(hm) not in ("AM", "PM"):
                stats["quote_ngoai_phien_lien_tuc"] += 1
                continue
            sym, ts = r["symbol"], r["recv_ts"]
            bp, bv, ap, av = r["bid_prices"], r["bid_volumes"], r["ask_prices"], r["ask_volumes"]
            b0, a0 = bp[0], ap[0]
        except (KeyError, TypeError, IndexError):
            stats["quote_dong_hong"] += 1
            continue
        a = agg.setdefault((sym, hm), {"n": 0, "valid": 0, "sum_bps": 0.0, "ts": "", "last": None})
        a["n"] += 1
        if not (b0 > 0 and a0 > b0):
            stats["quote_so_lenh_mot_phia_hoac_cheo"] += 1
            continue
        a["valid"] += 1
        mid, d = (a0 + b0) / 2, a0 - b0
        bps = d / mid * 1e4
        a["sum_bps"] += bps
        if ts >= a["ts"]:
            B, A = sum(bv[:3]), sum(av[:3])
            a["ts"] = ts
            a["last"] = {
                "bid": b0, "ask": a0, "spread_bps": bps, "spread_ticks": d / tick(mid),
                "depth3_bid": B, "depth3_ask": A,
                "depth3_val_bid": sum(p * v for p, v in zip(bp[:3], bv[:3])),
                "depth3_val_ask": sum(p * v for p, v in zip(ap[:3], av[:3])),
                "obi3": (B - A) / (B + A) if B + A else None,
            }
    return agg


def trade_minutes(files, symbols, stats=None):
    """Gop trade theo (ma, phut) va tong ket theo ma. Loai dong trung (resubscribe)."""
    stats = stats if stats is not None else defaultdict(int)
    agg, daily, seen = {}, {}, set()
    for r in iter_records(files, symbols, stats):
        try:
            tt, sym = r["trading_time"], r["symbol"]
            p, q, tv = r["price"], r["quantity"], r["total_volume"]
            side = r.get("side")
        except KeyError:
            stats["trade_dong_hong"] += 1
            continue
        key = (sym, tt, p, q, tv)
        if key in seen:
            stats["trade_trung"] += 1
            continue
        seen.add(key)
        a = agg.setdefault((sym, tt[11:16]), {"n": 0, "vol": 0, "val": 0.0, "open": p, "close": p,
                                              "high": p, "low": p, "buy": 0, "sell": 0, "other": 0})
        a["n"] += 1
        a["vol"] += q
        a["val"] += p * q
        a["high"], a["low"], a["close"] = max(a["high"], p), min(a["low"], p), p
        a["buy" if side == "B" else "sell" if side == "S" else "other"] += q
        d = daily.setdefault(sym, {"sum_qty": 0, "last_tv": 0, "avg": None, "open": None,
                                   "high": None, "low": None, "last_price": None})
        d["sum_qty"] += q
        d["last_price"] = p
        if tv >= d["last_tv"]:
            d["last_tv"], d["avg"] = tv, r.get("avg")
            d["open"], d["high"], d["low"] = r.get("open"), r.get("high"), r.get("low")
    return agg, daily


def room_last(files, symbols, stats=None):
    """Snapshot room cuoi cung (theo recv_ts) cua tung ma. Gia tri la luy ke trong ngay."""
    stats = stats if stats is not None else defaultdict(int)
    last = {}
    for r in iter_records(files, symbols, stats):
        sym = r.get("symbol")
        if sym and r.get("recv_ts", "") >= last.get(sym, {}).get("recv_ts", ""):
            last[sym] = r
    return last
import json

def dumps(obj):
    """Chuyển đổi object sang chuỗi JSON."""
    return json.dumps(obj, ensure_ascii=False)

def now():
    from datetime import datetime
    return datetime.now()
