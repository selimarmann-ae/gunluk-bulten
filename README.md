# Günlük Bülten

Site: https://selimarmann-ae.github.io/gunluk-bulten/

| Dosya | Görevi |
|---|---|
| `data.json` | Günün verisi. Hafta içi 07:00 ile 12:00 arasında, yeni veri geldikçe yenilenir. |
| `gecmis.json` | Grafiklerin geçmişi (13 değerin son üç aya kadarki gün sonu değerleri), tahvillerin ve kıyaslandıkları Hazine tahvillerinin getirisi, günün cümlesi, günün alert'leri, sıradaki tarihler ve haftalık özet. Yalnız `gecmis.py` yazar. |
| `alert-ayar.json` | Alert eşikleri. Eşik değiştirmek için yalnız bu dosyadaki sayı değişir, sonraki güncellemede geçerli olur. |
| `takvim.json` | Sıradaki tarihler: enflasyon, TCMB ve Fed kararları, kuponlar, itfa hakkı ve anapara günleri. Yalnız resmî kaynaktan doğrulanan tarih elle yazılır, sonraki güncellemede siteye çıkar. |
| `index.html` | Site |
| `manifest.webmanifest`, `simge/` | Site ana ekrana eklenince uygulama gibi açılsın diye: adı ve simgesi. Önbellek (service worker) bilerek yok, eski bülten yeniymiş gibi görünmesin. |
| `widget-kodu.js` | Widget'ın tasarımı. Telefon bunu siteden okur. |
| `telefon-kodu.js` | Scriptable'a bir kez yapıştırılan kısa kod |
| `kurulum.html` | Telefona kurulum adımları ve kodu kopyalama düğmesi |
| `tahvil.py` | Üç tahvilin alış fiyatını, bunların ve kıyaslandıkları Hazine tahvillerinin getirisini Gedik bülteninden okur, fiyatların ait olduğu kapanış gününü yazar. Bülteni Gedik'in iki liste sayfasında ve ana sayfasında arar. Bültene ilk kez giren 50 mn ve üstü şirket ve banka tahvillerini `yeniIhrac` satırında gösterir, Hazine'nin tahvilleri ve sukukları hariç |
| `haber.py` | SPK bültenlerinin tam metnini, Enerji Günlüğü haberlerini ve Resmî Gazete'de EPDK, Enerji Bakanlığı, TCMB, BDDK ve Hazine/vergi kararlarını, Cumhurbaşkanlığı'nın da enerji, KKDF, gecikme zammı ve Orta Vadeli Program belgelerini okur; hepsinin tam metninde şirket adlarını arar |
| `haber-ayar.json` | `gizle`: şimdilik gösterilmeyecek haber konuları (geçici olarak PTF), yeniden göstermek için boşaltılır. `adlar`: metinlerde aranan şirket adları. `kaynakOlmaz`: haberde kaynak olarak kullanılmayan siteler. |
| `gecmis.py` | doviz.com'dan 7 değeri ve geçmişini okur, orada bulunamayan beşini (USD 5Y, TL 2Y, TL 10Y, BIST 100, USD/TRY) Gedik'in Günlük Bülten'inden tamamlar; `python3 gecmis.py ekle` günün kalan değerlerini ve getirileri geçmişe ekler, günün cümlesini yazar, alert'leri hesaplar, sıradaki tarihleri kopyalar, haftanın ilk iş gününde haftalık özeti hesaplar. `python3 gecmis.py hafta` geçen haftanın haberlerini numaralı listeler, `python3 gecmis.py hafta 4 1 7` seçilenleri özete yazar. `python3 gecmis.py doldur` son üç ayın eksik bültenlerini Gedik arşivinden tamamlar, günlük işleyişte gerekmez |
| `kontrol.mjs` | Yayından önce `data.json` denetimi: `node kontrol.mjs`. `takvim.json` hatalıysa yalnız uyarır |
| `araclar/` | Yayından önce deneme: `node araclar/site-dene.mjs`, `node araclar/widget-dene.mjs çıktı.png` ve `python3 araclar/alert-dene.py` (kurallar ve örnek senaryolar) |
| `.github/workflows/alarm.yml` | Hafta içi 07:47 ve 11:47 alarmı: site güncel değilse GitHub e-posta gönderir. Kuralı `araclar/alarm.py` dosyasında. |
| `yazi/` | Inter yazı tipi. Yalnız Apple dışı cihazlarda kullanılır; iPhone ve Mac kendi yazı tipini kullanır. |

Sabahın sırası: `tahvil.py`, `gecmis.py`, haberler ve kalan değerler, `kontrol.mjs`, `gecmis.py ekle`, haftanın ilk iş gününde `gecmis.py hafta`, yayın.

Kurallar:
- Günün cümlesini yapay zekâ değil kural yazar (`gecmis.py`): her hareket, o değerin son bir aydaki olağan günlük hareketine bölünür, en çok iki değer söylenir. Bir tahvilin TR Hazine farkı bir günde en az 0,40 puan değiştiyse cümle onunla başlar (eşik `alert-ayar.json` içinde).
- TR Hazine farkı, tahvilin alış getirisi eksi vadesi en yakın dolar cinsi Hazine tahvilinin alış getirisidir, ikisi aynı bültenden: GDZ için 26/04/2029, ADM için 15/01/2031, Aydem Yenilenebilir için 13/07/2030. Hazine tahvili kodla değil adı, vadesi, kuponu ve para birimiyle bulunur. Ülke bileşeni aynı Hazine tahvilinin ABD 5 yıllığa farkıdır. Hazine getirisi okunamazsa sitedeki çubuk tek parça kalır.
- "3 Ay", üç aylık geçmişi dolan ilk değerle birlikte kendiliğinden açılır; geçmişi yetmeyen değer 1 ayda kalır ve bunu yazar.
- Sıradaki tarihler tahmin edilmez: resmî takvimde yayımlanmamış tarih boş kalır. Günü geçen tarih kendiliğinden gizlenir. Site dört tarih, ekstra büyük widget yalnız en yakınını gösterir; alert günü ve "kontrol edilemedi" notu varken widget'ta yazılmaz. İkisinde de o gün "Bugün", bir gün önce "Yarın" yazar; widget yenilenene kadar değişmediği için bu yazı varken 00:01'de bir kez daha yenilenir.
- Haberin simgesi türünü söyler: GDZ, ADM veya Aydem adı geçen haber, kredi notu, Resmî Gazete, gerçekleşmiş eurobond ihracı, SPK bülteni, Enerji Günlüğü. Türü bulan satır (`haberTuru`) `index.html`, `widget-kodu.js` ve `kontrol.mjs` içinde aynıdır. Sıra: önce şirket adı, sonra kredi notu, sonra diğer kaynaklar tur tur, her turda birer haber.
- Resmî Gazete'de ilgili karar yoksa haber eklenmez. Taranmış, gövdesi resim olan veya harfleri bozuk çıkan sayfayı makine okur; yazılacak sayı sayfanın resminden doğrulanır.
- Cumhurbaşkanlığı'nın karar, kararname ve genelgeleri başlığına göre seçilir: elektrik, doğal gaz, enerji, nükleer, petrol veya aydınlatma geçenler alınır (enerji anlaşmalarının onayı da böyle bir karardır). KKDF kesintisi, gecikme zammı ve Orta Vadeli Program kararları da alınır. Kamulaştırma, atama ve vekâlet işlemleri alınmaz.
- Resmî Gazete'nin sitesi isteklerin bir kısmını hiç yanıtlamaz. `haber.py` 3 saniye susan isteği bırakıp yineler, indirmeye toplam 75 saniye ayırır, önce EPDK ve diğer ilgili kurumların belgelerini indirir. Yetişmeyen, yarım veya bozuk inen belge `hata` satırında adıyla yazar; aynı klasörle ikinci çalıştırma yalnız onları indirir.
- Haftalık özet haftanın ilk iş gününde sitenin başındadır, widget'ta yoktur. En büyük üç hareket kuralla seçilir: her değerin haftalık değişimi, kendi olağan haftalık hareketine bölünür. Brent, kontratının bittiği haftada karşılaştırmaya girmez: iki ayrı kontratın farkı fiyat hareketi sanılır. Tahvillerin fiyat, getiri ve TR Hazine farkı değişimi aynı iki kapanıştan hesaplanır, biri yoksa o alan boş kalır. Haberler o hafta yayımlandığı gibi durur, yeni cümle yazılmaz. Başlığı gün içinde düzeltilen haber bir kez listelenir: haberi adresi belirler, yalnız SPK bülteninde ve aynı belgeden çıkan ayrı kararlarda başlığına da bakılır.
- Paylaşılan özet metni sayfadaki değerlerden kurulur; kişi adı ve bağlantı içermez.
- Sayfanın en altındaki ünlemli "Yenilikler" düğmesi sitedeki yenilikleri gösterir, günlük veriyi değil; fiyat haberi sanılmasın diye üst bölümde durmaz. Metni `index.html` içindeki `#yenilikler` bölümünde elle yazılır: görünen bir değişiklik yayımlanınca yayın günü ve kısa maddeler yenilenir, düğmedeki tarih oradan gelir. Maddenin `data-simge` adı bir haber türüdür veya `YENI_SIMGE` içindedir.
- Yeşil iyi, kırmızı kötü demektir ve yalnız tahvil fiyatı ile borsalarda kullanılır. Faiz, risk primi, getiri, dolar/TL, Brent ve altın nötrdür, yönü ok söyler.
- Alert'e kural karar verir: son iki iş gününün yuvarlanmamış kapanışları arasındaki fark eşiğe eşitse veya onu aşıyorsa alert vardır. Red kötü, green iyi yöndeki hareket demektir. Altın alert üretmez. Şerit widget'ta ve sitede en üsttedir, sitede dokununca açılan pencerede aşılan eşik yazar.
- USD/TRY'nin red eşiği hafta sonu ve tatil öncesi kapanışta büyür. Kur her takvim günü biraz arttığı için o kapanış birkaç günün artışını birden taşır; taşıdığı her ek gün eşiği yarısı kadar büyütür: olağan gün %0,15, cuma %0,30, dört gün taşıyan kapanış %0,375. ABD yaz saatindeyken bu artış perşembe kapanışına da yazılabildiği için perşembe de cuma gibi sayılır. Green eşiği değişmez. Kural `gecmis.py` içindeki `tasidigi_gun`.
- Kapanışlardan biri eksik veya eskiyse alert üretilmez, widget'ta "kontrol edilemedi" yazar. Yalnız tahviller ve CDS, sabah bültenleri çıkana kadar (en geç 11:00) bir iş günü geriden gelebilir; o zaman şeritte tarihi yazar. Tatil günleri eksik gün sayılmaz; dini bayramlar her aralıkta `gecmis.py` içindeki `BAYRAM` listesine eklenir.
- Tahvil fiyatının günü, Gedik bülteninin üstündeki tarih değil bir önceki iş günüdür: bülten o günün piyasası açılmadan hazırlanır (21.12.2026 Pazartesi bülteni 18 Aralık kapanışını taşır). `bultenGunu` ve geçmiş hep fiyatın gününü yazar. İş günü tahvil piyasasınınkidir: yılbaşı, Noel ve Kutsal Cuma kapalı, Türkiye tatilleri açık sayılır. Yalnız Londra'nın kapalı olduğu Paskalya Pazartesisi ile Boxing Day'de (Noel ve Boxing Day hafta sonuna gelirse yerlerine geçen günler dahil) fiyat gelmezse eksik gün sayılmaz, gelirse kendi gününe yazılır.
- Bültenin günü Gedik'in sitesindeki başlıktan okunur ("Eurobond Fiyat Bülteni - 25.12.2026"), dosyanın adresinden değil: Gedik dosyayı ara sıra başka klasöre koyuyor, klasördeki tarih de bir gün eski olabiliyor. Liste sayfaları eski kalınca son bülten ana sayfadan bulunur. Sitenin abonelik istediği dosya alınmaz.
- Yeni bülten yoksa son bilinen tahvil fiyatı silinmez, sitede ve ekstra büyük widget'ta günüyle birlikte kalır. 5 günden eskiyse denetim yalnız uyarır.
- doviz.com'un, piyasanın kapalı olduğu günlere yazdığı satırlar alınmaz (örneğin ABD tatillerinde USD 5Y). USD 5Y'nin takvimi borsanın değil ABD tahvil piyasasınınkidir (SIFMA): Columbus Day ve Veterans Day de kapalıdır.
- doviz.com'da sayfası açılmayan veya son iş gününün satırı olmayan değer, Gedik'in o sabahki Günlük Bülten'inden alınır (hafta içi 09:00 civarında yüklenir). Bültenin yazdığı günlük değişim bizim önceki kapanışımızla tutmuyorsa değer alınmaz. USD 5Y'nin değişimi bültende yazmaz: yalnız düzeyi alınır, farkı boş kalır, o gün alert hesabına girmez. TLREF ve altın yedekte yoktur. doviz.com açılınca onun değeri geçer.
- Getiri, fiyatla aynı günün bülteninden okunamadıysa hiç gösterilmez.

Repo ve site herkese açıktır. Buraya yalnızca kamuya açık bilgi yazılır.
