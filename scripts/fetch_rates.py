#!/usr/bin/env python3
"""Fetch official Central Bank of Egypt interest & exchange rates -> data/rates.json.

Kept separate from data/macro.json on purpose: apps already reading macro.json
are not affected by anything in this file.

Sources (cbe.org.eg "Historical Data" forms, HTML download):
  - Overnight deposit / lending rate: every change since 2010.
  - Weighted average EGP deposit rates by tenor (monthly, sample of 23 banks).
  - Official USD/EGP rate (buy/sell), summarised per month.

Output (data/rates.json):
{
  "updatedAt": "...", "source": "Central Bank of Egypt (cbe.org.eg)", "sourceUrls": {...},
  "overnight": {"deposit": 20.0, "lending": 21.0, "since": "2026-11-01",
                "changes": [{"d": "2010-..", "deposit": 8.25, "lending": 9.75}, ...]},   # oldest first
  "overnightMonthly": [{"m": "2010-01", "deposit": 8.25}, ...],   # rate in force at month end
  "depositAverages": {"latestMonth": "2026-10", "months": [{"m": "2026-10", "1-3m": 14.9, "3-6m": 15.6, "6-12m": 14.9}, ...]},
  "usdMonthly": [{"m": "2016-01", "avg": 7.83, "last": 7.83}, ...]   # CBE official sell rate
}
Every section is optional: if one source fails, the previous values of that
section are kept and the others still update. Standard library only.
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
OUT = os.path.join(ROOT, "data", "rates.json")
CAIRO = ZoneInfo("Africa/Cairo")
BASE = "https://www.cbe.org.eg"
STATS = "/en/economic-research/statistics/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

PAGES = {
    "overnight": STATS + "overnight-deposit-and-lending-rate/historical-data",
    "deposits": STATS + "monthly-interest-rates/historical-data",
    "depositsLatest": STATS + "monthly-interest-rates",
    "usd": STATS + "exchange-rates/historical-data",
}


def log(*a):
    print(*a, file=sys.stderr)


def opener():
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [("User-Agent", UA), ("Accept-Language", "en,ar;q=0.8")]
    return op


def get(op, url, data=None, headers=None) -> str:
    with op.open(urllib.request.Request(url, data=data, headers=headers or {}), timeout=90) as r:
        return r.read().decode("utf-8", "replace")


def cells(row: str) -> list[str]:
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).replace("&nbsp;", " ").strip()
            for c in re.findall(r"<t[dh][^>]*>.*?</t[dh]>", row, re.S)]


def num(s: str) -> float | None:
    s = s.replace("%", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_date(s: str) -> dt.date | None:
    s = re.sub(r"\s*-\s*", "-", s.strip()) if re.fullmatch(r"[A-Za-z]{3,9}\s*-\s*\d{4}", s.strip()) else s.strip()
    for f in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%Y-%m-%d", "%b %Y", "%B %Y", "%b-%Y", "%m/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def historical(path: str, start: dt.date, end: dt.date, extra: list[tuple[str, str]] = ()) -> list[list[str]]:
    """Submit a CBE historical-data form and return table rows (header row first)."""
    op = opener()
    page = get(op, BASE + path)
    form_m = re.search(r'<form[^>]*action="(/api/statistics/[A-Za-z]+)"[^>]*id="historicalDataForm"', page)
    if not form_m:
        raise RuntimeError(f"no historical form on {path}")

    def hidden(name):
        m = re.search(rf'name="{name}" type="hidden" value="([^"]*)"', page)
        if not m:
            raise RuntimeError(f"hidden field {name} missing on {path}")
        return m.group(1)

    uid = re.search(r'id="uid" name="uid" type="hidden" value="([^"]+)"', page).group(1)
    fields = [
        ("__RequestVerificationToken", hidden("__RequestVerificationToken")),
        ("uid", uid),
        ("DataSourceId", hidden("DataSourceId")),
        ("FallbackUrl", path),
        ("LanguageName", "en"),
        ("FromDateRaw", start.strftime("%d/%m/%Y")),
        ("ToDateRaw", end.strftime("%d/%m/%Y")),
        *extra,
        ("SubmitAction", "3"),
    ]
    html = get(op, BASE + form_m.group(1), urllib.parse.urlencode(fields).encode(),
               {"Content-Type": "application/x-www-form-urlencoded", "Referer": BASE + path, "Origin": BASE})
    rows = [cells(r) for r in re.findall(r"<tr.*?</tr>", html, re.S)]
    return [r for r in rows if r]


def chunks(start: dt.date, end: dt.date, years: int = 1):
    a = start
    while a <= end:
        b = min(dt.date(a.year + years, a.month, a.day) - dt.timedelta(days=1), end)
        yield a, b
        a = b + dt.timedelta(days=1)


# ---------------------------------------------------------------- sections

def overnight(today: dt.date) -> dict:
    rows = historical(PAGES["overnight"], dt.date(2010, 1, 1), today)
    log("overnight header:", rows[:1])
    changes = {}
    for r in rows:
        if len(r) < 3:
            continue
        d, dep, lend = parse_date(r[0]), num(r[1]), num(r[2])
        if d and dep is not None and lend is not None and 0 < dep < 60 and 0 < lend < 60 and lend >= dep:
            changes[d] = (dep, lend)
    if len(changes) < 20:
        raise RuntimeError(f"only {len(changes)} overnight rate changes")
    ordered = sorted(changes.items())
    monthly, i = [], 0
    m = dt.date(ordered[0][0].year, ordered[0][0].month, 1)
    while m <= today:
        nxt = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        while i + 1 < len(ordered) and ordered[i + 1][0] < nxt:
            i += 1
        if ordered[i][0] < nxt:
            monthly.append({"m": m.strftime("%Y-%m"), "deposit": ordered[i][1][0]})
        m = nxt
    last_d, (dep, lend) = ordered[-1]
    return {
        "overnight": {
            "deposit": dep, "lending": lend, "since": last_d.isoformat(),
            "changes": [{"d": d.isoformat(), "deposit": a, "lending": b} for d, (a, b) in ordered],
        },
        "overnightMonthly": monthly,
    }


TENORS = [(r"1\s*Month\s*<=\s*3\s*Months", "1-3m"), (r"3\s*Months\s*<=\s*6\s*Months", "3-6m"),
          (r"6\s*Months\s*<=\s*1\s*Year", "6-12m")]


def deposits_latest() -> dict | None:
    """Latest month from the summary page (always shown even if history is empty)."""
    page = get(opener(), BASE + PAGES["depositsLatest"])
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("&gt;", ">").replace("&lt;", "<")
    m = re.search(r"Weighted Average Interest Rates for ([A-Za-z]{3,9})\s*-\s*(\d{4})", text)
    if not m:
        return None
    month = dt.datetime.strptime(f"{m.group(1)[:3]} {m.group(2)}", "%b %Y").strftime("%Y-%m")
    out = {"m": month}
    for pat, key in TENORS:
        v = re.search(pat + r"\s*([\d.]+)\s*%", text)
        if v:
            out[key] = float(v.group(1))
    return out if len(out) == 4 else None


def deposits_history(today: dt.date) -> list[dict]:
    """Best effort: the historical table. Column labels are matched by tenor."""
    rows = historical(PAGES["deposits"], dt.date(2015, 1, 1), today)
    log("deposits header:", rows[:2])
    if not rows:
        return []
    hdr_i = next((i for i, r in enumerate(rows) if r and r[0].strip().lower() in ("month", "date")), 0)
    header = [h.replace("&gt;", ">").replace("&lt;", "<") for h in rows[hdr_i]]
    rows = rows[hdr_i:]
    cols = {}
    for idx, h in enumerate(header):
        for pat, key in TENORS:
            if re.search(pat, h, re.I) and key not in cols:
                cols[key] = idx
    out = []
    for r in rows[1:]:
        d = parse_date(r[0]) if r else None
        if not d or len(cols) < 3:
            continue
        item = {"m": d.strftime("%Y-%m")}
        for key, idx in cols.items():
            v = num(r[idx]) if idx < len(r) else None
            if v is not None and 0 < v < 60:
                item[key] = v
        if len(item) == 4:
            out.append(item)
    return out


def usd_monthly(today: dt.date) -> list[dict]:
    daily: dict[dt.date, float] = {}
    for a, b in chunks(dt.date(2016, 1, 1), today):
        rows = historical(PAGES["usd"], a, b, [("SelectedSelectOptions", "US Dollar")])
        if a.year == 2016:
            log("usd header:", rows[:3])
        header = [h.lower() for h in rows[0]] if rows else []
        sell_idx = next((i for i, h in enumerate(header) if "sell" in h), None)
        for r in rows[1:]:
            d = parse_date(r[0]) if r else None
            if not d:
                continue
            vals = [num(x) for x in r[1:]]
            v = num(r[sell_idx]) if sell_idx is not None and sell_idx < len(r) else None
            if v is None:
                nums = [x for x in vals if x is not None]
                v = max(nums) if nums else None
            if v is not None and 3 < v < 500:
                daily[d] = v
    if len(daily) < 1000:
        raise RuntimeError(f"only {len(daily)} USD days")
    by_month: dict[str, list[float]] = {}
    for d in sorted(daily):
        by_month.setdefault(d.strftime("%Y-%m"), []).append(daily[d])
    return [{"m": m, "avg": round(sum(v) / len(v), 4), "last": v[-1]} for m, v in sorted(by_month.items())]


# ---------------------------------------------------------------- main

def previous() -> dict:
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).astimezone(CAIRO)
    today = now.date()
    prev = previous()
    doc = {
        "source": "Central Bank of Egypt (cbe.org.eg)",
        "sourceUrls": {k: BASE + v for k, v in PAGES.items() if k != "depositsLatest"},
        "notes": {
            "overnight": "CBE overnight deposit/lending rate (policy corridor), history available from 2014-07. Not a bank certificate yield.",
            "depositAverages": "Weighted average rates on outstanding EGP deposits, sample of ~23 banks, monthly.",
            "usdMonthly": "CBE official USD/EGP sell rate; avg = monthly mean, last = last published day of the month.",
        },
    }
    ok = 0

    try:
        doc.update(overnight(today))
        ok += 1
    except Exception as e:  # noqa: BLE001
        log("overnight failed:", e)
        for k in ("overnight", "overnightMonthly"):
            if k in prev:
                doc[k] = prev[k]

    dep_months = {m["m"]: m for m in prev.get("depositAverages", {}).get("months", [])}
    try:
        for m in deposits_history(today):
            dep_months[m["m"]] = m
    except Exception as e:  # noqa: BLE001
        log("deposit history failed:", e)
    try:
        latest = deposits_latest()
        if latest:
            dep_months[latest["m"]] = latest
            ok += 1
    except Exception as e:  # noqa: BLE001
        log("deposit latest failed:", e)
    if dep_months:
        months = [dep_months[k] for k in sorted(dep_months)]
        doc["depositAverages"] = {"latestMonth": months[-1]["m"], "months": months}

    try:
        usd = usd_monthly(today)
        if len(usd) >= len(prev.get("usdMonthly", [])):
            doc["usdMonthly"] = usd
            ok += 1
        else:
            doc["usdMonthly"] = prev["usdMonthly"]
    except Exception as e:  # noqa: BLE001
        log("usd failed:", e)
        if "usdMonthly" in prev:
            doc["usdMonthly"] = prev["usdMonthly"]

    if ok == 0:
        log("Every source failed; keeping previous rates.json")
        return 1
    if {k: v for k, v in prev.items() if k != "updatedAt"} == doc:
        log("No change")
        return 0
    doc = {"updatedAt": now.isoformat(timespec="seconds"), **doc}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    log("rates.json written:",
        "overnight", doc.get("overnight", {}).get("deposit"),
        "| deposits", doc.get("depositAverages", {}).get("latestMonth"),
        len(doc.get("depositAverages", {}).get("months", [])),
        "| usd months", len(doc.get("usdMonthly", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
