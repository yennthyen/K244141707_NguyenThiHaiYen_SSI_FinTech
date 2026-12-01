"""So sanh 2 project doc lap cung thu luong SSI, phien chieu 13:00-14:30, 30 ma VN30.
So sanh snapshot hop le cuoi moi phut (gop theo phut vi tan suat ghi khac nhau), cong them
total_volume cuoi ngay va room cuoi ngay.
  & $py compare_quote.py [ngay]     mac dinh 2026-11-23
Ban cu: data/_archive/<ngay>_partial   Ban moi: data/raw/<ngay>
"""
import csv
import statistics as stt
import sys
from collections import defaultdict
from common import RAW, ARCHIVE, OUT, load_vn30, files_of, quote_minutes, trade_minutes, room_last

day = sys.argv[1] if len(sys.argv) > 1 else "2026-11-23"
old_dir, new_dir = ARCHIVE / f"{day}_partial", RAW / day
for p in (old_dir, new_dir):
    if not files_of(p, "quote"):
        sys.exit(f"Khong thay quote*.jsonl trong {p}")
vn30 = load_vn30()


def pm_only(agg):
    return {k: v for k, v in agg.items() if k[1] >= "13:00" and v["last"]}


old = pm_only(quote_minutes(files_of(old_dir, "quote"), vn30))
new = pm_only(quote_minutes(files_of(new_dir, "quote"), vn30))

rows, tot = [], defaultdict(int)
for sym in sorted(vn30):
    mo = {hm for s, hm in old if s == sym}
    mn = {hm for s, hm in new if s == sym}
    both = sorted(mo & mn)
    c = defaultdict(int)
    dsp, dob, ob_o, ob_n = [], [], [], []
    for hm in both:
        a, b = old[(sym, hm)]["last"], new[(sym, hm)]["last"]
        tk = max(1, round(a["spread_bps"] and (a["ask"] - a["bid"]) / a["spread_ticks"]))
        c["eq_bid"] += a["bid"] == b["bid"]
        c["eq_ask"] += a["ask"] == b["ask"]
        c["eq_d3"] += (a["depth3_bid"], a["depth3_ask"]) == (b["depth3_bid"], b["depth3_ask"])
        c["near"] += abs(a["bid"] - b["bid"]) <= tk and abs(a["ask"] - b["ask"]) <= tk
        dsp.append(abs(a["spread_ticks"] - b["spread_ticks"]))
        if a["obi3"] is not None and b["obi3"] is not None:
            dob.append(abs(a["obi3"] - b["obi3"]))
            ob_o.append(a["obi3"]); ob_n.append(b["obi3"])
    n = len(both)
    corr = ""
    if len(ob_o) > 2 and len(set(ob_o)) > 1 and len(set(ob_n)) > 1:
        corr = round(stt.correlation(ob_o, ob_n), 4)
    pct = lambda k: round(100 * c[k] / n, 2) if n else ""
    rows.append([sym, len(mo), len(mn), n, pct("eq_bid"), pct("eq_ask"), pct("eq_d3"), pct("near"),
                 round(stt.median(dsp), 3) if dsp else "", round(stt.mean(dob), 4) if dob else "", corr])
    tot["n"] += n
    for k in c:
        tot[k] += c[k]

hdr = ["symbol", "phut_cu", "phut_moi", "phut_chung", "%bid_bang", "%ask_bang", "%depth3_bang",
       "%trong_1_buoc_gia", "med|d_spread_ticks|", "mean|d_OBI|", "corr_OBI"]
with open(OUT / f"compare_quote_{day}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(hdr)
    w.writerows(rows)

print(f"=== QUOTE {day} 13:00-14:30, snapshot cuoi phut ===")
print(" | ".join(hdr))
for r in rows:
    print(" | ".join(str(x) for x in r))
if tot["n"]:
    p = lambda k: round(100 * tot[k] / tot["n"], 2)
    print(f"GOP: {tot['n']} (ma,phut) chung | bid bang {p('eq_bid')}% | ask bang {p('eq_ask')}% | "
          f"depth3 bang {p('eq_d3')}% | trong 1 buoc gia {p('near')}%")

# total_volume cuoi ngay
_, do = trade_minutes(files_of(old_dir, "trade"), vn30)
_, dn = trade_minutes(files_of(new_dir, "trade"), vn30)
print("\n=== total_volume cuoi ngay (cu vs moi) ===")
bad = [(s, do[s]["last_tv"], dn[s]["last_tv"]) for s in sorted(vn30) if s in do and s in dn
       and do[s]["last_tv"] != dn[s]["last_tv"]]
print(f"{sum(1 for s in vn30 if s in do and s in dn)} ma so sanh duoc, {len(bad)} ma khac nhau")
for s, a, b in bad:
    print(f"  {s}: cu {a} | moi {b} | chenh {b - a}")

# room cuoi ngay
ro, rn = room_last(files_of(old_dir, "room"), vn30), room_last(files_of(new_dir, "room"), vn30)
print("\n=== room cuoi ngay: mua/ban rong khoi ngoai (VND) ===")
diff = []
for s in sorted(vn30):
    if s in ro and s in rn:
        a = ro[s]["buy_value"] - ro[s]["sell_value"]
        b = rn[s]["buy_value"] - rn[s]["sell_value"]
        if a != b:
            diff.append((s, ro[s]["trading_time"][11:], rn[s]["trading_time"][11:], a, b))
print(f"{len(diff)} ma khac nhau (khac thoi diem snapshot cuoi co the gay chenh)")
for s, ta, tb, a, b in diff:
    print(f"  {s}: cu {a} ({ta}) | moi {b} ({tb})")