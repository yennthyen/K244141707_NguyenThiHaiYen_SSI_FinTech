"""7 chi so thanh khoan tren du lieu da chuan hoa (out/*.csv do build_intraday.py tao).
  & $py compute_metrics.py [--position 1e10] [--participation 0.1] [--min-z-days 5] [--include-partial]
Dau ra: out/metrics_symbol_day.csv (moi dong = 1 ma x 1 ngay).

Quy uoc:
- Chi so noi ngay (Spread, Depth3, OBI, Amihud 5 phut) dung phut AM/PM co so lenh hop le.
- Ngay PARTIAL (thieu phien sang/chieu) van tinh chi so noi ngay, nhung KHONG dua vao
  phan vi pool cua Composite (khong so sanh duoc voi ngay day du).
- ADV, dong tien ngoai lay tu total_volume/room luy ke trong ngay nen ngay partial van dung.
- Days to liquidate = position / (participation * ADV_value), ADV = trung binh mo rong cac ngay <= ngay xet.
- Z-score dong tien ngoai rong: theo thoi gian (can >= min-z-days ngay; co the nap lich su tu
  data/history/foreign_net.csv cot date,symbol,net_value) va theo mat cat 30 ma cung ngay.
- Composite: xep hang phan vi pool (ma x ngay day du), 0-100, cao = thanh khoan tot.
  Trong so la gia dinh, can thong nhat voi thay.
"""
import argparse
import csv
import math
import statistics as stt
import sys
from bisect import bisect_left, bisect_right
from collections import defaultdict
from common import OUT, ROOT

W = {"spread": 0.3, "depth": 0.3, "amihud": 0.2, "dtl": 0.2}
FULL_AM, FULL_PM = 134, 90  # phut lien tuc: 09:16-11:29 va 13:00-14:29


def num(x):
    try:
        return float(x) if x not in ("", None) else None
    except ValueError:
        return None


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def prank(sorted_vals, x):
    n = len(sorted_vals)
    return (bisect_left(sorted_vals, x) + bisect_right(sorted_vals, x)) / 2 / n


def quant(sorted_vals, q):
    return sorted_vals[min(len(sorted_vals) - 1, int(q * len(sorted_vals)))]


def amihud_5m(rows):
    """mean(|ln(c_t/c_t-1)| / value_ty_dong) tren thanh 5 phut, trong tung phien AM/PM."""
    bars = defaultdict(lambda: {"close": None, "val": 0.0})
    for r in rows:
        if r["phase"] not in ("AM", "PM") or num(r["t_val"]) is None:
            continue
        h, m = int(r["minute"][:2]), int(r["minute"][3:])
        b = bars[(r["phase"], (h * 60 + m) // 5)]
        b["val"] += num(r["t_val"])
        b["close"] = num(r["t_close"])
    vals = []
    for ph in ("AM", "PM"):
        prev = None
        for key in sorted(k for k in bars if k[0] == ph):
            b = bars[key]
            if b["val"] > 0 and b["close"]:
                if prev:
                    vals.append(abs(math.log(b["close"] / prev)) / (b["val"] / 1e9))
                prev = b["close"]
    return (stt.mean(vals), len(vals)) if vals else (None, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--position", type=float, default=1e10, help="gia tri vi the (VND)")
    ap.add_argument("--participation", type=float, default=0.10)
    ap.add_argument("--min-z-days", type=int, default=5)
    ap.add_argument("--z-window", type=int, default=20)
    ap.add_argument("--include-partial", action="store_true")
    a = ap.parse_args()

    days = sorted(p.stem.replace("intraday_", "") for p in OUT.glob("intraday_*.csv"))
    if not days:
        sys.exit("Chua co out/intraday_*.csv. Chay build_intraday.py truoc.")

    recs, status = {}, {}
    for d in days:
        rows = read(OUT / f"intraday_{d}.csv")
        by = defaultdict(list)
        for r in rows:
            by[r["symbol"]].append(r)
        cov = {}
        for s, rr in by.items():
            cov[s] = (sum(1 for r in rr if r["phase"] == "AM" and num(r["q_valid"])),
                      sum(1 for r in rr if r["phase"] == "PM" and num(r["q_valid"])))
        am_med = stt.median(c[0] for c in cov.values())
        pm_med = stt.median(c[1] for c in cov.values())
        status[d] = "FULL" if am_med >= 0.8 * FULL_AM and pm_med >= 0.8 * FULL_PM else "PARTIAL"
        dt = {r["symbol"]: r for r in read(OUT / f"daily_trade_{d}.csv")}
        rm = {r["symbol"]: r for r in read(OUT / f"room_{d}.csv")}
        for s, rr in by.items():
            cont = [r for r in rr if r["phase"] in ("AM", "PM") and num(r["q_valid"])]
            sp = [num(r["spread_bps"]) for r in cont if num(r["spread_bps"]) is not None]
            st_ = [num(r["spread_ticks"]) for r in cont if num(r["spread_ticks"]) is not None]
            dep = [(num(r["depth3_val_bid"]) + num(r["depth3_val_ask"])) / 1e9 for r in cont
                   if num(r["depth3_val_bid"]) is not None]
            obi = [num(r["obi3"]) for r in cont if num(r["obi3"]) is not None]
            ami, n_bars = amihud_5m(rr)
            tr = [r for r in rr if r["phase"] in ("AM", "PM") and num(r["t_val"])]
            if tr:
                v = sum(num(r["t_val"]) for r in tr)
                o, c_ = num(tr[0]["t_open"]), num(tr[-1]["t_close"])
                ami_d = abs(math.log(c_ / o)) / (v / 1e9) if v and o and c_ else None
            else:
                ami_d = None
            x = dt.get(s)
            recs[(d, s)] = {
                "day": d, "symbol": s, "day_status": status[d],
                "min_am": cov[s][0], "min_pm": cov[s][1],
                "spread_bps_med": stt.median(sp) if sp else None,
                "spread_ticks_med": stt.median(st_) if st_ else None,
                "depth3_val_bn": stt.mean(dep) if dep else None,
                "obi3_mean": stt.mean(obi) if obi else None,
                "obi3_std": stt.pstdev(obi) if len(obi) > 1 else None,
                "obi3_share_abs_gt_0.5": sum(abs(o_) > 0.5 for o_ in obi) / len(obi) if obi else None,
                "amihud_5m": ami, "amihud_bars": n_bars, "amihud_day": ami_d,
                "value_day_bn": num(x["value_est_vnd"]) / 1e9 if x and num(x["value_est_vnd"]) else None,
                "foreign_net_vnd": num(rm[s]["net_value"]) if s in rm else None,
            }

    # lich su khoi ngoai tu lop ngay (neu co)
    hist = defaultdict(dict)
    hp = ROOT / "data" / "history" / "foreign_net.csv"
    if hp.exists():
        for r in read(hp):
            if num(r["net_value"]) is not None:
                hist[r["symbol"]][r["date"]] = num(r["net_value"])
    syms = sorted({s for _, s in recs})
    adv = defaultdict(list)
    for d in days:
        zs_ratio = {}
        for s in syms:
            r = recs.get((d, s))
            if not r:
                continue
            if r["value_day_bn"]:
                adv[s].append(r["value_day_bn"])
            adv_now = stt.mean(adv[s]) if adv[s] else None
            r["adv_bn"] = adv_now
            r["dtl_days"] = a.position / (a.participation * adv_now * 1e9) if adv_now else None
            if r["foreign_net_vnd"] is not None:
                hist[s][d] = r["foreign_net_vnd"]
                if r["value_day_bn"]:
                    zs_ratio[s] = r["foreign_net_vnd"] / (r["value_day_bn"] * 1e9)
            series = [hist[s][k] for k in sorted(hist[s]) if k <= d][-a.z_window:]
            r["foreign_z_ts"] = None
            if len(series) >= a.min_z_days and stt.pstdev(series) > 0:
                r["foreign_z_ts"] = (series[-1] - stt.mean(series)) / stt.stdev(series)
            r["foreign_n_days"] = len(series)
        if len(zs_ratio) > 2 and stt.pstdev(zs_ratio.values()) > 0:
            m_, s_ = stt.mean(zs_ratio.values()), stt.stdev(zs_ratio.values())
            for s, v in zs_ratio.items():
                recs[(d, s)]["foreign_z_cs"] = (v - m_) / s_

    # Composite
    pool_days = [d for d in days if status[d] == "FULL" or a.include_partial]
    pool = [r for (d, s), r in recs.items() if d in pool_days]
    comp = {"spread": "spread_bps_med", "depth": "depth3_val_bn", "amihud": "amihud_5m", "dtl": "dtl_days"}
    sv = {k: sorted(r[c] for r in pool if r.get(c) is not None) for k, c in comp.items()}
    sv["obi"] = sorted(abs(r["obi3_mean"]) for r in pool if r["obi3_mean"] is not None)
    for (d, s), r in recs.items():
        r["composite"], flags = None, []
        if d in pool_days:
            sc = {}
            for k, c in comp.items():
                if r.get(c) is not None and sv[k]:
                    p = prank(sv[k], r[c])
                    sc[k] = p if k == "depth" else 1 - p
            if sc:
                r["composite"] = 100 * sum(W[k] * v for k, v in sc.items()) / sum(W[k] for k in sc)
                r["n_components"] = len(sc)
            lim = lambda k, q: quant(sv[k], q) if sv[k] else None
            if r["spread_bps_med"] is not None and r["spread_bps_med"] > lim("spread", 0.9):
                flags.append("spread>p90")
            if r["depth3_val_bn"] is not None and r["depth3_val_bn"] < lim("depth", 0.1):
                flags.append("depth<p10")
            if r.get("amihud_5m") is not None and r["amihud_5m"] > lim("amihud", 0.9):
                flags.append("amihud>p90")
            if r.get("dtl_days") is not None and r["dtl_days"] > lim("dtl", 0.9):
                flags.append("dtl>p90")
            if r["obi3_mean"] is not None and sv["obi"] and abs(r["obi3_mean"]) > lim("obi", 0.9):
                flags.append("|obi|>p90")
            if len(pool_days) < 5:
                flags.append("pool<5_ngay:phan_vi_chua_on_dinh")
        else:
            flags.append("PARTIAL:khong_dua_vao_composite")
        if r.get("foreign_z_ts") is not None and abs(r["foreign_z_ts"]) > 2:
            flags.append("|z_ngoai|>2")
        r["flags"] = ";".join(flags)

    cols = ["day", "symbol", "day_status", "min_am", "min_pm", "spread_bps_med", "spread_ticks_med",
            "depth3_val_bn", "obi3_mean", "obi3_std", "obi3_share_abs_gt_0.5", "amihud_5m", "amihud_bars",
            "amihud_day", "value_day_bn", "adv_bn", "dtl_days", "foreign_net_vnd", "foreign_n_days",
            "foreign_z_ts", "foreign_z_cs", "composite", "n_components", "flags"]
    with open(OUT / "metrics_symbol_day.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for key in sorted(recs):
            w.writerow(["" if recs[key].get(c) is None else
                        (round(recs[key][c], 6) if isinstance(recs[key][c], float) else recs[key][c])
                        for c in cols])

    print("Trang thai ngay:", ", ".join(f"{d}={status[d]}" for d in days))
    print(f"Pool Composite: {len(pool)} dong (ma x ngay) tu {len(pool_days)} ngay day du")
    last = [r for (d, s), r in recs.items() if d == days[-1] and r["composite"] is not None]
    last.sort(key=lambda r: r["composite"])
    if last:
        print(f"\nNgay {days[-1]}: 5 ma thanh khoan yeu nhat / tot nhat theo Composite")
        for r in last[:5] + last[-5:]:
            print(f"  {r['symbol']:5s} {r['composite']:6.1f}  {r['flags']}")
    print("\nGhi:", OUT / "metrics_symbol_day.csv")

if __name__ == "__main__":
    main()
