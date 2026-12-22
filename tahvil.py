#!/usr/bin/env python3
"""Gedik Eurobond Fiyat Bülteni'nden üç tahvilin alış fiyatını okur.
Kullanım: python3 tahvil.py            en yeni bülteni bulur, indirir, JSON yazar
          python3 tahvil.py dosya.txt  sınama: hazır metni okur
Çıkış kodu 0: üç fiyat da okundu. 1: okunamadı, nedeni "hata" alanında."""
import html, json, re, subprocess, sys, tempfile, urllib.parse

LISTELER = [
    "https://gedik.com/analiz/rapor-ve-analizler/yurt-disi-piyasa-rapor-ve-analizleri?categoryName=Eurobond-Fiyat-B%C3%BClteni",
    "https://gedik.com/yurt-disi-piyasa-bultenleri/eurobond-fiyat-bulteni",
]
TAHVILLER = [  # ad, satır başı, vade, kupon
    ("GDZ Elektrik", "GDZ ELEKTRIK DAGITIM", "15/10/2029", "9.000"),
    ("ADM Elektrik", "ADM ELEKTRIK DAGITIM", "05/02/2031", "9.500"),
    ("Aydem Yen.", "AYDEM YENILENEBILIR", "30/09/2030", "9.875"),
]
gunluk = []


def indir(adres, dosya):
    r = subprocess.run(["curl", "-sSL", "--retry", "2", "-m", "60", "-o", dosya, "-w", "%{http_code}", adres], capture_output=True, text=True)
    gunluk.append(f"{adres} -> {r.stdout.strip()} {r.stderr.strip()[:160]}".strip())
    return r.returncode == 0 and r.stdout.strip() == "200"


def bultenler(metin):
    """Sayfadaki bülten PDF'leri: {YYYY-AA-GG: adres}"""
    metin = html.unescape(metin.replace("\\/", "/").replace("\\u002F", "/"))
    bulunan = {}
    for m in re.finditer(r"https://cdn\.gedik\.com/[A-Za-z0-9/_.%-]*?/(\d{4})/(\d\d)/(\d\d)/Eurobond_Bulten_[A-Za-z0-9_.%-]*?\.pdf", urllib.parse.unquote(metin)):
        bulunan["-".join(m.groups())] = m.group(0)
    return bulunan


def fiyatlar(metin):
    sonuc = {}
    for ad, bas, vade, kupon in TAHVILLER:
        for satir in metin.splitlines():
            if bas not in satir or vade not in satir or kupon not in satir:
                continue
            sayilar = [float(x) for x in re.findall(r"(?<![\d./,])\d{2,3}\.\d{3}(?![\d./,])", satir)]
            # Alış ve satış fiyatı yan yanadır; alış, satıştan en çok 3 puan yüksektir
            for a, s in zip(sayilar, sayilar[1:]):
                if 30 < s < a < 150 and a - s < 3:
                    sonuc[ad] = f"{a:.3f}".replace(".", ",")
                    break
            break
    return sonuc


def bitir(hata=None, **alan):
    print(json.dumps({"hata": hata, **alan, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


def main():
    if len(sys.argv) > 1:
        bitir(fiyatlar=fiyatlar(open(sys.argv[1], encoding="utf-8").read()))
    with tempfile.TemporaryDirectory() as t:
        hepsi = {}
        for i, adres in enumerate(LISTELER):
            if indir(adres, f"{t}/liste{i}"):
                b = bultenler(open(f"{t}/liste{i}", encoding="utf-8", errors="replace").read())
                gunluk.append(f"liste {i + 1}: {len(b)} bülten, en yeni {max(b, default='yok')}")
                hepsi.update(b)
        if not hepsi:
            bitir("Bülten listesi okunamadı")
        for tarih in sorted(hepsi, reverse=True)[:2]:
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
                bitir(bultenGunu=tarih, bonds=[{"name": x[0], "price": birlesik[x[0]]} for x in TAHVILLER], pdf=hepsi[tarih])
            gunluk.append(f"{tarih}: yalnız {sorted(birlesik)} okundu")
        bitir("PDF'ten üç fiyat okunamadı")


if __name__ == "__main__":
    main()
