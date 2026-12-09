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
  "gold": { "24": 6737.25, "21": 5895.0, "18": 5052.75 },
  "goldSell": { "24": 6794.25, "21": 5945.0, "18": 5095.75 },
  "silver": { "999": 80.0 },
  "silverSell": { "999": 83.0 }
}
```

- `gold` / `silver`: سعر **الشراء** (السعر الذي يشتري به الصائغ منك) / dealer buy price.
- `goldSell` / `silverSell`: سعر **البيع** (السعر الذي يبيع به الصائغ) / dealer sell price.

المصدر: [آي صاغة iSagha](https://market.isagha.com/prices) — يُقرأ مرتين يومياً فقط.

`sourceType` = `local` (سعر الصاغة) أو `global` (السعر العالمي محوّلاً للجنيه، يُستخدم فقط لو تعذّر الوصول لأسعار الصاغة).

## تنبيه / Disclaimer

الأسعار استرشادية وقد تختلف عن سعر محل الصاغة الفعلي. Prices are indicative only.
