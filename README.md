# Günlük Bülten

Site: https://selimarmann-ae.github.io/gunluk-bulten/

| Dosya | Görevi |
|---|---|
| `data.json` | Günün verisi. Hafta içi her sabah yenilenir. |
| `gecmis.json` | Grafiklerin geçmişi: 13 değerin son üç aya kadarki gün sonu değerleri. Her sabah yenilenir. |
| `index.html` | Site |
| `widget-kodu.js` | Widget'ın tasarımı. Telefon bunu siteden okur. |
| `telefon-kodu.js` | Scriptable'a bir kez yapıştırılan kısa kod |
| `kurulum.html` | Telefona kurulum adımları ve kodu kopyalama düğmesi |
| `tahvil.py` | Üç tahvilin alış fiyatını Gedik bülteninden okur |
| `gecmis.py` | doviz.com'dan 7 değeri ve geçmişini okur; `python3 gecmis.py ekle` günün kalan değerlerini geçmişe ekler |
| `kontrol.mjs` | Yayından önce `data.json` denetimi: `node kontrol.mjs` |
| `araclar/` | Yayından önce deneme: `node araclar/site-dene.mjs` ve `node araclar/widget-dene.mjs çıktı.png` |
| `yazi/` | Inter yazı tipi. Yalnız Apple dışı cihazlarda kullanılır; iPhone ve Mac kendi yazı tipini kullanır. |

Sabahın sırası: `tahvil.py`, `gecmis.py`, haberler ve kalan değerler, `kontrol.mjs`, `gecmis.py ekle`, yayın.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
