#!/usr/bin/env python3
"""Alert hesabını, TR Hazine farkını, günün cümlesini, sıradaki tarihleri, haftalık özeti, haber süzgeçlerini, Gedik'in bülten listesini, doviz.com'un yedeğini ve
değerlerin kaynak kaydını örnek veriyle dener. Gerçek data.json ve gecmis.json dosyalarına dokunmaz, ağa çıkmaz.
Kullanım: python3 araclar/alert-dene.py                     kuralları sınar (hata varsa çıkış kodu 1)
          python3 araclar/alert-dene.py SENARYO KLASÖR      o senaryonun örnek dosyalarını klasöre yazar; sonra: VERI=KLASÖR node araclar/widget-dene.mjs çıktı.png
Senaryolar: yok, red, green, karışık, ayrışma, eşik, eksik, eksik-red, tahvil-geride. Tarih de yazılabilir (2026-12-02): o sabahın bülteni gerçek geçmişle
yeniden kurulur, haberler bugünündür; widget'ı çizerken SIMDI=2026-12-02T09:00:00Z de ver"""
import contextlib, copy, datetime as dt, http.server, io, json, os, re, shutil, subprocess, sys, tempfile, threading, time, types
from decimal import Decimal

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.dont_write_bytecode = True
sys.path.insert(1, os.path.join(KOK, "araclar"))
import gecmis as G  # noqa: E402
import haber as H  # noqa: E402
import tahvil as T  # noqa: E402
from alarm import sorunlar  # noqa: E402

ESIK = G.esikleri_oku()
YUZDELI = ("TLREF", "USD 5Y", "TL 2Y", "TL 10Y")
GETIRI_PAYI = {"GDZ Elektrik": -0.59, "ADM Elektrik": -0.37, "Aydem Yen.": -0.4}  # örnekte 1 puanlık fiyat değişiminin getiriye yaklaşık etkisi (Aralık 2026 bültenleri)


def ornek(farklar, bu, sil=(), degisimsiz=(), eski=()):
    """Son iş günlerine gerçek geçmişten alınmış değerler (tahvillerde bütün geçmiş, diğerlerinde 22 gün), son güne istenen fark. farklar: {ad: fark, kendi biriminde}
    sil: {ad: sondan kaçıncı gün silinsin}, eski: {ad: son kaç gün silinsin}, degisimsiz: listede farkı boş kalan değerler"""
    seriler, getiri, _ = G.ac()
    d = json.load(open(G.VERI, encoding="utf-8"))
    d.update(at=dt.datetime.combine(bu, dt.time(4, 40)).isoformat() + "Z", gun=G.onceki_gun(bu, G.tr_tatili))
    satirlar = {re.sub(r" \d\d\.\d\d$", "", x["name"]): x for x in d["rates"] + d["markets"]}  # "CDS 30.12" > "CDS", ayın her gününde
    s2, sil, eski = {}, dict(sil), dict(eski)
    for ad in G.SIRA:
        tur, kapali, gunler = G.cumle_turu(ad), G.TAKVIM.get(ad, G.tr_tatili), []
        g = bu.isoformat()
        kac = len(seriler[ad]) + 1 if tur == "tahvil" else 22
        for _ in range(kac):
            g = G.onceki_gun(dt.date.fromisoformat(g), kapali)
            gunler.insert(0, g)
        ham = [seriler[ad][x] for x in sorted(seriler[ad])][1 - kac:]
        ham = [ham[0]] * (kac - 1 - len(ham)) + ham
        a, f = Decimal(str(ham[-1])), Decimal(str(farklar.get(ad, 0)))
        if tur == "piyasa":
            hane, oran = 4 if ad == "USD/TRY" else 2, 1 + f / 100
            k = round(a * 10 ** hane)  # önceki kapanış, fark eklenince de küsuratsız çıkan en yakın fiyata çekilir: yuvarlama %2,5'i %2,4999 yapmasın
            a = Decimal(next((x for i in range(k // 200) for x in (k - i, k + i) if x * oran % 1 == 0), k)) / 10 ** hane
            b = round(a * oran, hane)
        else:
            b = a + f / (100 if tur == "faiz" else 1)
        ham[-1] = float(a)
        s2[ad] = dict(zip(gunler, ham + [float(b)]))
        for x in gunler[len(gunler) - eski.get(ad, 0):]:
            del s2[ad][x]
        if ad in sil:
            del s2[ad][gunler[-1 - sil[ad]]]
        kalan = sorted(s2[ad])
        son, once = s2[ad][kalan[-1]], s2[ad][kalan[-2]]
        if tur == "tahvil":
            next(x for x in d["bonds"] if x["name"] == ad)["price"] = G.yaz(son, 3)
            d["bultenGunu"] = kalan[-1]
            for x, etki in ((ad, float(f) * GETIRI_PAYI[ad]), (G.KIYAS[ad], 0)):  # Hazine'nin getirisi sabit: fark yalnız tahvilden gelir
                v = [getiri[x][y] for y in sorted(getiri[x])]
                getiri[x] = {y: z for y, z in zip(gunler, v + [round(v[-1] + etki, 3)]) if y in s2[ad]}
            continue
        r = satirlar[ad]
        metin, yon = G.degisim("faiz" if tur == "faiz" else "piyasa", son, once) if tur != "cds" else (G.yaz(abs(son - once), 1).removesuffix(",0") + " bp", "up" if son > once else "down" if son < once else "flat")
        r.update(value=("%" if ad in YUZDELI else "") + G.yaz(son, 1 if ad == "CDS" else 2), change="" if ad in degisimsiz else metin, dir="flat" if ad in degisimsiz else yon)
        if ad == "CDS":
            r["name"] = f"CDS {kalan[-1][8:]}.{kalan[-1][5:7]}"
    return d, s2, getiri


# Her değerin eşiğinin çok altında kalan sakin bir gün
SAKIN = {"GDZ Elektrik": -0.22, "ADM Elektrik": 0.08, "Aydem Yen.": 0.11, "TLREF": 0, "USD 5Y": -0.9, "TL 2Y": 2, "TL 10Y": -3, "CDS": -3.1, "BIST 100": 0.64, "S&P 500": -0.42, "USD/TRY": 0.04, "Brent": 1.12, "Altın": -0.48}
SENARYO = {
    "yok": {},
    "red": {"farklar": {"CDS": 52}},
    "green": {"farklar": {"USD 5Y": -15}},
    "karışık": {"farklar": {"CDS": 52, "BIST 100": -4.1, "GDZ Elektrik": -2.183, "TLREF": 135, "USD 5Y": -15, "S&P 500": 3.19, "Brent": -8.67}},
    "ayrışma": {"farklar": {"GDZ Elektrik": -0.93}},  # alert yok, TR Hazine farkı 0,55 puan açılır: cümle onunla başlar
    "eşik": {"farklar": {"TL 2Y": 100, "Aydem Yen.": -1, "BIST 100": 3, "TL 10Y": 74, "CDS": 19.9, "S&P 500": 2.49, "ADM Elektrik": -0.999}},
    "eksik": {"sil": {"TL 10Y": 1}, "eski": {"GDZ Elektrik": 2, "ADM Elektrik": 2, "Aydem Yen.": 2}},
    "eksik-red": {"farklar": {"CDS": 24.1, "TL 2Y": 304}, "sil": {"TL 2Y": 1}, "eski": {"CDS": 1}},
    "tahvil-geride": {},  # sabah 08:00: Gedik bülteni daha çıkmadı, elde bir önceki iş gününün fiyatı var
}


def tahvil_geride(farklar, bu, n=1, saat="04:40"):
    """Tahviller n iş günü geride. farklar: elde kalan son günün farkı, puan"""
    d, s, g = ornek(SAKIN, bu, eski={ad: n for ad in G.TAHVIL})
    for ad in G.TAHVIL:
        once, son = sorted(s[ad])[-2:]
        s[ad][once] = round(s[ad][son] - farklar.get(ad, SAKIN[ad]), 3)
    d["at"] = d["at"].replace("T04:40", "T" + saat)
    return d, s, g


def senaryo(ad, bu):
    oz = copy.deepcopy(SENARYO[ad])
    farklar = {**SAKIN, **oz.pop("farklar", {})}
    if ad == "tahvil-geride":
        return tahvil_geride({"GDZ Elektrik": -1.303}, bu)
    if ad == "eksik-red":  # CDS bir iş günü geride: büyük fark, elde kalan son günde
        d, s, g = ornek({**farklar, "CDS": 0}, bu, **oz)
        gunler = sorted(s["CDS"])
        s["CDS"][gunler[-1]] = s["CDS"][gunler[-2]] + 24.1
        r = next(x for x in d["rates"] if x["name"].startswith("CDS"))
        r.update(value=G.yaz(s["CDS"][gunler[-1]], 1), change="24,1 bp", dir="up")
        s["CDS"][gunler[-1]] = G.sayi(r["value"])
        s["CDS"][gunler[-2]] = round(s["CDS"][gunler[-1]] - 24.1, 1)
        return d, s, g
    return ornek(farklar, bu, **oz)


def gecmis_gun(bu):
    """O sabah 11:40'ta eldeki gerçek değerler: bir önceki güne kadarki geçmiş, liste de onun son iki gününden"""
    kes = lambda grup: {ad: {g: v for g, v in s.items() if g < bu.isoformat()} for ad, s in grup.items()}
    (seriler, getiri), d = map(kes, G.ac()[:2]), json.load(open(G.VERI, encoding="utf-8"))
    d.update(at=f"{bu}T08:40:00Z", gun=G.onceki_gun(bu, G.tr_tatili), bultenGunu=max(seriler[G.TAHVIL[0]]))
    for b in d["bonds"]:
        b["price"] = G.yaz(seriler[b["name"]][d["bultenGunu"]], 3)
    for r in d["rates"] + d["markets"]:
        ad = "CDS" if r["name"].startswith("CDS") else r["name"]
        once, son = sorted(seriler[ad])[-2:]
        a, b, tur = seriler[ad][once], seriler[ad][son], G.cumle_turu(ad)
        metin, yon = G.degisim(tur, b, a) if tur != "cds" else (G.yaz(abs(b - a), 1).removesuffix(",0") + " bp", "up" if b > a else "down" if b < a else "flat")
        deger = G.yaz(b, 2)
        r.update(name=f"CDS {son[8:]}.{son[5:7]}" if ad == "CDS" else ad, value=("%" if ad in YUZDELI else "") + (deger.rstrip("0").rstrip(",") if ad == "CDS" else deger), change=metin, dir=yon)
    return d, seriler, getiri


def yaz_klasore(ad, klasor):
    if ad[:2] == "20":
        bu = dt.date.fromisoformat(ad)
        d, s, getiri = gecmis_gun(bu)
    else:
        bu = G.bugun()
        d, s, getiri = senaryo(ad, bu)
        d["at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tarihler = {x: max(s[x]) for x in G.SIRA if x not in G.TAHVIL}
    alert = G.alertleri_hesapla(d, s, ESIK)
    os.makedirs(klasor, exist_ok=True)
    G.GECMIS = os.path.join(klasor, "gecmis.json")
    G.kaydet(s, getiri, G.gunun_cumlesi(d, s, tarihler, getiri), alert, G.siradaki_tarihler(bu))
    with open(os.path.join(klasor, "data.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print(f"{ad}: {G.alert_ozeti(alert)}")


# Resmî Gazete örneği: başlıklar gerçek kararlardan, sayfa düzeni eski (tablo, windows-1254) ve yeni (div) fihristten kısaltılmıştır
RG_ESKI = """<html><head><meta http-equiv="Content-Type" content="text/html; charset=windows-1254"></head><body><table><tr><td><p>YÜRÜTME VE İDARE BÖLÜMÜ</p><p>YÖNETMELİKLER</p>
<p>–– <a href="20261228-1.htm">Elektrik Piyasası Yan Hizmetler Yönetmeliğinde Değişiklik Yapılmasına Dair Yönetmelik</a></p><p>–– <a href="20261228-2.htm">Örnek Üniversitesi Enerji Verimliliği Merkezi Yönetmeliği</a></p>
<p>TEBLİĞLER</p><p>–– <a href="https://www.resmigazete.gov.tr/eskiler/2026/12/20261228-3.htm">Bazı Maddelerin İthaline İlişkin Tebliğ</a></p><p>–– <a href="20261228-4.htm">Katma Değer Vergisi Genel Uygulama Tebliğinde Değişiklik</a></p>
<p>YARGI BÖLÜMÜ</p><p>–– <a href="20261228-5.htm">Enerji Piyasası Düzenleme Kurumu ile ilgili Danıştay kararı</a></p><p>İLÂN BÖLÜMÜ</p><p><a href="ilanlar/eskiilanlar/2026/12/20261228-6.htm">Yargı İlânları</a></p></td></tr></table></body></html>"""
RG_YENI = """<html><head><meta charset="utf-8"></head><body><div class="card-title">YÜRÜTME VE İDARE BÖLÜMÜ</div><div>KURUL KARARLARI</div>
<div class="fihrist-item"><a href="/eskiler/2026/12/20261229-1.pdf">Enerji Piyasası Düzenleme Kurulunun 24/12/2026 Tarihli ve 15162 Sayılı Kararı</a></div>
<div class="fihrist-item"><a href="/eskiler/2026/12/20261229-2.htm">Acele Kamulaştırma Kararı (Enerji iletim hattı)</a></div></body></html>"""
RG_BELGE = {"20261228-1.htm": "Enerji Piyasası Düzenleme Kurumundan:<p>MADDE 1</p>", "20261228-3.htm": "Ticaret Bakanlığından:<p>MADDE 1</p>",
            "20261228-4.htm": "Hazine ve Maliye Bakanlığından:<p>GDZ Elektrik için örnek satır</p>", "20261229M1-1.htm": "Türkiye Cumhuriyet Merkez Bankasından:<p>MADDE 1</p>"}


def pdf(sayfalar):
    """Küçük bir PDF'in baytları. sayfalar: [(metin, sayfadaki resmin inç olarak eni; 0 ise resim yok)]"""
    metin = lambda m: "BT /F1 9 Tf 40 700 Td 12 TL " + " ".join(f"({m[i:i + 80]}) Tj T*" for i in range(0, len(m), 80)) + " ET"
    icerik = [metin(m) + (f" q {en * 72:.0f} 0 0 60 40 300 cm /R Do Q" if en else "") for m, en in sayfalar]
    nesneler = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {len(sayfalar)}/Kids[{' '.join(f'{5 + 2 * i} 0 R' for i in range(len(sayfalar)))}]>>", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
                f"<</Type/XObject/Subtype/Image/Width 600/Height 60/ColorSpace/DeviceGray/BitsPerComponent 8/Length 36000>>stream\n{'x' * 36000}\nendstream"]
    for i, x in enumerate(icerik):
        nesneler += [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R>>/XObject<</R 4 0 R>>>>/Contents {6 + 2 * i} 0 R>>", f"<</Length {len(x)}>>stream\n{x}\nendstream"]
    return ("%PDF-1.4\n" + "".join(f"{i} 0 obj\n{x}\nendobj\n" for i, x in enumerate(nesneler, 1)) + f"trailer<</Root 1 0 R/Size {len(nesneler) + 1}>>\n%%EOF\n").encode("latin-1")


class Yavas(int):
    """Toplanırken bekleyen sayı: araya başka iş parçacığı girer, kilitsiz sayaç eksik kalır"""
    def __radd__(self, o):
        time.sleep(0.002)
        return int(o) + int(self)


def gazete_dene(bugun, dosyalar, yanitsiz=(), klasor=None, ayni=8):
    """haber.gazete, ağ yerine verilen sayfalarla. dosyalar: {dosya adı: bayt}, yanitsiz: süresi içinde hiç yanıt gelmeyen dosyalar. Dönen: (kararlar, alınamayanlar, şirket adı geçen yerler, istenen dosyalar)"""
    istenen = []

    def al(adres, yol, bitis):
        ad = adres.rsplit("/", 1)[1]
        istenen.append(ad)
        if ad in yanitsiz:
            return 0, Yavas(3)
        if ad in dosyalar:
            open(yol, "wb").write(dosyalar[ad])
        return (200 if ad in dosyalar else 404), 0
    eski, H.gazete_al, H.bugun, H.RG_AYNI_ANDA = (H.gazete_al, H.bugun, H.RG_AYNI_ANDA), al, lambda: bugun, ayni
    try:
        with tempfile.TemporaryDirectory() as t:
            sonuc, eksik = H.gazete(klasor or t, (bugun - dt.timedelta(1)).isoformat(), t)
            return sonuc, eksik, H.adi_gecenler({"spk": [], "gazete": sonuc, "enerji": []}, t), istenen
    finally:
        H.gazete_al, H.bugun, H.RG_AYNI_ANDA = eski


class Suskun(http.server.BaseHTTPRequestHandler):
    """Resmî Gazete gibi davranan sunucu: "/iki" ilk iki istekte susar, "/hic" hiç yanıt vermez"""
    sayac = {}

    def do_GET(self):
        n = self.sayac[self.path] = self.sayac.get(self.path, 0) + 1
        if self.path == "/hic" or self.path == "/iki" and n < 3:
            return time.sleep(6)
        self.send_response(404 if self.path == "/yok" else 200)
        self.end_headers()
        self.wfile.write(b"tamam")

    def log_message(self, *_):
        pass


def kart(baslik, adres, abonelik=False):
    """Gedik'in sayfasındaki bir bülten kaydı"""
    return json.dumps({"title": baslik, "summaryTitle": None, "pdfUrl": "https://cdn.gedik.com/" + adres, "subscriptionRequired": abonelik}, ensure_ascii=False, separators=(",", ":"))


# Gedik Günlük Bülten'in "pdftotext -raw" metni: düzeni gerçek, sayıları 29 Aralık 2026 kapanışından. Bültenin yazı tipi "i" harflerini vermiyor
GUNLUK_BULTEN = """Günlük Bülten 30 Aralık 2026
BIST 100 endeks dün 11.070 le 11.476 sev yeler arasında
dalgalanarak günü yüzde 3,92'l k sert yüksel şle 11.476
sev yes nden tamamladı.
Veri Tarihi : 29.12.2026
Kapanış Günlük Değ. (%) Yılbaşı Değ. (%)
BİST 100 11,476 3.92 1.90
BİST 30 14,570 4.20 19.20
USD/TRY 51.6746 0.05 20.30
EUR/TRY 54.9551 -0.32 8.71
10 yıllık uzun vadel haz ne tahv l fa z 3 baz puan düşüşle yüzde 37,59, 2
yıllık kısa vadel tahv l fa z 6 baz puan artışla yüzde 41,65 sev yes nde
günü tamamladılar. ABD haz ne tahv ller nde 2 yıllıkta fa z %4,87, 5 yıllıkta
fa z %4,90, 10 yıllıkta %5,06 sev yeler nde seyred yor.
Türk ye 2 Yıllık 41.37 0.03 bp 4.15 bp
Türk ye 10 yıllık 37.59 -0.03 bp 8.59 bp"""
ONCEKI = {"TLREF": 38.99, "USD 5Y": 4.868, "TL 2Y": 41.59, "TL 10Y": 37.62, "BIST 100": 11043.34, "USD/TRY": 51.6472, "Altın": 3593.35}  # 28 Aralık 2026 kapanışları
DUN = {"TLREF": 38.99, "USD 5Y": 4.896, "TL 2Y": 41.65, "TL 10Y": 37.59, "BIST 100": 11475.92, "USD/TRY": 51.6749, "Altın": 3541.62}  # 29 Aralık


def sabah(kapali=(), eksik=(), bulten=GUNLUK_BULTEN, gecmis=None, kaynak=None):
    """30 Aralık 2026 sabahı "python3 gecmis.py", ağ yerine örnek sayfalarla. kapali: açılmayan doviz.com sayfaları, eksik: son günün satırı olmayanlar, bulten: Gedik Günlük Bülten'in
    metni, None ise daha yok, gecmis: önceki çalışmadan kalan seriler, kaynak: ondan kalan kaynak kaydı. Dönen: (çıktı ve "kayit" adıyla yeni kaynak kaydı, kaydedilen seriler,
    istenen adresler, sayfa başına bekleme)"""
    istenen, sureler, saat = [], [], [0]
    seriler = gecmis or {ad: {"2026-12-25": v, "2026-12-28": v} for ad, v in ONCEKI.items()}

    def indir(adres, dosya, sure=None):
        istenen.append(adres)
        ad = next((x for x, y in G.DOVIZ.items() if y[0] == adres), None)
        if ad:
            sureler.append(sure)
            if ad in kapali:
                saat[0] += sure  # yanıt vermeyen sayfa süresinin sonuna kadar bekletir
                return False
            gunler = [("28 Aralık 2026", ONCEKI[ad])] + ([] if ad in eksik else [("29 Aralık 2026", DUN[ad])])
            satir = "".join(f"<tr><td>{g}</td>" + "<td>1</td>" * 3 + f"<td>{G.yaz(v, 4)}</td></tr>" for g, v in [("24 Aralık 2026", ONCEKI[ad]), *gunler])
            sayfa = f'<a href="{adres}"></a><table> <thead><tr>' + "".join(f"<th>{x}</th>" for x in ("Tarih", "Açılış", "Yüksek", "Düşük", "Kapanış")) + f"</tr></thead><tbody>{satir}</tbody></table>"
        else:
            sayfa = kart("Günlük Bülten - 30.12.2026", "a/Gunluk_Bulten_30122026_a.pdf") if bulten and adres in G.YEDEK_LISTELER else ""
        open(dosya, "w", encoding="utf-8").write(sayfa)
        return True
    eski = G.indir, G.bugun, G.GECMIS, G.subprocess, G.time
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as cikti:
        try:
            G.GECMIS = os.path.join(t, "gecmis.json")
            G.kaydet({ad: seriler.get(ad, {}) for ad in G.SIRA}, {ad: {} for ad in G.GETIRILI}, kaynak=kaynak)
            G.indir, G.bugun, G.time = indir, lambda at=None: dt.date(2026, 12, 30), types.SimpleNamespace(monotonic=lambda: saat[0])
            G.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=bulten))
            G.oku()
        except SystemExit:
            return {**json.loads(cikti.getvalue()), "kayit": G.ac()[2]["kaynak"]}, G.ac()[0], istenen, sureler
        finally:
            G.indir, G.bugun, G.GECMIS, G.subprocess, G.time = eski


def son_adim(degisen=None, kaynak=None, eksik=(), bozuk=None):
    """16 Aralık 2026 sabahı "python3 gecmis.py ekle", ağsız. degisen: {ad: data.json satırına eklenecek alanlar}, kaynak: önceki çalışmadan kalan kaynak kaydı,
    eksik: son günü geçmişte olmayan değerler, bozuk: gecmis.json'daki "kaynak" alanının yerine yazılacak değer. Dönen: kaydedilen gecmis.json"""
    d, s, getiri = ornek(SAKIN, dt.date(2026, 12, 16))
    for ad in ("CDS", "S&P 500", "Brent", *eksik):  # bunları "ekle" yazar
        del s[ad][max(s[ad])]
    for r in d["rates"] + d["markets"]:
        r.update((degisen or {}).get(re.sub(r" \d\d\.\d\d$", "", r["name"]), {}))
    eski = G.GECMIS, G.VERI, G.eksik_bultenler
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()):
        try:
            G.GECMIS, G.VERI, G.eksik_bultenler = os.path.join(t, "gecmis.json"), os.path.join(t, "data.json"), lambda *a: ([], [])
            json.dump(d, open(G.VERI, "w", encoding="utf-8"))
            G.kaydet(s, getiri, kaynak=kaynak)
            if bozuk is not None:
                x = json.load(open(G.GECMIS, encoding="utf-8"))
                json.dump({**x, "kaynak": bozuk}, open(G.GECMIS, "w", encoding="utf-8"))
            G.ekle()
        except SystemExit:
            return json.load(open(G.GECMIS, encoding="utf-8"))
        finally:
            G.GECMIS, G.VERI, G.eksik_bultenler = eski


def denetle(haberler, satira=None):
    """kontrol.mjs'in haberler için verdiği hatalar. satira: bütün değer satırlarına eklenecek alanlar"""
    with tempfile.TemporaryDirectory() as t:
        for x in ("kontrol.mjs", "haber-ayar.json", "takvim.json", "gecmis.json"):
            shutil.copy(os.path.join(KOK, x), t)
        d, an = json.load(open(G.VERI, encoding="utf-8")), dt.datetime.now(dt.timezone.utc)
        dun = G.onceki_gun(G.bugun())
        d.update(at=an.strftime("%Y-%m-%dT%H:%M:%SZ"), gun=dun, bultenGunu=dun, news=haberler)
        for r in d["bonds"] + d["rates"] + d["markets"]:
            r.update(satira or {})
        json.dump(d, open(os.path.join(t, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        r = subprocess.run(["node", os.path.join(t, "kontrol.mjs")], capture_output=True, text=True)
        return [x[6:].split(":")[0].split(". ")[0] for x in r.stdout.splitlines() if x.startswith("HATA: ")]


def sina():
    hata = 0

    def bak(ad, sonuc, beklenen):
        nonlocal hata
        hata += sonuc != beklenen
        print(("  tamam  " if sonuc == beklenen else "  HATA   ") + ad + ("" if sonuc == beklenen else f"  → {sonuc}, beklenen {beklenen}"))

    gun = dt.date(2026, 12, 16)  # çarşamba, çevresinde tatil yok
    hesapla = lambda f=None, bu=gun, **oz: G.alertleri_hesapla(*ornek({**SAKIN, **(f or {})}, bu, **oz)[:2], ESIK)
    kisa = lambda a: ([(x["metrik"], x["tur"]) for x in a["liste"]], [x["metrik"] for x in a["kontrolsuz"]])

    print("Eşik: eşitse alert var, bir adım altındaysa yok")
    adim = {"tahvil": "0.001", "faiz": "0.1", "cds": "0.1", "piyasa": "0.01"}
    for ad in ESIK:
        for tur, e in ESIK[ad].items():
            f = Decimal(adim[G.cumle_turu(ad)]) * (1 if e > 0 else -1)
            if ad == "USD/TRY":  # 4 ondalıklı kapanış: eşiğe en yakın iki komşu değer
                ust, alt = e + f, e - f
            else:
                ust, alt = e, e - f
            bak(f"{ad} {tur} {e}", [x["tur"] for x in hesapla({ad: ust})["liste"] if x["metrik"] == ad], [tur])
            bak(f"{ad} {tur} {alt} çıkmaz", kisa(hesapla({ad: alt})), ([], []))
    d, s, _ = ornek(SAKIN, gun)
    gunler = sorted(s["USD/TRY"])
    s["USD/TRY"][gunler[-2]], s["USD/TRY"][gunler[-1]] = 50.0, 50.075
    next(x for x in d["markets"] if x["name"] == "USD/TRY").update(value="50,08", change="%0,15", dir="up")
    bak("USD/TRY tam %0,15 (50,0000 → 50,0750)", kisa(G.alertleri_hesapla(d, s, ESIK)), ([("USD/TRY", "red")], []))
    s["USD/TRY"][gunler[-1]] = 50.0749  # listede yine %0,15 yazar
    bak("USD/TRY %0,1498: listede %0,15 yazsa da çıkmaz", kisa(G.alertleri_hesapla(d, s, ESIK)), ([], []))

    print("USD/TRY: hafta sonu ve tatil öncesi kapanış birkaç günün artışını taşır")
    for once, son, beklenen, neden in (
            ("2026-12-15", "2026-12-16", 1, "olağan gün"), ("2026-12-17", "2026-12-18", 3, "cuma"), ("2026-12-18", "2026-12-21", 1, "pazartesi"),
            ("2026-11-24", "2026-11-25", 2, "Şükran Günü'nden önceki çarşamba"), ("2026-12-23", "2026-12-24", 4, "Noel cumaya gelince perşembe"), ("2026-12-24", "2026-12-25", 1, "Noel günü"),
            ("2026-12-30", "2026-12-31", 4, "yılbaşı cumaya gelince perşembe"), ("2026-12-31", "2027-01-01", 1, "yılbaşı günü"), ("2027-03-05", "2027-03-08", 4, "Ramazan Bayramı'ndan önceki pazartesi"),
            ("2027-06-17", "2027-06-18", 3, "cumartesiye gelen ABD tatili cumaya alınmaz"), ("2027-07-01", "2027-07-02", 4, "pazara gelen ABD tatilinde pazartesi kapalı"),
            ("2027-10-07", "2027-10-08", 4, "Columbus Day'den önceki cuma"), ("2027-03-25", "2027-03-26", 3, "Kutsal Cuma'da ABD bankaları açık"), ("2027-01-13", "2027-01-14", 1, "kışın perşembe"),
            ("2027-06-09", "2027-06-10", 3, "ABD yaz saatinde perşembe"), ("2026-03-04", "2026-03-05", 1, "yaz saatinden önceki son perşembe"), ("2026-03-11", "2026-03-12", 3, "yaz saatindeki ilk perşembe"),
            ("2026-10-28", "2026-10-29", 3, "yaz saatindeki son perşembe"), ("2026-11-04", "2026-11-05", 1, "yaz saati bitince ilk perşembe")):
        bak(f"{son}, {neden}: {beklenen} gün", G.tasidigi_gun(once, son), beklenen)
    usd = lambda a: [(x["tur"], x["esik"]) for x in a["liste"] if x["metrik"] == "USD/TRY"]
    for bu, ad, f, beklenen in ((dt.date(2026, 12, 21), "cuma", 0.29, []), (dt.date(2026, 12, 21), "cuma", 0.30, [("red", 0.3)]), (dt.date(2026, 12, 21), "cuma", -0.05, [("green", -0.05)]),
                                (dt.date(2026, 12, 25), "Noel öncesi", 0.37, []), (dt.date(2026, 12, 25), "Noel öncesi", 0.38, [("red", 0.375)]), (dt.date(2026, 12, 22), "pazartesi", 0.16, [("red", 0.15)])):
        bak(f"{ad} kapanışı {f}: {beklenen or 'çıkmaz'}", usd(hesapla({"USD/TRY": f}, bu)), beklenen)
    # Eski kuralın boş yere red verdiği gerçek kapanışlar (doviz.com). Son ikisi yaz perşembesi. En sondaki 14 Eylül pazartesisi olağan gün sayılır, red kalır
    for once, a, son, b, beklenen in (("2026-11-26", 50.6653, "2026-11-27", 50.7674, []), ("2026-12-03", 50.8786, "2026-12-04", 50.9836, []), ("2026-12-10", 51.0972, "2026-12-11", 51.2017, []),
                                      ("2026-12-17", 51.3017, "2026-12-18", 51.4176, []), ("2026-12-23", 51.4837, "2026-12-24", 51.6148, []), ("2026-09-16", 48.6528, "2026-09-17", 48.7307, []),
                                      ("2026-10-21", 49.5590, "2026-10-22", 49.6507, []), ("2026-09-11", 48.5250, "2026-09-14", 48.6190, [("red", 0.15)])):
        bu = dt.date.fromisoformat(son) + dt.timedelta(1 if dt.date.fromisoformat(son).weekday() < 4 else 3)
        d, s, _ = ornek(SAKIN, bu)
        s["USD/TRY"] = {**{g: v for g, v in s["USD/TRY"].items() if g < once}, once: a, son: b}
        metin, yon = G.degisim("piyasa", b, a)
        next(x for x in d["markets"] if x["name"] == "USD/TRY").update(value=G.yaz(b, 2), change=metin, dir=yon)
        sonuc = G.alertleri_hesapla(d, s, ESIK)
        bak(f"{son} gerçek kapanışı ({metin}): {beklenen or 'çıkmaz'}", (usd(sonuc), "USD/TRY" in [x["metrik"] for x in sonuc["kontrolsuz"]]), (beklenen, False))

    print("Eksik ve eski veri")
    d, s, _ = ornek({**SAKIN, "TL 2Y": 304}, gun, sil={"TL 2Y": 1})
    gunler = sorted(s["TL 2Y"])
    s["TL 2Y"][gunler[-2]], s["TL 2Y"][gunler[-1]] = 40.38, 43.42
    next(x for x in d["rates"] if x["name"] == "TL 2Y").update(value="%43,42", change="304 bp", dir="up")
    a = G.alertleri_hesapla(d, s, ESIK)
    bak("arada gün eksik: alert yok, büyük fark notta yazar", (a["liste"], [(x["metrik"], x["fark"]) for x in a["kontrolsuz"]]), ([], [("TL 2Y", "+304 bp")]))
    bak("arada gün eksik, fark küçük: yalnız not", [(x["metrik"], x["fark"]) for x in hesapla(sil={"TL 10Y": 1})["kontrolsuz"]], [("TL 10Y", None)])
    bak("eski veri", kisa(hesapla({"S&P 500": 0}, eski={"S&P 500": 1})), ([], ["S&P 500"]))
    for saat, beklenen in (("07:59", []), ("08:00", G.TAHVIL)):  # 10:59 ve 11:00 İstanbul
        bak(f"tahvil bir iş günü geride, {saat} UTC", kisa(G.alertleri_hesapla(*tahvil_geride({}, gun, saat=saat)[:2], ESIK)), ([], beklenen))
    bak("tahvil iki iş günü geride olamaz", kisa(G.alertleri_hesapla(*tahvil_geride({}, gun, 2)[:2], ESIK)), ([], G.TAHVIL))
    for saat in ("04:40", "08:40"):
        bak(f"geride kalan tahvilin alert'i fiyatın gününü yazar, {saat} UTC", [x["metin"] for x in G.alertleri_hesapla(*tahvil_geride({"GDZ Elektrik": -1.5}, gun, saat=saat)[:2], ESIK)["liste"]], ["GDZ 14.12 −1,50 puan"])
    bak("günlük değişim yazılmamış (Brent kontrat değişimi)", kisa(hesapla({"Brent": 9}, degisimsiz=["Brent"])), ([], ["Brent"]))
    d, s, _ = senaryo("eksik-red", gun)
    a = G.alertleri_hesapla(d, s, ESIK)
    bak("CDS bir iş günü geride olabilir, tarihi yazar", [x["metin"] for x in a["liste"]], ["CDS 14.12 +24,1 bp"])
    d["at"] = d["at"].replace("T04:40", "T08:40")  # 11:40 İstanbul
    bak("CDS alert'i 11:00'den sonra da şeritte kalır", [x["metrik"] for x in G.alertleri_hesapla(d, s, ESIK)["liste"]], ["CDS"])
    for saat, beklenen in (("07:59", []), ("08:00", ["CDS"])):  # 10:59 ve 11:00 İstanbul
        d, s, _ = ornek(SAKIN, gun, eski={"CDS": 1})
        d["at"] = d["at"].replace("T04:40", "T" + saat)
        bak(f"CDS bir iş günü geride, {saat} UTC", kisa(G.alertleri_hesapla(d, s, ESIK)), ([], beklenen))
    bak("CDS iki iş günü geride olamaz", kisa(hesapla(eski={"CDS": 2})), ([], ["CDS"]))
    d, s, _ = ornek({**SAKIN, "BIST 100": -4}, gun)
    next(x for x in d["markets"] if x["name"] == "BIST 100").update(value="–", change="", dir="flat")
    bak("listede değer yoksa alert de yok", kisa(G.alertleri_hesapla(d, s, ESIK)), ([], ["BIST 100"]))
    d, s, _ = ornek({**SAKIN, "TL 2Y": 120}, gun)
    next(x for x in d["rates"] if x["name"] == "TL 2Y").update(change="20 bp")
    bak("liste ile geçmiş uyuşmuyorsa alert yok", kisa(G.alertleri_hesapla(d, s, ESIK)), ([], ["TL 2Y"]))
    d, s, _ = tahvil_geride({"GDZ Elektrik": -1.5}, gun)
    d["bultenGunu"] = "2026-12-15"
    for x in G.TAHVIL:
        s[x]["2026-12-15"] = s[x]["2026-12-14"]
    bak("aynı sabah yeni bülten gelince onun farkına bakılır", kisa(G.alertleri_hesapla(d, s, ESIK)), ([], []))

    print("Tahvil fiyatının günü")
    for yayin, fiyat in (("2026-12-18", "2026-12-17"), ("2026-12-21", "2026-12-18"), ("2026-12-28", "2026-12-24"), ("2027-01-04", "2026-12-31"), ("2027-03-12", "2027-03-11"), ("2027-03-29", "2027-03-25"),
                          ("2026-12-29", "2026-12-28"), ("2027-03-30", "2027-03-29")):  # son ikisi: yalnız Londra kapalıyken Gedik yine de yayımlarsa
        bak(f"{yayin} bülteni {fiyat} kapanışını taşır", G.fiyat_gunu(yayin), fiyat)
    seriler, getiri, _ = G.ac()
    d = json.load(open(G.VERI, encoding="utf-8"))
    bak("fiyat ve getiri aynı günlerde", [sorted(seriler[x]) == sorted(getiri[x]) for x in G.TAHVIL], [True] * 3)
    bak("listedeki fiyat, geçmişte aynı günün fiyatı", [G.yaz(seriler[b["name"]].get(d["bultenGunu"], 0), 3) for b in d["bonds"]], [b["price"] for b in d["bonds"]])
    cumle = lambda d, s, g=None: G.gunun_cumlesi(d, s, {x: max(s[x]) for x in G.SIRA if x not in G.TAHVIL}, g or {})
    for n, saat, beklenen in ((1, "04:40", ""), (1, "08:40", "Tahvillerde yeni fiyat yok."), (2, "04:40", "Tahvillerde yeni fiyat yok.")):
        bak(f"cümlenin notu: {n} iş günü geride, {saat} UTC", cumle(*tahvil_geride({}, gun, n, saat)[:2])["not"], beklenen)
    d, s, _ = ornek({**SAKIN, "GDZ Elektrik": -4}, gun)
    bak("büyük düşüş cümleye girer", "GDZ" in cumle(d, s)["metin"], True)
    del s["GDZ Elektrik"]["2026-12-14"]
    bak("arada bülten eksikse girmez, fark tek günün değildir", "GDZ" in cumle(d, s)["metin"], False)

    print("TR Hazine farkı")
    PDF = """TÜRKİYE CUMHURİYETİ US900123CT57 Sr Unsecured 200,000 118 26/04/2029 7.625 3.00 7.158 100.969 100.745 7.264 102.191 USD Ba3
TÜRKİYE CUMHURİYETİ US900123DJ66 Sr Unsecured 200,000 15 13/07/2030 9.125 2.50 7.420 105.215 104.908 7.518 109.269 USD Ba3
TÜRKİYE CUMHURİYETİ US900123DA57 Sr Unsecured 200,000 17 15/01/2031 5.950 2.25 7.505 94.657 94.347 7.598 97.213 USD Ba3
TURK IHRACAT KR BK XS3269561554 Sr Unsecured 200,000 16 15/01/2031 6.375 0.50 8.416 93.122 92.898 8.486 95.932 USD Ba3
GDZ ELEKTRIK DAGITIM AS XS2911134604 Sr Unsecured 200,000 15/10/2029 9.000 0.52 21.767 74.236 73.459 22.236 75.723 USD B2
AYDEM YENILENEBILIR ENER XS3065322862 1st lien 200,000 30/09/2030 9.875 0.55 13.317 91.357 91.003 13.468 93.649 USD -
ADM ELEKTRIK DAGITIM AS XS3260262988 Sr Unsecured 200,000 05/02/2031 9.500 0.50 16.275 80.269 79.767 16.474 83.844 USD B2"""  # 28.12.2026 bülteninin satırları
    TAM = {"GDZ Elektrik": 21.767, "ADM Elektrik": 16.275, "Aydem Yen.": 13.317, "TR 2029": 7.158, "TR 2031": 7.505, "TR 2030": 7.42}
    oku = lambda metin: T.getiriler(metin, "2026-12-24")
    bak("altı getiri de okunur, Eximbank'ın aynı vadeli tahvili karışmaz", oku(PDF), TAM)
    satir = PDF.splitlines()
    eksik = lambda ad: {k: v for k, v in TAM.items() if k != ad}
    bak("kod (ISIN) değişse de okunur", oku(PDF.replace("US900123DA57", "US900123DU12")), TAM)
    bak("dolar cinsi değilse alınmaz", oku(PDF.replace("109.269 USD", "109.269 EUR")), eksik("TR 2030"))
    bak("aynı tahvil iki satırdaysa alınmaz", oku("\n".join([satir[2].replace("7.505", "7.905"), *satir])), eksik("TR 2031"))
    bak("satır yoksa yalnız o boş kalır", oku("\n".join(satir[1:])), eksik("TR 2029"))
    bak("fiyatlar yalnız üç tahvilinki", T.fiyatlar(PDF), {"GDZ Elektrik": "74,236", "ADM Elektrik": "80,269", "Aydem Yen.": "91,357"})
    bak("24 Aralık farkı (dosyadan)", [G.hazine_farki(getiri, x).get("2026-12-24", 14.609 if x == "GDZ Elektrik" else 8.77 if x == "ADM Elektrik" else 5.897) for x in G.TAHVIL], [14.609, 8.77, 5.897])

    def ayrisma(farklar, sil=None, hazine=None):
        """farklar: {ad: TR Hazine farkının o günkü değişimi, puan}. hazine: {ad: Hazine getirisinin değişimi}. Dönen: cümle"""
        d, s, g = ornek(SAKIN, gun)
        for ad in G.TAHVIL:
            h, (once, son) = G.KIYAS[ad], sorted(g[ad])[-2:]
            g[h][son] = round(g[h][once] + (hazine or {}).get(ad, 0), 3)
            g[ad][son] = round(g[ad][once] + farklar.get(ad, 0) + (hazine or {}).get(ad, 0), 3)
            if sil == ad:
                del g[h][son]
        return cumle(d, s, g)["metin"]
    bak("eşik 0,40 puan (alert-ayar.json)", G.fark_esigi(), 0.4)
    bak("0,399 puan cümleye girmez", "Hazine" in ayrisma({"GDZ Elektrik": 0.399}), False)
    bak("0,400 puan girer, cümle onunla başlar", ayrisma({"GDZ Elektrik": 0.4}).split(". ")[0].rstrip("."), "GDZ 0,22 puan düştü, TR Hazine farkı 0,40 puan açıldı")
    bak("küçülürse daraldı yazar", ayrisma({"ADM Elektrik": -0.62}).split(". ")[0].rstrip("."), "ADM 0,08 puan yükseldi, TR Hazine farkı 0,62 puan daraldı")
    bak("ikisi birden değiştiyse büyüğü yazılır", ayrisma({"GDZ Elektrik": 0.51, "Aydem Yen.": 0.73}).split(" ")[0], "Aydem")
    bak("getiri Hazine ile birlikte yükseldiyse ayrışma değildir", "Hazine" in ayrisma({}, hazine={x: 0.9 for x in G.TAHVIL}), False)
    bak("Hazine getirisi okunamadıysa yazılmaz", "Hazine" in ayrisma({"GDZ Elektrik": 0.9}, sil="GDZ Elektrik"), False)
    bak("cümle widget'ın iki satırına sığar", max(len(ayrisma({x: v})) for x in G.TAHVIL for v in (0.4, 12.34, -12.34)) <= 83, True)

    print("Sıradaki tarihler")
    bak("geçen tarih yazılmaz, bugünkü yazılır", [G.siradaki_tarihler(dt.date(2027, 1, g))[0]["gun"] for g in (4, 5)], ["2027-01-04", "2027-01-21"])
    bak("sırayla ve en çok 8", [(len(x), x == sorted(x, key=lambda t: t["gun"])) for x in [G.siradaki_tarihler(dt.date(2026, 12, 29))]], [(8, True)])
    bak("kaynak adresi siteye taşınmaz", sorted(G.siradaki_tarihler(dt.date(2026, 12, 29))[0]), ["ad", "gun", "not"])

    print("Haftalık özet")
    aralik = lambda *g: G.gecen_hafta(dt.date(*g)) and "/".join(x.isoformat()[5:] for x in G.gecen_hafta(dt.date(*g)))
    bak("yalnız haftanın ilk iş gününde", [aralik(2026, 12, g) for g in (28, 29, 31)], ["12-21/12-25", None, None])
    bak("tatil haftasında ilk iş gününe kadar", [aralik(2027, 5, g) for g in (17, 18, 20, 21)], ["05-10/05-14", "05-10/05-14", "05-10/05-14", None])
    bak("hafta sonunda yok", aralik(2027, 1, 2), None)
    uc = {"2026-12-11": 1, "2026-12-18": 2, "2026-12-21": 3, "2026-12-24": 4, "2026-12-28": 9}
    bak("önceki cumadan haftanın son değerine", G.hafta_uclari(uc, "2026-12-21", "2026-12-25"), ("2026-12-18", "2026-12-24"))
    bak("haftada değer yoksa yazılmaz", G.hafta_uclari({"2026-12-18": 2, "2026-12-28": 9}, "2026-12-21", "2026-12-25"), None)
    bak("önceki değer çok eskiyse yazılmaz", G.hafta_uclari({"2026-12-04": 2, "2026-12-22": 9}, "2026-12-21", "2026-12-25"), None)
    pzt, gunler = dt.date(2026, 12, 28), []
    for _ in range(40):
        gunler.insert(0, G.onceki_gun(dt.date.fromisoformat(gunler[0]) if gunler else pzt))
    # her değer günde olağan 1 birim gidip gelir; son hafta istenen kadar oynar
    taban = {"piyasa": (100, 1.0), "faiz": (40, 0.1), "cds": (280, 2.0), "tahvil": (80, 0.2)}
    def haftalik(son):
        s2 = {}
        for ad in G.SIRA:
            a, adim = taban[G.cumle_turu(ad)]
            s2[ad] = {g: a + (adim * 1.5 if i % 7 < 3 else 0) for i, g in enumerate(gunler[:-5])} | {g: a + son.get(ad, 0) * (i + 1) / 5 for i, g in enumerate(gunler[-5:])}
            s2[ad][gunler[-6]] = a
        g2 = {ad: {g: 15.0 + (0.25 if ad in G.TAHVIL and g == gunler[-1] else 0) for g in gunler} for ad in [*G.TAHVIL, *G.KIYAS.values()]}
        return G.hafta_ozeti(s2, g2, pzt)
    o = haftalik({"CDS": 40, "Brent": -7, "TL 2Y": 0.31, "S&P 500": 1, "GDZ Elektrik": -1.25})
    bak("kendi olağan haftasına göre en büyük üç hareket", [(x["ad"], x["fark"], x["yon"]) for x in o["hareketler"]], [("CDS", "40 bp", "up"), ("Brent", "%7,00", "down"), ("TL 2Y", "31 bp", "up")])
    bak("tahviller ayrı yazılır: fiyat, getiri, TR Hazine farkı", [(x["ad"], x["fiyat"], x["getiri"], x["hazine"]) for x in o["tahviller"]][0], ("GDZ Elektrik", -1.25, 0.25, 0.25))
    bak("hiçbiri oynamadıysa hareket yazılmaz", haftalik({})["hareketler"], [])
    bak("Brent kontratının son günü: ay sonu, İngiltere tatili, yılbaşı", [G.brent_son_gunu(*x) for x in ((2026, 11), (2027, 1), (2026, 8), (2027, 5), (2026, 12), (2027, 12), (2028, 12))],
        ["2026-11-30", "2027-01-29", "2026-08-28", "2027-05-28", "2026-12-30", "2027-12-30", "2028-12-28"])
    bak("Brent kontratının değiştiği hafta", [G.kontrat_degisti(*x) for x in (("2026-12-18", "2026-12-24"), ("2026-12-24", "2026-12-31"), ("2026-12-31", "2027-01-08"), ("2027-01-22", "2027-01-29"), ("2027-01-29", "2027-02-05"), ("2027-02-05", "2027-02-12"))],
        [False, True, False, True, True, False])
    brent = lambda bu, **s: [x["ad"] for x in G.hafta_ozeti({ad: {} for ad in G.SIRA} | {"Brent": {g.replace("_", "-")[1:]: v for g, v in s.items()}}, {ad: {} for ad in [*G.TAHVIL, *G.KIYAS.values()]}, bu)["hareketler"]]
    bak("kontratın değiştiği haftada Brent karşılaştırılmaz", (brent(pzt, _2026_12_18=84.0, _2026_12_24=90.8), brent(dt.date(2027, 1, 4), _2026_12_24=90.8, _2026_12_31=86.6)), (["Brent"], []))
    s2, g2 = {ad: {} for ad in G.SIRA} | {"GDZ Elektrik": {"2026-12-18": 80.0, "2026-12-24": 79.0}}, {ad: {"2026-12-17": 15.0, "2026-12-24": 16.0} for ad in [*G.TAHVIL, *G.KIYAS.values()]}
    bak("getirisi aynı iki güne ait değilse boş kalır", G.hafta_ozeti(s2, g2, pzt)["tahviller"][0], {"ad": "GDZ Elektrik", "gun": "2026-12-24", "fiyat": -1.0, "getiri": None, "hazine": None})
    bak("salı özet hesaplanmaz, kayıttaki silinmez", G.hafta_tazele({"ilk": "a"}, G.hafta_ozeti({}, {}, dt.date(2026, 12, 29))), {"ilk": "a"})
    bak("gün içindeki yeni hesap seçilen haberleri korur", G.hafta_tazele({"ilk": "a", "haberler": [1]}, {"ilk": "a", "son": 2, "haberler": []}), {"ilk": "a", "son": 2, "haberler": [1]})
    bak("yeni haftada eski haberler kalmaz", G.hafta_tazele({"ilk": "a", "haberler": [1]}, {"ilk": "b", "haberler": []}), {"ilk": "b", "haberler": []})
    n = lambda b, no="Not", u=None: {"title": b, "note": no, "url": u or "https://ornek.com/" + b}

    def haftalik_haber(bultenler, uzak=None):
        """bultenler: [(an, haberler)], her biri bir yayın. uzak verilirse son yayının sığ kopyasında çalışır, git oradan tamamlar. Dönen: (haberler, günlük)"""
        with tempfile.TemporaryDirectory() as t:
            kok, sig = os.path.join(t, "kok"), os.path.join(t, "sig")
            os.makedirs(kok)
            git = lambda *a, **k: subprocess.run(["git", "-C", kok, "-c", "user.name=a", "-c", "user.email=a@example.com", *a], capture_output=True, text=True, check=True, env={**os.environ, **k})
            git("init", "-q")
            shutil.copy(os.path.join(KOK, "haber-ayar.json"), kok)
            for an, haberler in bultenler:
                json.dump({"at": an + ":00Z", "news": haberler}, open(os.path.join(kok, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)
                git("add", "-A")
                git("commit", "-q", "-m", "x", GIT_COMMITTER_DATE=an + ":00+00:00", GIT_AUTHOR_DATE=an + ":00+00:00")
            if uzak:
                subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + kok, sig], capture_output=True, check=True)
                subprocess.run(["git", "-C", sig, "remote", "set-url", "origin", uzak.replace("KOK", kok)], check=True)
            (eski, G.KLASOR), once = (G.KLASOR, sig if uzak else kok), len(G.gunluk)
            try:
                return [(x["title"], x["note"], x["gun"], x["gunler"]) for x in G.hafta_haberleri("2026-12-21")], G.gunluk[once:]
            finally:
                G.KLASOR = eski
    bultenler = [("2026-12-18T08:00", [n("Önceki hafta")]), ("2026-12-21T04:00", [n("Sabah, sonra çıkarıldı"), n("A", "ilk not")]), ("2026-12-21T08:00", [n("A", "son not"), n("PTF 3.000 TL")]),
                 ("2026-12-24T04:00", [n("B"), n("A", "son not"), n("Önceki hafta")]), ("2026-12-28T04:00", [n("Bu hafta")])]
    beklenen = [("A", "son not", "2026-12-21", 2), ("B", "Not", "2026-12-24", 1)]
    bak("geçen hafta ilk kez çıkan haberler: günün son hali, tekrarsız, gizlenen konu çıkarılmış", haftalik_haber(bultenler), (beklenen, []))
    bak("sığ kopyada geçmiş kendiliğinden tamamlanır", haftalik_haber(bultenler, "file://KOK"), (beklenen, []))
    haberler, gunluk_ = haftalik_haber(bultenler, "file:///yok/gizli-anahtar@ornek")
    bak("geçmiş indirilemezse sessiz geçilmez, adres günlüğe yazılmaz", (len(gunluk_), gunluk_[0][:40] if gunluk_ else "", "gizli-anahtar" in "".join(gunluk_)), (1, "git fetch başarısız (çıkış kodu 128), ge", False))
    rg_, en_, spk_ = "https://www.resmigazete.gov.tr/eskiler/2026/12/20261221-4.pdf", "https://www.enerjigunlugu.net/a-1h.htm", "https://spk.gov.tr/data/6b/2026-92.pdf#page=2"
    adlari = lambda *gunler: [(x[0], x[3]) for x in haftalik_haber([(f"2026-12-{21 + i}T08:00", liste) for i, liste in enumerate(gunler)])[0]]
    bak("başlığı düzeltilen haber ikinci kez listelenmez, son hali kalır", [adlari([n("Fitch: ADM notu", u=u)], [n("Fitch: ADM notu B", u=u)]) for u in (rg_, en_, "https://ornek.com/not")], [[("Fitch: ADM notu B", 2)]] * 3)
    bak("SPK bülteninin aynı sayfasındaki iki haber ayrı kalır", adlari([n("X: tavan", u=spk_)], [n("Y: tavan", u=spk_)]), [("X: tavan", 1), ("Y: tavan", 1)])
    bak("aynı gün aynı belgeden iki karar ayrı kalır", adlari([n("EPDK: tarife", u=rg_), n("EPDK: lisans", u=rg_)], [n("EPDK: tarife", u=rg_)]), [("EPDK: tarife", 2), ("EPDK: lisans", 1)])

    print("Haber süzgeçleri")
    adlar = H.ayar("adlar")
    bak("aranan adlar", adlar, ["GDZ Elektrik", "Gediz Elektrik", "ADM Elektrik", "Aydem"])
    bak("şirket adı ekiyle de bulunur", [H.gecen_adlar(x, adlar) for x in ("Aydem'in payları", "AYDEM YENİLENEBİLİR", "Gdz  Elektrik Dağıtım", "ADM\nELEKTRİK", "GEDİZ ELEKTRİK DAĞITIM A.Ş.'nin", "Gediz  Elektrik Perakende")], [["Aydem"], ["Aydem"], ["GDZ Elektrik"], ["ADM Elektrik"], ["Gediz Elektrik"], ["Gediz Elektrik"]])
    bak("benzer sözcük şirket sayılmaz", H.gecen_adlar("Aydemir ailesi, ADM kısaltması, GDZ, Gediz ilçesinde elektrik, Gediz Nehri", adlar), [])
    bak("kurum başlıktan bulunur", [H.kurum_bul(x) for x in ("Doğal Gaz Piyasası Lisans Yönetmeliği", "Zorunlu Karşılıklar Hakkında Tebliğ", "Bankaların Kredi İşlemleri", "Gelir Vergisi Genel Tebliği", "Rüzgâr için Nükleer Düzenleme", "Kıyı Kanunu Yönetmeliği")], ["EPDK", "TCMB", "BDDK", "Hazine, vergi", "Enerji Bakanlığı", ""])
    finans = ["Kaynak Kullanımını Destekleme Fonu Kesintisi Hakkındaki Ekli Kararın Yürürlüğe Konulması Hakkında Karar (Karar Sayısı: 12027)", "Orta Vadeli Program (2027-2029)’ın Onaylanması Hakkında Karar (Karar Sayısı: 11752)",
              "6183 Sayılı Amme Alacaklarının Tahsil Usulü Hakkında Kanunun 51 inci Maddesinin Birinci Fıkrasında Yer Alan Gecikme Zammı Oranının, Her Ay İçin Ayrı Ayrı Uygulanmak Üzere %3,2 Olarak Belirlenmesi Hakkında Karar (Karar Sayısı: 12028)"]
    bak("KKDF kesintisi, gecikme zammı ve Orta Vadeli Program maliye konusudur", [H.kurum_bul(x) for x in finans], ["Hazine, vergi"] * 3)
    bak("uzun kurum adı iki satıra bölünse de okunur", H.kurum_bul(H.veren("27 Aralık 2026 PAZAR Resmî Gazete Sayı : 33473\nTEBLİĞ\nHazine ve Maliye\nBakanlığı (Gelir İdaresi Başkanlığı)ndan:\nMADDE 1")), "Hazine, vergi")
    dosyalar = {"20261228.htm": RG_ESKI.encode("cp1254"), "20261229.htm": RG_YENI.encode(), "20261229M1.htm": RG_YENI.replace("20261229-1.pdf", "20261229M1-1.htm").replace("Enerji Piyasası Düzenleme Kurulunun 24/12/2026 Tarihli ve 15162 Sayılı Kararı", "Bazı Tebliğlerde Değişiklik").encode(),
                **{k: f"<html><meta charset=utf-8><body><p>{v}</body></html>".encode() for k, v in RG_BELGE.items()}}
    g, eksik, gecen, istenen = gazete_dene(dt.date(2026, 12, 29), dosyalar)
    bak("Resmî Gazete: eski ve yeni sayfa düzeni, mükerrer sayı, yalnız ilgili kurumlar", [(x["tarih"][8:], x["kurum"], x["url"].rsplit("/", 1)[1]) for x in g],
        [("28", "EPDK", "20261228-1.htm"), ("28", "Hazine, vergi", "20261228-4.htm"), ("29", "EPDK", "20261229-1.pdf"), ("29", "TCMB", "20261229M1-1.htm")])
    bak("üniversite, kamulaştırma, yargı ve başka bakanlığın kararı alınmaz", {x["url"][-6:-4] for x in g} & {"-2", "-3", "-5", "-6"}, set())
    bak("onlar hiç indirilmez", {x for x in istenen if "-" in x} & {"20261228-2.htm", "20261228-5.htm", "20261228-6.htm", "20261229-2.htm"}, set())
    bak("açılamayan kararın yalnız başlığı verilir, eksik olduğu yazılır", ([x["metin"] for x in g if x["url"].endswith("1229-1.pdf")], [x[:9] for x in eksik]), ([None], ["29 Aralık"]))
    bak("metinde şirket adı aranır", [(x["kaynak"], x["ad"]) for x in gecen], [("Resmî Gazete", ["GDZ Elektrik"])])
    bak("ilgili karar yoksa sıfır haber, hata da yok", gazete_dene(dt.date(2026, 12, 29), {"20261228.htm": RG_YENI.replace("Enerji Piyasası Düzenleme Kurulunun 24/12", "Acele Kamulaştırma 24/12").encode(), "20261229.htm": RG_YENI.replace("Enerji Piyasası Düzenleme Kurulunun 24/12", "Acele Kamulaştırma 24/12").encode()})[:2], ([], []))
    baslik = lambda b, bolum="KURUL KARARLARI": RG_YENI.replace("Enerji Piyasası Düzenleme Kurulunun 24/12/2026 Tarihli ve 15162 Sayılı Kararı", b).replace("KURUL KARARLARI", bolum).replace("29-1.pdf", "29-1.htm").encode()
    tek = lambda b, veren="Örnek Kurumundan:", **k: gazete_dene(dt.date(2026, 12, 29), {"20261229.htm": baslik(b, **k), "20261229-1.htm": f"<meta charset=utf-8><p>{veren}<p>MADDE 1".encode()})
    bak("başlığında şirket adı olan karar elenmez", [(x["kurum"], x["url"][-6:]) for x in tek("GEDİZ ELEKTRİK Dağıtım A.Ş. Tarafından Kamulaştırma Yapılması")[0]], [("Başlığında şirket adı", "-1.htm")])
    bak("kurum belgenin kendi satırından düzeltilir, şirket adı etiketi kalır", [tek(b, v)[0][0]["kurum"] for b, v in (("Bankaların Hamile Ödemekle Yükümlü Olduğu Miktara İlişkin Tebliğ", "Türkiye Cumhuriyet Merkez Bankasından:"), ("Yenilenebilir Enerji Kaynaklarının Belgelendirilmesi Yönetmeliği", "Enerji Piyasası Düzenleme Kurumundan:"),
        ("Bankaların Kredi İşlemleri Yönetmeliği", "Örnek Bakanlığından:"), ("ADM Elektrik Hakkında Karar", "Enerji Piyasası Düzenleme Kurumundan:"))], ["TCMB", "EPDK", "BDDK", "Başlığında şirket adı"])
    bak("başka bakanlığın konusu açılmaz, elektrik geçiyorsa açılıp kurumuna bakılır", ["20261229-1.htm" in tek(b)[3] for b in ("Orman Kanununun Uygulanması Yönetmeliği", "Elektrik Sayaçları Muayene Yönetmeliği", "Bazı Tebliğlerde Değişiklik")], [False, True, True])
    bak("başlığı ilgisiz Cumhurbaşkanı kararı açılmaz, vergiyle ilgili olan açılır", ["20261229-1.htm" in tek(b, bolum="CUMHURBAŞKANI KARARLARI")[3] for b in ("Bazı Alanların Endüstri Bölgesi İlan Edilmesi", "Vergi Oranı Hakkında Karar")], [False, True])
    bak("KKDF, gecikme zammı ve Orta Vadeli Program kararı açılır ve alınır", [[y["kurum"] for y in tek(x, "CUMHURBAŞKANI KARARI", bolum="CUMHURBAŞKANI KARARLARI")[0]] for x in finans], [["Hazine, vergi"]] * 3)
    # Başlıklar 2026'nın gerçek fihristlerindendir; atama ve yargı örnekleri aynı kalıpta yazılmıştır
    cb = lambda bolum, b: H.cumhurbaskanligi({"bolum": bolum, "baslik": b})
    bak("Cumhurbaşkanlığı'nın enerji karar ve genelgeleri alınır", [cb(*x) for x in (
        ("GENELGE", "Elektrik ve Doğal Gaz İletim Sistemi Yatırımlarına İlişkin İş ve İşlemler ile İlgili 2026/16 Sayılı Cumhurbaşkanlığı Genelgesi"),
        ("CUMHURBAŞKANI KARARLARI", "6446 Sayılı Elektrik Piyasası Kanununun 14 üncü Maddesi Kapsamında Lisanssız Üretim Faaliyetinde Bulunan Tesislerde Üretilen İhtiyaç Fazlası Elektrik Enerjisi İçin Uygulanacak Fiyat Hakkında Karar (Karar Sayısı: 11415)"),
        ("#CUMHURBAŞKANI KARARI#", "TÜRKİYE ELEKTRİK İLETİM Anonim Şirketi Genel Müdürlüğü Ana Statüsünün Yürürlüğe Konulması Hakkında Karar (Karar Sayısı: 11790)"),
        ("CUMHURBAŞKANI KARARLARI", "Belediyeler ve İl Özel İdarelerinin Genel Bütçe Vergi Gelirleri Payından Yapılacak Aydınlatma Gideri Kesintilerine İlişkin Karar (Karar Sayısı: 11573)"),
        ("CUMHURBAŞKANLIĞI KARARNAMESİ", "Nükleer Düzenleme Kurumunun Teşkilat ve Görevleri Hakkında Cumhurbaşkanlığı Kararnamesinde Değişiklik"),
        ("MİLLETLERARASI ANDLAŞMA", "Türkiye Cumhuriyeti Hükümeti ile Suudi Arabistan Krallığı Hükümeti Arasında Yenilenebilir Enerji Santrali Projelerine İlişkin Hükümetlerarası Anlaşmanın Onaylanması Hakkında Karar (Karar Sayısı: 11670)"))], [True] * 6)
    disarida = [("CUMHURBAŞKANI KARARLARI", "154 kV Kilis-Elbeyli Enerji İletim Hattı Projesi Kapsamında Bazı Taşınmazların Türkiye Elektrik İletim Anonim Şirketi Genel Müdürlüğü Tarafından Acele Kamulaştırılması Hakkında Karar (Karar Sayısı: 12061)"),
                ("CUMHURBAŞKANI KARARLARI", "CNG İstasyon Yeri Yapımı Amacıyla Rize İlinde Bulunan Taşınmazın Enerji Piyasası Düzenleme Kurumu Tarafından Acele Kamulaştırılması Hakkında Karar (Karar Sayısı: 12069)"),
                ("CUMHURBAŞKANI KARARLARI", "Kamulaştırma Bilgileri ve Güzergâhları Gösterilen Enerji Nakil Hatlarının Yapımı Amacıyla Bazı Taşınmazlar Hakkında Karar (Karar Sayısı: 12154)"),
                ("CUMHURBAŞKANI KARARLARI", "Enerji Piyasası Düzenleme Kurulu Üyeliklerine Atanma Hakkında Karar (Karar Sayısı: 1)"), ("ATAMA KARARLARI", "Enerji ve Tabii Kaynaklar Bakanlığında Görev Değişikliği Hakkında Karar (Karar Sayısı: 2)"),
                ("BAKANLIKLARA VEKÂLET ETME İŞLEMİ", "Enerji ve Tabii Kaynaklar Bakanlığına Vekâlet Etmeye Dair Cumhurbaşkanlığı Tezkeresi"), ("DANIŞTAY KARARI", "Elektrik Piyasasıyla İlgili 11415 Sayılı Cumhurbaşkanı Kararının İptali")]
    bak("acele kamulaştırma, atama, vekâlet ve yargı kararı alınmaz", [cb(*x) for x in disarida], [False] * 7)
    bak("onlar açılmaz da", [x[1][:40] for x in disarida if "20261229-1.htm" in tek(x[1], bolum=x[0])[3]], [])
    bak("genelge açılır, kurumu Cumhurbaşkanlığı yazılır", [(x["kurum"], x["url"][-6:]) for x in tek("Elektrik ve Doğal Gaz İletim Sistemi Yatırımları ile İlgili 2026/16 Sayılı Cumhurbaşkanlığı Genelgesi", "Cumhurbaşkanlığından:", bolum="GENELGE")[0]], [("Cumhurbaşkanlığı", "-1.htm")])
    bak("konusu enerji olmayan genelge açılmaz", "20261229-1.htm" in tek("Eğitim Süreçlerinin Güvenliği ile İlgili 2026/15 Sayılı Cumhurbaşkanlığı Genelgesi", bolum="GENELGE")[3], False)
    bak("bir günün fihristi alınamazsa öbür gün kalır, eksik yazılır", [(len(x[0]), x[1]) for x in [gazete_dene(dt.date(2026, 12, 29), dosyalar, yanitsiz=["20261228.htm"])]], [(2, ["28 Aralık fihristi", eksik[0]])])
    bak("mükerrer sayı sorulamadıysa çıkmamış sayılmaz", gazete_dene(dt.date(2026, 12, 29), dosyalar, yanitsiz=["20261228M1.htm"])[1][0], "28 Aralık mükerrer sayısı")
    with tempfile.TemporaryDirectory() as t:
        ilk_, ikinci = [gazete_dene(dt.date(2026, 12, 29), dosyalar, klasor=t, yanitsiz=y) for y in (["20261228-4.htm"], [])]
    bak("aynı klasörle ikinci çalışma yalnız kalanı indirir", ([x["metin"] is None for x in ilk_[0]], sorted(x for x in ikinci[3] if "-" in x), [x["url"][-14:] for x in ikinci[0]] == [x["url"][-14:] for x in g]), ([False, True, True, False], ["20261228-4.htm", "20261229-1.pdf"], True))
    bak("sayı çıkmayan gün hata değildir", gazete_dene(dt.date(2026, 12, 29), {"20261228.htm": dosyalar["20261228.htm"], **{k: v for k, v in dosyalar.items() if k.startswith("20261228-")}})[1], [])
    bak("1 Ocak: sayfada yalnız eski tarihli bir bağlantı varsa sayı çıkmamıştır, hata yazılmaz", gazete_dene(dt.date(2026, 12, 29), {"20261228.htm": b'<p>MEVZUAT<p><a href="20110101-1.htm">bug\xfcn Resm\xee Gazete yay\xfdmlanmamaktad\xfdr</a>', **{k: v for k, v in dosyalar.items() if k.startswith("20261229")}, "20261229-1.pdf": pdf([("Enerji Piyasasi Duzenleme Kurumundan: MADDE 1. " * 5, 0)])})[1], [])
    saglam = pdf([("Karar metni burada durur ve okunur. " * 6, 0)])
    for ad, bozuk in (("0 sayfa veren", b"%PDF-1.4\nbozuk\n%%EOF\n"), ("boş", b""), ("yarıda kesilmiş", saglam[:len(saglam) // 2]), ("sonu kesilmiş", saglam[:-8])):
        with tempfile.TemporaryDirectory() as t:
            ilk_, ikinci = [gazete_dene(dt.date(2026, 12, 29), {"20261229.htm": RG_YENI.encode(), "20261229-1.pdf": x}, klasor=t) for x in (bozuk, saglam)]
        bak(f"{ad} PDF saklanmaz: eksik yazılır, aynı klasörle ikinci çalışmada yeniden iner",
            ([x["metin"] for x in ilk_[0]], [x[:20] for x in ilk_[1] if "," in x], [x["metin"] is None for x in ikinci[0]], [x for x in ikinci[1] if "," in x], "20261229-1.pdf" in ikinci[3]), ([None], ["29 Aralık, Enerji Pi"], [False], [], True))
    kalabalik = RG_YENI.replace('<div class="fihrist-item"><a href="/eskiler/2026/12/20261229-1.pdf">', "".join(f'<div><a href="20261229-{i}.htm">Vergi Tebliği {i}</a></div>' for i in range(3, 203)) + '<div class="fihrist-item"><a href="/eskiler/2026/12/20261229-1.pdf">')
    _, eksik_, _, _ = gazete_dene(dt.date(2026, 12, 29), {"20261229.htm": kalabalik.encode(), "20261228.htm": dosyalar["20261228.htm"]}, yanitsiz=[f"20261229-{i}.htm" for i in range(3, 203)])
    bak("sekiz iş parçacığı birlikte sayar, hiçbiri kaybolmaz", (len([x for x in eksik_ if "Vergi Tebliği" in x]), re.search(r"(\d+) istek yanıtsız", H.gunluk[-1] if "yanıtsız" in H.gunluk[-1] else H.gunluk[-2])[1]), (200, "600"))
    sirali = RG_YENI.replace('<div class="fihrist-item"><a href="/eskiler/2026/12/20261229-1.pdf">Enerji Piyasası Düzenleme Kurulunun 24/12/2026 Tarihli ve 15162 Sayılı Kararı</a></div>', "".join(f'<div><a href="20261229-{i}.htm">{b}</a></div>' for i, b in enumerate(("Bazı Tebliğler", "Gelir Vergisi Tebliği", "Bankaların Kredi İşlemleri", "Enerji Yatırımları (Karar Sayısı: 1)", "Doğal Gaz Piyasası Kararı", "GDZ Elektrik için karar"), 1)))
    g, _, _, istenen = gazete_dene(dt.date(2026, 12, 29), {"20261229.htm": sirali.encode(), **{f"20261229-{i}.htm": b"<p>x" for i in range(1, 7)}}, ayni=1)
    bak("süre yetmezse önemlisi inmiş olsun: önce şirket adı, EPDK, Cumhurbaşkanlığı, banka, vergi, sonra kurumu belirsiz olan", sorted(range(1, 7), key=lambda i: istenen.index(f"20261229-{i}.htm")), [6, 5, 4, 3, 2, 1])
    bak("sonuç yine Gazete'nin sırasıyla yazılır", [x["url"][-5:-4] for x in g], ["2", "3", "4", "5", "6"])
    duz, tablo = "Bu sayfanin metni gercek yazidir ve okunur. " * 6, "Dagitim bedeli .......... 1.234,56 7.890,12 -3,45 " * 12
    with tempfile.TemporaryDirectory() as t:
        eski, H.goruntu_oku = H.goruntu_oku, lambda pdf, sayfalar, on: {i: f"okunan {i}" for i in sayfalar}
        open(f"{t}/uzun.pdf", "wb").write(pdf([("", 0)] * 61))  # taranmış belge gibi, metni yok
        metin, kac, bos = H.belge(f"{t}/uzun.pdf", f"{t}/x", True)
        open(f"{t}/karma.pdf", "wb").write(pdf([(duz, 0), (duz, 4.8), (duz, 0.9), ("&%#%! '#%&%& $ $ '$# ' " * 12, 0), (tablo, 0)]))
        karma, _, okunan = H.belge(f"{t}/karma.pdf", f"{t}/y", True)
        H.goruntu_oku = eski
        baslikli = {"20261229.htm": baslik("Bazı Esaslar Hakkında Tebliğ").replace(b"29-1.htm", b"29-1.pdf")}
        eski, H.goruntu_oku, H.KURUM = (H.goruntu_oku, H.KURUM), lambda pdf, sayfalar, on: {i: "resimdeki GDZ Elektrik" for i in sayfalar}, [("EPDK", "enerji piyasasi duzenleme"), *H.KURUM]
        icinden = gazete_dene(dt.date(2026, 12, 29), {**baslikli, "20261229-1.pdf": pdf([("Enerji Piyasasi Duzenleme Kurumundan: " + duz, 4.8)])})
        H.goruntu_oku, H.KURUM = eski
    bak("çok uzun taranmış belgenin yalnız ilk üç sayfası okunur", (metin.count("okunan"), metin.count("=== sayfa"), kac, len(bos)), (3, 3, 61, 61))
    sayfa = [x.split("===\n")[1].strip() for x in karma.split("=== sayfa ")[1:]]
    bak("başlığı yazı, gövdesi resim olan sayfa ile harfleri bozuk sayfa makineyle okunur; bayrak ve sayı tablosu okutmaz", (okunan, [x.count("okunan") for x in sayfa]), ([2, 4], [0, 1, 0, 1, 0]))
    bak("bozuk harfler metne girmez, gerçek yazı kalır", ("%" in karma, sayfa[1].startswith("Bu sayfanin"), "1.234,56" in sayfa[4]), (False, True, True))
    bak("kurumu açılınca anlaşılan belgenin resmi de okunur", ([x["kurum"] for x in icinden[0]], [x["ad"] for x in icinden[2]]), (["EPDK"], [["GDZ Elektrik"]]))
    sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Suskun)
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
    with tempfile.TemporaryDirectory() as t:
        al = lambda yol, sure: H.gazete_al(f"http://127.0.0.1:{sunucu.server_port}{yol}", f"{t}/x", time.monotonic() + sure)
        an = time.monotonic()
        bak("yanıtsız kalan istek yinelenir", al("/iki", 30), (200, 2))
        bak("bir susuş en çok 5 saniye sürer", (time.monotonic() - an) / 2 < 5, True)
        bak("olmayan sayfa yinelenmez", (al("/yok", 30), Suskun.sayac["/yok"]), ((404, 0), 1))
        an = time.monotonic()
        bak("süre bitince bırakılır", (al("/hic", 5)[0], time.monotonic() - an < 7), (0, True))
        an, once_ = time.monotonic(), Suskun.sayac["/hic"]
        bak("süre sınırlı sayfa bir kez beklenir", (T.indir(f"http://127.0.0.1:{sunucu.server_port}/hic", f"{t}/x", 1), Suskun.sayac["/hic"] - once_, time.monotonic() - an < 4), (False, 1, True))
    sunucu.server_close()

    print("Haber denetimi")
    n = lambda b, u, no="Not": {"title": b, "note": no, "url": u}
    spk, en, rg = [lambda i, k=k: n(f"{k[0]} {i}", k[1].format(i)) for k in (("SPK", "https://spk.gov.tr/data/6b/2026-92.pdf#page={}"), ("Enerji", "https://www.enerjigunlugu.net/a-{}h.htm"), ("Karar", "https://www.resmigazete.gov.tr/eskiler/2026/12/20261229-{}.pdf#page=2"))]
    sirket, kredi, ihrac = n("Fitch: Aydem Yen. notu B", "https://ornek.com/1"), n("Moody's: Türkiye notu", "https://ornek.com/2"), n("X: 500 mn $ eurobond", "https://cdn.gedik.com/b.pdf")
    bak("altı tür, doğru sırayla geçer", denetle([sirket, kredi, rg(1), spk(1), en(1), ihrac, rg(2), spk(2), en(2)]), [])
    belgeler = ["20261229-1.htm", "20261229-2.html", "20261229-3.PDF", "20261229M1-1.HTM", "20261229M2-12.Pdf"]
    bak("haber.py'nin Resmî Gazete'den aldığı her adres biçimi denetimden geçer", [(len(H.fihrist(f'<a href="{x}">Karar</a>')), denetle([n("Karar", "https://www.resmigazete.gov.tr/eskiler/2026/12/" + x)])) for x in belgeler], [(1, [])] * 5)
    bak("Gediz Elektrik de şirket haberidir", denetle([n("Gediz Elektrik: tarife", "https://www.enerjigunlugu.net/a-9h.htm"), rg(1)]), [])
    bak("yalnız iki kaynak da geçer", denetle([en(1), spk(1), en(2), spk(2), spk(3)]), [])
    bak("haber yoksa geçer", denetle([]), [])
    for ad, haberler, beklenen in (
        ("kaynaklar birer birer", [spk(1), spk(2), en(1)], ["Haber sırası yanlış"]),
        ("şirket adı en başta", [spk(1), sirket], ["Haber sırası yanlış"]),
        ("tanınmayan site", [n("Yeni santral", "https://ornek.com/3")], ["Haberin türü belli değil"]),
        ("fihrist değil, kararın kendisi", [n("Karar", "https://www.resmigazete.gov.tr/eskiler/2026/12/20261229.htm")], ["Resmî Gazete adresi haberin kendisine gitmeli (bülten PDF'i, haber sayfası veya kararın belgesi)"]),
        ("kullanılmayan site", [n("Aydem Yen. notu", "https://www.hibya.com/a")], ["Bu site kaynak olarak kullanılamaz (haber-ayar.json, kaynakOlmaz)"]),
        ("aynı haber iki kez", [n("Fitch: ADM notu", "https://ornek.com/1"), n("Fitch: GDZ notu", "https://ornek.com/1")], ["Aynı haber sayfası iki kez kullanılmış"]),
        ("aynı başlık iki kez", [spk(1), en(1), spk(1)], ["Aynı başlık iki kez"]),
        ("en çok 3 Resmî Gazete", [rg(1), rg(2), rg(3), rg(4)], ["Resmî Gazete haberi en çok 3 olmalı"]),
        ("gizlenen konu", [n("PTF 3.000 TL", "https://www.enerjigunlugu.net/a-1h.htm")], ["Bu konu şimdilik gösterilmiyor (haber-ayar.json, PTF), haberi listeden çıkar"]),
        ("S&P 500 kredi notu değildir", [n("S&P 500 rekor kırdı", "https://ornek.com/4")], ["Haberin türü belli değil"]),
    ):
        bak(ad, denetle(haberler), beklenen)

    print("Yeni eurobond ihracı")
    satir_ = lambda ad, vade="15/10/2031", kod="XS1234567890", milyar="0.50": f"{ad}      {kod}   Sr Unsecured   200,000   109   {vade}   9.000   {milyar}   8.767   100.236   99.690   9.021   75.186   USD   NA"
    once_ = [satir_(f"SIRKET {i} AS", f"{i + 1:02d}/10/2031") for i in range(25)]
    ad_ = lambda yeni, eski=once_: [(x["ad"], x["vade"], x["kupon"], x["milyar"], x["alisGetirisi"]) for x in T.yeni_ihraclar("\n".join(yeni), "\n".join(eski))]
    bak("listeye ilk kez giren tahvil", ad_([*once_, satir_("YENI BANKA AS")]), [("YENI BANKA AS", "15/10/2031", "9.000", 0.5, 8.767)])
    bak("kod değişikliği yeni ihraç değildir", ad_([satir_("SIRKET 0 AS", "01/10/2031", "XS0987654321"), *once_[1:]]), [])
    bak("50 mn doların altı alınmaz", ad_([*once_, satir_("KUCUK AS", milyar="0.04")]), [])
    bak("Hazine'nin tahvili ve sukuku şirket ihracı değildir", ad_([*once_, satir_("TÜRKİYE CUMHURİYETİ"), satir_("HAZINE MUSTESARLIGI VARL"), satir_("HAZİNE VE MALİYE BAKANLIĞI VARLIK KİRALAMA")]), [])
    bak("şirket sukuku alınır", [x[0] for x in ad_([*once_, satir_("TT VARLIK KIRALAMA")])], ["TT VARLIK KIRALAMA"])
    try:
        bicim = ad_(once_, once_[:3])
    except ValueError as e:
        bicim = str(e)
    bak("bülten okunamadıysa hepsini yeni sanmaz", bicim, "iki bülten karşılaştırılamadı (3 ve 25 tahvil)")

    print("Gedik'in bülten listesi")
    e_ = lambda *kartlar: {k: v.removeprefix("https://cdn.gedik.com/") for k, v in T.bultenler("".join(kartlar)).items()}
    olagan = kart("Eurobond Fiyat Bülteni - 28.12.2026", "cdn/bulletin/2026/12/28/Eurobond_Bulten_28_12_26_c8.pdf")
    baska = kart("Eurobond Fiyat Bülteni  - 25.12.2026", "media/media/ayij/eurobond-bulten_251226.pdf")
    bak("başka klasöre konan bülten de görülür", e_(olagan, baska), {"2026-12-28": "cdn/bulletin/2026/12/28/Eurobond_Bulten_28_12_26_c8.pdf", "2026-12-25": "media/media/ayij/eurobond-bulten_251226.pdf"})
    bak("gün başlıktan alınır, klasördeki tarihten değil", list(e_(kart("Eurobond Fiyat Bülteni - 30.10.2026", "cdn/bulletin/2026/10/29/Eurobond_Bulten_30_10_26_ba.pdf"))), ["2026-10-30"])
    bak("dosya adı yanlışsa da başlık geçerlidir, aynı dosya iki güne yazılmaz", e_(kart("Eurobond Fiyat Bülteni - 05.01.2026", "media/a/eurobond-bulten_020126.pdf")), {"2026-01-05": "media/a/eurobond-bulten_020126.pdf"})
    bak("başlığı okunamayan dosyada adındaki tarih", [list(T.bultenler(f'<a href="https://cdn.gedik.com/{x}">')) for x in ("cdn/bulletin/2026/10/29/Eurobond_Bulten_30_10_26_ba.pdf", "media/a/eurobond-bulten_251226.pdf", "media/a/eurobond_bulten-31072025.pdf")],
        [["2026-10-30"], ["2026-12-25"], ["2025-07-31"]])
    bak("ana sayfadaki gibi kaçışlı yazılsa da okunur", list(T.bultenler(olagan.replace('"', '\\"').replace("/", "\\/"))), ["2026-12-28"])
    bak("sitenin abonelik istediği dosya alınmaz", e_(olagan, kart("Eurobond Fiyat Bülteni - 29.12.2026", "cdn/bulletin/2026/12/29/Eurobond_Bulten_29_12_26_aa.pdf", True)), {"2026-12-28": "cdn/bulletin/2026/12/28/Eurobond_Bulten_28_12_26_c8.pdf"})
    basligi, adresi, isareti = {"title": "Eurobond Fiyat Bülteni - 29.12.2026"}, {"pdfUrl": "https://cdn.gedik.com/cdn/bulletin/2026/12/29/Eurobond_Bulten_29_12_26_aa.pdf"}, {"subscriptionRequired": True}
    for ad, nesne in (("en başta", {**isareti, **basligi, **adresi}), ("başlıkla adresin arasında", {**basligi, **isareti, **adresi}), ("en sonda, araya alan ve alt nesne girmiş", {**basligi, **adresi, "period": "Günlük", "category": {"id": 3, "ust": {"id": 1}}, "tabs": [{"id": 2}], **isareti})):
        yazimlar = [json.dumps(nesne, ensure_ascii=False, separators=(",", ":")), json.dumps(nesne, ensure_ascii=False), json.dumps(nesne, ensure_ascii=False, separators=(",", ":")).replace('"', '\\"').replace("/", "\\/")]
        bak(f"abonelik işareti {ad}: yalnız kendi bülteni elenir, iki komşusu kalır", [list(e_(olagan, ",", x, ",", baska)) for x in yazimlar], [["2026-12-28", "2026-12-25"]] * 3)
    kayit = lambda **k: json.dumps({x: "https://cdn.gedik.com/" + v if x == "pdfUrl" and v else v for x, v in k.items()}, ensure_ascii=False, separators=(",", ":"))
    ters = [kayit(pdfUrl=dosya, period="Günlük", title="Eurobond Fiyat Bülteni - " + g) for g, dosya in (("28.12.2026", "a/Eurobond_Bulten_28_12_26_c8.pdf"), ("29.12.2026", None), ("25.12.2026", "a/Eurobond_Bulten_25_12_26_d1.pdf"), ("05.01.2026", "a/eurobond-bulten_020126.pdf"))]
    bak("adres başlıktan önce yazılsa da her başlık kendi dosyasıyla eşleşir, dosyası olmayan komşusununkini almaz", [e_(",".join(x)) for x in (ters, [y.replace('"', '\\"').replace("/", "\\/") for y in ters])],
        [{"2026-12-28": "a/Eurobond_Bulten_28_12_26_c8.pdf", "2026-12-25": "a/Eurobond_Bulten_25_12_26_d1.pdf", "2026-01-05": "a/eurobond-bulten_020126.pdf"}] * 2)  # sonuncusunda dosya adı yanlış, başlık geçerli
    bak("başlıkla adresin arasına alt nesne girse de gün başlıktan alınır", e_(kayit(title="Eurobond Fiyat Bülteni - 05.01.2026", category={"id": 3, "title": "Günlük"}, pdfUrl="a/eurobond-bulten_020126.pdf")), {"2026-01-05": "a/eurobond-bulten_020126.pdf"})
    gunluk_kart = kart("Günlük Bülten - 30.12.2026", "cdn/bulletin/2026/12/30/Gunluk_Bulten_30122026_d0.pdf")
    bak("iki bülten türü karışmaz", (list(e_(gunluk_kart, olagan)), list(T.bultenler(gunluk_kart + olagan, G.YEDEK_BULTEN))), (["2026-12-28"], ["2026-12-30"]))
    bak("olmayan tarih atlanır", e_(kart("Eurobond Fiyat Bülteni - 31.02.2026", "a/Eurobond_Bulten_31_02_26_a.pdf")), {})
    bak("ana sayfaya da bakılır", "https://gedik.com/" in T.LISTELER and "https://gedik.com/" in G.YEDEK_LISTELER, True)

    def tamamla(bu):
        """O gün "ekle"nin eksik bülten adımı: 24 Aralık'ın getirileri eksik, listelerde 25 ve 28 Aralık bültenleri var, ikisi de o kapanışı taşır. Dönen: (tamamlanan günler, inen dosyalar)"""
        inen, sahte = [], types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=PDF))

        def al(adres, dosya, sure=None):
            if adres.endswith(".pdf"):
                inen.append(adres.rsplit("/", 1)[1])
            else:
                open(dosya, "w", encoding="utf-8").write(olagan + baska)
            return True
        eski, G.indir, G.bugun, G.subprocess = (G.indir, G.bugun, G.subprocess), al, lambda at=None: bu, sahte
        try:
            return G.eksik_bultenler({x: {"2026-12-24": G.sayi(v)} for x, v in T.fiyatlar(PDF).items()}, {x: {} for x in G.GETIRILI})[0], inen
        finally:
            G.indir, G.bugun, G.subprocess = eski
    bak("akşamdan yüklenen yarının bülteni sabahı bekler: 25 Aralık akşamı o günkü, 28 Aralık'ta yenisi okunur", [tamamla(dt.date(2026, 12, g)) for g in (25, 27, 28)],
        [(["2026-12-24"], ["eurobond-bulten_251226.pdf"])] * 2 + [(["2026-12-24"], ["Eurobond_Bulten_28_12_26_c8.pdf"])])

    print("doviz.com'un yedeği")
    TAMAMI = {"USD 5Y": (4.9, None), "TL 2Y": (41.65, 6), "TL 10Y": (37.59, -3), "BIST 100": (11476.0, 3.92), "USD/TRY": (51.6746, 0.05)}
    bak("beş değer okunur, tablodaki farklı 2 yıllık alınmaz", G.gedik_gunluk(GUNLUK_BULTEN), ("2026-12-29", TAMAMI))
    bak('"i" harfleri tam olsa da okunur', G.gedik_gunluk(GUNLUK_BULTEN.replace("vadel haz ne tahv l fa z", "vadeli hazine tahvil faizi").replace("vadel tahv l fa z", "vadeli tahvil faizi").replace("sev yes n", "seviyesin"))[1], TAMAMI)
    b_ = lambda eski, yeni: G.gedik_gunluk(GUNLUK_BULTEN.replace(eski, yeni))[1]
    bak("BIST'in hücresi boşsa cümleden", b_("BİST 100 11,476 3.92", "BİST 100 3.92")["BIST 100"], (11476.0, 3.92))
    bak("sabit kalan ve yuvarlak yazılan faiz", (b_("tahv l fa z 6 baz puan artışla yüzde 41,65", "tahv l fa z -de sab t kalarak yüzde 41,59")["TL 2Y"], b_("6 baz puan artışla yüzde 41,65", "se 41 baz puan artışla yüzde 42")["TL 2Y"], b_("yüzde 37,59, 2", "yüzde 37, 2")["TL 10Y"]), ((41.59, 0), (42.0, 41), (37.0, -3)))
    bak('"değişmeyerek" yazan faiz de okunur, farkı 0', (b_("tahv l fa z 6 baz puan artışla yüzde 41,65", "tahv l fa z se değ şmeyerek yüzde 41,59").get("TL 2Y"), b_("tahv l fa z 3 baz puan düşüşle yüzde 37,59", "tahvil faizi değişmeyerek yüzde 37,62").get("TL 10Y")), ((41.59, 0), (37.62, 0)))
    bak("biçim değiştiyse uydurmaz", G.gedik_gunluk("Günlük Bülten 30 Aralık 2026\nBIST 100 güne yükselişle başladı"), (None, {}))
    yonlu = lambda soz: G.gedik_gunluk(GUNLUK_BULTEN.replace("puan düşüşle", "puan " + soz).replace("puan artışla", "puan " + soz))[1]
    for yonu, sozler in ((-1, ("düşüşle", "düşerek", "azalışla", "gerilemeyle", "ger lemeyle")), (1, ("artışla", "artarak", "yükselişle", "yüksel şle", "arışla"))):  # sonuncu Gedik'in yazım hatası (9 Ekim 2026)
        bak(("düşüş" if yonu < 0 else "artış") + " sözcükleri: " + ", ".join(sozler), [[yonlu(x).get(ad, (0, 0))[1] for ad in ("TL 10Y", "TL 2Y")] for x in sozler], [[3 * yonu, 6 * yonu]] * len(sozler))
    bak('yön sözcüğü yoksa ("3 baz puan yüzde 37,59", 1 Temmuz 2026) değer alınmaz', [ad for ad in yonlu("") if ad.startswith("TL")], [])
    once5, sonra5 = GUNLUK_BULTEN.split("ABD haz ne tahv ller nde")  # örnekteki tek ABD cümlesi, yerine başkası konur
    bes = lambda cumle: G.gedik_gunluk(once5 + cumle + sonra5.split("seyred yor.")[1])[1].get("USD 5Y", (None,))[0]
    ALMAN = "Almanya tahvillerinde 2 yıllıkta faiz %2,31, 5 yıllıkta faiz %2,45, 10 yıllıkta %2,88 seviyelerinde."
    bak("başka ülkenin 5 yıllığı ABD'ninki sanılmaz", [bes(x) for x in (ALMAN, "ABD hazine tahvillerinde 2 yıllıkta faiz %4,87. " + ALMAN, "ABD hazine tahvillerinde 2 yıllıkta faiz %4,87, İngiltere'de 5 yıllıkta faiz %4,41.",
        "ABD ile Almanya tahvillerinde 5 yıllıkta faiz %2,45.", "ABD hazine tahvilleri gerilerken İtalya tahvillerinde 5 yıllıkta faiz %3,02.", "ABD hazine tahvillerinde 2 yıllıkta faiz %4,87, 15 yıllıkta faiz %5,10.")], [None] * 6)
    bak("ABD cümlesi başka ülkeden sonra gelse de, başka türlü yazılsa da bulunur", [bes(x) for x in (ALMAN + " ABD hazine tahvillerinde 2 yıllıkta faiz %4,87, 5 yıllıkta faiz %4,90 ve 10 yıllıkta ise %5,06.",
        "Abd hazine tahvillerinde 2 yıllıkta faiz %4,87, 5 yıllıkta faiz %4,90.", "Amerikan tahvillerinde 5 yıllıkta faiz %4,90.", "ABD'nin devlet tahvillerinde 10 yıllıkta ise %5,06 ve 5 yıllıkta faiz %4,90.")], [4.9] * 4)  # "Abd" Ekim 2025 bültenlerinde
    ozet_ = lambda d: {k: (v["value"], v["change"], v["dir"], v["tarih"][8:]) for k, v in d.get("degerler", {}).items()}
    YEDEKTEN = {"USD 5Y": ("%4,90", "", "flat", "29"), "TL 2Y": ("%41,65", "6 bp", "up", "29"), "TL 10Y": ("%37,59", "3 bp", "down", "29"), "BIST 100": ("11.476", "%3,92", "up", "29"), "USD/TRY": ("51,67", "%0,05", "up", "29")}
    d, s, istenen, _ = sabah()
    bak("doviz.com açıkken Gedik'e hiç gidilmez", (len(d["degerler"]), d["okunamayan"], d["yedek"], [x for x in istenen if "gedik" in x]), (7, {}, None, []))
    d, s, istenen, sureler = sabah(kapali=G.DOVIZ)
    bak("doviz.com kapalıysa beş değer Gedik'ten, USD 5Y'nin farkı boş", ozet_(d), YEDEKTEN)
    bak("TLREF ve altın okunamayan listesinde kalır", (sorted(d["okunamayan"]), d["hata"]), (["Altın", "TLREF"], None))
    bak("geçmişe yuvarlanmamış değer yazılır, okunamayanlara dokunulmaz", (s["USD/TRY"]["2026-12-29"], s["TL 2Y"]["2026-12-29"], "2026-12-29" in s["Altın"]), (51.6746, 41.65, False))
    bak("güncel liste bulununca öbür sayfalara bakılmaz", [x for x in istenen if "gedik" in x], [G.YEDEK_LISTELER[0], "https://cdn.gedik.com/a/Gunluk_Bulten_30122026_a.pdf"])
    bak("yanıt vermeyen site sabahı bekletmez", (sureler, sum(sureler) < 200), ([60, 60, 8, 8, 8, 8, 8], True))
    x = json.load(open(G.VERI, encoding="utf-8"))
    x.update(at="2026-12-30T06:40:00Z", gun="2026-12-29")
    for r in x["rates"] + x["markets"]:
        if r["name"] in d["degerler"]:
            r.update({k: d["degerler"][r["name"]][k] for k in ("value", "change", "dir")})
    a = G.alertleri_hesapla(x, s, {k: v for k, v in ESIK.items() if k in G.YEDEK})
    bak("alert yedekteki değerle de hesaplanır, farkı yazılmayan USD 5Y hesaba girmez", ([y["metin"] for y in a["liste"]], [(y["metrik"], y["neden"]) for y in a["kontrolsuz"]]), (["BIST +%3,9"], [("USD 5Y", "günlük değişim yazılmamış")]))
    bak("doviz.com açılınca onun değeri geçer", (sabah(gecmis=s)[1]["BIST 100"]["2026-12-29"], ozet_(sabah(gecmis=s)[0])["BIST 100"][0]), (11475.92, "11.475,92"))
    d, s, _, _ = sabah(kapali=G.DOVIZ, bulten=None)
    bak("bülten daha çıkmadıysa hiçbir şey yazılmaz", (d["hata"], d["yedek"], "2026-12-29" in s["BIST 100"]), ("doviz.com okunamadı", "Gedik Günlük Bülten bugün için daha yok", False))
    d, _, _, _ = sabah(eksik=["TL 10Y"])
    bak("son günün satırı olmayan tek değer tamamlanır, öbürleri doviz.com'dan kalır", (ozet_(d)["TL 10Y"], [k for k, v in d["degerler"].items() if "kaynak" in v]), (YEDEKTEN["TL 10Y"], ["TL 10Y"]))
    d, s, _, _ = sabah(kapali=["USD/TRY"], bulten=GUNLUK_BULTEN.replace("51.6746 0.05", "51.6188 0.26"))
    bak("bültende bir gün eski kalan dolar satırı alınmaz", ("USD/TRY" in d["degerler"], list(d["okunamayan"]), "2026-12-29" in s["USD/TRY"], "0.26" in d["yedek"]), (False, ["USD/TRY"], False, True))
    bak("bültenin verisi eskiyse hiçbiri alınmaz", ozet_(sabah(kapali=G.DOVIZ, bulten=GUNLUK_BULTEN.replace("29.12.2026", "28.12.2026"))[0]), {})
    bak("önceki kapanış yoksa sınanamaz, alınmaz", ozet_(sabah(kapali=G.DOVIZ, gecmis={"TLREF": {"2026-12-28": 38.99}})[0]), {})
    bak('"azalışla" ve "yükselişle" yazan gün de iki faiz yedekten alınır', {k: v for k, v in ozet_(sabah(kapali=G.DOVIZ, bulten=GUNLUK_BULTEN.replace("düşüşle", "azalışla").replace("artışla", "yükselişle"))[0]).items() if k.startswith("TL")}, {k: v for k, v in YEDEKTEN.items() if k.startswith("TL")})

    d, s, _, _ = sabah(kapali=G.DOVIZ, bulten=GUNLUK_BULTEN.replace("6 baz puan artışla yüzde 41,65", "değ şmeyerek yüzde 41,59"))
    bak('"değişmeyerek" yazan gün de faiz yedekten alınır, geçmişe yazılır', (ozet_(d).get("TL 2Y"), s["TL 2Y"].get("2026-12-29")), (("%41,59", "0 bp", "flat", "29"), 41.59))

    print("Kaynak kaydı")  # gecmis.json'daki "kaynak": durum.html değerin yanında gösterir. Yalnız gerçekten okunan yer yazılır
    DOVIZDEN, YEDEKLI = dict.fromkeys(G.DOVIZ, "doviz.com"), {**dict.fromkeys(G.DOVIZ, "doviz.com"), **dict.fromkeys(G.YEDEK, "Gedik Bülten")}
    bak("doviz.com açıkken yedi değerin kaynağı doviz.com, öbürlerinin kaydı yok", sabah()[0]["kayit"], DOVIZDEN)
    d, s, _, _ = sabah(kapali=G.DOVIZ, kaynak=DOVIZDEN)
    bak("doviz.com kapalıysa yedekten gelen beşi Gedik Bülten; yenilenmeyen TLREF ve altının kaydı kalır", d["kayit"], YEDEKLI)
    bak("yalnız yedekten tamamlanan değerin kaydı değişir", sabah(eksik=["TL 10Y"])[0]["kayit"], {**DOVIZDEN, "TL 10Y": "Gedik Bülten"})
    bak("doviz.com açılınca değerle birlikte kaydı da döner", sabah(gecmis=s, kaynak=d["kayit"])[0]["kayit"], DOVIZDEN)
    bak("doviz.com'da o gün daha yoksa ve yedek bu kez inmezse, önceki çalışmanın yedekten aldığı değer kendi kaydıyla kalır", sabah(eksik=["TL 10Y"], bulten=None, gecmis=s, kaynak=d["kayit"])[0]["kayit"]["TL 10Y"], "Gedik Bülten")
    bak("o değerin nereden geldiği bilinmiyorsa doviz.com yazılmaz", "TL 10Y" in sabah(eksik=["TL 10Y"], bulten=None, gecmis=s)[0]["kayit"], False)
    UC, ESKI = ("CDS", "S&P 500", "Brent"), {**dict.fromkeys(G.SIRA, "eski kayıt")}
    kayit = son_adim(kaynak=DOVIZDEN)["kaynak"]
    bak("son adım: üç tahvil Gedik Eurobond, doviz.com kayıtları aynen, sabah görevinin bulduğu üçünün kaydı yok", kayit, {**dict.fromkeys(G.TAHVIL, "Gedik Eurobond"), **DOVIZDEN})
    bak("satırında kaynak yazan değerin kaydı odur", {ad: x for ad, x in son_adim({"CDS": {"kaynak": "BMD / hibya.com"}, "S&P 500": {"kaynak": " AP "}, "Brent": {"kaynak": "x" * 60}})["kaynak"].items() if ad in UC}, {"CDS": "BMD / hibya.com", "S&P 500": "AP", "Brent": "x" * 24})
    bak("yeni değerin satırında kaynak yoksa eski kayıt ona kalmaz", [ad for ad in UC if ad in son_adim(kaynak=ESKI)["kaynak"]], [])
    bak("değer boşsa son verinin kaydı kalır", son_adim({"S&P 500": {"value": "–", "change": "", "dir": "flat"}}, ESKI)["kaynak"]["S&P 500"], "eski kayıt")
    bak("doviz.com'da bulunmayıp başka yerden yazılan değer doviz.com sayılmaz, satırında kaynağı varsa o geçer", [son_adim(x, DOVIZDEN, ["TL 10Y"])["kaynak"].get("TL 10Y") for x in (None, {"TL 10Y": {"kaynak": "Hazine"}})], [None, "Hazine"])
    bak("o günün satırı olmayıp önceki kapanışı taşıyan değerde kayıt o kapanışınkidir", son_adim(None, DOVIZDEN, ["TLREF"])["kaynak"]["TLREF"], "doviz.com")
    bak("alanı olmayan veya bozuk dosya da okunur", [son_adim(bozuk=x)["kaynak"] for x in ([], "doviz.com", 7)], [dict.fromkeys(G.TAHVIL, "Gedik Eurobond")] * 3)
    a_, b_ = son_adim(kaynak=DOVIZDEN), son_adim({ad: {"kaynak": "AP"} for ad in UC})
    bak("cümle, alert'ler ve öbür alanlar kayıttan etkilenmez", ({k for k in a_ if a_[k] != b_[k]} - {"at"}, bool(a_["cumle"] and a_["alertler"])), ({"kaynak"}, True))
    asil = G.GECMIS
    with tempfile.TemporaryDirectory() as t:
        try:
            s_, g_, ek_ = G.ac()
            G.GECMIS = os.path.join(t, "gecmis.json")
            G.kaydet(s_, g_, **{**ek_, "kaynak": {"Altın": "doviz.com", "yabancı": "x", "CDS": "", "GDZ Elektrik": "Gedik Eurobond"}})
            G.kaydet(*G.ac()[:2], **G.ac()[2])  # "hafta" ve "doldur" da böyle okuyup geri yazar
            bak("her yazışta taşınır; yalnız bilinen değerler, listedeki sırayla, boş kayıt yazılmaz", list(json.load(open(G.GECMIS, encoding="utf-8"))["kaynak"].items()), [("GDZ Elektrik", "Gedik Eurobond"), ("Altın", "doviz.com")])
        finally:
            G.GECMIS = asil
    bak("satırlarında kaynak yazan data.json denetimden aynı sonuçla geçer", (denetle([]), denetle([], {"kaynak": "BMD / hibya.com"})), ([], []))

    print("Öğle alarmı")
    def alarm(bu, bulten, saat="08:40", cds=None):
        x = ornek(SAKIN, bu)[0]
        x.update(at=f"{bu}T{saat}:00Z", bultenGunu=bulten)
        if cds:
            next(r for r in x["rates"] if r["name"].startswith("CDS"))["name"] = f"CDS {cds}"
        return [y.split(":")[0] for y in sorunlar(x, "öğle", bu)]
    for bu, bulten, beklenen, ad in (
        (dt.date(2026, 12, 24), "2026-12-23", [], "o sabahın bülteni geldi"),
        (dt.date(2026, 12, 24), "2026-12-22", ["Tahvil fiyatları eski veya boş"], "bülten gelmedi"),
        (dt.date(2026, 12, 28), "2026-12-24", [], "Noel sonrası"),
        (dt.date(2026, 12, 29), "2026-12-24", [], "Londra dün kapalıydı, bülten çıkmadı"),
        (dt.date(2026, 12, 29), "2026-12-23", ["Tahvil fiyatları eski veya boş"], "Londra tatilinde de eski fiyat yakalanır"),
        (dt.date(2026, 12, 30), "2026-12-29", [], "tatilden sonraki ilk kapanış geldi"),
        (dt.date(2026, 12, 30), "2026-12-24", ["Tahvil fiyatları eski veya boş"], "tatilden sonraki kapanış gelmediyse çalar"),
        (dt.date(2027, 3, 30), "2027-03-25", [], "Paskalya Pazartesisi sonrası"),
        (dt.date(2027, 1, 4), "2026-12-31", [], "yılbaşı sonrası"),
        (dt.date(2027, 3, 12), "2027-03-11", [], "bayram sonrası"),
    ):
        bak(f"{bu}, tahvil {bulten}: {ad}", alarm(bu, bulten), beklenen)
    for bu, bulten, cds, beklenen, ad in (  # tatil günü BMD notu çıkmaz, CDS bir önceki notun gününde kalır
        (dt.date(2027, 1, 1), "2026-12-30", "30.12", [], "yılbaşı, son not 31 Aralık sabahından"),
        (dt.date(2027, 1, 1), "2026-12-30", "31.12", [], "yılbaşı, daha yeni değer de olur"),
        (dt.date(2027, 1, 1), "2026-12-30", "29.12", ["CDS eski veya boş"], "yılbaşında da eski değer yakalanır"),
        (dt.date(2027, 1, 1), "2026-12-29", "30.12", ["Tahvil fiyatları eski veya boş"], "yılbaşında eski tahvil yakalanır"),
        (dt.date(2026, 12, 24), "2026-12-23", "22.12", ["CDS eski veya boş"], "tatil değilse bir gün geride CDS yetmez"),
        (dt.date(2027, 3, 10), "2027-03-05", "05.03", [], "bayramın ikinci günü"),
    ):
        bak(f"{bu}, CDS {cds}: {ad}", alarm(bu, bulten, cds=cds), beklenen)

    print("Tatiller")
    satirlar = {f"2026-11-{g}": 4.7 for g in (24, 25, 26, 27)} | {f"2026-12-{g}": 4.8 for g in (23, 24, 25, 28)} | {"2026-12-31": 4.8, "2027-01-01": 4.8, "2027-01-04": 4.9}
    for ad, silinen in (("USD 5Y", ["2026-11-26", "2026-12-25", "2027-01-01"]), ("BIST 100", ["2027-01-01"]), ("Altın", ["2026-12-25", "2027-01-01"]), ("USD/TRY", [])):
        bak(f"{ad}: doviz.com'un tatil satırı yazılmaz", sorted(set(satirlar) - set(G.acik_gunler(ad, satirlar))), silinen)
    satirlar = {"2027-10-08": 4.5, "2027-10-11": 4.5, "2027-10-12": 4.6, "2027-11-10": 4.6, "2027-11-11": 4.6, "2027-11-12": 4.7}
    bak("USD 5Y: Columbus Day ve Veterans Day satırı yazılmaz, borsa açıktır", [sorted(set(satirlar) - set(G.acik_gunler(ad, satirlar))) for ad in ("USD 5Y", "S&P 500")], [["2027-10-11", "2027-11-11"], []])
    # Tahvilde Londra tatili kapalı gün sayılmaz: Gedik o günün fiyatını yine de yayımlayabilir
    bak("geçmişte kapalı güne ait değer yok", {ad: g for ad, s in G.ac()[0].items() if (g := [x for x in s if (G.ice_tatili if ad in G.TAHVIL else G.TAKVIM.get(ad, G.tr_tatili))(dt.date.fromisoformat(x))])}, {})
    hafta = [dt.date(2025, 12, 23) + dt.timedelta(i) for i in range(365)]
    kapali = lambda f: [g.isoformat() for g in hafta if g.weekday() < 5 and f(g)]
    bak("Borsa İstanbul 2026", kapali(G.tr_tatili), "2026-01-01 2026-03-20 2026-04-23 2026-05-01 2026-05-19 2026-05-27 2026-05-28 2026-05-29 2026-07-15 2026-10-29".split())
    bak("New York 2026", kapali(G.abd_tatili), "2025-12-25 2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26".split())
    bak("ABD tahvil piyasası 2026 (SIFMA)", sorted(set(kapali(G.abd_tahvil_tatili)) - set(kapali(G.abd_tatili))), ["2026-10-12", "2026-11-11"])
    bak("11 Kasım pazarsa pazartesi kapalı, cumartesiyse cuma açık", [G.abd_tahvil_tatili(dt.date(*x)) for x in ((2018, 11, 12), (2029, 11, 12), (2017, 11, 10), (2028, 11, 10))], [True, True, False, False])
    bak("Brent 2026", kapali(G.ice_tatili), "2025-12-25 2026-01-01 2026-04-03".split())
    bak("Eurobond 2026", kapali(G.tahvil_tatili), "2025-12-25 2025-12-26 2026-01-01 2026-04-03 2026-04-06".split())
    aralik_sonu = lambda yil: [g for g in range(20, 32) if (x := dt.date(yil, 12, g)).weekday() < 5 and G.tahvil_tatili(x)]
    bak("Noel ve Boxing Day hafta sonuna gelirse yerine geçen günler", [aralik_sonu(y) for y in (2022, 2025, 2026, 2027, 2028)], [[26, 27], [25, 26], [25, 28], [27, 28], [25, 26]])
    for g, beklenen in (("2026-12-28", (True, False, False)), ("2026-12-30", (False, False, False)), ("2027-03-29", (True, False, False)), ("2027-10-11", (False, True, False)), ("2027-11-11", (False, True, False))):
        bak(f"{g}: tahvil, USD 5Y, S&P 500 kapalı mı", tuple(f(dt.date.fromisoformat(g)) for f in (G.tahvil_tatili, G.abd_tahvil_tatili, G.abd_tatili)), beklenen)
    for ad, bu in (("bayram sonrası ilk sabah", dt.date(2027, 3, 15)), ("Noel sonrası", dt.date(2026, 12, 28)), ("yılbaşı sonrası", dt.date(2027, 1, 4)), ("Kutsal Cuma sonrası", dt.date(2027, 3, 29)),
                   ("Paskalya Pazartesisi sonrası", dt.date(2027, 3, 31)), ("Columbus Day sonrası", dt.date(2027, 10, 13)), ("Veterans Day sonrası", dt.date(2027, 11, 15))):
        bak(f"{ad}: tatil eksik gün sayılmaz", kisa(hesapla(bu=bu)), ([], []))

    def londra(gunler, bu, saat, fark=-1.5):
        """Tahvillerin son kapanışları verilen günlerde (yeniden eskiye), son günde GDZ'nin farkı istenen kadar"""
        d, s, _ = ornek(SAKIN, bu)
        for ad in G.TAHVIL:
            eski = [s[ad][g] for g in sorted(s[ad]) if g < min(gunler)][-20:]
            s[ad] = {g: v for g, v in zip([G.onceki_gun(dt.date.fromisoformat(min(gunler)) - dt.timedelta(7 * i)) for i in range(20, 0, -1)], eski)} | dict.fromkeys(gunler, 80.0)
        s["GDZ Elektrik"][gunler[0]] = 80.0 + fark
        d.update(at=f"{bu}T{saat}:00Z", bultenGunu=gunler[0])
        for b in d["bonds"]:
            b["price"] = G.yaz(s[b["name"]][gunler[0]], 3)
        a = G.alertleri_hesapla(d, s, ESIK)
        return [x["metin"] for x in a["liste"]], [x["neden"] for x in a["kontrolsuz"]], cumle(d, s)["not"]
    bak("29 Aralık öğlen, Londra dün kapalıydı: 24 Aralık fiyatı eski sayılmaz", londra(["2026-12-24", "2026-12-23"], dt.date(2026, 12, 29), "08:40", 0), ([], [], ""))
    bak("30 Aralık 06:40, bülten daha çıkmadı", londra(["2026-12-24", "2026-12-23"], dt.date(2026, 12, 30), "03:40", 0), ([], [], ""))
    bak("30 Aralık, 29 Aralık kapanışı geldi: 28 Aralık eksik gün değildir, alert hesaplanır", londra(["2026-12-29", "2026-12-24"], dt.date(2026, 12, 30), "07:40"), (["GDZ −1,50 puan"], [], ""))
    bak("28 Aralık'ın fiyatı varsa fark ondan alınır", londra(["2026-12-29", "2026-12-28", "2026-12-24"], dt.date(2026, 12, 30), "07:40"), (["GDZ −1,50 puan"], [], ""))
    bak("24 Aralık'ın fiyatı eksikse yine eksik gün sayılır", londra(["2026-12-29", "2026-12-23"], dt.date(2026, 12, 30), "07:40")[1], ["2026-12-23 ile 2026-12-29 arasında gün eksik"] * 3)

    bak("Altın 2026", kapali(G.altin_tatili), ["2025-12-25", "2026-01-01"])
    for bu, son in ((dt.date(2026, 12, 28), "2026-12-24"), (dt.date(2027, 1, 4), "2026-12-31")):
        d, s, _ = ornek(SAKIN, bu)
        bak(f"{bu}: altının son günü {son}", max(s["Altın"]), son)
        c = cumle(d, s)
        bak(f"{bu}: tatil ertesinde cümle var", bool(c and c["metin"]), True)

    print("Kapalı günler alanı")  # durum.html tatili eksik günden bununla ayırır, kendi takvimi yoktur
    noel = G.kapali_gunler(["2026-12-29", "2026-12-30"])
    bak("Noel ve yılbaşı: gün ve o gün kapalı olan değerler", {g: len(x) for g, x in noel.items()}, {"2026-12-25": 7, "2026-12-28": 3, "2027-01-01": 12, "2027-01-18": 2})
    bak("yalnız Londra kapalıyken üç tahvil; yılbaşında dolar/TL dışında hepsi", (noel["2026-12-28"], [x for x in G.SIRA if x not in noel["2027-01-01"]]), (G.TAHVIL, ["USD/TRY"]))
    sapma = []
    for i in range(0, 1100, 3):
        son, pencere = dt.date(2026, 1, 1) + dt.timedelta(i), {}
        for j in range(-21, 36):
            g = son + dt.timedelta(j)
            if g.weekday() < 5 and (x := [ad for ad in G.SIRA if G.TAKVIM.get(ad, G.tr_tatili)(g)]):
                pencere[g.isoformat()] = x
        sapma += [son.isoformat()] * (G.kapali_gunler([son.isoformat()]) != pencere)
    bak("2026-2028 boyunca alert hesabının takvimleriyle birebir aynı: üç hafta geri, beş hafta ileri, hafta sonu yok", sapma, [])
    bak("geçmiş boşsa alan da boştur", G.kapali_gunler([]), {})
    asil, kopya = G.GECMIS, json.load(open(G.GECMIS, encoding="utf-8"))
    with tempfile.TemporaryDirectory() as t:
        try:
            s_, g_, ek_ = G.ac()
            G.GECMIS = os.path.join(t, "gecmis.json")
            G.kaydet(s_, g_, **ek_)
            ilk_ = json.load(open(G.GECMIS, encoding="utf-8"))
            ikinci = G.ac()
            G.kaydet({ad: {**s_[ad], "2027-03-05": 1.0} for ad in s_}, g_)
            sonra = json.load(open(G.GECMIS, encoding="utf-8"))
        finally:
            G.GECMIS = asil
    bak("her yazışta kendiliğinden gelir, öbür alanların hiçbiri değişmez", (ilk_["kapali"] == G.kapali_gunler(ilk_["gunler"]), {k: ilk_[k] for k in kopya if k not in ("at", "kapali")} == {k: v for k, v in kopya.items() if k not in ("at", "kapali")}), (True, True))
    bak("okunup taşınmaz, yeni günle yeniden hesaplanır", ("kapali" in ikinci[2], sorted(sonra["kapali"])[:3]), (False, ["2027-02-15", "2027-03-09", "2027-03-10"]))

    print("Sıra ve kayıt")
    a = hesapla(SENARYO["karışık"]["farklar"])
    bak("önce red, sonra eşiğini en çok aşan", [x["metrik"] for x in a["liste"]], ["TLREF", "CDS", "GDZ Elektrik", "BIST 100", "Brent", "USD 5Y", "S&P 500"])
    bak("bir değer en çok bir alert", len({x["metrik"] for x in a["liste"]}), len(a["liste"]))
    bak("altın alert üretmez", kisa(hesapla({"Altın": -10})), ([], []))
    bak("kayıtta metrik, tür, değişim, eşik ve tarih var", all(set(x) >= {"metrik", "tur", "degisim", "birim", "esik", "tarih"} for x in a["liste"]), True)
    print(f"\n{hata} hata" if hata else "\nHepsi tamam")
    sys.exit(1 if hata else 0)


if __name__ == "__main__":
    yaz_klasore(sys.argv[1], sys.argv[2]) if len(sys.argv) == 3 else sina()
