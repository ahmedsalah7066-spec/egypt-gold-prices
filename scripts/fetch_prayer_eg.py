#!/usr/bin/env python3
"""Fetch official Egyptian prayer times for the current month.

Primary source: Dar al-Ifta (dar-alifta.org/ar/prayer?town=...), which
publishes the Egyptian General Survey Authority (ESA) timetable.
Fallback per city: ESA's own monthly page (esa.gov.eg/monthlymwaket.aspx).

Output:
  data/prayer/eg/YYYY-MM/<city-id>.json   one small file per city per month
  data/prayer/eg/cities.json              city list with coordinates

Times are local Egypt clock time (24h, "HH:MM"), exactly as published.
Only standard library is used.
"""
import datetime as dt
import html
import http.cookiejar
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "data", "prayer", "eg")
CITIES_FILE = os.path.join(ROOT, "scripts", "eg_cities.json")
CAIRO = ZoneInfo("Africa/Cairo")
UA = "Mozilla/5.0 (compatible; prayer-times-feed/1.0)"
KEYS = ["fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"]
AR_MONTHS = {
    "يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "أبريل": 4, "إبريل": 4,
    "مايو": 5, "يونيو": 6, "يوليو": 7, "اغسطس": 8, "أغسطس": 8,
    "سبتمبر": 9, "اكتوبر": 10, "أكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}


def get(url, data=None, opener=None, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            op = opener or urllib.request.build_opener()
            with op.open(req, timeout=40) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise last


def strip(t):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def norm(name):
    """Normalise Arabic city names so both sources can be matched."""
    n = name.replace("ـ", "").replace(" ", "")
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        n = n.replace(a, b)
    return n


def to24(h, m, key):
    """Sources mark AM/PM inconsistently (Dar al-Ifta labels Dhuhr as PM even
    at 11:44), so the hour is resolved from the prayer itself."""
    if key in ("fajr", "sunrise"):
        pass
    elif key == "dhuhr":
        if h < 10:
            h += 12
    elif h < 12:
        h += 12
    return f"{h:02d}:{m:02d}"


def parse_row(times):
    return {k: to24(int(h), int(m), k) for k, (h, m) in zip(KEYS, times)}


# ---------- Dar al-Ifta ----------
def fetch_ifta(city, year, month):
    url = "https://www.dar-alifta.org/ar/prayer?" + urllib.parse.urlencode({"town": city["ar"]})
    txt = strip(get(url))
    i = txt.find("مواقيت الصلاة خلال الشهر")
    if i < 0:
        raise ValueError("monthly table not found")
    body = txt[i:]
    rows = re.findall(
        r"(\d{1,2}) (\S+) (\d{4}) م((?: \d{1,2}:\d{2} [صم]){6})", body)
    days = {}
    for d, mon, y, rest in rows:
        if AR_MONTHS.get(mon) != month or int(y) != year:
            continue
        t = re.findall(r"(\d{1,2}):(\d{2})", rest)
        days[int(d)] = parse_row(t)
    return days


# ---------- ESA (fallback) ----------
ESA_URL = "https://www.esa.gov.eg/monthlymwaket.aspx"
_esa_names = None


def _hidden(t):
    return dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', t))


def fetch_esa(city, year, month):
    global _esa_names
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    t = get(ESA_URL, opener=op)
    if _esa_names is None:
        sel = re.search(r'name="ctl00\$placeholder1\$DropDownList1".*?</select>', t, re.S).group(0)
        _esa_names = {norm(v): v for v in re.findall(r'<option[^>]*value="([^"]*)"', sel)}
    esa_name = _esa_names.get(norm(city["ar"]))
    if not esa_name:
        raise ValueError("city not on ESA")
    f = _hidden(t)
    f.update({"ctl00$placeholder1$DropDownList1": esa_name, "__EVENTTARGET": "ctl00$placeholder1$DropDownList1"})
    t = get(ESA_URL, urllib.parse.urlencode(f).encode(), op)
    f = _hidden(t)
    f.update({"ctl00$placeholder1$DropDownList1": esa_name,
              "ctl00$placeholder1$DropDownList2": str(month),
              "__EVENTTARGET": "ctl00$placeholder1$DropDownList2"})
    txt = strip(get(ESA_URL, urllib.parse.urlencode(f).encode(), op))
    days = {}
    for y, m, d, rest in re.findall(r"(\d{4})-(\d{2})-(\d{2}) .*?((?:\d{1,2}:\d{1,2} [صم] ?){6})", txt):
        if int(y) != year or int(m) != month:
            continue
        t6 = re.findall(r"(\d{1,2}):(\d{1,2})", rest)
        days[int(d)] = parse_row(t6)
    return days


# ---------- sanity checks ----------
def approx_times(lat, lon, y, m, d, tz):
    """Egyptian method (19.5/17.5) estimate, only used to catch garbage."""
    jd = dt.date(y, m, d).toordinal() + 1721424.5 - lon / 360 + 0.5
    n = jd - 2451545.0
    g = math.radians((357.529 + 0.98560028 * n) % 360)
    q = (280.459 + 0.98564736 * n) % 360
    L = math.radians((q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360)
    e = math.radians(23.439 - 0.00000036 * n)
    ra = math.degrees(math.atan2(math.cos(e) * math.sin(L), math.cos(L))) / 15
    decl = math.asin(math.sin(e) * math.sin(L))
    eqt = ((q / 15 - (ra % 24)) + 12) % 24 - 12
    noon = 12 - eqt - lon / 15 + tz
    la = math.radians(lat)

    def at(angle, sign):
        v = (-math.sin(math.radians(angle)) - math.sin(la) * math.sin(decl)) / (math.cos(la) * math.cos(decl))
        return noon + sign * math.degrees(math.acos(max(-1, min(1, v)))) / 15

    asr = -math.degrees(math.atan(1 / (1 + math.tan(abs(la - decl)))))
    return [at(19.5, -1), at(0.833, -1), noon, at(asr, 1), at(0.833, 1), at(17.5, 1)]


def valid(city, year, month, days):
    ndays = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)).day
    if sorted(days) != list(range(1, ndays + 1)):
        return f"expected {ndays} days, got {len(days)}"
    for d, t in days.items():
        tz = dt.datetime(year, month, d, 12, tzinfo=CAIRO).utcoffset().total_seconds() / 3600
        est = approx_times(city["lat"], city["lon"], year, month, d, tz)
        mins = [int(t[k][:2]) * 60 + int(t[k][3:]) for k in KEYS]
        if mins != sorted(mins):
            return f"day {d}: times out of order"
        for k, a, b in zip(KEYS, mins, est):
            if abs(a - b * 60) > 15:
                return f"day {d} {k}: {t[k]} far from expected {int(b)}:{int(b % 1 * 60):02d}"
    return None


def main():
    now = dt.datetime.now(CAIRO)
    year, month = now.year, now.month
    if len(sys.argv) > 1:
        year, month = map(int, sys.argv[1].split("-"))
    cities = json.load(open(CITIES_FILE, encoding="utf-8"))
    os.makedirs(OUT_DIR, exist_ok=True)
    month_dir = os.path.join(OUT_DIR, f"{year:04d}-{month:02d}")
    have = {f[:-5] for f in os.listdir(month_dir)} if os.path.isdir(month_dir) else set()
    if os.environ.get("FORCE") != "1" and {c["id"] for c in cities} <= have:
        print(f"{year}-{month:02d} already complete, nothing to do (set FORCE=1 to refresh)")
        return
    out_cities, failed = [], []
    for c in cities:
        days, src, err = None, None, None
        for name, fn in (("dar-alifta", fetch_ifta), ("esa", fetch_esa)):
            try:
                got = fn(c, year, month)
                err = valid(c, year, month, got)
                if err is None:
                    days, src = got, name
                    break
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"
            print(f"  {c['id']}: {name} failed ({err})", file=sys.stderr)
        time.sleep(1)
        if days is None:
            failed.append(c["id"])
            continue
        out_cities.append({
            "id": c["id"], "nameAr": c["ar"], "nameEn": c["en"], "lat": c["lat"], "lon": c["lon"],
            "source": src,
            "days": [dict(day=d, **days[d]) for d in sorted(days)],
        })
        print(f"{c['id']}: ok ({src})")

    print(f"{len(out_cities)}/{len(cities)} cities ok; failed: {failed}")
    if len(out_cities) < len(cities) * 0.8:
        print("Too many failures, keeping previous data", file=sys.stderr)
        sys.exit(1)

    month_dir = os.path.join(OUT_DIR, f"{year:04d}-{month:02d}")
    os.makedirs(month_dir, exist_ok=True)
    for c in out_cities:
        doc = {
            "country": "EG",
            "month": f"{year:04d}-{month:02d}",
            "timezone": "Africa/Cairo",
            "authority": "Egyptian General Survey Authority",
            "source": c.pop("source"),
            "city": {k: c[k] for k in ("id", "nameAr", "nameEn", "lat", "lon")},
            "days": c["days"],
        }
        with open(os.path.join(month_dir, c["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    index = [{"id": c["id"], "nameAr": c["ar"], "nameEn": c["en"], "lat": c["lat"], "lon": c["lon"]} for c in cities]
    with open(os.path.join(OUT_DIR, "cities.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
