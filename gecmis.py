#!/usr/bin/env python3
"""Grafiklerin geçmişini, tahvillerin ve kıyas Hazine tahvillerinin getirisini, günün cümlesini, alert'leri, sıradaki tarihleri, piyasaların kapalı günlerini ve her değerin
son verisinin kaynağını tutar: gecmis.json
Kullanım: python3 gecmis.py          doviz.com'dan 7 değerin son bir ayını okur, geçmişi yeniler, günün değerlerini yazar. Orada bulunamayan beşini Gedik'in Günlük Bülten'inden tamamlar
          python3 gecmis.py ekle     data.json bittikten sonra: kalan değerleri ve getirileri ekler, günün cümlesini yazar, alert'leri hesaplar, liste ile grafiği karşılaştırır
          python3 gecmis.py hafta    haftanın ilk çalışmasında, "ekle"den sonra: geçen hafta yayımlanmış haberleri numaralı listeler
          python3 gecmis.py hafta 4 1 7   haftalık özete bu numaraları bu sırayla yazar (en çok 5). Yeni cümle yazılmaz, haberler yayımlandığı gibi geçer
          python3 gecmis.py doldur   gerekirse bir kez: son üç ayın eksik Gedik bültenlerini arşivden okur. Günlük işleyişte gerekmez, "ekle" son günleri kendisi tamamlar
Bozuk veya şüpheli veri dosyaya hiç yazılmaz, eski geçmiş kalır.
Çıkış kodu 0: dosya sağlam. 1: hiçbir şey eklenemedi, nedeni "hata" alanında."""
import datetime as dt, html, json, os, re, subprocess, sys, tempfile, time
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

KLASOR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KLASOR)
sys.dont_write_bytecode = True
from tahvil import EUROBOND, HAZINE, KIYAS, LISTELER, TAHVILLER, bultenler, fiyatlar, getiriler, gunluk, indir  # noqa: E402

GECMIS, VERI, ALERT_AYAR, TARIHLER = (os.path.join(KLASOR, x) for x in ("gecmis.json", "data.json", "alert-ayar.json", "takvim.json"))
SAKLA = 75  # iş günü: üç ay, bir de dönem başı tatile gelirse veya bülten gecikirse diye pay
AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
# ad: (adres, tür, bir günde olabilecek en büyük hareket). Türü "faiz" olanın farkı baz puan, "piyasa" olanınki yüzde
DOVIZ = {
    "TLREF": ("https://borsa.doviz.com/endeksler/tlref-turk-lirasi-gecelik-referans-faiz-orani/tarihsel-veri", "faiz", 10),
    "USD 5Y": ("https://www.doviz.com/tahvil/abd-5-yillik-tahvil/tarihsel-veri", "faiz", 0.6),
    "TL 2Y": ("https://www.doviz.com/tahvil/tr-2-yillik-tahvil/tarihsel-veri", "faiz", 6),
    "TL 10Y": ("https://www.doviz.com/tahvil/tr-10-yillik-tahvil/tarihsel-veri", "faiz", 6),
    "BIST 100": ("https://borsa.doviz.com/endeksler/xu100-bist-100/tarihsel-veri", "piyasa", 0.12),
    "USD/TRY": ("https://kur.doviz.com/serbest-piyasa/amerikan-dolari/tarihsel-veri", "piyasa", 0.12),
    "Altın": ("https://altin.doviz.com/ons/tarihsel-veri", "piyasa", 0.15),
}
DOVIZ_SURESI = 120  # saniye: doviz.com yanıt vermezse yedi sayfa için toplam bekleme. Dolunca kalan sayfalar en çok 8'er saniye beklenir, yedeğe geçilir
# doviz.com'da bulunamayan beş değerin yedeği: Gedik'in Günlük Bülten'i, hafta içi 09:00 civarında yüklenir. TLREF ve altın onda her gün yazmıyor
YEDEK = ("USD 5Y", "TL 2Y", "TL 10Y", "BIST 100", "USD/TRY")
YEDEK_BULTEN = ("Günlük Bülten", "gunluk[-_]bulten")
YEDEK_LISTELER = [
    "https://gedik.com/analiz/rapor-ve-analizler/yurt-ici-piyasa-rapor-ve-analizleri?categoryName=G%C3%BCnl%C3%BCk-B%C3%BClten",
    "https://gedik.com/",
    "https://gedik.com/yurt-ici-piyasa-bultenleri/gunluk-bulten",
]
TAHVIL = [t[0] for t in TAHVILLER]
GETIRILI = TAHVIL + [h[0] for h in HAZINE]  # getirisi tutulanlar
SIRA = TAHVIL + ["TLREF", "USD 5Y", "TL 2Y", "TL 10Y", "CDS", "BIST 100", "S&P 500", "USD/TRY", "Brent", "Altın"]
# gecmis.json'daki "kaynak": her değerin en yeni gününün gerçekten okunduğu yer, durum.html gösterir. Yalnız değeri yazan adım kaydeder; nereden geldiği bilinmiyorsa kayıt silinir
DOVIZDEN, YEDEKTEN, BULTENDEN = "doviz.com", "Gedik Bülten", "Gedik Eurobond"


def bugun(at=None):
    """İstanbul'da bugün (UTC+3)"""
    an = dt.datetime.fromisoformat(at.replace("Z", "+00:00")) if at else dt.datetime.now(dt.timezone.utc)
    return (an + dt.timedelta(hours=3)).date()


def sayi(metin):
    """'%38,99', '11.098,00' veya '$3.617,34' -> sayı. Boşsa None"""
    m = re.fullmatch(r"[%$]?\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d+))?", str(metin or "").strip())
    return float(m.group(1).replace(".", "") + "." + (m.group(2) or "0")) if m else None


def yaz(deger, basamak):
    """11098.0 -> '11.098,00'"""
    tam = Decimal(str(deger)).quantize(Decimal(1).scaleb(-basamak), ROUND_HALF_UP)
    return f"{tam:,}".replace(",", "x").replace(".", ",").replace("x", ".")


def tablo(sayfa, adres, bitis):
    """Sayfadaki 'Tarih, Açılış, Yüksek, Düşük, Kapanış' tablosu: {gün: kapanış}. Bugün ve hafta sonu alınmaz."""
    if f'href="{adres}"' not in sayfa:
        raise ValueError("sayfa beklenen değere ait değil")
    t = re.search(r"<table>\s*<thead>(.*?)</thead>(.*?)</table>", sayfa, re.S)
    if not t or re.findall(r"<th>(.*?)</th>", t.group(1)) != ["Tarih", "Açılış", "Yüksek", "Düşük", "Kapanış"]:
        raise ValueError("tablo bulunamadı veya sütunları değişmiş")
    sonuc = {}
    for satir in re.findall(r"<tr>(.*?)</tr>", t.group(2), re.S):
        h = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<td.*?</td>", satir, re.S)]
        g, ay, yil = h[0].split()
        gun, deger = dt.date(int(yil), AYLAR.index(ay) + 1, int(g)), sayi(h[4])
        if deger and gun.weekday() < 5 and gun < bitis:
            sonuc[gun.isoformat()] = deger
    if len(sonuc) < 2:
        raise ValueError("tabloda yeterli gün yok")
    return sonuc


def acik_gunler(ad, seri):
    """Değerin kendi piyasasının kapalı olduğu günler çıkarılır: doviz.com o günlere de satır yazabiliyor
    (26 Kasım 2026'da, Şükran Günü'nde ABD faizine yazdı)"""
    kapali = TAKVIM.get(ad, tr_tatili)
    return {g: v for g, v in seri.items() if not kapali(dt.date.fromisoformat(g))}


def sicrama(ad, seri):
    """Bir günde olamayacak kadar büyük hareketin tarihi, yoksa None"""
    _, tur, sinir = DOVIZ[ad]
    gunler = sorted(seri)
    for a, b in zip(gunler, gunler[1:]):
        fark = abs(seri[b] - seri[a]) if tur == "faiz" else abs(seri[b] / seri[a] - 1)
        if fark > sinir:
            return b
    return None


def degisim(tur, son, once):
    if tur == "faiz":
        f = (Decimal(str(son)) - Decimal(str(once))) * 100
        f = f.quantize(Decimal("0.1"), ROUND_HALF_UP)
        metin = (yaz(abs(f), 0) if f == f.to_integral() else yaz(abs(f), 1)) + " bp"
    else:
        f = ((Decimal(str(son)) / Decimal(str(once)) - 1) * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        metin = "%" + yaz(abs(f), 2)
    return metin, "up" if f > 0 else "down" if f < 0 else "flat"


def ac():
    """gecmis.json -> değerler {ad: {gün: değer}}, getiriler {ad: {gün: %}}, ek: {"cumle", "alertler", "takvim", "hafta", "kaynak": {ad: kaynağı}}"""
    ekler = ("cumle", "alertler", "takvim", "hafta")
    try:
        with open(GECMIS, encoding="utf-8") as f:
            d = json.load(f)
        oku_ = lambda grup, ad: {g: v for g, v in zip(d["gunler"], d.get(grup, {}).get(ad, [])) if v is not None}
        kaynak = d.get("kaynak")  # 2 Ocak 2027'den önceki dosyada yoktur
        return {ad: oku_("seriler", ad) for ad in SIRA}, {ad: oku_("getiriler", ad) for ad in GETIRILI}, {**{k: d.get(k) for k in ekler}, "kaynak": dict(kaynak) if isinstance(kaynak, dict) else {}}
    except (OSError, ValueError, KeyError):
        return {ad: {} for ad in SIRA}, {ad: {} for ad in GETIRILI}, {**dict.fromkeys(ekler), "kaynak": {}}


def kaydet(seriler, getiri, cumle=None, alertler=None, takvim=None, hafta=None, kaynak=None):
    gunler = sorted({g for s in seriler.values() for g in s if dt.date.fromisoformat(g).weekday() < 5})[-SAKLA:]
    kaynak = {ad: kaynak[ad] for ad in SIRA if (kaynak or {}).get(ad)}  # kaydı olmayan yazılmaz
    grup = lambda s: "{\n" + ",\n".join("  " + json.dumps(ad, ensure_ascii=False) + ": " + json.dumps([v.get(g) for g in gunler], separators=(",", ":")) for ad, v in s.items()) + "\n }"
    metin = ('{\n "at": "' + dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + '",\n "gunler": ' + json.dumps(gunler, separators=(",", ":"))
             + ',\n "seriler": ' + grup(seriler) + ',\n "getiriler": ' + grup(getiri)
             + "".join(f',\n "{ad}": ' + json.dumps(v, ensure_ascii=False) for ad, v in (("cumle", cumle), ("alertler", alertler), ("takvim", takvim), ("hafta", hafta), ("kapali", kapali_gunler(gunler)), ("kaynak", kaynak))) + "\n}\n")
    json.loads(metin)
    with open(GECMIS + ".yeni", "w", encoding="utf-8") as f:
        f.write(metin)
    os.replace(GECMIS + ".yeni", GECMIS)
    return gunler


def bitir(hata=None, **alan):
    print(json.dumps({"hata": hata, **alan, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


def gedik_gunluk(metin):
    """Gedik Günlük Bülten'in "pdftotext -raw" metni -> (verinin günü, {ad: (değer, bültenin yazdığı günlük değişim)}). Değişim yüzde veya baz puandır, USD 5Y için yazmaz: None.
    Bazı bültenlerin yazı tipi "i" harfini vermiyor ("tahv l fa z"), BIST'in tablodaki hücresi boş kalabiliyor: cümleler boşluksuz ve "i"siz aranır.
    Tablodaki "Türkiye 2 Yıllık" cümledekinden farklı çıkıyor (30 Aralık 2026'da 41,37 ve 41,65); doviz.com ile tutan cümledekidir, o alınır"""
    gun, sonuc, duz = re.search(r"Veri Tarihi\s*:\s*(\d\d)\.(\d\d)\.(\d{4})", metin), {}, re.sub(r"[iıİ\s]", "", metin)
    if m := re.search(r"BİST 100\s+(?:(\d{1,3}(?:,\d{3})+)\s+)?(-?\d+\.\d\d)\s+-?\d+\.\d\d\b", metin):
        kapanis = m[1] or next(iter(re.findall(r"(\d{1,2}\.\d{3})sevyesnden\D{0,20}?tamamla", duz)), None)
        if kapanis:
            sonuc["BIST 100"] = float(re.sub(r"[.,]", "", kapanis)), float(m[2])
    if m := re.search(r"USD/TRY\s+(\d+\.\d{4})\s+(-?\d+\.\d\d)\s", metin):
        sonuc["USD/TRY"] = float(m[1]), float(m[2])
    for ad, bas, son in (("TL 10Y", "10yllkuzunvade", ",2yllkksa"), ("TL 2Y", "2yllkksavade", "sevye")):  # "... faizi 3 baz puan düşüşle yüzde 37,59", "... sabit kalarak yüzde 42" veya "... değişmeyerek yüzde 41,22"
        # Yönü sözcüğün kökü söyler: düşüşle, azalışla, gerilemeyle eksi; artışla, yükselişle artı. "arışla" gibi yazım hataları da çıkıyor (9 Ekim 2026), artıda "ar" yeter
        if m := re.search(bas + r"\D{0,30}?(?:(\d+)bazpuan(?:(düş|azal|ger)|ar|yüks)|sab|değşme)\D{0,20}?yüzde(\d\d(?:,\d\d?)?)" + son, duz):
            sonuc[ad] = float(m[3].replace(",", ".")), int(m[1] or 0) * (-1 if m[2] else 1)
    # "ABD hazine tahvillerinde 2 yıllıkta faiz %4,87, 5 yıllıkta faiz %4,90": önünde ABD tahvili yazmayan 5 yıllık başka ülkenindir, alınmaz. Araya yalnız ABD'nin öbür vadeleri girebilir
    if m := re.search(r"(?:ABD|Amerkan?)(?:['’]\w{2,3})?(?:hazne|devlet)?tahvl[^\W\d]{0,12}(?:\d+yllkta[^\W\d]{0,6}%\d+(?:,\d+)?(?:,|ve))*5yllktafaz%(\d,\d\d)", duz, re.I):
        sonuc["USD 5Y"] = float(m[1].replace(",", ".")), None
    return "-".join(gun.groups()[::-1]) if gun else None, sonuc


def yedekten_oku(aranan, seriler, bu, t):
    """aranan: {ad: gün}. O günün değerini Gedik'in bu sabahki Günlük Bülten'inden okur, geçmişe de yazar. Dönen: ({ad: değer}, çalışma günlüğü için açıklama).
    Bültenin yazdığı günlük değişim bizim önceki kapanışımızla tutmuyorsa değer alınmaz: döviz tablosu tatil ertesinde bir gün eski kalabiliyor (28 Aralık 2026).
    USD 5Y'nin değişimi bültende yazmaz, sınanamaz: yalnız düzeyi alınır, farkı boş kalır"""
    pdf = next((y for adres in YEDEK_LISTELER if (y := yayinlari_oku(adres, t, YEDEK_BULTEN, 20).get(bu.isoformat()))), None)
    if not pdf or not indir(pdf, f"{t}/g.pdf", 30):
        return {}, "Gedik Günlük Bülten " + ("inmedi" if pdf else "bugün için daha yok")
    try:
        gun, okunan = gedik_gunluk(subprocess.run(["pdftotext", "-raw", f"{t}/g.pdf", "-"], capture_output=True, text=True).stdout)
    except FileNotFoundError:
        return {}, "pdftotext yok (poppler-utils kurulmalı)"
    sonuc, alinmayan = {}, []
    for ad, g in aranan.items():
        (_, tur, sinir), onceki = DOVIZ[ad], max((x for x in seriler[ad] if x < g), default=None)
        deger, yazan = okunan.get(ad, (None, None))
        fark = hareket(tur, seriler[ad][onceki], deger) if deger is not None and onceki else None
        if fark is None:
            neden = "okunamadı" if onceki else "önceki kapanış yok"
        elif not g <= (gun or "") < bu.isoformat() or yazan is None and gun != g:
            neden = f"verinin günü {gun}"
        elif abs(fark) > sinir * 100 if yazan is None else abs(fark - yazan) > (1.01 if tur == "faiz" else 0.02):
            neden = f"günlük değişim {fark:.2f} çıkıyor, bültende {yazan}"
        else:
            neden = None
        if neden:
            alinmayan.append(f"{ad} ({neden})")
            continue
        if yazan is None:
            metin, yon = "", "flat"
        elif ad == "BIST 100" and abs(fark - yazan) <= 0.01:  # kapanışı yuvarlak yazıldığı için bültenin kendi yüzdesi daha doğrudur
            metin, yon = "%" + yaz(abs(yazan), 2), "up" if yazan > 0 else "down" if yazan < 0 else "flat"
        else:
            metin, yon = degisim(tur, deger, seriler[ad][onceki])
        seriler[ad][g] = deger
        sonuc[ad] = {"value": ("%" if tur == "faiz" else "") + yaz(deger, 0 if ad == "BIST 100" else 2), "change": metin, "dir": yon, "tarih": g, "onceki": onceki, "kaynak": "Gedik Günlük Bülten"}
    return sonuc, "Gedik Günlük Bülten: " + "; ".join(x for x in (", ".join(sonuc), "alınmayan " + ", ".join(alinmayan) if alinmayan else "") if x)


def oku():
    """Sabahın ilk adımı: doviz.com tabloları. Sayfası açılmayan veya son iş gününün satırı olmayan değer yedekten tamamlanır"""
    (seriler, getiri, ek), degerler, okunamayan, bitis, yedek = ac(), {}, {}, bugun(), None
    son_an = time.monotonic() + DOVIZ_SURESI
    with tempfile.TemporaryDirectory() as t:
        for ad, (adres, tur, _) in DOVIZ.items():
            try:
                if not indir(adres, f"{t}/s", max(8, min(60, round(son_an - time.monotonic())))):
                    raise ValueError("sayfa açılmadı")
                with open(f"{t}/s", encoding="utf-8", errors="replace") as f:
                    yeni = acik_gunler(ad, tablo(f.read(), adres, bitis))
                if len(yeni) < 2:
                    raise ValueError("tabloda yeterli gün yok")
                birlesik = {**acik_gunler(ad, seriler[ad]), **yeni}
                if g := sicrama(ad, {k: v for k, v in birlesik.items() if k >= min(yeni)}):
                    raise ValueError(f"{g} gününde olağan dışı sıçrama")
            except (ValueError, IndexError) as e:
                okunamayan[ad] = str(e)
                continue
            seriler[ad] = birlesik
            once, son = sorted(yeni)[-2:]
            if son == max(birlesik):  # geçmişte daha yeni bir gün varsa o başka yerden gelmiştir, kaynağı da onunki kalır
                ek["kaynak"][ad] = DOVIZDEN
            metin, yon = degisim(tur, yeni[son], yeni[once])
            degerler[ad] = {"value": ("%" if tur == "faiz" else "") + yaz(yeni[son], 2), "change": metin, "dir": yon, "tarih": son, "onceki": once}
        aranan = {ad: g for ad in YEDEK if degerler.get(ad, {"tarih": ""})["tarih"] < (g := onceki_gun(bitis, TAKVIM.get(ad, tr_tatili)))}
        if aranan:
            bulunan, yedek = yedekten_oku(aranan, seriler, bitis, t)
            degerler.update(bulunan)
            ek["kaynak"].update(dict.fromkeys(bulunan, YEDEKTEN))
            okunamayan = {ad: neden for ad, neden in okunamayan.items() if ad not in bulunan}
    if not degerler:
        bitir("doviz.com okunamadı", okunamayan=okunamayan, yedek=yedek)
    kaydet(seriler, getiri, **ek)
    bitir(degerler=degerler, okunamayan=okunamayan, yedek=yedek)


def paskalya(yil):
    """Paskalya pazarı (Gregoryen)"""
    a, b, c = yil % 19, yil // 100, yil % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    return dt.date(yil, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)


def kacinci(yil, ay, gun, kac):
    """Ayın ikinci pazartesisi gibi günler. gun: 0 pazartesi, 3 perşembe"""
    bir = dt.date(yil, ay, 1)
    return bir + dt.timedelta((gun - bir.weekday()) % 7 + 7 * (kac - 1))


def abd_tatili(g):
    """New York borsasının kapalı olduğu iş günleri"""
    n = lambda *x: kacinci(g.year, *x)
    mayis = dt.date(g.year, 5, 31)
    gunler = {n(1, 0, 3), n(2, 0, 3), paskalya(g.year) - dt.timedelta(2), mayis - dt.timedelta(mayis.weekday()), n(9, 0, 1), n(11, 3, 4)}
    for ay, gun in ((1, 1), (6, 19), (7, 4), (12, 25)):
        t = dt.date(g.year, ay, gun)
        if t.weekday() == 5 and ay != 1:
            t -= dt.timedelta(1)
        elif t.weekday() == 6:
            t += dt.timedelta(1)
        gunler.add(t)
    return g in gunler


def abd_tahvil_tatili(g):
    """ABD tahvil piyasasının kapalı olduğu iş günleri (SIFMA takvimi): borsa tatilleri, bir de Columbus Day (ekimin ikinci pazartesisi) ve Veterans Day (11 Kasım).
    11 Kasım pazara gelirse pazartesi kapalıdır; cumartesiye gelirse piyasa kapanmaz (SIFMA arşivinde 2018 ve 2017)"""
    kasim = dt.date(g.year, 11, 11)
    return abd_tatili(g) or g in (kacinci(g.year, 10, 0, 2), kasim + dt.timedelta(kasim.weekday() == 6))


def abd_banka_tatili(g):
    """ABD bankalarının kapalı olduğu iş günleri (Fed takvimi). Borsadan farkı: cumartesiye gelen tatil cumaya alınmaz, Kutsal Cuma açıktır, Columbus Day ile 11 Kasım kapalıdır"""
    n, mayis = lambda *x: kacinci(g.year, *x), dt.date(g.year, 5, 31)
    gunler = {n(1, 0, 3), n(2, 0, 3), mayis - dt.timedelta(mayis.weekday()), n(9, 0, 1), n(10, 0, 2), n(11, 3, 4)}
    for ay, gun in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25)):
        t = dt.date(g.year, ay, gun)
        gunler.add(t + dt.timedelta(t.weekday() == 6))
    return g in gunler


def ice_tatili(g):
    """Brent'in uzlaşma fiyatı yayımlanmayan iş günleri: yılbaşı, Noel ve Kutsal Cuma"""
    return (g.month, g.day) in ((1, 1), (12, 25)) or (g.month in (3, 4) and abd_tatili(g))


def tahvil_tatili(g):
    """Eurobond fiyatı beklenmeyen iş günleri: yılbaşı, Noel ve Kutsal Cuma, bir de Londra'nın kapalı olduğu Paskalya Pazartesisi ile Noel ve Boxing Day (26 Aralık),
    hafta sonuna gelirse onların yerine geçen günler. O günün fiyatı yoksa eksik gün sayılmaz; Gedik yine de yayımladıysa atılmaz, kendi gününe yazılır (fiyat_gunu).
    Türkiye tatillerinde Londra açıktır"""
    noel = {4: (25, 28), 5: (27, 28), 6: (26, 27)}.get(dt.date(g.year, 12, 25).weekday(), (25, 26))  # Noel cuma, cumartesi, pazar günüyse; değilse 25 ve 26
    return ice_tatili(g) or g == paskalya(g.year) + dt.timedelta(1) or g.month == 12 and g.day in noel


def brent_son_gunu(yil, ay):
    """O ay biten Brent kontratının son işlem günü, ICE'nin kuralıyla: ayın son iş günü, yılbaşından önceki iş gününe denk gelirse bir önceki iş günü.
    İngiltere'nin resmî tatilleri iş günü sayılmaz; ay sonuna mayıs ve ağustosun son pazartesisi de gelebilir"""
    kapali = lambda g: tahvil_tatili(g) or g.month in (5, 8) and g.weekday() == 0 and g.day > 24
    son = onceki_gun(dt.date(yil + ay // 12, ay % 12 + 1, 1), kapali)
    return onceki_gun(dt.date.fromisoformat(son), kapali) if ay == 12 else son


def kontrat_degisti(once, bitis):
    """İki kapanış arasında en yakın Brent kontratı bitti mi? Bittiyse fark, fiyat hareketi değil iki kontratın farkı da olabilir (29 Aralık 2026'da 2,19 dolar).
    Son işlem günü iki uçta da sayılır: o günün kapanışı hangi kontrattan yazıldı, belli değildir"""
    b = dt.date.fromisoformat(bitis)
    return any(once <= brent_son_gunu(g.year, g.month) <= bitis for g in (b, b.replace(day=1) - dt.timedelta(1)))


def altin_tatili(g):
    """Altının işlem görmediği iş günleri: yılbaşı ve Noel"""
    return (g.month, g.day) in ((1, 1), (12, 25))


# Dini bayramların hafta içine gelen günleri (Borsa İstanbul tatil takvimi). Her aralıkta yeni yılınki eklenir;
# eklenmezse yanlış alert çıkmaz, yalnız bayram günlerinde "kontrol edilemedi" yazar
BAYRAM = {"2026-03-20", "2026-05-27", "2026-05-28", "2026-05-29", "2027-03-09", "2027-03-10", "2027-03-11", "2027-05-17", "2027-05-18", "2027-05-19"}


def tr_tatili(g):
    """Borsa İstanbul'un kapalı olduğu iş günleri"""
    return (g.month, g.day) in ((1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29)) or g.isoformat() in BAYRAM


def kapali_gunler(gunler):
    """Son veri gününün çevresinde, üç hafta geri ve beş hafta ileri, piyasası kapalı olan iş günleri: {gün: [değerler]}. durum.html boş günün tatil mi eksik mi olduğunu
    buradan öğrenir, kendi takvimi yoktur. Gelecek günler de yazılır: bülten gelmez olursa sayfa tatili yine bilir. Her yazışta yeniden hesaplanır, okunup taşınmaz"""
    if not gunler:
        return {}
    son = dt.date.fromisoformat(gunler[-1])
    gunler = [g for i in range(-21, 36) if (g := son + dt.timedelta(i)).weekday() < 5]
    return {g.isoformat(): adlar for g in gunler if (adlar := [ad for ad in SIRA if TAKVIM.get(ad, tr_tatili)(g)])}


def onceki_gun(g, kapali=lambda x: False):
    g -= dt.timedelta(1)
    while g.weekday() > 4 or kapali(g):
        g -= dt.timedelta(1)
    return g.isoformat()


def teslim_gunu(g):
    """Dolar/TL işleminin teslim günü: Türkiye'de ve ABD'de bankaların açık olduğu ertesi ilk gün"""
    g += dt.timedelta(1)
    while g.weekday() > 4 or tr_tatili(g) or abd_banka_tatili(g):
        g += dt.timedelta(1)
    return g


def tasidigi_gun(once, son):
    """Dolar/TL'nin son kapanışı kaç takvim gününün artışını taşıyor: olağan gün 1, cuma 3, uzun tatil öncesi daha çok. İki kapanış arasında teslim gününün ilerlediği gündür:
    kur her takvim günü biraz arttığı için teslim pazartesiye geçince üç günlük artış bir kapanışa yazılır. Geçiş New York'ta 17:00'dedir; kışın İstanbul'da 01:00, artış hep o günün
    kapanışında durur. ABD yaz saatindeyken tam gece yarısıdır, artış bir önceki kapanışa da yazılabilir (2026 yazında perşembe ile cumaya bölündü): o aylarda ertesi günün taşıdığı da sayılır"""
    a, b = dt.date.fromisoformat(once), dt.date.fromisoformat(son)
    gun = max(1, (teslim_gunu(b) - teslim_gunu(a)).days)
    if kacinci(b.year, 3, 6, 2) <= b < kacinci(b.year, 11, 6, 1):
        ertesi = b + dt.timedelta({4: 3, 5: 2}.get(b.weekday(), 1))
        gun = max(gun, (teslim_gunu(ertesi) - teslim_gunu(b)).days)
    return gun


def fiyat_gunu(yayin):
    """Gedik bültenindeki fiyatların günü. Bülten, üstündeki günün piyasası açılmadan hazırlanır, bir önceki iş gününün kapanışını taşır:
    21.12.2026 Pazartesi bülteni -> 2026-12-18. Fiyat ve getiri geçmişe hep bu günle yazılır, yayın günüyle değil. Yalnız Londra kapalıysa o gün yine
    sayılır: Gedik öyle günlerde de yeni fiyat yazıyor (31 Ağustos 2026'da 124 tahvilin 122'sinin alışı değişti), önceki güne yazılsa onun fiyatını ezerdi"""
    return onceki_gun(dt.date.fromisoformat(yayin), ice_tatili)


def eksik_gunler(seriler, getiri, kac):
    """Son "kac" iş gününden fiyatı veya bir getirisi eksik olanlar, yeniden eskiye. En yeni fiyatın günü de bakılanlardandır"""
    gun, gunler = max(seriler[TAHVIL[0]], default=None), []
    for _ in range(kac if gun else 0):
        if any(gun not in seriler[ad] for ad in TAHVIL) or any(gun not in getiri[ad] for ad in GETIRILI):
            gunler.append(gun)
        gun = onceki_gun(dt.date.fromisoformat(gun))
    return gunler


def bultenleri_isle(seriler, getiri, gunler, liste, t):
    """liste: {fiyatların günü: adres}. Eksik günlerin bültenini indirir; fiyatı, üç tahvilin ve Hazine tahvillerinin getirisini geçmişe yazar"""
    eklenen, uyari = [], []
    for gun in gunler:
        if gun not in liste or not indir(liste[gun], f"{t}/b.pdf"):
            continue
        metin = subprocess.run(["pdftotext", "-layout", f"{t}/b.pdf", "-"], capture_output=True, text=True).stdout
        fiyat = fiyatlar(metin)
        if len(fiyat) < len(TAHVIL):
            continue
        for ad, v in getiriler(metin, gun).items():
            getiri[ad][gun] = v
        for ad in TAHVIL:
            if seriler[ad].setdefault(gun, sayi(fiyat[ad])) != sayi(fiyat[ad]):
                uyari.append(f"{ad}: listede {yaz(seriler[ad][gun], 3)}, {gun} kapanışı bültende {fiyat[ad]}")
        eklenen.append(gun)
    return eklenen, uyari


def yayinlari_oku(adres, t, tur=EUROBOND, sure=None):
    if not indir(adres, f"{t}/l", sure):
        return {}
    with open(f"{t}/l", encoding="utf-8", errors="replace") as f:
        return bultenler(f.read(), tur)


def eksik_bultenler(seriler, getiri):
    """Son 12 iş gününde fiyatı veya getirisi eksik kalmış Gedik bülteni varsa indirip okur, bir çalışmada en çok 4. En yeni bültenin getirileri de buradan gelir"""
    gunler, yayinlar = eksik_gunler(seriler, getiri, 13), {}
    with tempfile.TemporaryDirectory() as t:
        for adres in LISTELER if gunler else []:
            yayinlar.update(yayinlari_oku(adres, t))
        liste = {fiyat_gunu(y): yayinlar[y] for y in sorted(yayinlar) if y <= bugun().isoformat()}  # akşamdan yüklenen yarının bülteni sabahı bekler, tahvil.py'deki gibi
        return bultenleri_isle(seriler, getiri, [x for x in gunler if x in liste][:4], liste, t)


def doldur():
    """Son SAKLA iş gününün eksiklerini Gedik arşivinden tamamlar. Var olan fiyatı değiştirmez, bültenle uyuşmuyorsa uyarır"""
    (seriler, getiri, ek), yayinlar = ac(), {}
    gunler = eksik_gunler(seriler, getiri, SAKLA + 1)
    if not gunler:
        bitir(eklenen=[], bilgi="eksik bülten yok")
    with tempfile.TemporaryDirectory() as t:
        for sayfa in range(1, 13):
            yeni = yayinlari_oku(LISTELER[1] + (f"?page={sayfa}" if sayfa > 1 else ""), t)
            yayinlar.update(yeni)
            if not yeni or min(yayinlar) <= min(gunler):
                break
        liste = {fiyat_gunu(y): yayinlar[y] for y in sorted(yayinlar)}
        eklenen, uyari = bultenleri_isle(seriler, getiri, gunler, liste, t)
    kaydet(seriler, getiri, **ek)
    gunluk[:] = [x for x in gunluk if "-> 200" not in x]
    bitir(eklenen=sorted(eklenen), okunamayan=sorted(set(gunler) - set(eklenen)), uyari=uyari)


# Günün cümlesi. Bugün hangi hareket olağan dışıydı? Cümleyi kural yazar: her hareket, o değerin son bir aydaki
# olağan günlük hareketine bölünür. Bir ayın en yükseği veya en düşüğü ile tahviller ek puan alır, en çok iki değer söylenir.
# Bir tahvilin TR Hazine farkı bir günde alert-ayar.json'daki "cumle" eşiği kadar değiştiyse (tahvil, Türkiye'nin kendi tahvilinden ayrıştıysa) cümle onunla başlar.
CUMLE_ADI = {"GDZ Elektrik": "GDZ", "ADM Elektrik": "ADM", "Aydem Yen.": "Aydem Yenilenebilir", "USD 5Y": "ABD 5 yıllık faizi",
             "TL 2Y": "2 yıllık TL faizi", "TL 10Y": "10 yıllık TL faizi", "USD/TRY": "Dolar/TL"}
KUCUK = {"tahvil": 0.4, "faiz": 8, "cds": 4, "piyasa": 0.8}  # puan, baz puan, baz puan, yüzde: bundan küçük hareket söylenmez


def cumle_turu(ad):
    return "tahvil" if ad in TAHVIL else "cds" if ad == "CDS" else "faiz" if DOVIZ.get(ad, ("", ""))[1] == "faiz" else "piyasa"


def hareket(tur, once, son):
    return (son / once - 1) * 100 if tur == "piyasa" else (son - once) * (100 if tur == "faiz" else 1)


def onem(tur, fark, seri):
    """seri: {gün: değer}, son gün dahil. Dönen: (önem puanı, cümlenin eki)"""
    son = max(seri)
    ay = [seri[g] for g in sorted(seri) if g >= (dt.date.fromisoformat(son) - dt.timedelta(31)).isoformat()]
    if len(ay) < 8:
        return 0, ""
    olagan = max(median(abs(hareket(tur, a, b)) for a, b in zip(ay[:-2], ay[1:-1])), KUCUK[tur] / 2)
    ek = "" if len(ay) < 13 or abs(fark) < KUCUK[tur] / 2 else ", bir ayın en yükseğinde" if ay[-1] >= max(ay) else ", bir ayın en düşüğünde" if ay[-1] <= min(ay) else ""
    buyuk = abs(fark) >= KUCUK[tur]
    return (abs(fark) / olagan if buyuk else 0) + (1.2 if ek else 0) + (0.8 if buyuk and tur == "tahvil" else 0), ek


def hazine_farki(getiri, ad):
    """TR Hazine farkı, puan: tahvilin alış getirisi eksi vadesi en yakın Hazine tahvilininki, ikisi de aynı bültenden. {gün: puan}"""
    hazine = getiri.get(KIYAS[ad], {})
    return {g: round(v - hazine[g], 3) for g, v in getiri.get(ad, {}).items() if g in hazine}


def fark_esigi():
    try:
        with open(ALERT_AYAR, encoding="utf-8") as f:
            return float(json.load(f)["cumle"]["TR Hazine farkı"])
    except (OSError, ValueError, TypeError, KeyError):  # ayar bozuksa cümle yine yazılır
        return 0.4


def gunun_cumlesi(d, seriler, tarihler, getiri):
    """tarihler: {ad: data.json'daki değerin günü}. Yalnız son iş gününe ait yeni değerler söylenir. Yeterli veri yoksa None"""
    son_gun, olaylar, ayrisan, yeni, esik = onceki_gun(bugun(d["at"]), tr_tatili), [], [], 0, fark_esigi()
    acik = sum(ad not in TAHVIL and ad != "CDS" and not TAKVIM.get(ad, tr_tatili)(dt.date.fromisoformat(son_gun)) for ad in SIRA)  # o gün açık olan piyasalar
    for ad in SIRA:
        tur, gunler = cumle_turu(ad), sorted(seriler[ad])
        if tur == "tahvil":
            if len(gunler) < 2 or gunler[-1] < son_gun or gun_eksik(gunler[-2], gunler[-1], tahvil_tatili):  # arada bülten eksikse fark tek günün değildir
                continue
            fark = seriler[ad][gunler[-1]] - seriler[ad][gunler[-2]]
            miktar, f = yaz(abs(fark), 2) + " puan", hazine_farki(getiri, ad)
            if f.keys() >= set(gunler[-2:]) and abs(ayrisma := round(f[gunler[-1]] - f[gunler[-2]], 3)) >= esik:
                ayrisan.append((abs(ayrisma), ad, f"{CUMLE_ADI[ad]} {miktar + (' yükseldi' if fark > 0 else ' düştü') if round(fark, 2) else 'değişmedi'}, TR Hazine farkı {yaz(abs(ayrisma), 2)} puan {'açıldı' if ayrisma > 0 else 'daraldı'}"))
        else:  # sayı listedekiyle aynı olsun diye data.json'dan alınır
            r = next((x for x in d["rates"] + d["markets"] if re.sub(r" \d\d\.\d\d$", "", x["name"]) == ad), None)
            if not r or not r["change"] or tarihler.get(ad, "") < son_gun or not gunler or gunler[-1] != tarihler[ad]:
                continue
            yeni += 1
            fark = sayi(r["change"].replace(" bp", "")) * (-1 if r["dir"] == "down" else 1)
            miktar = r["change"].replace(" bp", " baz puan")
        puan, ek = onem(tur, fark, seriler[ad])
        if puan >= 1.3:
            olaylar.append((puan, f"{CUMLE_ADI.get(ad, ad)} {miktar} {'yükseldi' if fark > 0 else 'düştü'}", ek, ad))
    olaylar.sort(key=lambda o: -o[0])
    if not olaylar and not ayrisan and yeni < min(6, acik):  # Noel gibi günlerde yalnız beş piyasa açıktır
        return None
    if ayrisan:
        _, ad, a = max(ayrisan)
        b, b_ek = next(((x[1], x[2]) for x in olaylar if x[3] != ad), ("", ""))
        adaylar = ([f"{a}. {b}{b_ek}.", f"{a}. {b}."] if b else []) + [f"{a}."]
    elif not olaylar:
        adaylar = ["Sakin bir gün, hiçbir değer olağanın dışına çıkmadı.", "Sakin bir gün."]
    else:
        (_, a, a_ek, _), (_, b, b_ek, _) = (olaylar + [(0, "", "", "")])[:2]
        adaylar = [f"{a}{a_ek}.", f"{a}."]
        if b:
            adaylar = ([f"{a}{a_ek}. {b}{b_ek}.", f"{a}{a_ek}. {b}."] if a_ek or b_ek else []) + [f"{a}, {b}."] + adaylar
    tahvil_gunu = onceki_gun(bugun(d["at"]), tahvil_tatili)
    if not gelmis_olmali(d["at"]):  # o sabahın bülteni daha çıkmamış olabilir
        tahvil_gunu = onceki_gun(dt.date.fromisoformat(tahvil_gunu), tahvil_tatili)
    not_ = "" if max(seriler[TAHVIL[0]], default="") >= tahvil_gunu else "Tahvillerde yeni fiyat yok."
    return {"at": d["at"], "metin": next((x for x in adaylar if len(x) + len(not_) <= 83), adaylar[-1]), "not": not_}  # widget'ta iki satıra sığar


# Alert'ler. Karar yorum değil kuraldır: son iki iş gününün kapanışı arasındaki fark, alert-ayar.json dosyasındaki eşiğe
# eşitse veya onu aşıyorsa alert vardır. Kapanışlardan biri eksik veya eskiyse o değer alert üretmez, "kontrolsuz" listesine
# girer ve widget'ta "kontrol edilemedi" yazar. Hesap yuvarlanmamış kapanışlarla, ondalık aritmetikle yapılır.
KISA_AD = {"GDZ Elektrik": "GDZ", "ADM Elektrik": "ADM", "BIST 100": "BIST", "S&P 500": "S&P"}
GELME_SAATI = 11  # Gedik bülteni ve CDS notu bu saate kadar gelmiş olmalı (İstanbul). Öncesinde bir iş günü geride olmaları olağandır
BIRIM = {"tahvil": "puan", "faiz": "bp", "cds": "bp", "piyasa": "%"}
TAKVIM = {**dict.fromkeys(TAHVIL, tahvil_tatili), "S&P 500": abd_tatili, "USD 5Y": abd_tahvil_tatili, "Brent": ice_tatili, "USD/TRY": lambda g: False, "Altın": altin_tatili}  # kalanı Türkiye


def gelmis_olmali(at):
    """O sabahın Gedik bülteni ve CDS notu bu saatte elde olmalı mı? Türkiye'de tatil olan gün ikisi de çıkmaz"""
    an = dt.datetime.fromisoformat(at.replace("Z", "+00:00")) + dt.timedelta(hours=3)
    return an.hour >= GELME_SAATI and not tr_tatili(an.date())


def esikleri_oku():
    """alert-ayar.json -> {ad: {"red": eşik, "green": eşik}}. Tanınmayan ad veya aynı yönde iki eşik hatadır"""
    with open(ALERT_AYAR, encoding="utf-8") as f:
        esikler = json.load(f, parse_float=Decimal, parse_int=Decimal)["esikler"]
    for ad, e in esikler.items():
        if ad not in SIRA or set(e) != {"red", "green"} or e["red"] * e["green"] >= 0:
            raise ValueError(f"alert-ayar.json: {ad} satırı hatalı")
    return esikler


def gun_eksik(once, son, kapali):
    """İki tarih arasında, piyasanın açık olduğu ama verisi olmayan bir gün var mı?"""
    g, bitis = dt.date.fromisoformat(once) + dt.timedelta(1), dt.date.fromisoformat(son)
    while g < bitis:
        if g.weekday() < 5 and not kapali(g):
            return True
        g += dt.timedelta(1)
    return False


def fark_metni(ad, tur, fark):
    basamak = 2 if tur == "tahvil" or ad == "USD/TRY" else 1
    miktar = yaz(abs(fark), basamak)
    if tur in ("faiz", "cds"):
        miktar = miktar.removesuffix(",0")
    return ("+" if fark > 0 else "−") + (f"%{miktar}" if tur == "piyasa" else f"{miktar} {BIRIM[tur]}")


def alertleri_hesapla(d, seriler, esikler):
    """Dönen: {"at", "liste": alert'ler (önce red, sonra eşiğini en çok aşan), "kontrolsuz": bakılamayan değerler ve nedeni}"""
    bu, liste, kontrolsuz = bugun(d["at"]), [], []
    gec = gelmis_olmali(d["at"])
    satirlar = {re.sub(r" \d\d\.\d\d$", "", x["name"]): x for x in d["rates"] + d["markets"]}
    for ad in [x for x in SIRA if x in esikler]:
        tur, kapali, s = cumle_turu(ad), TAKVIM.get(ad, tr_tatili), seriler[ad]
        satir = next((b for b in d["bonds"] if b["name"] == ad), {}) if tur == "tahvil" else satirlar.get(ad, {})
        listede, gunler = sayi(satir.get("price" if tur == "tahvil" else "value")), sorted(s)
        beklenen, sabah_gelir = onceki_gun(bu, kapali), tur in ("tahvil", "cds")
        en_eski = onceki_gun(dt.date.fromisoformat(beklenen), kapali) if sabah_gelir else beklenen  # Gedik bülteni ve CDS notu sabah çıkana kadar bir iş günü geridedir
        neden = fark = None
        if listede is None or len(gunler) < 2:
            neden = "veri yok"
        elif gunler[-1] < en_eski:
            neden = f"son veri {gunler[-1]}"
        elif abs(s[gunler[-1]] - listede) > 0.006:  # liste iki ondalıkla yazılır
            neden = "liste ile geçmiş farklı"
        else:
            once, son = gunler[-2:]
            a, b = Decimal(str(s[once])), Decimal(str(s[son]))
            fark = (b / a - 1) * 100 if tur == "piyasa" else (b - a) * (100 if tur == "faiz" else 1)
            asti = lambda e: ((b - a) * 100 - e * a if tur == "piyasa" else fark - e) * (1 if e > 0 else -1) >= 0  # bölmesiz: tam eşikteki değer kaçmaz
            esik = esikler[ad]
            if ad == "USD/TRY":  # hafta sonu ve tatil öncesi kapanış birkaç günün artışını taşır: her ek gün red eşiğini yarısı kadar büyütür, cuma iki katıdır
                esik = {**esik, "red": esik["red"] * (tasidigi_gun(once, son) + 1) / 2}
            alert = next((t for t in ("red", "green") if asti(esik[t])), None)
            if gun_eksik(once, son, kapali):
                neden = f"{once} ile {son} arasında gün eksik"
            elif tur != "tahvil":
                yazan = sayi(satir["change"].removesuffix(" bp")) if satir["change"] else None
                if yazan is None:
                    neden = "günlük değişim yazılmamış"  # Brent'te kontratın değiştiği gün de böyledir
                elif abs(abs(fark) - Decimal(str(yazan))) > (Decimal("0.011") if tur == "piyasa" else Decimal("0.11")):
                    neden = "değişim geçmişle uyuşmuyor"
        if sabah_gelir and gec and not neden and not alert and son < beklenen:  # alert varsa şeritte tarihiyle kalır
            neden = f"son veri {son}"
        if neden:
            buyuk = neden.endswith("gün eksik") and alert
            kontrolsuz.append({"metrik": ad, "neden": neden, "fark": fark_metni(ad, tur, fark) if buyuk else None})
        elif alert:
            e, gecikti = esik[alert], sabah_gelir and son < beklenen
            tarihli = KISA_AD.get(ad, ad) + (f" {son[8:]}.{son[5:7]}" if gecikti else "")
            liste.append({"metrik": ad, "tur": alert, "degisim": float(round(fark, 4)), "birim": BIRIM[tur], "esik": float(e), "tarih": son, "onceki": once,
                          "kat": float(round(fark / e, 3)), "metin": f"{tarihli} {fark_metni(ad, tur, fark)}"})
    liste.sort(key=lambda x: (x["tur"] == "green", -x["kat"]))
    return {"at": d["at"], "liste": liste, "kontrolsuz": kontrolsuz}


def alert_ozeti(a):
    """Çalışma günlüğü için tek satır"""
    if not a:
        return "hesaplanamadı"
    kirmizi = sum(x["tur"] == "red" for x in a["liste"])
    ozet = f"{len(a['liste'])} alert ({kirmizi} red, {len(a['liste']) - kirmizi} green): " + ", ".join(x["metin"] for x in a["liste"]) if a["liste"] else "alert yok"
    return ozet + ("; kontrol edilemeyen: " + ", ".join(f"{x['metrik']} ({x['neden']})" for x in a["kontrolsuz"]) if a["kontrolsuz"] else "")


def siradaki_tarihler(bu, kac=8):
    """takvim.json'daki yaklaşan tarihler, bugün dahil. Site ilk dördünü, ekstra büyük widget en yakınını gösterir; günü geçeni kendileri gizler.
    Fazlası, bülten birkaç gün güncellenmezse de satır boş kalmasın diyedir"""
    with open(TARIHLER, encoding="utf-8") as f:
        tarihler = json.load(f)["tarihler"]
    return [{k: t[k] for k in ("gun", "ad", "not")} for t in sorted(tarihler, key=lambda t: t["gun"]) if dt.date.fromisoformat(t["gun"]) >= bu][:kac]


# Haftalık özet: haftanın ilk iş gününde sitede en üstte, önceki pazartesi-cuma. Sayılar kuralla hesaplanır: her değerin haftalık hareketi, kendi
# olağan haftalık hareketine bölünür, en büyük üçü yazılır; üç tahvilin fiyat, getiri ve TR Hazine farkı değişimi ayrıca durur. Cuma kapanışı
# pazartesi sabahki Gedik bülteniyle gelir, o çalışmada özet kendiliğinden yenilenir.
def gecen_hafta(bu):
    """Haftanın ilk iş gününe kadar (o gün dahil) önceki haftanın pazartesisi ve cuması, sonraki günlerde None"""
    pzt = bu - dt.timedelta(bu.weekday())
    return (pzt - dt.timedelta(7), pzt - dt.timedelta(3)) if bu.weekday() < 5 and onceki_gun(bu, tr_tatili) < pzt.isoformat() else None


def hafta_uclari(seri, ilk, son):
    """Haftadan önceki son değerin ve haftanın son değerinin günü. Biri yoksa veya öncekinden bir haftadan uzaksa None"""
    once, bitis = max((g for g in seri if g < ilk), default=None), max((g for g in seri if ilk <= g <= son), default=None)
    return (once, bitis) if once and bitis and (dt.date.fromisoformat(ilk) - dt.date.fromisoformat(once)).days <= 7 else None


def hafta_ozeti(seriler, getiri, bu):
    h = gecen_hafta(bu)
    if not h:
        return None
    ilk, son = (x.isoformat() for x in h)
    hareketler, tahviller = [], []
    for ad in [x for x in SIRA if x not in TAHVIL]:
        s, tur, uc = seriler[ad], cumle_turu(ad), hafta_uclari(seriler[ad], ilk, son)
        if not uc or ad == "Brent" and kontrat_degisti(*uc):  # iki ayrı kontratın kapanışı karşılaştırılmaz
            continue
        gunler = [g for g in sorted(s) if g <= uc[1]]
        fark = hareket(tur, s[uc[0]], s[uc[1]])
        olagan = max(median([abs(hareket(tur, s[a], s[b])) for a, b in zip(gunler, gunler[5:])] or [0]), KUCUK[tur] * 1.5)
        metin = degisim("piyasa", s[uc[1]], s[uc[0]])[0] if tur == "piyasa" else yaz(abs(fark), 1).removesuffix(",0") + " bp"
        if abs(fark) >= KUCUK[tur] / 2:
            hareketler.append((abs(fark) / olagan, {"ad": ad, "fark": metin, "yon": "up" if fark > 0 else "down", "gun": uc[1]}))
    for ad in TAHVIL:
        uc = hafta_uclari(seriler[ad], ilk, son)
        satir = {"ad": ad, "gun": uc and uc[1]}
        for alan, seri in (("fiyat", seriler[ad]), ("getiri", getiri.get(ad, {})), ("hazine", hazine_farki(getiri, ad))):  # üçü de aynı iki kapanıştan
            satir[alan] = round(seri[uc[1]] - seri[uc[0]], 3) if uc and uc[0] in seri and uc[1] in seri else None
        tahviller.append(satir)
    hareketler.sort(key=lambda x: -x[0])
    return {"gun": bu.isoformat(), "ilk": ilk, "son": son, "hareketler": [x for _, x in hareketler[:3]], "tahviller": tahviller, "haberler": []}


def hafta_tazele(eski, yeni):
    """Yeni hesap yoksa kayıttaki kalır (site onu yalnız kendi gününde gösterir); varsa, o hafta için seçilmiş haberler korunur"""
    return {**yeni, "haberler": eski["haberler"] if eski and eski["ilk"] == yeni["ilk"] else []} if yeni else eski


def hafta_haberleri(ilk):
    """O hafta ilk kez yayımlanmış haberler, çıktıkları güne göre: data.json'un geçmiş sürümlerinden. haber-ayar.json'da gizlenen konular çıkarılır"""
    calistir = lambda *a: subprocess.run(["git", "-C", KLASOR, *a], capture_output=True, text=True)
    git = lambda *a: calistir(*a).stdout
    bas, bitis = dt.date.fromisoformat(ilk), dt.date.fromisoformat(ilk) + dt.timedelta(7)
    if git("rev-parse", "--is-shallow-repository").strip() == "true":  # sığ kopyada geçen haftanın sürümleri yoktur
        r = calistir("fetch", "-q", f"--shallow-since={bas - dt.timedelta(4)}", "origin", "HEAD")
        if r.returncode:  # adres yazılmaz: içinde erişim anahtarı olabilir, günlük herkese açık repoya gider
            gunluk.append(f"git fetch başarısız (çıkış kodu {r.returncode}), geçen haftanın haberleri eksik olabilir: " + re.sub(r"\s+", " ", re.sub(r"\S*://\S*|'[^']*'", "…", r.stderr)).strip()[-160:])
    with open(os.path.join(KLASOR, "haber-ayar.json"), encoding="utf-8") as f:
        gizle = [x.lower() for x in json.load(f)["gizle"]]
    haberler, gunun_sonu = {}, {}
    aralik = lambda *a: git("log", "--format=%H", *a, "--", "data.json").split()
    for satir in aralik("-1", f"--until={bas}T00:00:00+03:00") + aralik("--reverse", f"--since={bas}T00:00:00+03:00", f"--until={bitis}T00:00:00+03:00"):  # ilki önceki haftanın son bülteni
        try:
            d = json.loads(git("show", f"{satir}:data.json"))
            gunun_sonu[bugun(d["at"])] = d  # her günün yalnız son hali
        except (ValueError, KeyError, TypeError):
            continue
    listeler = [(gun, [n for n in d.get("news") or [] if isinstance(n, dict) and all(isinstance(n.get(k), str) for k in ("title", "note", "url"))]) for gun, d in sorted(gunun_sonu.items())]
    # Tekrarı adres belirler: başlığı sonradan düzeltilen haber ikinci kez listelenmez. SPK bülteninin bir sayfasında birkaç haber olabilir;
    # aynı gün aynı adresi paylaşan haberler de ayrıdır (Resmî Gazete'nin bir PDF'inde iki karar). Bunlarda başlığa da bakılır
    ortak = {u for _, liste in listeler for u, kac in Counter(n["url"] for n in liste).items() if kac > 1}
    for gun, liste in listeler:
        for n in liste:
            if any(x in (n["title"] + " " + n["note"]).lower() for x in gizle):
                continue
            anahtar = n["title"] + n["url"] if n["url"] in ortak or re.match(r"https://([\w-]+\.)*spk\.gov\.tr/", n["url"]) else n["url"]
            haberler.setdefault(anahtar, {"gun": gun.isoformat(), "gunler": set()}).update({k: n[k] for k in ("title", "note", "url")})
            haberler[anahtar]["gunler"].add(gun)
    return [{**x, "gunler": len(x["gunler"])} for x in haberler.values() if x["gun"] >= ilk]


def hafta(secim):
    seriler, getiri, ek = ac()
    if not (h := ek["hafta"]) or not gecen_hafta(dt.date.fromisoformat(h["gun"])) or (bugun() - dt.date.fromisoformat(h["gun"])).days > 0:
        bitir("Bugün haftalık özet yok: yalnız haftanın ilk iş gününde, \"ekle\"den sonra hazırlanır")
    liste = hafta_haberleri(h["ilk"])
    if not secim:
        bitir(hafta=f"{h['ilk']} - {h['son']}", haberler=[{"no": i, "gun": x["gun"], "kac_gun_yayinda": x["gunler"], "title": x["title"], "note": x["note"], "url": x["url"]} for i, x in enumerate(liste, 1)])
    if len(secim) > 5 or len(set(secim)) < len(secim) or not all(x.isdigit() and 1 <= int(x) <= len(liste) for x in secim):
        bitir(f"Numaralar 1 ile {len(liste)} arasında, birbirinden farklı ve en çok 5 olmalı")
    h["haberler"] = [{k: liste[int(x) - 1][k] for k in ("title", "note", "url")} for x in secim]
    kaydet(seriler, getiri, **ek)
    bitir(yazilan=[x["title"] for x in h["haberler"]])


def ekle():
    """Son adım: data.json'daki günün değerleri, tahvillerin ve Hazine tahvillerinin getirisi, günün cümlesi, alert'ler, sıradaki tarihler ve haftalık özet"""
    (seriler, getiri, ek), uyari, tarihler = ac(), [], {}
    kaynak = ek["kaynak"]
    with open(VERI, encoding="utf-8") as f:
        d = json.load(f)
    bu = bugun(d["at"])
    kuresel, ice = onceki_gun(bu), onceki_gun(bu, ice_tatili)
    gun_of = {"S&P 500": onceki_gun(bu, abd_tatili), "USD 5Y": onceki_gun(bu, abd_tahvil_tatili), "Brent": ice, "USD/TRY": kuresel, "Altın": onceki_gun(bu, altin_tatili)}
    for b in d["bonds"]:
        if v := sayi(b["price"]):
            if seriler[b["name"]].get(d["bultenGunu"], v) != v:  # aynı kapanışı taşıyan daha yeni bülten (Noel sonrası): getiri de ondan okunur
                getiri[b["name"]].pop(d["bultenGunu"], None)
            seriler[b["name"]][d["bultenGunu"]] = v
            kaynak[b["name"]] = BULTENDEN  # listedeki fiyatları yalnız tahvil.py okur
    for r in d["rates"] + d["markets"]:
        ad, v = re.sub(r" \d\d\.\d\d$", "", r["name"]), sayi(r["value"])
        if v is None or ad not in seriler:
            continue
        gun = gun_of.get(ad, d["gun"])
        if ad == "CDS":
            g, a = map(int, r["name"][-5:].split("."))
            t = dt.date(bu.year, a, g)
            gun = (t if t <= bu else dt.date(bu.year - 1, a, g)).isoformat()
        s, tarihler[ad] = seriler[ad], gun
        if ad in DOVIZ and s and max(s) < gun and abs(v - s[max(s)]) < 0.006:  # doviz.com'da o günün satırı yok, değer önceki kapanış: yeni güne yazılmaz
            tarihler[ad] = max(s)
            uyari.append(f"{ad}: {gun} satırı yok, değer {max(s)} kapanışı")
        elif ad not in DOVIZ or not s or max(s) < gun:
            s[gun] = v
            if gun == max(s):  # bu değeri program değil sabah görevi buldu: satırında "kaynak" yazıyorsa o geçer, yazmıyorsa eski kayıt yeni değere kalmasın diye silinir
                kaynak[ad] = str(r.get("kaynak") or "").strip()[:24]
        elif abs(v / s[max(s)] - 1) > 0.002:  # doviz.com'dan okunan geçmiş esastır, liste ondan sapmamalı
            uyari.append(f"{ad}: listede {r['value']}, grafiğin son günü ({max(s)}) {yaz(s[max(s)], 2)}")
    eklenen, bulten_uyari = eksik_bultenler(seriler, getiri)
    uyari += bulten_uyari
    for b in d["bonds"]:
        for ad, sonuc in ((b["name"], "boş kalır"), (KIYAS[b["name"]], "TR Hazine kıyası gösterilmez")):
            if b["price"] and d["bultenGunu"] not in getiri[ad]:
                uyari.append(f"{ad}: {d['bultenGunu']} getirisi okunamadı, {sonuc}")
    try:
        cumle = gunun_cumlesi(d, seriler, tarihler, getiri)
    except (ValueError, TypeError, KeyError, ZeroDivisionError) as e:  # cümle yazılamazsa bülten cümlesiz çıkar
        cumle = None
        uyari.append(f"günün cümlesi yazılamadı: {e!r}")
    try:
        alert = alertleri_hesapla(d, seriler, esikleri_oku())
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError) as e:  # hesap yapılamazsa widget "kontrol edilemedi" yazar
        alert = None
        uyari.append(f"alert'ler hesaplanamadı: {e!r}")
    try:
        takvim = siradaki_tarihler(bu)
    except (OSError, ValueError, TypeError, KeyError) as e:  # takvim okunamazsa yalnız o satır görünmez
        takvim = None
        uyari.append(f"takvim.json okunamadı: {e!r}")
    ozet = ek["hafta"]
    try:
        ozet = hafta_tazele(ozet, hafta_ozeti(seriler, getiri, bu))
    except (ValueError, TypeError, KeyError, ZeroDivisionError) as e:  # özet hesaplanamazsa yalnız o bölüm görünmez
        uyari.append(f"haftalık özet hesaplanamadı: {e!r}")
    gunler = kaydet(seriler, getiri, cumle, alert, takvim, ozet, kaynak)
    son_ay = [g for g in gunler if g >= (dt.date.fromisoformat(gunler[-1]) - dt.timedelta(31)).isoformat()]
    for ad in SIRA:
        if len([g for g in son_ay if g in seriler[ad]]) < 2:
            uyari.append(f"{ad}: son bir ayda iki günden az veri var, grafiği çizilmez")
    bitir(ozet={ad: f"son {max(seriler[ad], default='yok')}, bir ayda {sum(g in seriler[ad] for g in son_ay)} gün" for ad in SIRA}, cumle=cumle, alert=alert_ozeti(alert),
          hafta=f"{ozet['ilk']} haftasının özeti, {len(ozet['haberler'])} haber seçili" if ozet and ozet["gun"] == bu.isoformat() else "bugün haftalık özet yok", eklenen_bultenler=eklenen, uyari=uyari)


if __name__ == "__main__":
    if sys.argv[1:2] == ["hafta"]:
        hafta(sys.argv[2:])
    {"ekle": ekle, "doldur": doldur}.get("".join(sys.argv[1:]), oku)()
