#!/usr/bin/env python3
"""Haberlerin iki kaynağını okur: SPK bültenleri (PDF'in tam metni) ve Enerji Günlüğü.
Kullanım: python3 haber.py [KLASÖR]   yeni SPK bültenlerini KLASÖR içine metin olarak yazar (yazılmazsa geçici klasör), Enerji Günlüğü'nün haber listesini verir
          python3 haber.py ADRES      bir Enerji Günlüğü haberinin saatini ve tam metnini verir
Pencere: önceki iş gününün 00:00'ından (İstanbul) şu ana kadar. SPK'da en az son iki bülten verilir; pencereden eski olanda "yeni" false olur.
Çıkış kodu 0: iki kaynak da okundu. 1: en az biri okunamadı, nedeni "hata" alanında; okunan kaynak yine kullanılır."""
import datetime as dt, email.utils, html, json, os, re, subprocess, sys, tempfile, xml.etree.ElementTree as xml
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from gecmis import AYLAR, bugun, onceki_gun, tr_tatili  # noqa: E402
from tahvil import gunluk, indir  # noqa: E402

SPK, ENERJI = "https://spk.gov.tr/spk-bultenleri/{}-yili-spk-bultenleri", "https://www.enerjigunlugu.net/"
IST = dt.timezone(dt.timedelta(hours=3))
BOLUM = re.compile(r"^\s*([A-ZÇĞİÖŞÜ])\.\s+([A-ZÇĞİÖŞÜ /,İ]{8,})\s*$", re.M)


def oku(yol):
    return open(yol, encoding="utf-8", errors="replace").read()


def gizlenen():
    """haber-ayar.json: şimdilik gösterilmeyecek haberlerin sözleri. Aynı listeyi kontrol.mjs de uygular"""
    try:
        return [str(x) for x in json.loads(oku(os.path.join(os.path.dirname(os.path.abspath(__file__)), "haber-ayar.json")))["gizle"]]
    except (OSError, ValueError, KeyError, TypeError) as e:
        gunluk.append(f"haber-ayar.json okunamadı, hiçbir haber gizlenmedi: {e!r}")
        return []


def bulten_listesi(sayfa):
    """Liste sayfası: [{no, tarih, url}], yeniden eskiye"""
    sonuc = []
    for parca in re.split(r'(?=<a href="https://spk\.gov\.tr/data/)', html.unescape(sayfa))[1:]:  # bağlantı, numara ve tarih aynı kutudadır
        pdf, no, t = re.match(r'<a href="(https://spk\.gov\.tr/data/[0-9a-f]+/(\d{4}-\d+)[\w.%-]*\.pdf)"', parca), re.search(r"Bülten No\s*:\s*(\d{4})\s*[/-]\s*(\d+)", parca), re.search(r"Yayımlanma\s*:\s*(\d\d?) (\w+) (\d{4})", parca)
        if no and t and pdf and t.group(2) in AYLAR and pdf.group(2) == "-".join(no.groups()):
            sonuc.append({"no": "/".join(no.groups()), "tarih": f"{t.group(3)}-{AYLAR.index(t.group(2)) + 1:02d}-{int(t.group(1)):02d}", "url": pdf.group(1)})
    return sorted(sonuc, key=lambda b: (b["tarih"], int(b["no"].split("/")[1])), reverse=True)


def spk(klasor, bas, t):
    liste = []
    for yil in (bugun().year, bugun().year - 1):  # yılın ilk bülteni çıkana kadar yeni yılın sayfası boş olabilir
        if indir(SPK.format(yil), f"{t}/spk{yil}"):
            liste += bulten_listesi(oku(f"{t}/spk{yil}"))
        if len(liste) > 1 and liste[-1]["tarih"] < bas:  # yıl başında önceki yılın son bültenleri de gerekir
            break
    if not liste:
        raise ValueError("SPK bülten listesi okunamadı")
    yeniler, sonuc = [b for b in liste if b["tarih"] >= bas], []
    for b in liste[:max(2, len(yeniler))]:  # en az iki bülten: yenisi bazen tek sayfalık işlem yasağıdır, o zaman bir öncekinin kararları da görünür
        pdf, metin = f"{t}/b.pdf", os.path.join(klasor, "spk-" + b["no"].replace("/", "-") + ".txt")
        if not indir(b["url"], pdf):
            raise ValueError(f"SPK {b['no']} PDF'i indirilemedi")
        r = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True)
        icerik, sayfa = r.stdout, r.stdout.count("\f")
        if len(icerik) < 400 or any(len(s.strip()) < 300 for s in icerik.split("\f")[:sayfa - 1]) or b["no"] not in icerik[:3000]:  # taranmış, yarım veya başka bir belge
            raise ValueError(f"SPK {b['no']} PDF'inden metin okunamadı ({sayfa} sayfa, {len(icerik)} karakter)")
        # Her sayfanın altındaki adres satırları ve geniş boşluklar atılır, tablo sütunları arasında üç boşluk kalır
        icerik = "".join(f"\n=== sayfa {i} ===\n{s}" for i, s in enumerate(icerik.split("\f")[:sayfa], 1))
        satirlar = [re.sub(r" {3,}", "   ", s.rstrip()) for s in icerik.splitlines() if not re.match(r"\s*(MERKEZ Eskişehir Yolu|İSTANBUL TEMSİLCİLİĞİ|_{20,})", s)]
        temiz = re.sub(r"\n{3,}", "\n\n", "\n".join(satirlar)).strip() + "\n"
        open(metin, "w", encoding="utf-8").write(temiz)
        sonuc.append({**b, "yeni": b["tarih"] >= bas, "sayfa": sayfa, "satir": temiz.count("\n"), "bolumler": [f"{h}. {ad.strip()}" for h, ad in BOLUM.findall(temiz)], "metin": metin})
    return sonuc


def enerji(bas, t):
    if not indir(ENERJI + "rss", f"{t}/rss"):
        raise ValueError("Enerji Günlüğü akışı okunamadı")
    hepsi, akis, atlanan = [], oku(f"{t}/rss"), 0
    if "</rss>" not in akis:
        raise ValueError("Enerji Günlüğü akışı yarım geldi")
    ust = akis[:akis.find("<item")]
    for parca in re.findall(r"<item\b.*?</item>", akis, re.S):  # her haber ayrı okunur: bozuk biri bütün listeyi düşürmesin
        try:
            h = xml.fromstring((ust + parca + "</channel></rss>").encode()).find(".//item")
            an, url = email.utils.parsedate_to_datetime(h.findtext("pubDate")).astimezone(IST), (h.findtext("link") or "").strip()
        except (xml.ParseError, ValueError, TypeError, AttributeError):
            atlanan += 1
            continue
        ozet = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(h.findtext("description") or ""))).strip()
        if url.startswith(ENERJI):
            hepsi.append({"an": an.strftime("%Y-%m-%d %H:%M"), "baslik": re.sub(r"\s+", " ", h.findtext("title") or "").strip(), "ozet": ozet, "url": url, "yazar": url.endswith("yy.htm")})
    if atlanan:
        gunluk.append(f"Enerji Günlüğü akışında {atlanan} bozuk satır atlandı")
    if not hepsi:
        raise ValueError("Enerji Günlüğü akışı boş")
    hepsi.sort(key=lambda h: h["an"], reverse=True)
    if hepsi[-1]["an"][:10] >= bas:
        gunluk.append(f"Enerji Günlüğü akışı yalnız {hepsi[-1]['an']} anına kadar gidiyor, {bas} gününün daha eski haberleri görülmedi")
    secilen, gizle = [h for h in hepsi if h["an"][:10] >= bas and not h["yazar"]], gizlenen()  # köşe yazıları alınmaz
    kalan = [h for h in secilen if not any(x.lower() in h["baslik"].lower() for x in gizle)]
    if gizle:
        gunluk.append(f"Şimdilik gösterilmeyen konular: {', '.join(gizle)}. {len(secilen) - len(kalan)} haber listeden çıkarıldı; bu konularda haber yazma")
    return [{k: v for k, v in h.items() if k != "yazar"} for h in kalan]


class Govde(HTMLParser):
    """Haberin metni: itemprop="articleBody" kutusu, betikler hariç"""
    def __init__(self):
        super().__init__()
        self.derin, self.atla, self.parca, self.an = 0, 0, [], ""

    def handle_starttag(self, ad, oz):
        oz = dict(oz)
        if oz.get("itemprop") == "datePublished" and not self.an:
            self.an = oz.get("content", "")
        if ad == "div":
            self.derin = self.derin + 1 if self.derin else int(oz.get("itemprop") == "articleBody")
        elif ad in ("script", "style"):
            self.atla += 1
        elif self.derin and ad in ("p", "br", "li", "tr", "h2", "h3"):
            self.parca.append("\n")
        elif self.derin and ad == "td":
            self.parca.append("   ")

    def handle_endtag(self, ad):
        if ad == "div" and self.derin:
            self.derin -= 1
        elif ad in ("script", "style"):
            self.atla = max(0, self.atla - 1)

    def handle_data(self, metin):
        if self.derin and not self.atla:
            self.parca.append(metin)


def haber(adres, t):
    if not adres.startswith(ENERJI):
        raise ValueError("yalnız " + ENERJI + " adresleri açılır")
    if not indir(adres, f"{t}/h"):
        raise ValueError("haber açılamadı")
    sayfa, g = oku(f"{t}/h"), Govde()
    g.feed(sayfa)
    metin = re.sub(r"\n\s*\n+", "\n", "".join(g.parca)).strip()
    if len(metin) < 100 or not g.an:
        raise ValueError("haberin metni veya saati bulunamadı")
    b = re.search(r'<meta property="og:title" content="([^"]*)"', sayfa)
    return {"baslik": html.unescape(b.group(1)).strip() if b else "", "an": g.an[:16].replace("T", " "), "metin": metin, "url": adres}


def main():
    ek, hata, cikti = sys.argv[1] if len(sys.argv) > 1 else "", [], {}
    with tempfile.TemporaryDirectory() as t:
        if ek.startswith("http"):
            try:
                cikti = haber(ek, t)
            except Exception as e:
                hata.append(str(e))
        else:
            klasor, bas = ek or tempfile.mkdtemp(prefix="haber-"), onceki_gun(bugun(), tr_tatili)
            os.makedirs(klasor, exist_ok=True)
            cikti = {"bas": bas, "spk": [], "enerji": []}
            for ad, is_ in (("spk", lambda: spk(klasor, bas, t)), ("enerji", lambda: enerji(bas, t))):
                try:
                    cikti[ad] = is_()
                except Exception as e:
                    hata.append(str(e)[:300])
    print(json.dumps({"hata": "; ".join(hata) or None, **cikti, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


if __name__ == "__main__":
    main()
