#!/usr/bin/env python3
"""Grafiklerin geçmişini tutar: gecmis.json
Kullanım: python3 gecmis.py        doviz.com'dan 7 değerin son bir ayını okur, geçmişi yeniler, günün değerlerini yazar
          python3 gecmis.py ekle   data.json bittikten sonra: kalan değerleri geçmişe ekler, liste ile grafiği karşılaştırır
Bozuk veya şüpheli veri dosyaya hiç yazılmaz, eski geçmiş kalır.
Çıkış kodu 0: dosya sağlam. 1: hiçbir şey eklenemedi, nedeni "hata" alanında."""
import datetime as dt, html, json, os, re, subprocess, sys, tempfile
from decimal import ROUND_HALF_UP, Decimal

KLASOR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KLASOR)
sys.dont_write_bytecode = True
from tahvil import LISTELER, TAHVILLER, bultenler, fiyatlar, gunluk, indir  # noqa: E402

GECMIS, VERI = os.path.join(KLASOR, "gecmis.json"), os.path.join(KLASOR, "data.json")
SAKLA = 66  # iş günü, yaklaşık üç ay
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
SIRA = [t[0] for t in TAHVILLER] + ["TLREF", "USD 5Y", "TL 2Y", "TL 10Y", "CDS", "BIST 100", "S&P 500", "USD/TRY", "Brent", "Altın"]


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
    """gecmis.json -> {ad: {gün: değer}}"""
    try:
        with open(GECMIS, encoding="utf-8") as f:
            d = json.load(f)
        return {ad: {g: v for g, v in zip(d["gunler"], d["seriler"].get(ad, [])) if v is not None} for ad in SIRA}
    except (OSError, ValueError, KeyError):
        return {ad: {} for ad in SIRA}


def kaydet(seriler):
    gunler = sorted({g for s in seriler.values() for g in s if dt.date.fromisoformat(g).weekday() < 5})[-SAKLA:]
    satir = lambda ad: "  " + json.dumps(ad, ensure_ascii=False) + ": " + json.dumps([seriler[ad].get(g) for g in gunler], separators=(",", ":"))
    metin = ('{\n "at": "' + dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + '",\n "gunler": ' + json.dumps(gunler, separators=(",", ":"))
             + ',\n "seriler": {\n' + ",\n".join(satir(ad) for ad in SIRA) + "\n }\n}\n")
    json.loads(metin)
    with open(GECMIS + ".yeni", "w", encoding="utf-8") as f:
        f.write(metin)
    os.replace(GECMIS + ".yeni", GECMIS)
    return gunler


def bitir(hata=None, **alan):
    print(json.dumps({"hata": hata, **alan, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


def oku():
    """Sabahın ilk adımı: doviz.com tabloları"""
    seriler, degerler, okunamayan, bitis = ac(), {}, {}, bugun()
    with tempfile.TemporaryDirectory() as t:
        for ad, (adres, tur, _) in DOVIZ.items():
            try:
                if not indir(adres, f"{t}/s"):
                    raise ValueError("sayfa açılmadı")
                with open(f"{t}/s", encoding="utf-8", errors="replace") as f:
                    yeni = tablo(f.read(), adres, bitis)
                birlesik = {**seriler[ad], **yeni}
                if g := sicrama(ad, {k: v for k, v in birlesik.items() if k >= min(yeni)}):
                    raise ValueError(f"{g} gününde olağan dışı sıçrama")
            except (ValueError, IndexError) as e:
                okunamayan[ad] = str(e)
                continue
            seriler[ad] = birlesik
            once, son = sorted(yeni)[-2:]
            metin, yon = degisim(tur, yeni[son], yeni[once])
            degerler[ad] = {"value": ("%" if tur == "faiz" else "") + yaz(yeni[son], 2), "change": metin, "dir": yon, "tarih": son, "onceki": once}
    if not degerler:
        bitir("doviz.com okunamadı", okunamayan=okunamayan)
    kaydet(seriler)
    bitir(degerler=degerler, okunamayan=okunamayan)


def abd_tatili(g):
    """New York borsasının kapalı olduğu iş günleri"""
    n = lambda ay, gun, kac: dt.date(g.year, ay, 1) + dt.timedelta((gun - dt.date(g.year, ay, 1).weekday()) % 7 + 7 * (kac - 1))
    a, b, c = g.year % 19, g.year // 100, g.year % 100  # Paskalya (Gregoryen)
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    paskalya = dt.date(g.year, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)
    mayis = dt.date(g.year, 5, 31)
    gunler = {n(1, 0, 3), n(2, 0, 3), paskalya - dt.timedelta(2), mayis - dt.timedelta(mayis.weekday()), n(9, 0, 1), n(11, 3, 4)}
    for ay, gun in ((1, 1), (6, 19), (7, 4), (12, 25)):
        t = dt.date(g.year, ay, gun)
        if t.weekday() == 5 and ay != 1:
            t -= dt.timedelta(1)
        elif t.weekday() == 6:
            t += dt.timedelta(1)
        gunler.add(t)
    return g in gunler


def onceki_gun(g, kapali=lambda x: False):
    g -= dt.timedelta(1)
    while g.weekday() > 4 or kapali(g):
        g -= dt.timedelta(1)
    return g.isoformat()


def eksik_tahviller(seriler):
    """Son 12 iş gününde atlanmış Gedik bülteni varsa indirip okur"""
    ilk = seriler[TAHVILLER[0][0]]
    if not ilk:
        return []
    son, gunler = dt.date.fromisoformat(max(ilk)), []
    g = son
    for _ in range(12):
        g = dt.date.fromisoformat(onceki_gun(g))
        if g.isoformat() not in ilk and g.isoformat() > min(ilk):
            gunler.append(g.isoformat())
    eklenen = []
    with tempfile.TemporaryDirectory() as t:
        if not gunler or not indir(LISTELER[-1], f"{t}/l"):
            return []
        with open(f"{t}/l", encoding="utf-8", errors="replace") as f:
            liste = bultenler(f.read())
        for gun in [x for x in gunler if x in liste][:4]:
            if indir(liste[gun], f"{t}/b.pdf"):
                r = subprocess.run(["pdftotext", "-layout", f"{t}/b.pdf", "-"], capture_output=True, text=True)
                bulunan = fiyatlar(r.stdout)
                if len(bulunan) == len(TAHVILLER):
                    for ad, fiyat in bulunan.items():
                        seriler[ad][gun] = sayi(fiyat)
                    eklenen.append(gun)
    return eklenen


def ekle():
    """Son adım: data.json'daki günün değerleri"""
    seriler, uyari = ac(), []
    with open(VERI, encoding="utf-8") as f:
        d = json.load(f)
    bu = bugun(d["at"])
    abd, kuresel = onceki_gun(bu, abd_tatili), onceki_gun(bu)
    ice = onceki_gun(bu, lambda g: (g.month, g.day) in ((1, 1), (12, 25)))
    gun_of = {"S&P 500": abd, "USD 5Y": abd, "Brent": ice, "USD/TRY": kuresel, "Altın": kuresel}
    for b in d["bonds"]:
        if v := sayi(b["price"]):
            seriler[b["name"]][d["bultenGunu"]] = v
    for r in d["rates"] + d["markets"]:
        ad, v = re.sub(r" \d\d\.\d\d$", "", r["name"]), sayi(r["value"])
        if v is None or ad not in seriler:
            continue
        gun = gun_of.get(ad, d["gun"])
        if ad == "CDS":
            g, a = map(int, r["name"][-5:].split("."))
            t = dt.date(bu.year, a, g)
            gun = (t if t <= bu else dt.date(bu.year - 1, a, g)).isoformat()
        s = seriler[ad]
        if ad not in DOVIZ or not s or max(s) < gun:
            s[gun] = v
        elif abs(v / s[max(s)] - 1) > 0.002:  # doviz.com'dan okunan geçmiş esastır, liste ondan sapmamalı
            uyari.append(f"{ad}: listede {r['value']}, grafiğin son günü ({max(s)}) {yaz(s[max(s)], 2)}")
    eklenen = eksik_tahviller(seriler)
    gunler = kaydet(seriler)
    son_ay = [g for g in gunler if g >= (dt.date.fromisoformat(gunler[-1]) - dt.timedelta(31)).isoformat()]
    for ad in SIRA:
        if len([g for g in son_ay if g in seriler[ad]]) < 2:
            uyari.append(f"{ad}: son bir ayda iki günden az veri var, grafiği çizilmez")
    bitir(ozet={ad: f"son {max(seriler[ad], default='yok')}, bir ayda {sum(g in seriler[ad] for g in son_ay)} gün" for ad in SIRA}, eklenen_bultenler=eklenen, uyari=uyari)


if __name__ == "__main__":
    ekle() if sys.argv[1:] == ["ekle"] else oku()
