#!/usr/bin/env python3
"""Fetch Egyptian local-market gold & silver prices (EGP per gram) and write JSON.

Output (data/latest.json and data/history/YYYY-MM-DD.json):
{
  "currency": "EGP",
  "updatedAt": "2026-12-09T10:30:00+02:00",
  "source": "<source name>",
  "sourceType": "local" | "global",
  "gold": {"24": 0.0, "21": 0.0, "18": 0.0},
  "silver": {"999": 0.0},
  "usdEgp": 0.0          # market USD->EGP rate (optional; omitted if unavailable)
}

Strategy:
  1. Try each local-market source in LOCAL_SOURCES order; the first one that
     yields a sane 21K price wins.
  2. If every local source fails, fall back to the global spot price
     (fawazahmed0/exchange-api, keyless) converted to EGP by karat purity,
     marked sourceType="global".
  3. If even that fails, keep the previous latest.json untouched and exit 1,
     so the app never receives a broken file.
Standard library only.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
HISTORY = os.path.join(DATA, "history")
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
TROY_OUNCE_G = 31.1034768
UA = "Mozilla/5.0 (compatible; egypt-gold-prices/1.0; +https://github.com/ahmedsalah7066-spec/egypt-gold-prices)"

# Arabic-Indic digits -> ASCII
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

LOCAL_SOURCES = [
    {"name": "iSagha", "url": "https://market.isagha.com/", "parser": "isagha"},
    {"name": "iSagha", "url": "https://isagha.com/"},
    {"name": "Gold Price Today Egypt", "url": "https://egypt.gold-price-today.com/"},
]

GLOBAL_URLS = [
    "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/{m}.json",
    "https://latest.currency-api.pages.dev/v1/currencies/{m}.json",
]


def get(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def page_text(raw_html: str) -> str:
    raw_html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html)
    text = re.sub(r"(?s)<[^>]+>", " ", raw_html)
    text = html.unescape(text).translate(_DIGITS)
    return re.sub(r"\s+", " ", text)


def numbers_after(text: str, label_regex: str, window: int = 160) -> list[float]:
    """All plausible numbers that follow a label, within `window` chars."""
    out: list[float] = []
    for m in re.finditer(label_regex, text):
        chunk = text[m.end(): m.end() + window]
        for n in re.findall(r"\d{1,3}(?:[,٬]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", chunk):
            try:
                out.append(float(n.replace(",", "").replace("٬", "")))
            except ValueError:
                pass
    return out


def pick(nums: list[float], lo: float, hi: float) -> float | None:
    ok = [n for n in nums if lo <= n <= hi]
    return ok[0] if ok else None


def _num(x: str) -> float:
    return float(x.replace(",", "").replace("٬", ""))


def parse_isagha(text: str) -> dict | None:
    """iSagha price table: "عيار 21 <buy> <sell> <change>"; gold first, then silver.

    "شراء" (buy) is what the shop pays the customer; "بيع" (sell) is what it charges.
    The feed's "gold"/"silver" use the buy price (the realisable value of the metal);
    the sell price is kept in "goldSell"/"silverSell" for reference.
    """
    num = r"(\d[\d,]*(?:\.\d+)?)"
    silver_at = text.find("فضة ·")
    gold_part = text[:silver_at] if silver_at > 0 else text
    gold, gold_sell = {}, {}
    for k in ("24", "21", "18"):
        m = re.search(rf"عيار\s*{k}\s+{num}\s+{num}", gold_part)
        if m:
            gold[k], gold_sell[k] = _num(m.group(1)), _num(m.group(2))
    if "21" not in gold:
        return None
    g21 = gold["21"]
    for k, ratio in (("24", 24 / 21), ("18", 18 / 21)):
        if k not in gold or not (0.94 <= gold[k] / (g21 * ratio) <= 1.06):
            return None
    out = {"gold": gold, "goldSell": gold_sell}
    if silver_at > 0:
        m = re.search(rf"عيار\s*999\s+{num}\s+{num}", text[silver_at:])
        if m:
            out["silver"] = {"999": _num(m.group(1))}
            out["silverSell"] = {"999": _num(m.group(2))}
    return out


def parse_local(text: str) -> dict | None:
    # Karat labels in Arabic and English, e.g. "عيار 21", "21 قيراط", "21K"
    def karat(k: int) -> list[float]:
        pat = rf"(?:عيار\s*{k}\b|{k}\s*(?:قيراط|K\b|k\b)|Karat\s*{k}\b|{k}\s*Karat)"
        return numbers_after(text, pat)

    g21 = pick(karat(21), 500, 100000)
    if g21 is None:
        return None
    g24 = pick(karat(24), g21 * 1.05, g21 * 1.25) or round(g21 * 24 / 21, 2)
    g18 = pick(karat(18), g21 * 0.75, g21 * 0.95) or round(g21 * 18 / 21, 2)
    # sanity: purity ratios within 6%
    if not (0.94 <= (g24 * 21 / 24) / g21 <= 1.06 and 0.94 <= (g18 * 21 / 18) / g21 <= 1.06):
        return None
    silver_nums = numbers_after(text, r"(?:فضة|الفضة|Silver)(?:[^0-9]{0,40}?(?:عيار\s*)?999)?")
    silver = pick([n for n in silver_nums if n not in (925, 999, 1000)], 5, 2000)
    out = {"gold": {"24": g24, "21": g21, "18": g18}}
    if silver:
        out["silver"] = {"999": silver}
    return out


def global_prices() -> dict | None:
    def per_gram(metal: str) -> float | None:
        for tmpl in GLOBAL_URLS:
            try:
                data = json.loads(get(tmpl.format(m=metal)))
                egp = float(data[metal]["egp"])
                return egp / TROY_OUNCE_G
            except Exception as e:  # noqa: BLE001
                print(f"  global {metal} via {tmpl}: {e}", file=sys.stderr)
        return None

    g24 = per_gram("xau")
    if not g24:
        return None
    out = {"gold": {"24": round(g24, 2), "21": round(g24 * 21 / 24, 2), "18": round(g24 * 18 / 24, 2)}}
    s = per_gram("xag")
    if s:
        out["silver"] = {"999": round(s * 0.999, 2)}
    return out


def usd_egp() -> float | None:
    """Market USD->EGP rate (keyless). Returns None if no sane value is available."""
    for tmpl in GLOBAL_URLS:
        try:
            rate = float(json.loads(get(tmpl.format(m="usd")))["usd"]["egp"])
            if 10 <= rate <= 500:
                return round(rate, 4)
        except Exception as e:  # noqa: BLE001
            print(f"  usd via {tmpl}: {e}", file=sys.stderr)
    return None


def previous_21k() -> float | None:
    try:
        with open(os.path.join(DATA, "latest.json"), encoding="utf-8") as f:
            return float(json.load(f)["gold"]["21"])
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).astimezone(CAIRO)
    result, source, source_type = None, None, None

    for src in LOCAL_SOURCES:
        try:
            text = page_text(get(src["url"]))
            parsed = parse_isagha(text) if src.get("parser") == "isagha" else parse_local(text)
            print(f"{src['url']}: {parsed}", file=sys.stderr)
            if parsed:
                result, source, source_type = parsed, src["name"], "local"
                break
        except Exception as e:  # noqa: BLE001
            print(f"{src['url']}: ERROR {e}", file=sys.stderr)

    glob = global_prices()
    if result is None:
        result = glob
        source, source_type = "Global spot (fawazahmed0/exchange-api)", "global"
    elif glob and "silver" in glob:
        # Validate the local silver price against the global spot; replace it if implausible.
        g_silver = glob["silver"]["999"]
        local_silver = result.get("silver", {}).get("999")
        if not local_silver or not (0.8 <= local_silver / g_silver <= 1.5):
            print(f"Silver: local {local_silver} rejected, using global {g_silver}", file=sys.stderr)
            result["silver"] = glob["silver"]

    if result is None:
        print("All sources failed; keeping previous latest.json", file=sys.stderr)
        return 1

    prev = previous_21k()
    if prev and not (0.7 <= result["gold"]["21"] / prev <= 1.3):
        print(f"Rejected: 21K {result['gold']['21']} vs previous {prev} (>30% jump)", file=sys.stderr)
        return 1

    doc = {
        "currency": "EGP",
        "updatedAt": now.isoformat(timespec="seconds"),
        "source": source,
        "sourceType": source_type,
        **result,
    }
    usd = usd_egp()
    if usd:
        doc["usdEgp"] = usd
    os.makedirs(HISTORY, exist_ok=True)
    body = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    with open(os.path.join(DATA, "latest.json"), "w", encoding="utf-8") as f:
        f.write(body)
    with open(os.path.join(HISTORY, f"{now.date().isoformat()}.json"), "w", encoding="utf-8") as f:
        f.write(body)
    print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
