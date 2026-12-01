"""Ghi du lieu streaming SSI (VN30 + chi so) ra JSONL, tu dong ket noi lai.

Chay:   python recorder.py            # tu cho den 08:55, nghi trua, tu chay lai 12:55, dung 14:50 (gio VN, T2-T6)
Thu:    python recorder.py --smoke 60 # ghi 60 giay, in mau tin nhan de kiem tra truong du lieu

Ghi chu thiet ke (sau su co 16/11: phien chieu khong chay):
- Hai cua so giao dich rieng (sang / chieu). Giua hai cua so recorder NGAT ket noi roi dang nhap + dang ky lai
  luc 12:55, khong giu mot ket noi "chet" xuyen trua.
- Khong cho may ngu khi dang chay (Windows), ghi log ra logs/recorder.log, ghi su kien "alive" moi phut
  va "loop_gap" khi vong lap bi dung >30 giay (may ngu / treo) de phan biet ngu may voi crash.
- Chi dem tin quote/trade de xac dinh "stale" (tin room va ack khong tinh), va khong coi im lang truoc 13:00 la stale.
- Moi buoc ket noi co timeout; tien trinh tu bat ngoai le va ket noi lai, khong thoat.
- Luong SSI day ca ~400 ma du chi dang ky 30 ma: chi giu VN30 + chi so (dem so tin bi bo trong su kien "alive").
"""
import argparse, asyncio, logging, os, sys
from collections import Counter
from datetime import datetime, time as dtime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from ssi_sdk import AsyncAuth, AsyncData, AsyncStream

from common import dumps, make_config, now, to_dict

# Hai cua so ghi (gio VN). Ket noi chi duoc giu trong cua so.
WINDOWS = [(dtime(8, 55), dtime(11, 35)), (dtime(12, 55), dtime(14, 50))]
CONT = [(dtime(9, 15), dtime(11, 30)), (dtime(13, 0), dtime(14, 30))]  # khop lenh lien tuc
INDICES = ["VNINDEX", "VN30"]
FILE_OF = {  # ten lop tin nhan -> ten file
    "TradeMessage": "trade", "QuoteMessage": "quote", "ForeignRoomMessage": "room",
    "IndexTickMessage": "index", "IntervalMessage": "ohlcv", "PutMessage": "put",
    "MarketStatusMessage": "status", "MarketFlagMessage": "status", "IndexSummaryMessage": "index_summary",
}
PER_SYMBOL = {"TradeMessage", "QuoteMessage", "ForeignRoomMessage"}  # loc theo danh sach ma
MARKET_MSGS = {"TradeMessage", "QuoteMessage"}  # chi hai loai nay chung to luong du lieu dang song
STALE_SECONDS = 180
LOOP_GAP_SECONDS = 30   # watchdog ngu 5s; neu cach >30s => may ngu hoac tien trinh bi dung
STEP_TIMEOUT = 60       # timeout cho tung buoc ket noi
ALIVE_EVERY = 60
log = logging.getLogger("recorder")


class Writer:
    def __init__(self, root: Path):
        self.root, self.fh, self.counts = root, {}, Counter()

    def write(self, kind: str, rec: dict):
        day = rec["recv_ts"][:10]
        key = (day, kind)
        if key not in self.fh:
            d = self.root / day
            d.mkdir(parents=True, exist_ok=True)
            self.fh[key] = open(d / f"{kind}.jsonl", "a", encoding="utf-8")
        self.fh[key].write(dumps(rec) + "\n")
        self.counts[kind] += 1

    def event(self, event: str, **kw):
        self.write("events", {"recv_ts": now().isoformat(timespec="milliseconds"), "event": event, **kw})

    def flush(self):
        for f in self.fh.values():
            f.flush()

    def close(self):
        for f in self.fh.values():
            f.close()
        self.fh.clear()


# ---------------------------------------------------------------- lich phien
def in_window(t: datetime) -> bool:
    return t.weekday() < 5 and any(a <= t.time() <= b for a, b in WINDOWS)


def in_continuous(t: datetime) -> bool:
    return t.weekday() < 5 and any(a <= t.time() <= b for a, b in CONT)


def cont_start(t: datetime):
    """Thoi diem bat dau cua dot khop lien tuc dang dien ra (hoac None)."""
    if t.weekday() >= 5:
        return None
    for a, b in CONT:
        if a <= t.time() <= b:
            return datetime.combine(t.date(), a, tzinfo=t.tzinfo)
    return None


def next_open(t: datetime) -> datetime:
    """Thoi diem bat dau cua cua so ke tiep (> t)."""
    d = t.date()
    for _ in range(8):
        if d.weekday() < 5:
            for a, _b in WINDOWS:
                n = datetime.combine(d, a, tzinfo=t.tzinfo)
                if n > t:
                    return n
        d += timedelta(days=1)
    raise RuntimeError("khong tim duoc cua so ke tiep")


def keep_awake():
    """Windows: bao he thong khong ngu khi recorder dang chay."""
    if os.name != "nt":
        return False
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))


def setup_logging():
    Path("logs").mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in (logging.StreamHandler(sys.stdout),
              RotatingFileHandler("logs/recorder.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")):
        h.setFormatter(fmt)
        root.addHandler(h)


async def get_symbols(auth) -> list[str]:
    env = os.getenv("SYMBOLS", "").strip()
    if env:
        return [s.strip().upper() for s in env.split(",") if s.strip()]
    async with AsyncData(auth) as data:
        info = await data.market_data.get_securities_info_by_index("VN30")
    syms = sorted({i.symbol for i in info})
    log.info("VN30 constituents (%d): %s", len(syms), ",".join(syms))
    return syms


async def step(coro, name: str, timeout: int = STEP_TIMEOUT):
    try:
        return await asyncio.wait_for(coro, timeout)
    except asyncio.TimeoutError:
        raise TimeoutError(f"qua {timeout}s o buoc: {name}") from None


async def run_session(cfg, w: Writer, state: dict, smoke_until=None) -> str:
    async with AsyncAuth(cfg) as auth:
        await step(auth.authenticate(), "authenticate")  # market data: khong can OTP
        symbols = await step(get_symbols(auth), "get_symbols")
        keep = set(symbols)
        (w.root / "_meta").mkdir(parents=True, exist_ok=True)
        with open(w.root / "_meta" / f"symbols_{now():%Y-%m-%d}.txt", "w") as f:
            f.write("\n".join(symbols))

        state.update(last_mkt=now(), dropped=0, kept=0)

        def on_data(msg):
            t = now()
            name = type(msg).__name__
            if name == "HeartbeatMessage":
                return
            if name in MARKET_MSGS:
                state["last_mkt"] = t  # luong song, ke ca ma bi loc
            if name in PER_SYMBOL and getattr(msg, "symbol", None) not in keep:
                state["dropped"] += 1
                return
            rec = {"recv_ts": t.isoformat(timespec="milliseconds"), "msg": name, **to_dict(msg)}
            w.write(FILE_OF.get(name, "other"), rec)
            state["kept"] += 1
            state.setdefault("sample", {}).setdefault(name, rec)

        async with AsyncStream(auth) as stream:
            s = stream.streaming
            s.on_data = on_data
            await step(s.connect(), "connect")
            for i in range(0, len(symbols), 10):  # chia lo, tranh gui don dap
                await step(s.subscribe_symbol(symbols[i:i + 10]), "subscribe_symbol")
                await asyncio.sleep(0.5)
            await step(s.subscribe_index(INDICES), "subscribe_index")
            w.event("subscribed", n=len(symbols))
            log.info("Da subscribe %d ma + %s", len(symbols), INDICES)

            async def watchdog() -> str:
                prev, last_alive = now(), now()
                while True:
                    await asyncio.sleep(5)
                    t = now()
                    gap = (t - prev).total_seconds()
                    prev = t
                    if gap > LOOP_GAP_SECONDS:  # may ngu / tien trinh bi dung
                        w.event("loop_gap", seconds=round(gap))
                        log.warning("Vong lap bi dung %.0fs (may ngu?)", gap)
                    if smoke_until and t >= smoke_until:
                        return "smoke_done"
                    if not smoke_until and not in_window(t):
                        return "closed"
                    if (t - last_alive).total_seconds() >= ALIVE_EVERY:
                        last_alive = t
                        w.event("alive", kept=state["kept"], dropped=state["dropped"],
                                last_mkt=state["last_mkt"].isoformat(timespec="seconds"))
                    cs = cont_start(t)
                    if cs is not None:
                        ref = max(state["last_mkt"], cs)  # im lang truoc gio khop khong tinh la stale
                        if (t - ref).total_seconds() > STALE_SECONDS:
                            return "stale"

            async def flusher():
                while True:
                    await asyncio.sleep(1)
                    w.flush()

            tasks = [asyncio.create_task(x) for x in (s.wait(), watchdog(), flusher())]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t_ in tasks:
                t_.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            reason = "disconnected"
            for t_ in done:
                if t_.cancelled():
                    continue
                if t_.exception():
                    raise t_.exception()
                if isinstance(t_.result(), str):
                    reason = t_.result()
            return reason


async def main(args):
    setup_logging()
    cfg = make_config()
    w = Writer(Path(args.out))
    state: dict = {}
    smoke_until = now() + timedelta(seconds=args.smoke) if args.smoke else None
    log.info("Khoi dong recorder. keep_awake=%s, cua so=%s", keep_awake(),
             [f"{a:%H:%M}-{b:%H:%M}" for a, b in WINDOWS])
    w.event("start")
    backoff = 5
    try:
        while True:
            t = now()
            if not smoke_until and not in_window(t):
                n = next_open(t)
                log.info("Ngoai gio ghi. Cho den %s", n)
                # ngu tung doan <=30s de khong tre gio mo cua so (ban cu ngu toi 300s => co the tre 5 phut)
                await asyncio.sleep(min(30, max(1, (n - t).total_seconds())))
                continue
            try:
                reason = await run_session(cfg, w, state, smoke_until)
                w.event(reason)
                log.warning("Phien ket thuc: %s", reason)
                if reason == "smoke_done":
                    break
                backoff = 5
                await asyncio.sleep(3)  # tranh ket noi dap lien tuc
            except asyncio.CancelledError:
                raise
            except Exception as e:  # mat mang, token het han, timeout, loi API ...
                log.exception("Loi: %s", e)
                w.event("error", detail=repr(e))
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
    finally:
        w.flush(); w.close()
        log.info("Tong so ban ghi: %s", dict(w.counts))
        if args.smoke:
            print("\n=== MAU TIN NHAN (kiem tra don vi gia, so muc gia, mui gio) ===")
            for k, v in state.get("sample", {}).items():
                print(k, dumps(v)[:600])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--smoke", type=int, default=0, help="ghi N giay roi thoat (bo qua khung gio)")
    try:
        asyncio.run(main(ap.parse_args()))
    except KeyboardInterrupt:
        pass
