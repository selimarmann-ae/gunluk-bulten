#!/usr/bin/env python3
"""Gedik Eurobond Fiyat Bülteni'nden üç tahvilin alış fiyatını, bunların ve kıyaslandıkları Hazine tahvillerinin getirisini okur. Bülten, üstündeki günün piyasası açılmadan hazırlanır:
fiyatlar bir önceki iş gününün kapanışıdır. Çıktıda "bultenGunu" fiyatların günü (21.12 bülteni için 2026-12-18), "yayin" bültenin üstündeki tarihtir.
"yeniIhrac" bir önceki bültende olmayan, 50 mn ve üstü şirket ve banka tahvilleridir: yeni ihracın ipucudur, ihraç günü ayrıca doğrulanır.
Kullanım: python3 tahvil.py            en yeni bülteni bulur, indirir, JSON yazar
          python3 tahvil.py dosya.txt  sınama: hazır metni okur
Çıkış kodu 0: üç fiyat da okundu. 1: okunamadı, nedeni "hata" alanında."""
import datetime as dt, html, json, re, subprocess, sys, tempfile, urllib.parse

LISTELER = [
    "https://gedik.com/analiz/rapor-ve-analizler/yurt-disi-piyasa-rapor-ve-analizleri?categoryName=Eurobond-Fiyat-B%C3%BClteni",
    "https://gedik.com/yurt-disi-piyasa-bultenleri/eurobond-fiyat-bulteni",
    "https://gedik.com/",  # liste sayfaları bazen günlerce eski kalıyor, son bülten ana sayfada oluyor (30 Aralık 2026)
]
EUROBOND = ("Eurobond Fiyat Bülteni", "eurobond[-_]bulten")  # bültenin sitedeki başlığı ve dosya adı
TAHVILLER = [  # ad, satır başı, vade, kupon
    ("GDZ Elektrik", "GDZ ELEKTRIK DAGITIM", "15/10/2029", "9.000"),
    ("ADM Elektrik", "ADM ELEKTRIK DAGITIM", "05/02/2031", "9.500"),
    ("Aydem Yen.", "AYDEM YENILENEBILIR", "30/09/2030", "9.875"),
]
# Kıyas: her tahvilin yanında vadesi en yakın, dolar cinsi Hazine tahvili. Kodla (ISIN) aranmaz, Gedik kodu değiştirebiliyor (19 Kasım 2026'da
# ikisininkini değiştirdi): ad, vade, kupon ve para birimi birlikte tutmalı. Yalnız vade yetmez, Eximbank'ın da 15/01/2031 vadeli tahvili var
KIYAS = {"GDZ Elektrik": "TR 2029", "ADM Elektrik": "TR 2031", "Aydem Yen.": "TR 2030"}
HAZINE = [
    ("TR 2029", "TÜRKİYE CUMHURİYETİ", "26/04/2029", "7.625"),
    ("TR 2031", "TÜRKİYE CUMHURİYETİ", "15/01/2031", "5.950"),
    ("TR 2030", "TÜRKİYE CUMHURİYETİ", "13/07/2030", "9.125"),
]
gunluk = []


def indir(adres, dosya, sure=None):
    """sure (saniye) verilirse yanıt vermeyen sayfa yalnız o kadar beklenir"""
    r = subprocess.run(["curl", "-sSL", "--retry", "2", *(["--retry-max-time", str(sure)] if sure else []), "-m", str(sure or 60), "-o", dosya, "-w", "%{http_code}", adres], capture_output=True, text=True)
    gunluk.append(f"{adres} -> {r.stdout.strip()} {r.stderr.strip()[:160]}".strip())
    return r.returncode == 0 and r.stdout.strip() == "200"


def bultenler(metin, tur=EUROBOND):
    """Sayfadaki bülten PDF'leri: {yayın günü, YYYY-AA-GG: adres}. Gün, sitenin kendi başlığından okunur ("Eurobond Fiyat Bülteni - 25.12.2026"), adresten değil: Gedik dosyayı
    ara sıra başka klasöre koyuyor (25 Aralık 2026), klasördeki tarih bir gün eski olabiliyor (30 Ekim 2026). Başlığı okunamayan dosyada adındaki tarih geçerlidir. Sitenin abonelik istediği dosya alınmaz"""
    baslik, ad = tur
    metin = urllib.parse.unquote(html.unescape(metin.replace('\\"', '"').replace("\\/", "/").replace("\\u002F", "/")))
    # Başlık, adres ve abonelik işareti aynı JSON nesnesindeyse birbirinindir; hangisinin önce yazıldığına bakılmaz. Aradaki alt nesneler atlanır, komşu bültenin nesnesine geçilmez
    ara = r"(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*?"
    abonelik = {x for cift in re.findall(rf'"pdfUrl":\s*"([^"]+)"{ara}"subscriptionRequired":\s*true|"subscriptionRequired":\s*true{ara}"pdfUrl":\s*"([^"]+)"', metin) for x in cift}
    gun, ay, yil, pdf, bulunan = r"(?P<gun>\d\d)", r"(?P<ay>\d\d)", r"(?P<yil>(?:20)?\d\d)", r"https://cdn\.gedik\.com/[^\s\"'<>\\]*?", {}
    baslikta, adreste = rf'"title":\s*"{baslik}\s*-\s*{gun}\.{ay}\.{yil}\s*"', rf'"pdfUrl":\s*"(?P<adres>{pdf}\.pdf)"'
    for desen in (baslikta + ara + adreste, adreste + ara + baslikta,
                  rf"(?P<adres>{pdf}/{ad}[-_]{gun}[-_]?{ay}[-_]?{yil}(?!\d)[^\s\"'<>\\/]*?\.pdf)"):
        for m in re.finditer(desen, metin, re.S | re.I):
            try:
                tarih = dt.date(2000 + int(m["yil"]) % 100, int(m["ay"]), int(m["gun"])).isoformat()
            except ValueError:
                continue
            if m["adres"] not in abonelik and m["adres"] not in bulunan.values():
                bulunan.setdefault(tarih, m["adres"])
    return bulunan


def ihraclar(metin):
    """Bültendeki şirket ve banka tahvilleri: {(ad, vade, kupon, para birimi): bilgiler}. Hazine'nin tahvilleri ve sukukları (HAZINE MUSTESARLIGI VARL)
    alınmaz. Kod (ISIN) anahtar değildir, Gedik değiştirebiliyor"""
    sonuc = {}
    for satir in metin.splitlines():
        m = re.match(r"\s*(\S.*?)\s{2,}[A-Z]{2}[0-9A-Z]{9}\d\s.*?\s(\d\d/\d\d/\d{4})\s+(\d{1,2}\.\d{3})\s+(\d+\.\d+)\s+(\d{1,2}\.\d{3})\s.*?\s([A-Z]{3})\b", satir)
        if m and not re.match(r"TÜRKİYE CUMHURİYETİ|HAZ[Iİ]NE\b", m[1]):
            sonuc[(re.sub(r"\W+", " ", m[1]).strip().upper(), m[2], m[3], m[6])] = {"ad": m[1], "vade": m[2], "kupon": m[3], "milyar": float(m[4]), "para": m[6], "alisGetirisi": float(m[5])}
    return sonuc


def yeni_ihraclar(yeni, eski):
    """Yeni bültende olup öncekinde olmayanlar. Önceki okunamadıysa veya yarısından azı eşleşiyorsa boş: bülten biçimi değişmiştir"""
    y, e = ihraclar(yeni), ihraclar(eski)
    if len(e) < 20 or len(y.keys() & e.keys()) < len(e) / 2:
        raise ValueError(f"iki bülten karşılaştırılamadı ({len(e)} ve {len(y)} tahvil)")
    return [y[k] for k in y if k not in e and y[k]["milyar"] >= 0.05]


def satirlar(metin, bas, vade, kupon):
    return [x for x in metin.splitlines() if bas in x and vade in x and kupon in x]


def fiyatlar(metin, tahviller=TAHVILLER):
    sonuc = {}
    for ad, bas, vade, kupon in tahviller:
        for satir in satirlar(metin, bas, vade, kupon):
            sayilar = [float(x) for x in re.findall(r"(?<![\d./,])\d{2,3}\.\d{3}(?![\d./,])", satir)]
            # Alış ve satış fiyatı yan yanadır; alış, satıştan en çok 3 puan yüksektir
            for a, s in zip(sayilar, sayilar[1:]):
                if 30 < s < a < 150 and a - s < 3:
                    sonuc[ad] = f"{a:.3f}".replace(".", ",")
                    break
            break
    return sonuc


def getiriler(metin, tarih):
    """Alış getirileri (yıllık, %): {ad: sayı}, Hazine tahvilleri dahil. "pdftotext -layout" metninde alış fiyatının solundaki sayıdır.
    Satış getirisiyle ve kuponla vadeden yapılan kaba hesapla sınanır; tutmayan yazılmaz. Hazine'nin satırı tek ve dolar cinsi olmalı."""
    sonuc, alislar = {}, fiyatlar(metin, TAHVILLER + HAZINE)
    for ad, bas, vade, kupon in TAHVILLER + HAZINE:
        bulunan = satirlar(metin, bas, vade, kupon)
        if not bulunan or ad in KIYAS.values() and (len(bulunan) > 1 or " USD " not in bulunan[0] + " "):
            continue
        satir = bulunan[0]
        s = [float(x) for x in re.findall(r"(?<![\d./,])\d{1,3}\.\d{3}(?![\d./,])", satir)]  # kupon, getiri, alış, satış, satış getirisi
        alis = float(alislar.get(ad, "0").replace(",", "."))
        i = s.index(alis) if alis in s else 0
        if i < 2 or len(s) < i + 3:
            continue
        getiri, satis_getirisi = s[i - 1], s[i + 2]
        yil = (dt.datetime.strptime(vade, "%d/%m/%Y").date() - dt.date.fromisoformat(tarih)).days / 365.25
        kaba = (float(kupon) + (100 - alis) / yil) / (100 + alis) * 200
        if 0 < getiri < satis_getirisi < getiri + 3 and abs(getiri - kaba) < max(2, kaba * 0.15):
            sonuc[ad] = getiri
    return sonuc


def bitir(hata=None, **alan):
    print(json.dumps({"hata": hata, **alan, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


def main():
    if len(sys.argv) > 1:
        bitir(fiyatlar=fiyatlar(open(sys.argv[1], encoding="utf-8").read()))
    sys.dont_write_bytecode = True
    from gecmis import bugun, fiyat_gunu  # takvimler gecmis.py'de; o da bu dosyayı kullandığı için burada çağrılır
    with tempfile.TemporaryDirectory() as t:
        hepsi = {}
        for i, adres in enumerate(LISTELER):
            if indir(adres, f"{t}/liste{i}"):
                b = bultenler(open(f"{t}/liste{i}", encoding="utf-8", errors="replace").read())
                gunluk.append(f"liste {i + 1}: {len(b)} bülten, en yeni {max(b, default='yok')}")
                hepsi.update(b)
        if not hepsi:
            bitir("Bülten listesi okunamadı")
        for tarih in sorted((x for x in hepsi if x <= bugun().isoformat()), reverse=True)[:2]:  # akşamdan yüklenen yarının bülteni sabahı bekler
            if not indir(hepsi[tarih], f"{t}/b.pdf"):
                continue
            okumalar = []
            for secenek in (["-layout"], ["-raw"], []):
                try:
                    r = subprocess.run(["pdftotext", *secenek, f"{t}/b.pdf", "-"], capture_output=True, text=True)
                except FileNotFoundError:
                    bitir("pdftotext yok (poppler-utils kurulmalı)")
                if f := fiyatlar(r.stdout):
                    okumalar.append(f)
            birlesik = {}
            for f in okumalar:
                for ad, fiyat in f.items():
                    if birlesik.setdefault(ad, fiyat) != fiyat:
                        bitir(f"{ad} iki okumada farklı çıktı: {birlesik[ad]} ve {fiyat}", tarih=tarih)
            if len(birlesik) == 3:
                yeni = []
                try:  # ipucudur, fiyatların okunmasını durdurmaz
                    if (once := max((x for x in hepsi if x < tarih), default=None)) and indir(hepsi[once], f"{t}/o.pdf"):
                        yeni = [{**x, "url": hepsi[tarih]} for x in yeni_ihraclar(*(subprocess.run(["pdftotext", "-layout", f"{t}/{d}.pdf", "-"], capture_output=True, text=True).stdout for d in "bo"))]
                except ValueError as e:
                    gunluk.append(f"yeni ihraç: {e}")
                bitir(yeniIhrac=yeni, bultenGunu=fiyat_gunu(tarih), yayin=tarih, bonds=[{"name": x[0], "price": birlesik[x[0]]} for x in TAHVILLER], pdf=hepsi[tarih])
            gunluk.append(f"{tarih}: yalnız {sorted(birlesik)} okundu")
        bitir("PDF'ten üç fiyat okunamadı")


if __name__ == "__main__":
    main()
