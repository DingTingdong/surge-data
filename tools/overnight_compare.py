"""Archive public regular-session prices for the overnight comparison."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path

from urllib.request import urlopen


SEALED = Path("data/overnight_compare_history.sealed")
PAPER_START = "2026-12-28"
PRODUCTS = set("TMF M1F E4F TE ZEF TF ZFF XIF SOF BTF GTF G2F TJF UDF SPF UNF SXF F1F MTX TX CCF CDF NYF SRF".split())
ARCHIVE = Path("data/overnight_compare_daily.json")
BASE = Path("docs/overnight.json")
URL = "https://openapi.taifex.com.tw/v1/DailyMarketReportFut"
FOREIGN = {"TJF", "UDF", "SPF", "UNF", "SXF", "F1F"}


def save(path, value):
    content = json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        temporary = path.with_suffix(".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)


def positive(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def snapshot(rows, codes, today):
    days = {dt.datetime.strptime(r["Date"], "%Y%m%d").date().isoformat() for r in rows}
    if len(days) != 1 or max(days) > today:
        raise ValueError("Unexpected TAIFEX snapshot date")
    date = days.pop()
    quotes = {}
    for row in rows:
        code, contract = row["Contract"], row["ContractMonth(Week)"].strip()
        if code not in codes or row["TradingSession"] != "一般" or not (contract.isdigit() and len(contract)==6):
            continue
        volume = positive(row["Volume"])
        opening = positive(row["Open"]) if volume else None
        closing = positive(row["Last"]) if volume else None
        product = quotes.setdefault(code, {})
        if contract in product and product[contract] != [opening, closing]:
            raise ValueError("Conflicting daily contract quote")
        product[contract] = [opening, closing]
    if not any(p[1] for p in quotes.get("TMF", {}).values()):
        raise ValueError("Missing traded benchmark contracts")
    return date, quotes


def select_contract(code, day, standard, quotes):
    if code not in FOREIGN:
        return standard
    date = dt.date.fromisoformat(day)
    if date.day >= 15:
        date = (date.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    threshold = date.strftime("%Y%m")
    return min((month for month in quotes if month >= threshold), default="")


def paper_rows(history, archives, base, decisions):
    rows = []
    closed = {r["d"]: r for r in base["log"] if r["a"] == "進場" and r["x"] >= history["paper_start"]}
    scheduled = {r["d"]: r for r in base["cal"] if r["a"] == "進場" and r["d"] >= history["paper_start"]}
    for day, signal in sorted((scheduled | decisions | closed).items()):
        for code in history["products"]:
            day_quotes = archives.get(day, {}).get(code, {})
            contract = select_contract(code, day, signal["c"], day_quotes)
            buy = day_quotes.get(contract, [None,None])[1]
            sell = archives.get(signal["x"], {}).get(code, {}).get(contract, [None,None])[0] if day in closed else None
            state = "complete" if buy is not None and sell is not None else "waiting"
            if (day in archives and buy is None) or (day in closed and signal["x"] in archives and sell is None):
                state = "no_price"
            net = None
            if state == "complete":
                ratio = sell / buy
                net = round((ratio-1)*10000-6-.2*(1+ratio), 2)
            rows.append([code,day,signal["x"],contract,buy,sell,net,state])
    return rows



def storage():
    return json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else {"quotes": {}, "decisions": {}}


def embed_comparison(html, password):
    if not SEALED.exists():
        return html
    from strategy_snapshot import read_sealed

    history = read_sealed(SEALED, password)
    state = storage()
    archives, decisions = state["quotes"], state["decisions"]
    base = json.loads(BASE.read_text())
    summary = {**history, "snapshot": max(archives, default=None),
               "paper": paper_rows(history, archives, base, decisions)}
    encoded = json.dumps(summary, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    marker = "/*OVCOMPARE*/null"
    if html.count(marker) != 1:
        raise ValueError("Overnight comparison slot missing")
    return html.replace(marker, encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, help="Use a saved official response")
    args = parser.parse_args()
    state = storage()
    archives, decisions = state["quotes"], state["decisions"]
    base = json.loads(BASE.read_text())
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()
    if args.snapshot:
        rows = json.loads(args.snapshot.read_text())
    else:
        with urlopen(URL, timeout=20) as response:
            rows = json.load(response)
    day, quotes = snapshot(rows, PRODUCTS, today)
    if day >= PAPER_START and day not in archives:
        archives[day] = quotes
        signal = next((r for r in base["cal"] if r["d"] == day and r["a"] == "進場"), None)
        if signal:
            decisions[day] = signal
        save(ARCHIVE, state)
    print(f"Overnight comparison: observed {day}; latest archived {max(archives, default='none')}")


if __name__ == "__main__":
    main()
