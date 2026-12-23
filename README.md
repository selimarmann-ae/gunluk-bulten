# Günlük Bülten

Site: https://selimarmann-ae.github.io/gunluk-bulten/

| Dosya | Görevi |
|---|---|
| `data.json` | Günün verisi. Hafta içi 07:00 ile 12:00 arasında, yeni veri geldikçe yenilenir. |
| `gecmis.json` | Grafiklerin geçmişi (13 değerin son üç aya kadarki gün sonu değerleri), tahvillerin getirisi ve günün cümlesi. Yalnız `gecmis.py` yazar. |
| `index.html` | Site |
| `widget-kodu.js` | Widget'ın tasarımı. Telefon bunu siteden okur. |
| `telefon-kodu.js` | Scriptable'a bir kez yapıştırılan kısa kod |
| `kurulum.html` | Telefona kurulum adımları ve kodu kopyalama düğmesi |
| `tahvil.py` | Üç tahvilin alış fiyatını ve getirisini Gedik bülteninden okur |
| `gecmis.py` | doviz.com'dan 7 değeri ve geçmişini okur; `python3 gecmis.py ekle` günün kalan değerlerini ve getirileri geçmişe ekler, günün cümlesini yazar |
| `kontrol.mjs` | Yayından önce `data.json` denetimi: `node kontrol.mjs` |
| `araclar/` | Yayından önce deneme: `node araclar/site-dene.mjs` ve `node araclar/widget-dene.mjs çıktı.png` |
| `yazi/` | Inter yazı tipi. Yalnız Apple dışı cihazlarda kullanılır; iPhone ve Mac kendi yazı tipini kullanır. |

Sabahın sırası: `tahvil.py`, `gecmis.py`, haberler ve kalan değerler, `kontrol.mjs`, `gecmis.py ekle`, yayın.

Kurallar:
- Günün cümlesini yapay zekâ değil kural yazar (`gecmis.py`): her hareket, o değerin son bir aydaki olağan günlük hareketine bölünür, en çok iki değer söylenir.
- Faiz, risk primi ve getiri yeşil veya kırmızı olmaz, yönü ok söyler. Yeşil yukarı ve kırmızı aşağı yalnız fiyatlarda geçerlidir.
- Getiri, fiyatla aynı günün bülteninden okunamadıysa hiç gösterilmez.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
