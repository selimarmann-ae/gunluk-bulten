#!/usr/bin/env python3
"""Haberlerin üç kaynağını okur: SPK bültenleri (PDF'in tam metni), Enerji Günlüğü ve Resmî Gazete'nin ilgili kararları.
Kullanım: python3 haber.py [KLASÖR]   yeni SPK bültenlerini ve Resmî Gazete kararlarını KLASÖR içine metin olarak yazar (yazılmazsa geçici klasör), Enerji Günlüğü'nün haber listesini verir
          python3 haber.py ADRES      bir Enerji Günlüğü haberinin saatini ve tam metnini verir
Pencere: önceki iş gününün 00:00'ından (İstanbul) şu ana kadar. SPK'da en az son iki bülten verilir; pencereden eski olanda "yeni" false olur.
Üç kaynağın metninde haber-ayar.json'daki şirket adları aranır; geçtiği yerler "adiGecen" alanındadır.
Çıkış kodu 0: üç kaynak da okundu. 1: en az biri okunamadı veya Resmî Gazete'nin bir belgesi süresinde alınamadı, nedeni "hata" alanında; okunanlar yine kullanılır.
Aynı KLASÖR ile yeniden çalıştırılınca Resmî Gazete'nin okunmuş belgeleri bir daha inmez."""
import concurrent.futures, datetime as dt, email.utils, html, json, os, re, subprocess, sys, tempfile, threading, time, xml.etree.ElementTree as xml
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from gecmis import AYLAR, bugun, onceki_gun, tr_tatili  # noqa: E402
from tahvil import gunluk, indir  # noqa: E402

SPK, ENERJI = "https://spk.gov.tr/spk-bultenleri/{}-yili-spk-bultenleri", "https://www.enerjigunlugu.net/"
GAZETE = "https://www.resmigazete.gov.tr/eskiler/{:%Y/%m/%Y%m%d}{}.htm"  # günün fihristi; ikinci alan mükerrer sayı: M1, M2
# Site isteklerin yaklaşık yarısını hiç yanıtlamıyor (29 Aralık 2026'da ölçüldü: yanıt ya 1-2 saniyede başlıyor ya hiç gelmiyor, araya süre koymak değiştirmiyor).
# 3 saniye ses çıkmayan istek bırakılıp yinelenir; indirmenin tamamı RG_SURE saniyeyi geçemez, bülten Gazete'yi beklemez
RG_SURE, RG_AYNI_ANDA = 75, 8
RG_SAYFA = 60  # daha uzun taranmış belgenin yalnız ilk 3 sayfası okunur: tek tek işletmelere verilen kararlardır (27 Aralık 2026'da 227 sayfa)
IST = dt.timezone(dt.timedelta(hours=3))
BOLUM = re.compile(r"^\s*([A-ZÇĞİÖŞÜ])\.\s+([A-ZÇĞİÖŞÜ /,İ]{8,})\s*$", re.M)


def oku(yol):
    return open(yol, encoding="utf-8", errors="replace").read()


def ayar(alan):
    """haber-ayar.json: "gizle" şimdilik gösterilmeyecek haberlerin sözleri (kontrol.mjs de uygular), "adlar" metinlerde aranan şirket adları"""
    try:
        return [str(x) for x in json.loads(oku(os.path.join(os.path.dirname(os.path.abspath(__file__)), "haber-ayar.json")))[alan]]
    except (OSError, ValueError, KeyError, TypeError) as e:
        gunluk.append(f"haber-ayar.json: {alan} okunamadı, uygulanmadı: {e!r}")
        return []


def kucuk(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


def gecen_adlar(metin, adlar):
    """Metinde geçen şirket adları. "Aydem" gibi tek sözcük, ekiyle de bulunur (Aydem'in)"""
    m = re.sub(r"\s+", " ", kucuk(metin))
    return [a for a in adlar if re.search(rf"(?<!\w){re.escape(kucuk(a))}(?!\w)", m)]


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
    secilen, gizle = [h for h in hepsi if h["an"][:10] >= bas and not h["yazar"]], ayar("gizle")  # köşe yazıları alınmaz
    kalan = [h for h in secilen if not any(x.lower() in h["baslik"].lower() for x in gizle)]
    if gizle:
        gunluk.append(f"Şimdilik gösterilmeyen konular: {', '.join(gizle)}. {len(secilen) - len(kalan)} haber listeden çıkarıldı; bu konularda haber yazma")
    return [{k: v for k, v in h.items() if k != "yazar"} for h in kalan]


# Resmî Gazete: günün fihristinden yalnız EPDK, Enerji Bakanlığı, TCMB, BDDK ve Hazine/vergi kararları ile Cumhurbaşkanlığı'nın enerjiyle ilgili belgeleri alınır, gerisi hiç listelenmez.
# Kurum önce başlıkta aranır; başlıktan anlaşılmayan yönetmelik, tebliğ ve kararlarda belgenin başındaki "... Kurumundan:" satırına bakılır.
KURUM = [
    ("EPDK", r"enerji piyasası düzenleme|(elektrik|doğal ?gaz|petrol|\(?lpg\)?) piyasası|serbest tüketici|şarj hizmeti"),
    ("Enerji Bakanlığı", r"enerji ve tabii kaynaklar|enerji verimlili|yenilenebilir enerji|nükleer"),
    ("TCMB", r"merkez bankası|zorunlu karşılık|reeskont|menkul kıymet tesis|ödeme hizmet|elektronik para"),
    ("BDDK", r"bankacılık düzenleme|bankaların|banka kart|finansal kiralama, faktoring"),
    ("Hazine, vergi", r"hazine ve maliye|vergi|gelir idaresi|stopaj|tevkifat|harçlar kanunu|türk parası kıymetini|devlet yardımları hakkında karar|"
                      r"kaynak kullanımını destekleme|gecikme zammı|orta vadeli program"),  # KKDF kesintisi, gecikme zammı ve Orta Vadeli Program Cumhurbaşkanı kararıdır, konusu maliyedir
]
YARGI_ATAMA = r"yargı|danıştay|yargıtay|mahkeme|seçim|ilân|ilan|atama"
BOLUM_ATLA = YARGI_ATAMA + "|milletlerarası|andlaşma"
BASLIK_ATLA = r"üniversite|\bata(ma|n)|vek[aâ]let|seçilmesi|kamulaştır|disiplin amir|personel|görevde yükselme|malvarlığının dondurul|yer değiştirme"
# Cumhurbaşkanlığı'nın kararı, kararnamesi veya genelgesi, başlığında bu sözlerden biri varsa alınır. Enerji anlaşmalarının onayı da numaralı bir Cumhurbaşkanı kararıdır.
# 2026'nın 3122 başlığında denendi: bu sözlerin geçtiği 127 belgenin 119'u kamulaştırmaydı, onları BASLIK_ATLA eler; 8'i alındı
CB_ENERJI = r"elektri[kğ]|doğal ?gaz|enerji|nükleer|petrol|aydınlatma"
# Kurumu başlığından anlaşılmayan belge, kurumunu görmek için açılır. Konusu belli ki başka bakanlığın olan açılmaz; içinde ILGILI sözlerinden biri geçiyorsa yine açılır
ILGILI = r"elektrik|enerji|gaz\b|petrol|banka|kredi|mevduat|döviz|kambiyo|faiz|borçlan|ihracat bedel|hazine|maliye"
BASKA = (r"sayıştay|sağlık|arabulucu|bilirkişi|hukuk muhakeme|icra ve ifl|tebligat|orman|\bimar\b|kentsel|trafik|gümrük|odalar ve borsalar|tüketicinin korunması|tüketici hakem|iş yeri dışında|işkolları|"
         r"milli emlak|sigorta|ithalatta (haksız|kota|gözetim|korunma)|ithalat denetim|ürün güvenliği|tarım|hayvan|gıda|su ürünleri|\bspor|turizm|kültür|millî eğitim|milli eğitim|ürün ihtisas|muayene")


class Fihrist(HTMLParser):
    """Günün fihristi: [{bolum, baslik, dosya}]. Belgeler 20261227-4.pdf biçimindeki bağlantılardır; bölüm adı bağlantısız ve büyük harflidir. Eski ve yeni sayfa düzeni aynı kuralla okunur"""
    def __init__(self):
        super().__init__()
        self.liste, self.bolum, self.yazi, self.dosya = [], "", "", ""

    def satir_bitti(self):
        y, self.yazi = re.sub(r"\s+", " ", self.yazi).strip(), ""
        if 4 < len(y) < 80 and not re.search(r"[a-zçğıöşüâîû]", y) and re.search(r"[A-ZÇĞİÖŞÜ]{4}", y):
            self.bolum = y

    def handle_starttag(self, ad, oz):
        if ad in ("p", "div", "tr", "td", "br", "li"):
            self.satir_bitti()
        elif ad == "a":
            adres = dict(oz).get("href") or ""
            m = re.search(r"(?:^|/)(\d{8}(?:M\d+)?-\d+\.(?:html?|pdf))$", adres, re.I)
            self.dosya = m.group(1) if m and "ilan" not in adres.lower() else ""
            if self.dosya and not (self.liste and self.liste[-1]["dosya"] == self.dosya):
                self.satir_bitti()
                self.liste.append({"bolum": self.bolum, "baslik": "", "dosya": self.dosya})

    def handle_endtag(self, ad):
        if ad == "a":
            self.dosya = ""
        elif ad in ("p", "div", "tr", "td", "li"):
            self.satir_bitti()

    def handle_data(self, metin):
        if self.dosya:
            self.liste[-1]["baslik"] += metin
        else:
            self.yazi += metin


def coz(yol):
    """Resmî Gazete sayfaları çoğu zaman windows-1254 yazılır, kodlama sayfanın başındadır"""
    ham = open(yol, "rb").read()
    m = re.search(rb"charset=[\"']?([\w-]+)", ham[:3000], re.I)
    for kod in ([m.group(1).decode()] if m else []) + ["utf-8", "cp1254"]:
        try:
            return ham.decode("cp1254" if kod.lower() == "iso-8859-9" else kod)
        except (UnicodeDecodeError, LookupError):
            pass
    return ham.decode("utf-8", "replace")


def fihrist(sayfa):
    f = Fihrist()
    f.feed(sayfa)
    f.close()
    return [{**x, "baslik": re.sub(r"\s+", " ", x["baslik"]).strip(" –—-\u00a0")} for x in f.liste]


def kurum_bul(metin):
    m = kucuk(re.sub(r"\s+", " ", metin))
    return next((ad for ad, soz in KURUM if re.search(soz, m)), "")


def cumhurbaskanligi(x):
    """Fihrist satırı, Cumhurbaşkanlığı'nın elektrik, doğal gaz veya enerjiyle ilgili belgesi mi. Kamulaştırma, atama ve yargı kararı değildir"""
    bolum, baslik = kucuk(x["bolum"]), kucuk(x["baslik"])
    return bool(re.search(CB_ENERJI, baslik) and re.search(r"cumhurbaşkan|karar sayısı", bolum + " " + baslik) and not re.search(YARGI_ATAMA, bolum) and not re.search(BASLIK_ATLA, baslik))


def kurumu(x):
    """Belgenin kurumu, fihristten anlaşılıyorsa"""
    return "Cumhurbaşkanlığı" if cumhurbaskanligi(x) else kurum_bul(x["baslik"])


def veren(metin):
    """Belgenin başındaki "Enerji Piyasası Düzenleme Kurumundan:" sözü. Uzun kurum adı iki satıra bölünebilir, o yüzden satır sonuna bakılmaz"""
    m = re.search(r"([^:]{4,200}?)[dt][ae]n\s*:", re.sub(r"\s+", " ", metin)[:700])
    return m.group(1).strip() if m else ""


OKUYUCU = concurrent.futures.ThreadPoolExecutor(4)  # bütün belgelerin sayfaları aynı dört işçiyi paylaşır, bellek taşmaz


def goruntu_oku(pdf, sayfalar, on):
    """Taranmış sayfalar: resmi KLASÖR'e yazılır (sayıyı gözle doğrulamak için), metni tesseract ile okunur. Tesseract yoksa metin boş kalır"""
    def bir(i):
        subprocess.run(["pdftoppm", "-r", "150", "-gray", "-png", "-f", str(i), "-l", str(i), "-singlefile", pdf, f"{on}-s{i:02d}"], capture_output=True)
        try:
            return i, subprocess.run(["tesseract", f"{on}-s{i:02d}.png", "-", "-l", "tur", "--psm", "4"], capture_output=True, text=True, timeout=90, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout
        except (OSError, subprocess.TimeoutExpired):
            return i, ""
    return dict(OKUYUCU.map(bir, sayfalar))


def resimli_sayfalar(pdf):
    """Yazı sütunu genişliğinde (3 inçten geniş) resim olan sayfalar: Cumhurbaşkanlığı belgelerinde başlık ile imza gerçek yazı, aradaki metin resimdir"""
    satirlar = [x.split() for x in subprocess.run(["pdfimages", "-list", pdf], capture_output=True, text=True).stdout.splitlines()[2:]]  # 0: sayfa, 2: tür, 3: en, 4: boy, 12: inçteki nokta sayısı
    return {int(x[0]) for x in satirlar if len(x) > 13 and x[2] in ("image", "stencil") and int(x[3]) > max(300, 3 * float(x[12])) and int(x[4]) > 20}


def anlamsiz(sayfa):
    """Yazı tipi harflerin karşılığını vermiyorsa metin yerine &%"%! gibi işaretler çıkar. Harf ve rakam payı okunan sayfalarda en az %93, okunmayanlarda en çok %67'dir (2026'nın 188 PDF'i).
    Sayıların içindeki nokta ile virgül ve formlardaki noktalı boşluklar sayılmaz"""
    y = re.sub(r"\s|(?<=\d)[.,/:-](?=\d)|[._…-]{3,}", "", sayfa)
    return sum(map(str.isalnum, y)) < 0.8 * len(y)


def belge(yol, on, oku_goruntu):
    """Dönen: (metin, sayfa sayısı, taranmış sayfalar). PDF'te metni olmayan, metni resim olan veya yazı tipi harf vermeyen sayfa taranmış sayılır. RG_SAYFA'dan uzun taranmış belgenin metninde yalnız ilk 3 sayfa olur"""
    if yol.endswith(".pdf"):
        sayfalar = subprocess.run(["pdftotext", "-layout", yol, "-"], capture_output=True, text=True).stdout.split("\f")[:-1]
        sayfalar, resimli = ["" if anlamsiz(s) else s for s in sayfalar], resimli_sayfalar(yol)
        metinsiz = [i for i, s in enumerate(sayfalar, 1) if len(re.sub(r"\s|Resmî Gazete|Sayı|\d", "", s)) < 120]
        bos, kac = sorted({*metinsiz, *resimli}), len(sayfalar)
        if bos and oku_goruntu:
            sayfalar = sayfalar[:3] if len(metinsiz) > RG_SAYFA else sayfalar
            for i, m in goruntu_oku(yol, [i for i in bos if i <= len(sayfalar)], on).items():
                sayfalar[i - 1] = sayfalar[i - 1].strip() + "\n" + m
        return "\n".join(f"=== sayfa {i}{' (taranmış)' if i in bos else ''} ===\n{s.strip()}" for i, s in enumerate(sayfalar, 1)), kac, bos
    g = Govde(hepsi=True)
    g.feed(coz(yol))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\u00a0]+", " ", "".join(g.parca))).strip(), 1, []


def gazete_al(adres, yol, bitis):
    """Dönen: (HTTP kodu, yanıtsız kalan istek sayısı). Süre bittiyse kod 0'dır"""
    yanitsiz = 0
    while (kalan := bitis - time.monotonic()) > 1:
        r = subprocess.run(["curl", "-sSL", "--connect-timeout", "8", "--speed-limit", "1", "--speed-time", "3", "-m", str(int(min(60, kalan)) or 1), "-o", yol, "-w", "%{http_code}", adres], capture_output=True, text=True)
        if r.returncode == 0 and not r.stdout.startswith("5"):
            return int(r.stdout), yanitsiz
        yanitsiz += 1
    return 0, yanitsiz


def gazete(klasor, bas, t):
    """bas gününden bugüne kadar çıkan sayılar, mükerrerler dahil. Dönen: (kararlar, süresinde alınamayanlar). İlgili karar yoksa ilk liste boştur.
    Alınamayan sayı veya belge sessizce geçilmez: adı "hata" alanına yazılır"""
    basla, bitis, eksik, notlar, belirsiz, yanitsiz, adlar = time.monotonic(), time.monotonic() + RG_SURE, [], [], [], [0], ayar("adlar")
    kilit = threading.Lock()  # eksik, notlar, belirsiz ve yanitsiz'ı RG_AYNI_ANDA iş parçacığı birlikte günceller

    def al(adres, yol):
        kod, y = gazete_al(adres, yol, bitis)
        with kilit:
            yanitsiz[0] += y
        return kod

    def sayi(anahtar):
        """Bir günün asıl veya mükerrer sayısının başlıkları, sayı çıkmadıysa boş"""
        gun, ek = anahtar
        yol, ad = f"{t}/rg-{gun}{ek}", f"{gun.day} {AYLAR[gun.month - 1]}"
        kod = al(GAZETE.format(gun, ek), yol)
        liste = fihrist(coz(yol)) if kod == 200 else []
        gununki = [{**x, "gun": gun} for x in liste if x["dosya"].startswith(f"{gun:%Y%m%d}")]
        if kod == 404 or liste and not gununki:  # 1 Ocak'ta sayı çıkmaz, sayfada yalnız eski tarihli bir bağlantı durur
            if not ek:
                with kilit:
                    notlar.append(f"{ad}: sayı yok")
        elif not gununki:  # yanıt yok veya sayfa okunamadı: çıkmamış sayılmaz
            yok = f"{ad} {'mükerrer sayısı' if ek else 'fihristi'}"
            with kilit:
                if yok not in eksik:
                    eksik.append(yok)
        return gununki

    def secilir(x):
        if gecen_adlar(x["baslik"], adlar) or cumhurbaskanligi(x):  # başlığında şirket adı olan belge hiçbir süzgeçte elenmez
            return True
        if re.search(BOLUM_ATLA, kucuk(x["bolum"])) or re.search(BASLIK_ATLA, kucuk(x["baslik"])):
            return False
        if re.search(r"cumhurbaşkan|genelge", kucuk(x["bolum"])) and not kurum_bul(x["baslik"]):  # başlığına göre seçilir: içinde kurum adı yazmaz, açmanın yararı yok
            with kilit:
                belirsiz.append(x["baslik"][:90])
            return False
        return bool(kurum_bul(x["baslik"]) or re.search(ILGILI, kucuk(x["baslik"])) or not re.search(BASKA, kucuk(x["baslik"])))

    def isle(x):
        """Belgeyi indirir ve okur. Dönen: karar, ilgisizse veya alınamadıysa None"""
        ad, kurum = x["dosya"].rsplit(".", 1)[0], kurumu(x) or ("Başlığında şirket adı" if gecen_adlar(x["baslik"], adlar) else "")
        url, yol, on = GAZETE.format(x["gun"], "").rsplit("/", 1)[0] + "/" + x["dosya"], f"{t}/{ad}.{x['dosya'].rsplit('.', 1)[1].lower()[:3]}", os.path.join(klasor, "rg-" + ad)
        ortak = {"tarih": x["gun"].isoformat(), "kurum": kurum, "baslik": x["baslik"], "url": url}
        if os.path.exists(on + ".json"):  # aynı KLASÖR ile yeniden çalıştırıldı: okunmuş belge bir daha inmez, süre kalanlara yeter
            return json.loads(oku(on + ".json"))
        sakla = lambda sonuc: (open(on + ".json", "w", encoding="utf-8").write(json.dumps(sonuc, ensure_ascii=False)), sonuc)[1]
        indi = al(url, yol) == 200 and (not yol.endswith(".pdf") or b"%%EOF" in open(yol, "rb").read()[-2048:])  # yarım inen PDF'in sonu yoktur
        metin, sayfa, taranmis = belge(yol, on, bool(kurum)) if indi else ("", 0, [])
        if not sayfa:  # inmedi, yarım veya bozuk indi: saklanmaz, aynı KLASÖR ile ikinci çalıştırmada yeniden iner
            with kilit:
                eksik.append(f"{x['gun'].day} {AYLAR[x['gun'].month - 1]}, {x['baslik'][:80]}")
            return {**ortak, "sayfa": 0, "metin": None} if kurum else None  # karar bilinir, metni okunamadı: başlığından fazlası yazılmaz
        icinde = kurum_bul(veren(metin))  # belgenin kendi "... Kurumundan:" satırı başlıktaki sözden güvenilirdir: çek tebliğinin başlığında banka geçer, çıkaran TCMB'dir
        ortak["kurum"] = icinde if icinde and (not kurum or kurum in dict(KURUM)) else kurum
        if not ortak["kurum"]:
            if (taranmis and not veren(metin)) or "cumhurbaşkanlığ" in kucuk(veren(metin)):
                with kilit:
                    belirsiz.append(x["baslik"][:90])
            return sakla(None)
        if taranmis and not kurum:  # kurumu ancak açılınca anlaşıldı: resim sayfaları şimdi okunur
            metin = belge(yol, on, True)[0]
        open(on + ".txt", "w", encoding="utf-8").write(metin + "\n")
        if taranmis:
            ortak["taranmis"] = (f"{len(taranmis)} sayfa taranmış resimdir, metni makine okudu" + (", yalnız ilk 3 sayfası" if metin.count("=== sayfa ") < sayfa else "") + f". Yazacağın sayıyı {on}-sNN.png resminden doğrula")
        return sakla({**ortak, "sayfa": sayfa, "metin": on + ".txt"})

    ilk, gunler = dt.date.fromisoformat(bas), []
    while ilk + dt.timedelta(len(gunler)) <= bugun():
        gunler.append(ilk + dt.timedelta(len(gunler)))
    with concurrent.futures.ThreadPoolExecutor(RG_AYNI_ANDA) as havuz:
        ilkler = [(g, ek) for g in gunler for ek in ("", "M1")]
        sayilar = dict(zip(ilkler, havuz.map(sayi, ilkler)))
        diger = [(g, f"M{i}") for g in gunler if sayilar[g, "M1"] for i in range(2, 9)]  # ikinci ve sonraki mükerrerler yalnız birincisi çıktıysa sorulur
        sayilar.update(zip(diger, havuz.map(sayi, diger)))
        hepsi = [x for k in sorted(sayilar) for x in sayilar[k]]
        secilen = [x for x in hepsi if secilir(x)]
        # Yılbaşında bir günde yüzden çok belge çıkar: süre yetmezse kurumu başlığından belli olanlar inmiş olsun, önce EPDK ve Cumhurbaşkanlığı'nınkiler
        onem = lambda i: -1 if gecen_adlar(secilen[i]["baslik"], adlar) else ["EPDK", "Cumhurbaşkanlığı", *(ad for ad, _ in KURUM[1:])].index(k) if (k := kurumu(secilen[i])) else 9
        islenen = sorted(range(len(secilen)), key=onem)
        sonuc = [x for _, x in sorted(zip(islenen, havuz.map(isle, [secilen[i] for i in islenen])), key=lambda z: z[0]) if x]
    gunluk.append(f"Resmî Gazete {gunler[0].day} {AYLAR[gunler[0].month - 1]} - {gunler[-1].day} {AYLAR[gunler[-1].month - 1]}: {len(hepsi)} başlık, {len(secilen)} belge açıldı, {len(sonuc)} ilgili karar; "
                  f"{yanitsiz[0]} istek yanıtsız kalıp yinelendi, {time.monotonic() - basla:.0f} sn" + "".join("; " + n for n in notlar))
    if belirsiz:
        gunluk.append("Resmî Gazete'de konusu ilgili görünmeyen Cumhurbaşkanlığı belgeleri ve kurumu okunamayan taranmış belgeler (haber yazılmaz): " + "; ".join(belirsiz))
    return sonuc, eksik


class Govde(HTMLParser):
    """Haberin metni: itemprop="articleBody" kutusu, betikler hariç. hepsi=True ise sayfanın bütün metni"""
    def __init__(self, hepsi=False):
        super().__init__()
        self.derin, self.atla, self.parca, self.an, self.hepsi = int(hepsi), 0, [], "", hepsi

    def handle_starttag(self, ad, oz):
        oz = dict(oz)
        if oz.get("itemprop") == "datePublished" and not self.an:
            self.an = oz.get("content", "")
        if ad == "div" and not self.hepsi:
            self.derin = self.derin + 1 if self.derin else int(oz.get("itemprop") == "articleBody")
        elif ad in ("script", "style", "title"):
            self.atla += 1
        elif self.derin and ad in ("p", "br", "li", "tr", "h2", "h3", "div"):
            self.parca.append("\n")
        elif self.derin and ad == "td":
            self.parca.append("   ")

    def handle_endtag(self, ad):
        if ad == "div" and self.derin and not self.hepsi:
            self.derin -= 1
        elif ad in ("script", "style", "title"):
            self.atla = max(0, self.atla - 1)

    def handle_data(self, metin):
        if self.derin and not self.atla:
            self.parca.append(metin)


def haber(adres, t, dosya="h"):
    if not adres.startswith(ENERJI):
        raise ValueError("yalnız " + ENERJI + " adresleri açılır")
    if not indir(adres, f"{t}/{dosya}"):
        raise ValueError("haber açılamadı")
    sayfa, g = oku(f"{t}/{dosya}"), Govde()
    g.feed(sayfa)
    metin = re.sub(r"\n\s*\n+", "\n", "".join(g.parca)).strip()
    if len(metin) < 100 or not g.an:
        raise ValueError("haberin metni veya saati bulunamadı")
    b = re.search(r'<meta property="og:title" content="([^"]*)"', sayfa)
    return {"baslik": html.unescape(b.group(1)).strip() if b else "", "an": g.an[:16].replace("T", " "), "metin": metin, "url": adres}


def adi_gecenler(cikti, t):
    """Şirket adlarının geçtiği yerler. SPK ve Resmî Gazete'de belgenin tamamına, Enerji Günlüğü'nde haberlerin tam metnine bakılır.
    Bugün yayımlanmış bülten varsa yalnız ondan sonra çıkan enerji haberleri açılır, öncekilere o çalışmada bakılmıştır"""
    adlar, sonuc = ayar("adlar"), []
    for kaynak, liste in (("SPK", cikti["spk"]), ("Resmî Gazete", cikti["gazete"])):
        for b in liste if adlar else []:
            sayfalar = re.split(r"^=== sayfa (\d+).*===$", oku(b["metin"]) if b["metin"] else "", flags=re.M)
            for i in range(1, len(sayfalar), 2) if len(sayfalar) > 2 else []:
                if a := gecen_adlar(sayfalar[i + 1], adlar):
                    sonuc.append({"kaynak": kaynak, "ad": a, "baslik": b.get("no") or b["baslik"], "url": f"{b['url']}#page={sayfalar[i]}", "metin": b["metin"]})
            if len(sayfalar) < 3 and (a := gecen_adlar(sayfalar[0], adlar)):
                sonuc.append({"kaynak": kaynak, "ad": a, "baslik": b.get("baslik", ""), "url": b["url"], "metin": b["metin"]})
    try:
        at = dt.datetime.fromisoformat(json.loads(oku(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")))["at"].replace("Z", "+00:00")).astimezone(IST)
    except (OSError, ValueError, KeyError):
        at = dt.datetime.min.replace(tzinfo=IST)
    bakilacak = [h for h in cikti["enerji"] if adlar and (at.date() < bugun() or h["an"] >= (at - dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M"))][:45]
    once, okunan = len(gunluk), 0

    def bir(i_h):
        i, h = i_h
        try:
            return haber(h["url"], t, f"h{i}")["metin"]
        except (ValueError, OSError):
            return None
    with concurrent.futures.ThreadPoolExecutor(4) as havuz:
        for h, metin in zip(bakilacak, havuz.map(bir, enumerate(bakilacak))):
            okunan += metin is not None
            if a := gecen_adlar(" ".join((h["baslik"], h["ozet"], metin or "")), adlar):
                sonuc.append({"kaynak": "Enerji Günlüğü", "ad": a, "baslik": h["baslik"], "url": h["url"], "an": h["an"]})
    del gunluk[once:]
    gunluk.append(f"Şirket adı arandı ({', '.join(adlar) or 'ad yok'}): {len(cikti['spk'])} SPK bülteni, {len(cikti['gazete'])} Resmî Gazete belgesi, {okunan}/{len(bakilacak)} enerji haberi; {len(sonuc)} yerde geçti")
    return sonuc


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
            cikti = {"bas": bas, "adiGecen": [], "gazete": [], "spk": [], "enerji": []}
            with concurrent.futures.ThreadPoolExecutor(1) as yan:  # Resmî Gazete yavaştır, diğerleriyle aynı anda iner
                rg = yan.submit(gazete, klasor, bas, t)

                def rg_sonucu():
                    liste, eksik = rg.result()
                    if eksik:
                        hata.append("Resmî Gazete'den alınamadı: " + "; ".join(eksik))
                    return liste
                for ad, is_ in (("spk", lambda: spk(klasor, bas, t)), ("enerji", lambda: enerji(bas, t)), ("gazete", rg_sonucu), ("adiGecen", lambda: adi_gecenler(cikti, t))):
                    try:
                        cikti[ad] = is_()
                    except Exception as e:
                        hata.append(str(e)[:300])
    print(json.dumps({"hata": "; ".join(hata) or None, **cikti, "gunluk": gunluk}, ensure_ascii=False, indent=1))
    sys.exit(1 if hata else 0)


if __name__ == "__main__":
    main()
