#!/usr/bin/env python3
"""Alert hesabını, TR Hazine farkını, günün cümlesini ve sıradaki tarihleri örnek veriyle dener. Gerçek data.json ve gecmis.json dosyalarına dokunmaz.
Kullanım: python3 araclar/alert-dene.py                     kuralları sınar (hata varsa çıkış kodu 1)
          python3 araclar/alert-dene.py SENARYO KLASÖR      o senaryonun örnek dosyalarını klasöre yazar; sonra: VERI=KLASÖR node araclar/widget-dene.mjs çıktı.png
Senaryolar: yok, red, green, karışık, ayrışma, eşik, eksik, eksik-red, tahvil-geride. Tarih de yazılabilir (2026-12-02): o sabahın bülteni gerçek geçmişle
yeniden kurulur, haberler bugünündür; widget'ı çizerken SIMDI=2026-12-02T09:00:00Z de ver"""
import copy, datetime as dt, json, os, sys
from decimal import Decimal

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.dont_write_bytecode = True
sys.path.insert(1, os.path.join(KOK, "araclar"))
import gecmis as G  # noqa: E402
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
    satirlar = {x["name"].split(" 2")[0] if x["name"].startswith("CDS") else x["name"]: x for x in d["rates"] + d["markets"]}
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
            a = a.quantize(Decimal(1)) if ad in ("BIST 100", "S&P 500") else a  # tam eşiği tam sayıyla kurabilmek için
            b = a * (1 + f / 100)
            b = b if a * (100 + f) % 1 == 0 else round(b, 4 if ad == "USD/TRY" else 2)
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
