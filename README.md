# Günlük Bülten

Site: https://selimarmann-ae.github.io/gunluk-bulten/

| Dosya | Görevi |
|---|---|
| `data.json` | Günün verisi. Hafta içi 07:00 ile 12:00 arasında, yeni veri geldikçe yenilenir. |
| `gecmis.json` | Grafiklerin geçmişi (13 değerin son üç aya kadarki gün sonu değerleri), tahvillerin ve kıyaslandıkları Hazine tahvillerinin getirisi, günün cümlesi, günün alert'leri ve sıradaki tarihler. Yalnız `gecmis.py` yazar. |
| `alert-ayar.json` | Alert eşikleri. Eşik değiştirmek için yalnız bu dosyadaki sayı değişir, sonraki güncellemede geçerli olur. |
| `takvim.json` | Sıradaki tarihler: enflasyon, TCMB ve Fed kararları, kuponlar, itfa hakkı ve anapara günleri. Yalnız resmî kaynaktan doğrulanan tarih elle yazılır, sonraki güncellemede siteye çıkar. |
| `index.html` | Site |
| `widget-kodu.js` | Widget'ın tasarımı. Telefon bunu siteden okur. |
| `telefon-kodu.js` | Scriptable'a bir kez yapıştırılan kısa kod |
| `kurulum.html` | Telefona kurulum adımları ve kodu kopyalama düğmesi |
| `tahvil.py` | Üç tahvilin alış fiyatını, bunların ve kıyaslandıkları Hazine tahvillerinin getirisini Gedik bülteninden okur, fiyatların ait olduğu kapanış gününü yazar |
| `haber.py` | SPK bültenlerinin tam metnini ve Enerji Günlüğü haberlerini okur |
| `haber-ayar.json` | Şimdilik gösterilmeyecek haber konuları (geçici olarak PTF). Yeniden göstermek için `gizle` listesi boşaltılır. |
| `gecmis.py` | doviz.com'dan 7 değeri ve geçmişini okur; `python3 gecmis.py ekle` günün kalan değerlerini ve getirileri geçmişe ekler, günün cümlesini yazar, alert'leri hesaplar, sıradaki tarihleri kopyalar. `python3 gecmis.py doldur` son üç ayın eksik bültenlerini Gedik arşivinden tamamlar, günlük işleyişte gerekmez |
| `kontrol.mjs` | Yayından önce `data.json` denetimi: `node kontrol.mjs`. `takvim.json` hatalıysa yalnız uyarır |
| `araclar/` | Yayından önce deneme: `node araclar/site-dene.mjs`, `node araclar/widget-dene.mjs çıktı.png` ve `python3 araclar/alert-dene.py` (kurallar ve örnek senaryolar) |
| `.github/workflows/alarm.yml` | Hafta içi 07:47 ve 11:47 alarmı: site güncel değilse GitHub e-posta gönderir. Kuralı `araclar/alarm.py` dosyasında. |
| `yazi/` | Inter yazı tipi. Yalnız Apple dışı cihazlarda kullanılır; iPhone ve Mac kendi yazı tipini kullanır. |

Sabahın sırası: `tahvil.py`, `gecmis.py`, haberler ve kalan değerler, `kontrol.mjs`, `gecmis.py ekle`, yayın.

Kurallar:
- Günün cümlesini yapay zekâ değil kural yazar (`gecmis.py`): her hareket, o değerin son bir aydaki olağan günlük hareketine bölünür, en çok iki değer söylenir. Bir tahvilin TR Hazine farkı bir günde en az 0,40 puan değiştiyse cümle onunla başlar (eşik `alert-ayar.json` içinde).
- TR Hazine farkı, tahvilin alış getirisi eksi vadesi en yakın dolar cinsi Hazine tahvilinin alış getirisidir, ikisi aynı bültenden: GDZ için 26/04/2029, ADM için 15/01/2031, Aydem Yenilenebilir için 13/07/2030. Hazine tahvili kodla değil adı, vadesi, kuponu ve para birimiyle bulunur. Ülke bileşeni aynı Hazine tahvilinin ABD 5 yıllığa farkıdır. Hazine getirisi okunamazsa sitedeki çubuk tek parça kalır.
- "3 Ay", üç aylık geçmişi dolan ilk değerle birlikte kendiliğinden açılır; geçmişi yetmeyen değer 1 ayda kalır ve bunu yazar.
- Sıradaki tarihler tahmin edilmez: resmî takvimde yayımlanmamış tarih boş kalır. Günü geçen tarih kendiliğinden gizlenir. Site dört tarih, ekstra büyük widget yalnız en yakınını gösterir; alert günü ve "kontrol edilemedi" notu varken widget'ta yazılmaz.
- Yeşil iyi, kırmızı kötü demektir ve yalnız tahvil fiyatı ile borsalarda kullanılır. Faiz, risk primi, getiri, dolar/TL, Brent ve altın nötrdür, yönü ok söyler.
- Alert'e kural karar verir: son iki iş gününün yuvarlanmamış kapanışları arasındaki fark eşiğe eşitse veya onu aşıyorsa alert vardır. Red kötü, green iyi yöndeki hareket demektir. Altın alert üretmez. Şerit widget'ta ve sitede en üsttedir, sitede dokununca açılan pencerede aşılan eşik yazar.
- Kapanışlardan biri eksik veya eskiyse alert üretilmez, widget'ta "kontrol edilemedi" yazar. Yalnız tahviller ve CDS, sabah bültenleri çıkana kadar (en geç 11:00) bir iş günü geriden gelebilir; o zaman şeritte tarihi yazar. Tatil günleri eksik gün sayılmaz; dini bayramlar her aralıkta `gecmis.py` içindeki `BAYRAM` listesine eklenir.
- Tahvil fiyatının günü, Gedik bülteninin üstündeki tarih değil bir önceki iş günüdür: bülten o günün piyasası açılmadan hazırlanır (21.12.2026 Pazartesi bülteni 18 Aralık kapanışını taşır). `bultenGunu` ve geçmiş hep fiyatın gününü yazar. İş günü tahvil piyasasınınkidir: yılbaşı, Noel ve Kutsal Cuma kapalı, Türkiye tatilleri açık sayılır. Yalnız Londra'nın kapalı olduğu Paskalya Pazartesisi ile Boxing Day'de (Noel ve Boxing Day hafta sonuna gelirse yerlerine geçen günler dahil) fiyat gelmezse eksik gün sayılmaz, gelirse kendi gününe yazılır.
- Yeni bülten yoksa son bilinen tahvil fiyatı silinmez, sitede ve ekstra büyük widget'ta günüyle birlikte kalır. 5 günden eskiyse denetim yalnız uyarır.
- doviz.com'un, piyasanın kapalı olduğu günlere yazdığı satırlar alınmaz (örneğin ABD tatillerinde USD 5Y). USD 5Y'nin takvimi borsanın değil ABD tahvil piyasasınınkidir (SIFMA): Columbus Day ve Veterans Day de kapalıdır.
- Getiri, fiyatla aynı günün bülteninden okunamadıysa hiç gösterilmez.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
