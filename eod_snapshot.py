"""Lay du lieu cuoi ngay / lich su bang REST (nhe, co throttle) de doi chieu va backfill.

python eod_snapshot.py                       # hom nay
python eod_snapshot.py --from 2026/09/01 --to 2026/11/12   # backfill ngay
"""
import argparse, asyncio, logging
from pathlib import Path

from ssi_sdk import AsyncAuth, AsyncData

from common import dumps, make_config, now, to_dict

log = logging.getLogger("eod")


async def main(a):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    today = now().strftime("%Y/%m/%d")
    d_from, d_to = a.date_from or today, a.date_to or today
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    async with AsyncAuth(make_config()) as auth:
        await auth.authenticate()
        async with AsyncData(auth) as data:
            md = data.market_data
            info = await md.get_securities_info_by_index("VN30")
            symbols = sorted({i.symbol for i in info})
            summ = await md.get_securities_summary_by_index_historical("VN30", d_from, d_to)
            (out / f"summary_vn30_{d_from.replace('/','')}_{d_to.replace('/','')}.jsonl").write_text(
                "\n".join(dumps(to_dict(x)) for x in summ), encoding="utf-8")
            log.info("summary: %d dong", len(summ))
            for idx in ("VNINDEX", "VN30"):
                ohlc = await md.get_ohlc_1day_historical(idx, f"{d_from} 00:00:00", f"{d_to} 00:00:00", page=1, size=1000)
                (out / f"ohlc1d_{idx}.jsonl").write_text("\n".join(dumps(to_dict(x)) for x in ohlc), encoding="utf-8")
                await asyncio.sleep(0.4)
            for s in symbols:
                ohlc = await md.get_ohlc_1day_historical(s, f"{d_from} 00:00:00", f"{d_to} 00:00:00", page=1, size=1000)
                (out / f"ohlc1d_{s}.jsonl").write_text("\n".join(dumps(to_dict(x)) for x in ohlc), encoding="utf-8")
                log.info("%s: %d nen ngay", s, len(ohlc))
                await asyncio.sleep(0.4)  # ~2.5 req/s


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="date_from"); ap.add_argument("--to", dest="date_to")
    ap.add_argument("--out", default="data/eod")
    asyncio.run(main(ap.parse_args()))
