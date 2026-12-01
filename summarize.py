"""Bao cao chat luong du lieu cua mot ngay: python summarize.py 2026-11-16"""
import json, sys
from collections import Counter, defaultdict
from datetime import datetime, time as dtime
from pathlib import Path

day = sys.argv[1]
root = Path("data/raw") / day
if not root.exists():
    raise SystemExit(f"Khong co {root}")
for f in sorted(root.glob("*.jsonl")):
    n, per, ts, bad = 0, Counter(), [], 0
    last = defaultdict(lambda: None)
    for line in f.open(encoding="utf-8"):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            bad += 1; continue
        n += 1
        per[r.get("symbol", "-")] += 1
        ts.append(datetime.fromisoformat(r["recv_ts"]))
    gap = max(((b - a).total_seconds() for a, b in zip(ts, ts[1:])), default=0)
    print(f"{f.name:22s} {n:8d} dong | {len(per):3d} ma | {ts[0]:%H:%M:%S}-{ts[-1]:%H:%M:%S} | khoang trong lon nhat {gap:.0f}s | loi JSON {bad}")
    if f.stem in ("trade", "quote"):
        big = [(a, b, (b - a).total_seconds()) for a, b in zip(ts, ts[1:]) if (b - a).total_seconds() > 120
               and (dtime(9, 15) <= a.time() <= dtime(11, 30) or dtime(13, 0) <= a.time() <= dtime(14, 30))]
        if big:
            print("   khoang trong >120s trong gio khop lien tuc:", "; ".join(f"{a:%H:%M:%S}->{b:%H:%M:%S}" for a, b, _ in big))
        low = [s for s, c in per.items() if c < 50]
        if low:
            print("   ma it du lieu (<50 dong):", ", ".join(sorted(low)))
ev = root / "events.jsonl"
if ev.exists():
    print("\nSu kien:", dict(Counter(json.loads(l)["event"] for l in ev.open(encoding="utf-8"))))
