"""Read existing radar CSVs and compare them with saved official responses."""
import argparse
import csv
from decimal import Decimal
import gzip
import json
from pathlib import Path
import re

FOUR = re.compile(r"[1-9][0-9]{3}\Z")


def csv_rows(file):
    opener = gzip.open if file.suffix == ".gz" else open
    with opener(file, "rt", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def code_ok(code):
    return bool(FOUR.fullmatch(code))


def number(value):
    v = str(value).replace(",", "").strip()
    return None if v in {"", "-", "--", "----", "None", "除權", "除息", "除權息"} else Decimal(v.lstrip("+"))


def compare(official, archive):
    common = official.keys() & archive.keys()
    overlaps = {k: (official[k], archive[k]) for k in common
                if official[k] is not None and archive[k] is not None}
    differences = {k: v for k, v in overlaps.items() if v[0] != v[1]}
    return dict(official=len(official), archive=len(archive), common=len(common),
                comparable=len(overlaps), mismatches=len(differences),
                extra=sorted(official.keys() - archive.keys()), absent=sorted(archive.keys() - official.keys()),
                archived_null=sorted(k for k in common if archive[k] is None and official[k] is not None),
                official_null=sum(v is None for v in official.values()),
                examples={k: differences[k] for k in sorted(differences)[:10]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    data = args.repo / "data"
    raw = lambda name: json.loads((args.raw / name).read_bytes())
    revenue = {r["code"]: number(r["rev"]) for r in csv_rows(data/"revenue/2026.csv") if r["ym"]=="2026-11"}
    reports = {}
    official_revenue = {}
    for label in ("twse", "tpex"):
        rows = raw(label+"_revenue")
        assert {r["資料年月"] for r in rows} == {"11511"}
        assert len({r["公司代號"] for r in rows}) == len(rows)
        reports[label+"_revenue_dates"] = sorted({r["出表日期"] for r in rows})
        official_revenue.update({r["公司代號"]: number(r["營業收入-當月營收"]) for r in rows if code_ok(r["公司代號"])})
    reports["revenue"] = compare(official_revenue, revenue)
    for market, label, codefield in (("sii","twse","公司代號"),("otc","tpex","SecuritiesCompanyCode")):
        archive = {r["code"]: number(r["value"]) for r in csv_rows(data/"fin/2026Q3.csv.gz")
                   if (r["market"],r["stmt"],r["field"]) == (market,"is","營業收入")}
        rows = raw(label+"_earnings")
        assert {r.get("年度",r.get("Year")) for r in rows}=={"115"}
        assert {r.get("季別",r.get("Season")) for r in rows}=={"3"}
        reports[label+"_earnings"] = compare({r[codefield]: number(r["營業收入"]) for r in rows if code_ok(r[codefield])}, archive)
    archived = {(r["date"],r["code"]):r for r in csv_rows(data/"chips/2026.csv") if r["market"]=="TPEX"
                and r["date"] in {"2026-12-21","2026-12-22","2026-12-24"}}
    for name, fields in {
        "tpex_institution": {"foreign":"ForeignInvestorsInclude MainlandAreaInvestors-Difference",
                             "dealer":"Dealers-Difference","trust":"SecuritiesInvestmentTrustCompanies-Difference","inst":"TotalDifference"},
        "tpex_margin": {"margin":"MarginPurchaseBalance","short":"ShortSaleBalance"},
    }.items():
        rows = raw(name)
        assert {r["Date"] for r in rows} == {"1151224"}
        lots = Decimal(1000 if name == "tpex_institution" else 1)
        for field, key in fields.items():
            a = {c:number(r[field]) for (day,c),r in archived.items() if day=="2026-12-24" and r[field] != ""}
            x = {r["SecuritiesCompanyCode"]: number(r[key])/lots for r in rows if code_ok(r["SecuritiesCompanyCode"]) and number(r[key]) is not None}
            reports[f"{name}_{field}"] = compare(x,a)
    for day in ("21","22"):
        report = raw("tpex_margin_12"+day)
        table = next(t for t in report["tables"] if "資餘額" in t["fields"])
        for key, field in (("資餘額","margin"), ("券餘額","short")):
            a = {c:number(r[field]) for (date,c),r in archived.items() if date=="2026-12-"+day and r[field]!=""}
            x = {r[0]:number(r[table["fields"].index(key)]) for r in table["data"] if code_ok(r[0])}
            reports[f"{day}_margin_{field}"] = compare(x,a)
    for market, label, key, close in (("TWSE","twse","Code","ClosingPrice"),("TPEX","tpex","SecuritiesCompanyCode","Close")):
        a = {r["code"]:number(r["close"]) for r in csv_rows(data/"prices.csv") if r["date"]=="2026-12-24" and r["market"]==market}
        rows = raw(label+"_quotes")
        reports[label+"_closing_dates"] = sorted({r["Date"] for r in rows})
        x = {r[key]:number(r[close]) for r in rows if code_ok(r[key])}
        reports[label+"_close"] = compare(x,a)
    current = raw("twse_2330_2026")
    reports["sample_k"] = {"count":len(current["data"]), "first":current["data"][0][0],"last":current["data"][-1][0]}
    print(json.dumps(reports, default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
