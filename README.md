# Günlük Bülten

Site: https://selimarmann-ae.github.io/gunluk-bulten/

| Dosya | Görevi |
|---|---|
| `data.json` | Günün verisi. Hafta içi 07:00 ile 12:00 arasında, yeni veri geldikçe yenilenir. |
| `gecmis.json` | Grafiklerin geçmişi (13 değerin son üç aya kadarki gün sonu değerleri), tahvillerin getirisi, günün cümlesi ve günün alert'leri. Yalnız `gecmis.py` yazar. |
| `alert-ayar.json` | Alert eşikleri. Eşik değiştirmek için yalnız bu dosyadaki sayı değişir, sonraki güncellemede geçerli olur. |
| `index.html` | Site |
| `widget-kodu.js` | Widget'ın tasarımı. Telefon bunu siteden okur. |
| `telefon-kodu.js` | Scriptable'a bir kez yapıştırılan kısa kod |
| `kurulum.html` | Telefona kurulum adımları ve kodu kopyalama düğmesi |
| `tahvil.py` | Üç tahvilin alış fiyatını ve getirisini Gedik bülteninden okur |
| `haber.py` | SPK bültenlerinin tam metnini ve Enerji Günlüğü haberlerini okur |
| `haber-ayar.json` | Şimdilik gösterilmeyecek haber konuları (geçici olarak PTF). Yeniden göstermek için `gizle` listesi boşaltılır. |
| `gecmis.py` | doviz.com'dan 7 değeri ve geçmişini okur; `python3 gecmis.py ekle` günün kalan değerlerini ve getirileri geçmişe ekler, günün cümlesini yazar, alert'leri hesaplar |
| `kontrol.mjs` | Yayından önce `data.json` denetimi: `node kontrol.mjs` |
| `araclar/` | Yayından önce deneme: `node araclar/site-dene.mjs`, `node araclar/widget-dene.mjs çıktı.png` ve `python3 araclar/alert-dene.py` (kurallar ve örnek senaryolar) |
| `.github/workflows/alarm.yml` | Hafta içi 07:47 ve 11:47 alarmı: site güncel değilse GitHub e-posta gönderir. Kuralı `araclar/alarm.py` dosyasında. |
| `yazi/` | Inter yazı tipi. Yalnız Apple dışı cihazlarda kullanılır; iPhone ve Mac kendi yazı tipini kullanır. |

Sabahın sırası: `tahvil.py`, `gecmis.py`, haberler ve kalan değerler, `kontrol.mjs`, `gecmis.py ekle`, yayın.

Kurallar:
- Günün cümlesini yapay zekâ değil kural yazar (`gecmis.py`): her hareket, o değerin son bir aydaki olağan günlük hareketine bölünür, en çok iki değer söylenir.
- Yeşil iyi, kırmızı kötü demektir ve yalnız tahvil fiyatı ile borsalarda kullanılır. Faiz, risk primi, getiri, dolar/TL, Brent ve altın nötrdür, yönü ok söyler.
- Alert'e kural karar verir: son iki iş gününün yuvarlanmamış kapanışları arasındaki fark eşiğe eşitse veya onu aşıyorsa alert vardır. Red kötü, green iyi yöndeki hareket demektir. Altın alert üretmez.
- Kapanışlardan biri eksik veya eskiyse alert üretilmez, widget'ta "kontrol edilemedi" yazar. Yalnız CDS bir iş günü geriden gelebilir, o zaman şeritte tarihi yazar. Tatil günleri eksik gün sayılmaz; dini bayramlar her aralıkta `gecmis.py` içindeki `BAYRAM` listesine eklenir.
- Getiri, fiyatla aynı günün bülteninden okunamadıysa hiç gösterilmez.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
