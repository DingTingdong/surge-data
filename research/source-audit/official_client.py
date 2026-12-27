"""Read-only TWSE / TPEx snapshot client for research and parallel checks."""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from time import monotonic
from urllib.request import Request, urlopen

TWSE = "https://openapi.twse.com.tw/v1"
TPEX = "https://www.tpex.org.tw/openapi/v1"
REVENUE = {"TWSE": TWSE + "/opendata/t187ap05_L", "TPEX": TPEX + "/mopsfin_t187ap05_O"}
EARNINGS = {"TWSE": TWSE + "/opendata/t187ap06_L_ci", "TPEX": TPEX + "/mopsfin_t187ap06_O_ci"}
TPEX_MARGIN = TPEX + "/tpex_mainboard_margin_balance"
TPEX_INST = TPEX + "/tpex_3insti_daily_trading"
CODE = re.compile(r"[1-9][0-9]{3}\Z")
MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])\Z")


class SourceDataError(ValueError):
    """Payload would be unsafe to compare with the requested session or period."""


@dataclass(frozen=True)
class Receipt:
    url: str
    collected_at: datetime
    elapsed_seconds: float
    sha256: str


@dataclass(frozen=True)
class Snapshot:
    receipt: Receipt
    rows: dict


def roc_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{7}", value):
        raise SourceDataError("Invalid ROC calendar date")
    return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:]))


def decimal(value):
    if value is None or str(value).strip() in {"", "-", "--", "----"}:
        return None
    try:
        result = Decimal(str(value).replace(",", "").strip())
    except InvalidOperation as error:
        raise SourceDataError("Unrecognized numeric value") from error
    if not result.is_finite():
        raise SourceDataError("Non-finite numeric value")
    return result


def read_http(url, timeout):
    req = Request(url, headers={"User-Agent": "radar-source-audit/1.0 (research)", "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def fill_blanks(existing, incoming):
    """Return a preview and conflicts; protect any previously recorded nonblank value."""
    result = dict(existing)
    changed = {}
    for key, value in incoming.items():
        if value is None:
            continue
        previous = existing.get(key)
        if previous is None:
            result[key] = value
        elif previous != value:
            changed[key] = (previous, value)
    return result, changed


class OfficialClient:
    def __init__(self, timeout=30, transport=read_http):
        self.timeout = timeout
        self.transport = transport

    def _snapshot(self, url, code_field, check_period, fields, divisor=1):
        started = monotonic()
        raw = self.transport(url, self.timeout)
        collected = datetime.now(timezone.utc)
        try:
            response = json.loads(raw)
        except (ValueError, UnicodeError) as error:
            raise SourceDataError("Expected official JSON") from error
        if not isinstance(response, list) or not response or not all(isinstance(row, dict) for row in response):
            raise SourceDataError("Expected nonempty array of records")
        rows = {}
        try:
            for row in response:
                if not check_period(row):
                    raise SourceDataError("Source does not match the requested period")
                code = row[code_field].strip()
                if not CODE.fullmatch(code):
                    continue
                if code in rows:
                    raise SourceDataError(f"Duplicate stock code {code}")
                values = {name: decimal(row[field]) for name, field in fields.items()}
                rows[code] = {name: (n / divisor if n is not None else None) for name, n in values.items()}
        except (KeyError, AttributeError, TypeError) as error:
            raise SourceDataError("Source schema changed") from error
        if not rows or not any(value is not None for row in rows.values() for value in row.values()):
            raise SourceDataError("No usable common-stock records")
        return Snapshot(Receipt(url, collected, monotonic() - started, sha256(raw).hexdigest()), rows)

    def revenue(self, market, period):
        if not MONTH.fullmatch(period):
            raise ValueError("Expected YYYY-MM")
        roc_month = f"{int(period[:4])-1911:03d}{period[5:]}"
        fields = {"rev": "營業收入-當月營收", "mom": "營業收入-上月比較增減(%)",
                  "yoy": "營業收入-去年同月增減(%)", "cum_yoy": "累計營業收入-前期比較增減(%)"}
        return self._snapshot(REVENUE[market], "公司代號", lambda row: row["資料年月"] == roc_month, fields)

    def general_earnings(self, market, year, quarter):
        if quarter not in (1, 2, 3, 4):
            raise ValueError("Expected quarter 1–4")
        roc_year = str(year - 1911)
        year_field, quarter_field, code_field = (
            ("年度", "季別", "公司代號") if market == "TWSE" else ("Year", "Season", "SecuritiesCompanyCode")
        )
        return self._snapshot(EARNINGS[market], code_field,
                              lambda row: row[year_field] == roc_year and row[quarter_field] == str(quarter),
                              {"rev": "營業收入", "eps": "基本每股盈餘（元）"})

    def tpex_margin(self, session):
        return self._snapshot(TPEX_MARGIN, "SecuritiesCompanyCode", lambda row: roc_date(row["Date"]) == session,
                              {"margin": "MarginPurchaseBalance", "short": "ShortSaleBalance"})

    def tpex_institution(self, session):
        fields = {"foreign": "ForeignInvestorsInclude MainlandAreaInvestors-Difference",
                  "trust": "SecuritiesInvestmentTrustCompanies-Difference",
                  "dealer": "Dealers-Difference", "inst": "TotalDifference"}
        return self._snapshot(TPEX_INST, "SecuritiesCompanyCode", lambda row: roc_date(row["Date"]) == session,
                              fields, divisor=1000)
