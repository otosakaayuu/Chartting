"""Ambil data harian semua saham IDX dari Yahoo Finance, tulis JSON ke folder out/."""
import json
import os
import time
import urllib.request
from urllib.parse import urlparse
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


def websites(names):
    """Domain situs tiap emiten untuk logo. Yang sudah pernah diambil dipakai ulang."""
    web = {}
    try:
        url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/idx-data/web.json"
        with urllib.request.urlopen(url, timeout=30) as r:
            web = json.load(r)
    except Exception as e:
        print("belum ada web.json lama:", e)
    errors, started = 0, time.time()
    for code in names:
        if code in web or code == "IHSG":
            continue
        if errors >= 10 or time.time() - started > 1200:   # sisanya dilanjutkan run berikutnya
            break
        try:
            info = yf.Ticker(code + ".JK").info
            if not (info.get("longName") or info.get("shortName")):
                raise ValueError("info kosong")
            site = info.get("website") or ""
            web[code] = urlparse(site if "//" in site else "//" + site).netloc
            errors = 0
        except Exception:
            errors += 1
        time.sleep(0.3)
    return web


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
    web = websites(names)
    (OUT / "web.json").write_text(json.dumps(web))
    for s in summary:
        s["web"] = web.get(s["code"], "")
    print("logo:", sum(1 for s in summary if s["web"]), "situs")
    (OUT / "list.json").write_text(json.dumps(summary, separators=(",", ":")))
    print("selesai:", len(summary), "kode")


if __name__ == "__main__":
    main()
