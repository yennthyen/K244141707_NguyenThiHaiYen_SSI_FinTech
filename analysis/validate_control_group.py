"""Kiem chung bo sung: nhom VN30 vs nhom Doi chung (ngoai VN30), dung lai logic cua project.

Chay tu thu muc goc ssi-recorder:
    python analysis/validate_control_group.py
    python analysis/validate_control_group.py --n-control 60 --mode random --only-symbols hose.txt

TAI SU DUNG (khong sua file nao): common.py -> load_vn30, files_of, quote_minutes,
trade_minutes, phase_of, RAW, OUT. Sao chep NGUYEN logic tu compute_metrics.py:
amihud_5m, prank, quant, trong so W, cong thuc Days-to-Liquidate (khong import duoc
compute_metrics vi file do goi main() ngay khi import, khong co __main__ guard).

Y TUONG DO COMPOSITE: moi chi so cua ma ngoai VN30 duoc cham theo PHAN VI CUA POOL VN30
(cung pool nhu compute_metrics: ma VN30 x ngay day du). Do do Composite cua VN30 ~50 theo
cach xay dung, va dieu kiem chung la nhom doi chung co tut xuong thap hon 50 hay khong,
cung nhu ty le kich hoat canh bao (p90/p10 cua VN30) cao hon han VN30 (~10%).

Dau ra (chi tao moi, trong out/):
  validation_control_group.csv          bang so sanh de dua vao bao cao
  validation_control_group_alerts.csv   ty le canh bao
  validation_control_group_symbols.csv  chi tiet theo ma
"""
import argparse
import csv
import math
import random
import re
import statistics as stt
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from common import OUT, RAW, files_of, load_vn30, phase_of, quote_minutes, trade_minutes

try:
    from scipy.stats import mannwhitneyu
except Exception:
    mannwhitneyu = None

# --- sao chep tu compute_metrics.py (giu nguyen de nhat quan voi bao cao) -------------
W = {"spread": 0.3, "depth": 0.3, "amihud": 0.2, "dtl": 0.2}
COMP = {"spread": "spread_bps_med", "depth": "depth3_val_bn", "amihud": "amihud_5m", "dtl": "dtl_days"}


def num(x):
    try:
        return float(x) if x not in ("", None) else None
    except ValueError:
        return None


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
# ---------------------------------------------------------------------------------------

DEFAULT_EXCLUDE = {"20261127", "27112026"}   # 27/11 thieu phien sang
STRATA = ["HIGH", "MID", "LOW"]
INDICATORS = [  # (cot, ten, don vi, ky vong cua doi chung so voi VN30, so le)
    ("spread_bps_med", "Spread (bps)", "bps", "cao", 2),
    ("depth3_val_bn", "Depth (tỷ)", "tỷ VND", "thấp", 2),
    ("amihud_5m", "Amihud", "ln-ret/tỷ", "cao", 5),
    ("dtl_days", "Days to Liq.", "ngày", "cao", 3),
    ("composite", "Composite", "0-100", "thấp", 1),
]


def digits(s):
    return re.sub(r"\D", "", str(s))


def pick_days(args):
    dirs = {p.name: p for p in sorted(RAW.iterdir()) if p.is_dir()}
    if not dirs:
        sys.exit(f"Khong co thu muc ngay nao trong {RAW}")
    if args.dates:
        want = {d.strip() for d in args.dates.split(",") if d.strip()}
        wd = set()
        for d in want:
            g = digits(d)
            wd |= {g, g[6:8] + g[4:6] + g[:4]} if len(g) == 8 else {g}
        chosen = {n: p for n, p in dirs.items() if n in want or digits(n) in wd}
    else:
        full = None
        mp = OUT / "metrics_symbol_day.csv"
        if mp.exists():
            try:
                df = pd.read_csv(mp, usecols=["day", "day_status"], dtype=str)
                full = set(df.loc[df["day_status"] == "FULL", "day"])
                print(f"Ngay FULL theo out/metrics_symbol_day.csv: {sorted(full)}")
            except Exception as e:
                print(f"[CANH BAO] Khong doc duoc trang thai ngay: {e}", file=sys.stderr)
        chosen = {n: p for n, p in dirs.items() if (full is None or n in full)
                  and digits(n) not in DEFAULT_EXCLUDE}
    if not chosen:
        sys.exit(f"Khong khop ngay nao. Thu muc co: {list(dirs)[:12]}. Dung --dates.")
    return chosen


def process_day(day, day_dir, stats, spread_mode, min_valid):
    qf, tf = files_of(day_dir, "quote"), files_of(day_dir, "trade")
    print(f"  {day}: {len(qf)} file quote, {len(tf)} file trade (doc toan bo ma, co the mat vai phut)...")
    if not qf:
        print(f"  [CANH BAO] {day}: khong co quote*.jsonl", file=sys.stderr)
    qagg = quote_minutes(qf, None, stats)
    tagg, _ = trade_minutes(tf, None, stats)
    q_by, t_by = defaultdict(list), defaultdict(list)
    for (sym, hm), a in qagg.items():
        if a["valid"] and a["last"]:
            q_by[sym].append(a)
    for (sym, hm), a in tagg.items():
        t_by[sym].append((hm, a))
    rows = []
    for sym in set(q_by) | set(t_by):
        try:
            r = {"day": day, "symbol": sym, "valid_min": len(q_by.get(sym, [])),
                 "spread_bps_med": None, "depth3_val_bn": None, "amihud_5m": None,
                 "amihud_bars": 0, "value_day_bn": None}
            q = q_by.get(sym, [])
            if len(q) >= min_valid:
                sp = [a["sum_bps"] / a["valid"] if spread_mode == "mean" else a["last"]["spread_bps"]
                      for a in q]
                r["spread_bps_med"] = stt.median(sp)
                r["depth3_val_bn"] = stt.mean((a["last"]["depth3_val_bid"] + a["last"]["depth3_val_ask"]) / 1e9
                                              for a in q)
            t = t_by.get(sym, [])
            if t:
                bars = [{"phase": phase_of(hm), "minute": hm, "t_val": a["val"], "t_close": a["close"]}
                        for hm, a in t]
                r["amihud_5m"], r["amihud_bars"] = amihud_5m(bars)
                v = sum(a["val"] for _, a in t) / 1e9
                r["value_day_bn"] = v if v > 0 else None
            rows.append(r)
        except Exception as e:
            stats["loi_tinh_chi_so_ma_ngay"] += 1
            print(f"  [CANH BAO] Bo qua {sym} {day}: {e}", file=sys.stderr)
    return rows


def consistency_check(daily, vn30):
    mp = OUT / "metrics_symbol_day.csv"
    if not mp.exists():
        print("(Bo qua doi chieu: chua co out/metrics_symbol_day.csv)")
        return
    try:
        ref = pd.read_csv(mp, dtype={"day": str})
        ref["k"] = ref["day"].map(digits)
        mine = daily[daily["symbol"].isin(vn30)].copy()
        mine["k"] = mine["day"].map(digits)
        m = mine.merge(ref, on=["k", "symbol"], suffixes=("", "_ref"))
        print(f"\nDoi chieu VN30 voi out/metrics_symbol_day.csv ({len(m)} dong ma x ngay khop):")
        for c in ("spread_bps_med", "depth3_val_bn", "amihud_5m", "value_day_bn"):
            x, y = m[c], m[c + "_ref"]
            ok = x.notna() & y.notna() & (y != 0)
            if ok.sum() == 0:
                print(f"  {c:<16} khong co du lieu de doi chieu")
                continue
            d = ((x[ok] - y[ok]).abs() / y[ok].abs()).median() * 100
            print(f"  {c:<16} lech tuong doi trung vi = {d:6.2f}%  ({int(ok.sum())} dong)"
                  + ("   <-- LECH, xem --spread-mode / cach build_intraday tinh" if d > 2 else ""))
    except Exception as e:
        print(f"[CANH BAO] Khong doi chieu duoc: {e}", file=sys.stderr)


def fmt(x, nd=2):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:,.{nd}f}"


def compare(a, b, exp):
    a, b = a.dropna(), b.dropna()
    r = {"n_vn30": len(a), "n_control": len(b), "vn30_mean": a.mean() if len(a) else np.nan,
         "control_mean": b.mean() if len(b) else np.nan,
         "vn30_median": a.median() if len(a) else np.nan,
         "control_median": b.median() if len(b) else np.nan, "p_value": np.nan}
    for s in ("mean", "median"):
        d = r[f"control_{s}"] - r[f"vn30_{s}"]
        base = r[f"vn30_{s}"]
        r[f"diff_{s}"] = d
        r[f"diff_{s}_pct"] = d / base * 100 if base == base and base != 0 else np.nan
    if mannwhitneyu is not None and len(a) >= 3 and len(b) >= 3:
        try:
            r["p_value"] = float(mannwhitneyu(a, b, alternative="two-sided").pvalue)
        except Exception:
            pass
    d = r["diff_median"]
    r["dung_huong"] = None if d != d else bool(d > 0 if exp == "cao" else d < 0)
    return r


def print_table(title, key, res):
    print(f"\n{title}")
    h = f"{'Chỉ số':<14}| {'VN30':>12} | {'Đối chứng':>12} | {'Chênh lệch (ĐC - VN30)':<28}| p (MWU)"
    print(h)
    print("-" * len(h))
    for col, name, _, _, nd in INDICATORS:
        r = res[col]
        d, p = r[f"diff_{key}"], r[f"diff_{key}_pct"]
        dt = f"{d:+,.{nd}f} ({p:+.0f}%)" if d == d and p == p else fmt(d, nd)
        pt = "n/a" if r["p_value"] != r["p_value"] else f"{r['p_value']:.3g}"
        print(f"{name:<14}| {fmt(r['vn30_' + key], nd):>12} | {fmt(r['control_' + key], nd):>12} | {dt:<28}| {pt}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dates", default=None, help="vd 2026-11-17,2026-11-19 (mac dinh: cac ngay FULL, bo 27/11)")
    ap.add_argument("--n-control", type=int, default=45)
    ap.add_argument("--mode", choices=["stratified", "random"], default="stratified")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--only-symbols", default=None,
                    help="file .txt gioi han ung vien doi chung (vd chi ma HOSE, vi tick() cua project la tick HOSE)")
    ap.add_argument("--min-valid-minutes", type=int, default=30)
    ap.add_argument("--min-days", type=int, default=3)
    ap.add_argument("--spread-mode", choices=["mean", "last"], default="mean",
                    help="spread phut = TB cac snapshot hop le (mean) hoac snapshot cuoi phut (last)")
    ap.add_argument("--position", type=float, default=1e10)
    ap.add_argument("--participation", type=float, default=0.10)
    a = ap.parse_args()

    vn30 = load_vn30()
    print(f"Buoc 1: {len(vn30)} ma VN30 tu vn30.txt")
    day_dirs = pick_days(a)
    print(f"Ngay dung ({len(day_dirs)}): {list(day_dirs)}")

    stats = Counter()
    rows = []
    for day, d in day_dirs.items():
        rows += process_day(day, d, stats, a.spread_mode, a.min_valid_minutes)
    daily = pd.DataFrame(rows)
    if daily.empty:
        sys.exit("Khong doc duoc du lieu.")
    daily = daily.sort_values(["symbol", "day"]).reset_index(drop=True)
    universe = set(daily["symbol"])
    print(f"Buoc 2: {len(universe)} ma duy nhat da quet")
    miss = sorted(vn30 - universe)
    if miss:
        print(f"  [CANH BAO] VN30 thieu du lieu: {miss}", file=sys.stderr)

    # ADV mo rong + Days-to-Liquidate (giong compute_metrics)
    daily["adv_bn"] = daily.groupby("symbol")["value_day_bn"].transform(lambda s: s.expanding().mean())
    daily["dtl_days"] = np.where(daily["adv_bn"] > 0,
                                 a.position / (a.participation * daily["adv_bn"] * 1e9), np.nan)
    consistency_check(daily, vn30)

    # Buoc 3-4: nhom doi chung
    ok_days = daily[daily["spread_bps_med"].notna()].groupby("symbol")["day"].nunique()
    mval = daily.groupby("symbol")["value_day_bn"].mean()
    allowed = None
    if a.only_symbols:
        allowed = {s.strip().upper() for s in Path(a.only_symbols).read_text(encoding="utf-8").split()}
    cand = sorted(s for s in universe - vn30
                  if ok_days.get(s, 0) >= a.min_days and mval.get(s, 0) > 0
                  and (allowed is None or s in allowed))
    print(f"Buoc 3: {len(cand)} ma ngoai VN30 du dieu kien (>= {a.min_days} ngay co >= "
          f"{a.min_valid_minutes} phut quote hop le)")
    if len(cand) < 10:
        sys.exit("Qua it ma doi chung, thu giam --min-days / --min-valid-minutes.")
    rng = random.Random(a.seed)
    n = max(3, min(a.n_control, len(cand)))
    ranked = sorted(cand, key=lambda s: -mval[s])
    stratum = {}
    if a.mode == "random":
        picked = sorted(rng.sample(cand, n))
        rk = sorted(picked, key=lambda s: -mval[s])
        for nm, ch in zip(STRATA, np.array_split(rk, 3)):
            stratum.update({str(s): nm for s in ch})
    else:
        picked = []
        for nm, ch in zip(STRATA, np.array_split(ranked, 3)):
            ch = [str(s) for s in ch]
            take = sorted(rng.sample(ch, min(n // 3, len(ch))))
            stratum.update({s: nm for s in take})
            picked += take
    control = sorted(picked)
    print(f"Buoc 4: chon {len(control)} ma doi chung (mode={a.mode}, seed={a.seed})")

    # Buoc 5: Composite theo pool VN30
    d = daily[daily["symbol"].isin(vn30 | set(control))].copy()
    pool = d[d["symbol"].isin(vn30)]
    sv = {k: sorted(pool[c].dropna()) for k, c in COMP.items()}

    def comp(r):
        sc = {}
        for k, c in COMP.items():
            if pd.notna(r[c]) and sv[k]:
                p = prank(sv[k], r[c])
                sc[k] = p if k == "depth" else 1 - p
        return 100 * sum(W[k] * v for k, v in sc.items()) / sum(W[k] for k in sc) if sc else np.nan

    d["composite"] = d.apply(comp, axis=1)
    d["group"] = np.where(d["symbol"].isin(vn30), "VN30", "CONTROL")
    sv["composite"] = sorted(d.loc[d["group"] == "VN30", "composite"].dropna())

    cols = [c for c, *_ in INDICATORS]
    sym = d.groupby("symbol")[cols + ["value_day_bn"]].mean()
    sym["group"] = ["VN30" if s in vn30 else "CONTROL" for s in sym.index]
    sym["control_stratum"] = [stratum.get(s, "") for s in sym.index]
    vn, ct = sym[sym["group"] == "VN30"], sym[sym["group"] == "CONTROL"]
    print(f"\nKiem tra nhanh: GTGD/ngay trung vi VN30 = {vn['value_day_bn'].median():,.1f} tỷ; "
          f"doi chung = {ct['value_day_bn'].median():,.1f} tỷ")

    # Buoc 6: so sanh
    subsets = {"ALL": ct, **{s: ct[ct["control_stratum"] == s] for s in STRATA if (ct["control_stratum"] == s).any()}}
    res_sub = {k: {c: compare(vn[c], sub[c], exp) for c, _, _, exp, _ in INDICATORS} for k, sub in subsets.items()}
    res = res_sub["ALL"]
    print(f"\n=== KET QUA (VN30 n={len(vn)}, Doi chung n={len(ct)}, {len(day_dirs)} ngay FULL) ===")
    print_table("Bảng 1 - Trung bình (mỗi mã: TB qua các ngày)", "mean", res)
    print_table("Bảng 2 - Trung vị", "median", res)
    print("\nBảng 3 - Trung vị theo tầng thanh khoản của nhóm đối chứng")
    h3 = f"{'Nhóm':<22}" + "".join(f"| {n_:>13} " for _, n_, *_ in INDICATORS)
    print(h3)
    print("-" * len(h3))
    print(f"{'VN30':<22}" + "".join(f"| {fmt(res[c]['vn30_median'], nd):>13} " for c, *_, nd in INDICATORS))
    for st, lab in zip(STRATA, ["ĐC - thanh khoản cao", "ĐC - thanh khoản TB", "ĐC - thanh khoản thấp"]):
        if st in res_sub:
            print(f"{lab:<22}" + "".join(f"| {fmt(res_sub[st][c]['control_median'], nd):>13} "
                                          for c, *_, nd in INDICATORS))

    # Ty le canh bao theo nguong cua VN30 (giong quy tac flags trong compute_metrics)
    rules = [("spread>p90 VN30", "spread_bps_med", ">", 0.9, "spread_bps_med"),
             ("depth<p10 VN30", "depth3_val_bn", "<", 0.1, "depth3_val_bn"),
             ("amihud>p90 VN30", "amihud_5m", ">", 0.9, "amihud_5m"),
             ("dtl>p90 VN30", "dtl_days", ">", 0.9, "dtl_days"),
             ("composite<p10 VN30", "composite", "<", 0.1, "composite")]
    key_of = {"spread_bps_med": "spread", "depth3_val_bn": "depth", "amihud_5m": "amihud",
              "dtl_days": "dtl", "composite": "composite"}
    alert_rows = []
    print("\nBảng 4 - Tỷ lệ (mã x ngày) kích hoạt cảnh báo theo ngưỡng phân vị của VN30")
    print(f"{'Cảnh báo':<22}| {'VN30':>8} | {'Đối chứng':>10}")
    print("-" * 46)
    for name, col, op, q, _ in rules:
        if not sv[key_of[col]]:
            continue
        th = quant(sv[key_of[col]], q)
        out_ = {}
        for g in ("VN30", "CONTROL"):
            x = d.loc[d["group"] == g, col].dropna()
            out_[g] = float(((x > th) if op == ">" else (x < th)).mean() * 100) if len(x) else np.nan
        print(f"{name:<22}| {fmt(out_['VN30'], 1):>7}% | {fmt(out_['CONTROL'], 1):>9}%")
        alert_rows.append({"canh_bao": name, "nguong": th, "vn30_pct": out_["VN30"], "control_pct": out_["CONTROL"]})

    print("\nĐối chiếu kỳ vọng (nhóm đối chứng so với VN30, theo trung vị):")
    for c, name, _, exp, _ in INDICATORS:
        ok = res[c]["dung_huong"]
        print(f"  {name:<14} kỳ vọng {exp:<5} -> {'ĐÚNG' if ok else 'KHÔNG ĐÚNG' if ok is not None else 'n/a'}")

    # Buoc 7: luu file
    try:
        OUT.mkdir(exist_ok=True)
        recs = []
        for sub, rd in res_sub.items():
            for c, name, unit, exp, _ in INDICATORS:
                r = rd[c]
                recs.append({"control_subgroup": sub, "chi_so": name, "don_vi": unit, **{k: r[k] for k in (
                    "vn30_mean", "control_mean", "diff_mean", "diff_mean_pct", "vn30_median", "control_median",
                    "diff_median", "diff_median_pct", "n_vn30", "n_control")},
                    "mann_whitney_p": r["p_value"], "ky_vong_control_so_voi_vn30": exp,
                    "dung_huong_theo_trung_vi": r["dung_huong"]})
        f1, f2, f3 = (OUT / "validation_control_group.csv", OUT / "validation_control_group_alerts.csv",
                      OUT / "validation_control_group_symbols.csv")
        pd.DataFrame(recs).to_csv(f1, index=False, encoding="utf-8-sig")
        pd.DataFrame(alert_rows).to_csv(f2, index=False, encoding="utf-8-sig")
        sym.reset_index().to_csv(f3, index=False, encoding="utf-8-sig")
        print(f"\nDa luu:\n  {f1}\n  {f2}\n  {f3}")
    except Exception as e:
        sys.exit(f"Loi khi ghi file: {e}")
    if stats:
        print("\nDong bi bo qua / loi:", dict(stats))


if __name__ == "__main__":
    main()