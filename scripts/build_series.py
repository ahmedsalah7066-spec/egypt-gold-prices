#!/usr/bin/env python3
"""Combine every data/history/YYYY-MM-DD.json into one small file: data/series.json.

Lets an app draw a price chart for any range (week, month, year...) with ONE request
instead of downloading one file per day.

Output:
{
  "currency": "EGP",
  "updatedAt": "<latest day's updatedAt>",
  "fields": {...},
  "days": [
    {"d": "2026-12-09", "s21": 5945.0, "b21": 5895.0, "s24": 6794.25, "s18": 5095.75,
     "usd": 54.24, "src": "local"},
    ...
  ]
}
Days are sorted oldest first. Missing values are omitted (e.g. "usd" before it was recorded).
Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
HISTORY = os.path.join(DATA, "history")
DAY_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")


def _pos(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def main() -> int:
    days, last_updated = [], None
    for name in sorted(os.listdir(HISTORY)):
        m = DAY_FILE.match(name)
        if not m:
            continue
        try:
            with open(os.path.join(HISTORY, name), encoding="utf-8") as f:
                doc = json.load(f)
        except Exception as e:  # noqa: BLE001
            print(f"skip {name}: {e}", file=sys.stderr)
            continue
        buy = doc.get("gold") or {}
        sell = doc.get("goldSell") or {}
        row = {"d": m.group(1)}
        for key, val in (
            ("s21", sell.get("21")), ("b21", buy.get("21")),
            ("s24", sell.get("24")), ("s18", sell.get("18")),
            ("usd", doc.get("usdEgp")),
        ):
            v = _pos(val)
            if v is not None:
                row[key] = v
        if "s21" not in row and "b21" not in row:
            continue
        row["src"] = doc.get("sourceType", "local")
        days.append(row)
        last_updated = doc.get("updatedAt", last_updated)

    out = {
        "currency": "EGP",
        "updatedAt": last_updated,
        "fields": {
            "d": "date (Cairo)",
            "s21": "21K dealer SELL price per gram",
            "b21": "21K dealer BUY price per gram",
            "s24": "24K dealer SELL price per gram",
            "s18": "18K dealer SELL price per gram",
            "usd": "market USD->EGP rate",
            "src": "local (Sagha) or global (spot converted)",
        },
        "days": days,
    }
    with open(os.path.join(DATA, "series.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"series.json: {len(days)} days", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
