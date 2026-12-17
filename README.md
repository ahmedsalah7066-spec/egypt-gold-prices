# egypt-gold-prices

أسعار الذهب والفضة في السوق المصري (الصاغة) بالجنيه للجرام، تتحدّث تلقائياً كل 3 ساعات تقريباً عبر GitHub Actions.

Daily Egyptian local-market gold & silver prices (EGP per gram), updated automatically about every 3 hours by GitHub Actions.

## الروابط / Endpoints

- آخر سعر / Latest: `https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/latest.json`
- سعر يوم محدد / A given day: `https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/history/YYYY-MM-DD.json`
- كل الأيام في ملف واحد (للرسوم البيانية) / All days in one file (for charts): `https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/series.json`

## الصيغة / Format

```json
{
  "currency": "EGP",
  "updatedAt": "2026-12-09T10:17:00+02:00",
  "source": "iSagha",
  "sourceType": "local",
  "gold": { "24": 6737.25, "21": 5895.0, "18": 5052.75 },
  "goldSell": { "24": 6794.25, "21": 5945.0, "18": 5095.75 },
  "silver": { "999": 80.0 },
  "silverSell": { "999": 83.0 },
  "usdEgp": 54.24
}
```

- `usdEgp`: سعر الدولار في السوق بالجنيه (من fawazahmed0/currency-api). اختياري / market USD→EGP rate (optional).

### series.json
```json
{
  "currency": "EGP",
  "updatedAt": "2026-12-16T04:28:34+02:00",
  "days": [
    {"d": "2026-12-09", "s21": 5945.0, "b21": 5895.0, "s24": 6794.25, "s18": 5095.75, "usd": 54.07, "src": "local"}
  ]
}
```
`s21`/`s24`/`s18` = سعر البيع، `b21` = سعر الشراء، `usd` = الدولار، `src` = `local` أو `global`. الأيام مرتبة من الأقدم للأحدث، وأي قيمة مش متاحة بتتشال من اليوم بتاعها.

- `gold` / `silver`: سعر **الشراء** (السعر الذي يشتري به الصائغ منك) / dealer buy price.
- `goldSell` / `silverSell`: سعر **البيع** (السعر الذي يبيع به الصائغ) / dealer sell price.

المصدر: [آي صاغة iSagha](https://market.isagha.com/prices) — يُقرأ كل 3 ساعات تقريباً.

`sourceType` = `local` (سعر الصاغة) أو `global` (السعر العالمي محوّلاً للجنيه، يُستخدم فقط لو تعذّر الوصول لأسعار الصاغة).

## تنبيه / Disclaimer

الأسعار استرشادية وقد تختلف عن سعر محل الصاغة الفعلي. Prices are indicative only.

---

## التضخم وأسعار فايدة البنك المركزي / Egypt inflation & CBE rates

`https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/macro.json`

من موقع **البنك المركزي المصري** مباشرة، وبيتحدّث تلقائياً كل يوم (التضخم الجديد بينزل عادة حوالي يوم 10 في الشهر).
Official data from the Central Bank of Egypt, checked daily.

```json
{
  "updatedAt": "2026-12-17T09:47:00+02:00",
  "latestMonth": "2026-11",
  "cpiBase": "2010-01 = 100 (chained from CBE monthly urban headline m/m)",
  "policy": {"overnightDeposit": 20.0, "overnightLending": 21.0, "asOf": "2026-12-17"},
  "months": [{"m": "2010-01", "cpi": 100.0, "yy": 13.904, "mm": 0.0, "core": 7.391}]
}
```
- `yy` / `mm`: التضخم السنوي / الشهري (حضر، الرقم الرئيسي) بالنسبة المئوية. `core`: التضخم الأساسي السنوي.
- `cpi`: مؤشر أسعار محسوب من التضخم الشهري المنشور، بداية من يناير 2010 = 100. للمقارنة بين أي شهرين: `cpi(الشهر الأحدث) ÷ cpi(الشهر الأقدم)`.
- `policy`: سعر عائد الإيداع والإقراض لليلة واحدة، و`asOf` = أول يوم اتشاف فيه السعر ده.

---

## مواقيت الصلاة الرسمية في مصر

مواقيت الصلاة الشهرية الرسمية الصادرة عن **الهيئة المصرية العامة للمساحة** لـ 77 مدينة مصرية، تُسحب من موقع دار الإفتاء المصرية (وموقع الهيئة كمصدر احتياطي) أول كل شهر، ويُعاد التحقق منها يوم 15.

**الرابط لكل مدينة:**
```
https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/prayer/eg/YYYY-MM/<city-id>.json
```
مثال: `data/prayer/eg/2026-12/cairo.json`

**قائمة المدن وإحداثياتها:** `data/prayer/eg/cities.json`

**شكل الملف:**
```json
{
  "country": "EG", "month": "2026-12", "timezone": "Africa/Cairo",
  "authority": "Egyptian General Survey Authority", "source": "dar-alifta",
  "city": {"id": "cairo", "nameAr": "القاهرة", "nameEn": "Cairo", "lat": 30.0444, "lon": 31.2357},
  "days": [{"day": 1, "fajr": "05:01", "sunrise": "06:33", "dhuhr": "11:44", "asr": "14:35", "maghrib": "16:55", "isha": "18:17"}]
}
```
الأوقات بتوقيت مصر المحلي (24 ساعة) كما نشرتها الهيئة بالضبط، شاملة التوقيت الصيفي.

### Official Egypt prayer times (English)
Monthly official timetables from the Egyptian General Survey Authority for 77 cities, scraped from Dar al-Ifta (ESA as fallback). Checked every 6 hours; from the 20th the next month is fetched in advance, and each month is re-checked on the 15th. One small JSON per city per month at `data/prayer/eg/YYYY-MM/<city-id>.json`; city coordinates in `data/prayer/eg/cities.json`. Every month is validated (complete days, ordered times, within 15 minutes of an astronomical estimate) before it is published.

### فايدة البنك المركزي وسعر الدولار الرسمي / CBE interest & official USD history

`https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/rates.json`

ملف منفصل عن `macro.json` (عشان أي تطبيق بيقرا `macro.json` ما يتأثرش). بيتحدّث تلقائياً كل يوم من نفس الـ workflow.
```json
{
  "overnight": {"deposit": 20.0, "lending": 21.0, "since": "2026-11-01",
                "changes": [{"d": "2014-07-20", "deposit": 9.25, "lending": 10.25}]},
  "overnightMonthly": [{"m": "2014-07", "deposit": 9.25}],
  "depositAverages": {"latestMonth": "2026-10",
                      "months": [{"m": "2015-01", "1-3m": 7.2, "3-6m": 7.5, "6-12m": 8.9}]},
  "usdMonthly": [{"m": "2016-01", "avg": 7.8301, "last": 7.8301}]
}
```
- `overnight` / `overnightMonthly`: سعر عائد الإيداع لليلة واحدة (كل تغيير من يوليو 2014، والسعر الساري آخر كل شهر). **ده مش عائد الشهادات**، بس الشهادات بتتحرك معاه.
- `depositAverages`: متوسط مرجّح لفايدة الودائع القائمة بالجنيه حسب المدة (عينة ~23 بنك)، شهري من يناير 2015.
- `usdMonthly`: سعر البيع الرسمي للدولار من البنك المركزي — `avg` متوسط الشهر، `last` آخر يوم منشور فيه. من يناير 2016.
- لو مصدر فشل، القيم القديمة بتاعته بتفضل زي ما هي والباقي بيتحدّث.
