#!/usr/bin/env python3
"""Fetch official Egyptian inflation & CBE policy rates and write data/macro.json.

Source: Central Bank of Egypt (cbe.org.eg)
  - Inflation history (urban headline, y/y and m/m, plus core y/y) from the
    "Inflation Rates > Historical Data" form (HTML download).
  - Overnight deposit / lending rates from the CBE home page "Key rates" box.

Output (data/macro.json):
{
  "source": "Central Bank of Egypt",
  "updatedAt": "...",
  "cpiBase": "2010-01 = 100 (chained from CBE monthly headline m/m)",
  "latestMonth": "2026-11",
  "policy": {"overnightDeposit": 20.0, "overnightLending": 21.0, "asOf": "2026-12-17"},
  "months": [{"m": "2010-01", "cpi": 100.0, "yy": 13.904, "mm": ..., "core": 7.391}, ...]
}
The CPI index is rebuilt each run by chaining every published m/m figure, so a
revision by CBE flows through automatically. If anything looks wrong the previous
file is kept and the script exits 1. Standard library only.
"""
from __future__ import annotations

import datetime as dt
import http.cookiejar
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "macro.json")
CAIRO = ZoneInfo("Africa/Cairo")
BASE = "https://www.cbe.org.eg"
HIST_PAGE = "/en/economic-research/statistics/inflation-rates/historical-data"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

_jar = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_op.addheaders = [("User-Agent", UA), ("Accept-Language", "en,ar;q=0.8")]


def _get(url: str, data: bytes | None = None, headers: dict | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with _op.open(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def _cells(row: str) -> list[str]:
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<t[dh].*?</t[dh]>", row, re.S)]


def inflation_table(option: str, to_date: dt.date) -> dict[str, list[float]]:
    """option: 'yy' or 'mm'. Returns {'YYYY-MM': [headline, core, ...]}."""
    page = _get(BASE + HIST_PAGE)

    def hidden(name: str) -> str:
        m = re.search(rf'name="{name}" type="hidden" value="([^"]+)"', page)
        if not m:
            raise RuntimeError(f"form field {name} not found")
        return m.group(1)

    form = {
        "__RequestVerificationToken": hidden("__RequestVerificationToken"),
        "uid": re.search(r'id="uid" name="uid" type="hidden" value="([^"]+)"', page).group(1),
        "DataSourceId": hidden("DataSourceId"),
        "FallbackUrl": HIST_PAGE,
        "LanguageName": "en",
        "FromDateRaw": "01/01/2010",
        "ToDateRaw": to_date.strftime("%d/%m/%Y"),
        "SelectedRadioButtonOption": option,
        "SubmitAction": "3",  # "Download As HTML"
    }
    html = _get(BASE + "/api/statistics/GetItemsHistoricalData", urllib.parse.urlencode(form).encode(),
                {"Content-Type": "application/x-www-form-urlencoded", "Referer": BASE + HIST_PAGE, "Origin": BASE})
    out: dict[str, list[float]] = {}
    for row in re.findall(r"<tr.*?</tr>", html, re.S)[1:]:
        c = _cells(row)
        if len(c) < 3:
            continue
        try:
            month = dt.datetime.strptime(c[0], "%b %Y").strftime("%Y-%m")
            out[month] = [float(x.rstrip("%").replace(",", "")) for x in c[1:3]]
        except ValueError:
            continue
    return out


def policy_rates() -> dict | None:
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", _get(BASE + "/en")))

    def rate(label: str) -> float | None:
        m = re.search(label + r"[ |]*([\d.]+)\s*%", text)
        return float(m.group(1)) if m else None

    dep, lend = rate("Overnight Deposit Rate"), rate("Overnight Lending Rate")
    if dep is None or not (0 < dep < 60) or lend is None or not (0 < lend < 60):
        return None
    return {"overnightDeposit": dep, "overnightLending": lend}


def previous() -> dict | None:
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).astimezone(CAIRO)
    prev = previous()
    try:
        yy = inflation_table("yy", now.date())
        mm = inflation_table("mm", now.date())
    except Exception as e:  # noqa: BLE001
        print(f"Inflation fetch failed: {e}; keeping previous macro.json", file=sys.stderr)
        return 1

    months = sorted(set(yy) & set(mm))
    # Sanity: long, contiguous, plausible.
    if len(months) < 150 or months[0] != "2010-01":
        print(f"Rejected: only {len(months)} months starting {months[:1]}", file=sys.stderr)
        return 1
    for a, b in zip(months, months[1:]):
        ya, ma = map(int, a.split("-"))
        if (ya * 12 + ma) + 1 != sum(x * y for x, y in zip(map(int, b.split("-")), (12, 1))):
            print(f"Rejected: gap between {a} and {b}", file=sys.stderr)
            return 1
    for m in months:
        if not (-10 <= yy[m][0] <= 80 and -10 <= mm[m][0] <= 20):
            print(f"Rejected: implausible value at {m}: yy={yy[m][0]} mm={mm[m][0]}", file=sys.stderr)
            return 1
    if prev and len(months) < len(prev.get("months", [])):
        print("Rejected: fewer months than the previous file", file=sys.stderr)
        return 1

    rows, cpi = [], 100.0
    for i, m in enumerate(months):
        if i:
            cpi *= 1 + mm[m][0] / 100.0
        rows.append({"m": m, "cpi": round(cpi, 3), "yy": yy[m][0], "mm": mm[m][0], "core": yy[m][1]})

    policy = None
    try:
        policy = policy_rates()
    except Exception as e:  # noqa: BLE001
        print(f"Policy rates fetch failed: {e}", file=sys.stderr)
    if policy:
        same = prev and prev.get("policy", {}).get("overnightDeposit") == policy["overnightDeposit"] \
            and prev.get("policy", {}).get("overnightLending") == policy["overnightLending"]
        policy["asOf"] = prev["policy"]["asOf"] if same else now.date().isoformat()
    elif prev and prev.get("policy"):
        policy = prev["policy"]

    doc = {
        "source": "Central Bank of Egypt (cbe.org.eg)",
        "sourceUrls": {
            "inflation": BASE + HIST_PAGE,
            "policyRates": BASE + "/en",
        },
        "cpiBase": "2010-01 = 100 (chained from CBE monthly urban headline m/m)",
        "latestMonth": months[-1],
        "policy": policy,
        "months": rows,
    }
    # Only bump updatedAt when the data itself changed, so the commit step stays quiet.
    if prev and {k: v for k, v in prev.items() if k != "updatedAt"} == doc:
        print("No change", file=sys.stderr)
        return 0
    doc = {"updatedAt": now.isoformat(timespec="seconds"), **doc}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"macro.json: {len(rows)} months, latest {months[-1]} yy={yy[months[-1]][0]} policy={policy}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
