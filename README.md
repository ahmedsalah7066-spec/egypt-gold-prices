# egypt-gold-prices

أسعار الذهب والفضة في السوق المصري (الصاغة) بالجنيه للجرام، تتحدّث تلقائياً مرتين يومياً عبر GitHub Actions.

Daily Egyptian local-market gold & silver prices (EGP per gram), updated automatically twice a day by GitHub Actions.

## الروابط / Endpoints

- آخر سعر / Latest: `https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/latest.json`
- سعر يوم محدد / A given day: `https://cdn.jsdelivr.net/gh/ahmedsalah7066-spec/egypt-gold-prices@main/data/history/YYYY-MM-DD.json`

## الصيغة / Format

```json
{
  "currency": "EGP",
  "updatedAt": "2026-12-09T10:17:00+02:00",
  "source": "iSagha",
  "sourceType": "local",
  "gold": { "24": 6580.0, "21": 5760.0, "18": 4935.0 },
  "silver": { "999": 95.0 }
}
```

`sourceType` = `local` (سعر الصاغة) أو `global` (السعر العالمي محوّلاً للجنيه، يُستخدم فقط لو تعذّر الوصول لأسعار الصاغة).

## تنبيه / Disclaimer

الأسعار استرشادية وقد تختلف عن سعر محل الصاغة الفعلي. Prices are indicative only.
