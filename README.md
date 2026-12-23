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
| `tahvil.py` | Üç tahvilin alış fiyatını ve getirisini Gedik bülteninden okur, fiyatların ait olduğu kapanış gününü yazar |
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
- Kapanışlardan biri eksik veya eskiyse alert üretilmez, widget'ta "kontrol edilemedi" yazar. Yalnız tahviller ve CDS, sabah bültenleri çıkana kadar (en geç 11:00) bir iş günü geriden gelebilir; o zaman şeritte tarihi yazar. Tatil günleri eksik gün sayılmaz; dini bayramlar her aralıkta `gecmis.py` içindeki `BAYRAM` listesine eklenir.
- Tahvil fiyatının günü, Gedik bülteninin üstündeki tarih değil bir önceki iş günüdür: bülten o günün piyasası açılmadan hazırlanır (21.12.2026 Pazartesi bülteni 18 Aralık kapanışını taşır). `bultenGunu` ve geçmiş hep fiyatın gününü yazar. İş günü tahvil piyasasınınkidir: yılbaşı, Noel ve Kutsal Cuma kapalı, Türkiye tatilleri açık sayılır.
- Yeni bülten yoksa son bilinen tahvil fiyatı silinmez, sitede ve ekstra büyük widget'ta günüyle birlikte kalır. 5 günden eskiyse denetim yalnız uyarır.
- doviz.com'un, piyasanın kapalı olduğu günlere yazdığı satırlar alınmaz (örneğin ABD tatillerinde USD 5Y).
- Getiri, fiyatla aynı günün bülteninden okunamadıysa hiç gösterilmez.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
