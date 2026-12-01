"""Tao vn30.txt tu du lieu ban dau (project ghi dung 30 ma VN30).
Khong doan ro VN30 tu tri nho: lay dung 30 ma ma recorder da subscribe.
Cach dung:  & $py make_vn30.py
"""
import sys
from common import RAW, VN30_FILE, SYM_RE, files_of


def symbols_in_day(day_dir):
    s = set()
    for fp in files_of(day_dir, "quote"):
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                m = SYM_RE.search(line)
                if m:
                    s.add(m.group(1))
    return s


days = sorted(p for p in RAW.iterdir() if p.is_dir() and files_of(p, "quote"))
sets = {p.name: symbols_in_day(p) for p in days}
for d, s in sets.items():
    print(f"{d}: {len(s)} ma")

base = {d: s for d, s in sets.items() if len(s) == 30}
if not base:
    sys.exit("Khong ngay nao co dung 30 ma. Dung lai, kiem tra du lieu.")
ref_day = sorted(base)[0]
vn30 = base[ref_day]
diff = [d for d, s in base.items() if s != vn30]
if diff:
    sys.exit(f"Cac ngay 30 ma khong trung nhau: {diff}. Kiem tra thu cong.")
for d, s in sets.items():
    miss = vn30 - s
    if miss:
        print(f"CANH BAO {d}: thieu {sorted(miss)}")
VN30_FILE.write_text("# 30 ma recorder subscribe (lay tu %s)\n%s\n" % (ref_day, "\n".join(sorted(vn30))),
                     encoding="utf-8")
print(f"Da ghi {VN30_FILE.name}: {len(vn30)} ma: {' '.join(sorted(vn30))}")
print("Hay doi chieu danh sach nay voi ro VN30 hien hanh truoc khi dung cho bao cao.")