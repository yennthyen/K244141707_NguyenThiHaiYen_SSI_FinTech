"""Chuan hoa theo phut cho 30 ma VN30. Moi ngay ghi 3 file trong out/:
  intraday_<ngay>.csv     quote + trade theo (ma, phut)
  daily_trade_<ngay>.csv  tong ket trade + doi chieu khoi luong (sum quantity vs total_volume)
  room_<ngay>.csv         snapshot room cuoi ngay (luy ke), dong tien khoi ngoai rong
Them phien moi: chi can chay lai.  & $py build_intraday.py [ngay ...]
"""
import csv
import sys
from collections import defaultdict
from common import RAW, OUT, load_vn30, files_of, phase_of, quote_minutes, trade_minutes, room_last

QCOLS = ["bid", "ask", "spread_bps", "spread_ticks", "depth3_bid", "depth3_ask",
         "depth3_val_bid", "depth3_val_ask", "obi3"]
TCOLS = ["n", "vol", "val", "open", "close", "high", "low", "buy", "sell", "other"]


def process(day, vn30):
    d = RAW / day
    st = defaultdict(int)
    q = quote_minutes(files_of(d, "quote"), vn30, st)
    t, daily = trade_minutes(files_of(d, "trade"), vn30, st)
    room = room_last(files_of(d, "room"), vn30, st)

    with open(OUT / f"intraday_{day}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["day", "symbol", "minute", "phase", "q_rows", "q_valid", "spread_bps_mean"] + QCOLS
                   + ["t_" + c for c in TCOLS])
        for sym, hm in sorted(set(q) | set(t), key=lambda k: (k[0], k[1])):
            a, b = q.get((sym, hm)), t.get((sym, hm))
            row = [day, sym, hm, phase_of(hm)]
            if a:
                last = a["last"] or {}
                row += [a["n"], a["valid"], round(a["sum_bps"] / a["valid"], 4) if a["valid"] else ""]
                row += [last.get(c, "") if last.get(c) is not None else "" for c in QCOLS]
            else:
                row += [""] * (3 + len(QCOLS))
            row += [b[c] for c in TCOLS] if b else [""] * len(TCOLS)
            w.writerow(row)

    with open(OUT / f"daily_trade_{day}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["day", "symbol", "sum_quantity", "last_total_volume", "ratio_sum_vs_total",
                    "avg_price", "value_est_vnd", "open", "high", "low", "last_price"])
        for sym in sorted(daily):
            x = daily[sym]
            ratio = x["sum_qty"] / x["last_tv"] if x["last_tv"] else ""
            val = x["last_tv"] * x["avg"] if x["avg"] else ""
            w.writerow([day, sym, x["sum_qty"], x["last_tv"], ratio, x["avg"], val,
                        x["open"], x["high"], x["low"], x["last_price"]])

    with open(OUT / f"room_{day}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["day", "symbol", "last_trading_time", "buy_value", "sell_value", "net_value",
                    "buy_quantity", "sell_quantity", "current_room", "total_room"])
        for sym in sorted(room):
            r = room[sym]
            w.writerow([day, sym, r["trading_time"], r["buy_value"], r["sell_value"],
                        r["buy_value"] - r["sell_value"], r["buy_quantity"], r["sell_quantity"],
                        r["current_room"], r["total_room"]])

    am = defaultdict(int)
    pm = defaultdict(int)
    for (sym, hm), a in q.items():
        if a["valid"]:
            (am if hm < "12:00" else pm)[sym] += 1
    syms_found = {s for s, _ in q}
    miss = sorted(vn30 - syms_found)
    med = lambda dct: sorted(dct.get(s, 0) for s in syms_found)[len(syms_found) // 2] if syms_found else 0
    ratios = [x["sum_qty"] / x["last_tv"] for x in daily.values() if x["last_tv"]]
    print(f"{day}: {len(syms_found)}/{len(vn30)} ma co quote | phut hop le trung vi: sang {med(am)}/134, "
          f"chieu {med(pm)}/90 | sum_qty/total_volume: {min(ratios):.4f}-{max(ratios):.4f}"
          if ratios else f"{day}: khong co trade")
    if miss:
        print(f"   thieu quote: {miss}")
    for k, v in sorted(st.items()):
        print(f"   {k}: {v}")


if __name__ == "__main__":
    vn30 = load_vn30()
    days = sys.argv[1:] or sorted(p.name for p in RAW.iterdir() if p.is_dir())
    for dd in days:
        if files_of(RAW / dd, "quote"):
            process(dd, vn30)