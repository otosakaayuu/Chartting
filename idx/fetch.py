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


def us_caps():
    """Harga dan market cap saham AS (di atas $1 miliar) untuk pair saham di venue crypto."""
    q = yf.EquityQuery("and", [yf.EquityQuery("eq", ["region", "us"]),
                               yf.EquityQuery("gt", ["intradaymarketcap", 1_000_000_000])])
    out, offset = {}, 0
    while offset < 8000:
        res = yf.screen(q, offset=offset, size=250, sortField="intradaymarketcap", sortAsc=False)
        rows = res.get("quotes", [])
        for r in rows:
            price, cap = r.get("regularMarketPrice"), r.get("marketCap")
            if price and cap:
                out[r["symbol"].replace("-", ".")] = [price, cap]
        offset += len(rows)
        if not rows or offset >= res.get("total", 0):
            break
        time.sleep(1)
    return out


COMMODITIES = {"XAU": "GC=F", "BRENTOIL": "BZ=F", "XAG": "SI=F", "NATGAS": "NG=F", "COPPER": "HG=F"}
FX_UTAMA = ["EURUSD", "USDJPY", "GBPUSD"]
FX_LAIN = ["AUDUSD", "USDCAD", "USDCHF", "EURJPY", "CHFJPY", "NZDJPY", "CADJPY", "AUDJPY", "EURCHF",
           "EURAUD", "EURNZD", "EURCAD", "EURGBP", "GBPCAD", "GBPAUD", "AUDNZD", "AUDCHF", "AUDCAD"]
JUMLAH_VOLATIL = len(FX_LAIN)  # semua FX, diurutkan dari yang paling volatil


def macro():
    """Komoditas (futures) dan FX harian. FX selain yang utama dipilih menurut ATR 20 hari."""
    symbols = {**COMMODITIES, **{c: c + "=X" for c in FX_UTAMA + FX_LAIN}}
    data = yf.download(list(symbols.values()), period="2y", interval="1d", group_by="ticker",
                       auto_adjust=False, progress=False, threads=True)
    rows = {}
    for code, sym in symbols.items():
        try:
            h = data[sym].dropna(subset=["Open", "High", "Low", "Close"])
        except KeyError:
            continue
        if len(h) < 30:
            continue
        bars = [[f"{t:%Y-%m-%d}", *[round(float(x), 5) for x in (r.Open, r.High, r.Low, r.Close)],
                 int(r.Volume) if r.Volume == r.Volume else 0] for t, r in h.iterrows()]
        (OUT / f"{code}.json").write_text(json.dumps(bars, separators=(",", ":")))
        atr = sum((max(b[2], p[4]) - min(b[3], p[4])) / b[4] for p, b in zip(bars[-21:-1], bars[-20:])) / 20
        rows[code] = dict(code=code, date=bars[-1][0], close=bars[-1][4],
                          chg=round((bars[-1][4] / bars[-2][4] - 1) * 100, 2), atr=round(atr * 100, 2),
                          w1=round((bars[-1][4] / bars[-6][4] - 1) * 100, 2),
                          m1=round((bars[-1][4] / bars[-22][4] - 1) * 100, 2))
    volatil = sorted((c for c in FX_LAIN if c in rows), key=lambda c: -rows[c]["atr"])[:JUMLAH_VOLATIL]
    urutan = [c for c in [*COMMODITIES, *FX_UTAMA] if c in rows] + volatil
    if urutan:
        (OUT / "macro.json").write_text(json.dumps([rows[c] for c in urutan], separators=(",", ":")))
    print("FX & komoditas:", ", ".join(urutan))


def main():
    OUT.mkdir(exist_ok=True)
    try:
        macro()
    except Exception as e:
        print("FX & komoditas gagal:", e)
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
            vals = [b[4] * b[5] for b in bars[-21:]]
            prior = vals[:-1] or vals
            base = sum(prior) / len(prior)
            ma20 = sum(b[4] for b in bars[-20:]) / len(bars[-20:])
            summary.append(dict(code=code, date=last[0], close=last[4],
                                chg=round((last[4] / prev[4] - 1) * 100, 2) if prev[4] else 0,
                                value=round(vals[-1]), volume=last[5], mcap=CAPS.get(code),
                                adtv=round(sum(vals[-20:]) / len(vals[-20:])),
                                surge=round(vals[-1] / base, 2) if base else 0, up=last[4] > ma20))
        print(f"{min(i + 100, len(names))}/{len(names)}", flush=True)
        time.sleep(2)
    if len(summary) < len(names) * 0.8:
        raise SystemExit(f"Hanya {len(summary)} dari {len(names)} berhasil, data lama dibiarkan.")
    try:
        us = us_caps()
        (OUT / "us.json").write_text(json.dumps(us, separators=(",", ":")))
        print("saham AS:", len(us))
    except Exception as e:
        print("market cap saham AS gagal:", e)
    web = websites(names)
    (OUT / "web.json").write_text(json.dumps(web))
    for s in summary:
        s["web"] = web.get(s["code"], "")
    print("logo:", sum(1 for s in summary if s["web"]), "situs")
    (OUT / "list.json").write_text(json.dumps(summary, separators=(",", ":")))
    print("selesai:", len(summary), "kode")


if __name__ == "__main__":
    main()
