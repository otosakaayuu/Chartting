"""Ambil data harian semua saham IDX dari Yahoo Finance, tulis JSON ke folder out/."""
import json
import time
from pathlib import Path
import yfinance as yf

OUT = Path("out")


CAPS = {}


def codes():
    q = yf.EquityQuery("eq", ["exchange", "JKT"])
    found, offset = [], 0
    while True:
        res = yf.screen(q, offset=offset, size=250, sortField="ticker", sortAsc=True)
        rows = res.get("quotes", [])
        found += [r["symbol"].removesuffix(".JK") for r in rows]
        CAPS.update({r["symbol"].removesuffix(".JK"): r.get("marketCap") for r in rows})
        offset += len(rows)
        if not rows or offset >= res.get("total", 0):
            return sorted(set(found))


def main():
    OUT.mkdir(exist_ok=True)
    names = codes()
    if not names:
        raise SystemExit("Daftar saham kosong, data lama dibiarkan.")
    names = ["IHSG"] + names
    summary = []
    for i in range(0, len(names), 100):
        part = names[i:i + 100]
        symbols = ["^JKSE" if c == "IHSG" else c + ".JK" for c in part]
        data = yf.download(symbols, period="2y", interval="1d", group_by="ticker",
                           auto_adjust=False, progress=False, threads=True)
        for code, sym in zip(part, symbols):
            try:
                h = data[sym].dropna(subset=["Open", "High", "Low", "Close"])
            except KeyError:
                continue
            if h.empty:
                continue
            bars = [[f"{t:%Y-%m-%d}", round(float(r.Open), 2), round(float(r.High), 2), round(float(r.Low), 2),
                     round(float(r.Close), 2), int(r.Volume) if r.Volume == r.Volume else 0]
                    for t, r in h.iterrows()]
            (OUT / f"{code}.json").write_text(json.dumps(bars, separators=(",", ":")))
            last, prev = bars[-1], bars[-2] if len(bars) > 1 else bars[-1]
            summary.append(dict(code=code, date=last[0], close=last[4],
                                chg=round((last[4] / prev[4] - 1) * 100, 2) if prev[4] else 0,
                                value=round(last[4] * last[5]), volume=last[5], mcap=CAPS.get(code)))
        print(f"{min(i + 100, len(names))}/{len(names)}", flush=True)
        time.sleep(2)
    if len(summary) < len(names) * 0.8:
        raise SystemExit(f"Hanya {len(summary)} dari {len(names)} berhasil, data lama dibiarkan.")
    (OUT / "list.json").write_text(json.dumps(summary, separators=(",", ":")))
    print("selesai:", len(summary), "kode")


if __name__ == "__main__":
    main()
