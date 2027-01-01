#!/usr/bin/env python3
"""GEÇİCİ, yalnız devamlilik-dene dalında: Gedik, doviz.com, SPK, Enerji Günlüğü ve Resmî Gazete bu makineden okunabiliyor mu?
Sitenin kendi programlarını (tahvil.py, gecmis.py, haber.py) çalıştırır, her isteğin kodunu ve süresini ölçer, okunan değerleri sitedeki data.json ile karşılaştırır.
Yalnız kendisine verilen klasördeki geçici kopyaya yazar; repoya ve siteye hiçbir şey göndermez.
Kullanım: python3 ag-dene.py REPO_KLASÖRÜ [MAKİNE]     Çıkış kodu hep 0'dır, sonuç çıktıda yazar: başarısız çalışma alarm e-postasıyla karışmasın."""
import contextlib, io, json, os, re, sys, tempfile, threading, time
from collections import Counter

REPO, MAKINE = os.path.abspath(sys.argv[1]), (sys.argv[2:] or ["yerel"])[0]
sys.argv = ["ag-dene"]  # tahvil.py ilk argümanı dosya adı sanmasın
sys.path.insert(0, REPO)
sys.dont_write_bytecode = True
import tahvil  # noqa: E402

with open(os.path.join(REPO, "data.json"), encoding="utf-8") as f:
    site = json.load(f)
SURE = 510  # saniye. GitHub işi 10 dakikada keser; program ondan önce kendisi biter, eldekini ve hangi yanıtı beklediğini yazar
asil, istekler, satirlar, bekleyen, bir_kez = tahvil.indir, [], [], {}, threading.Lock()


def kisa(adres):
    ad = re.sub(r"^https://|/tarihsel-veri$|\?.*$", "", adres)
    return ad if len(ad) < 62 else ad[:26] + "…" + ad[-34:]


def yaz(x):
    """Her istek bittiği anda günlüğe düşer: kod, saniye, KB, adres"""
    print(f"  {x['kod'][:60]:<4} {x['saniye']:5.1f} {x['kb']:7.0f}  {kisa(x['adres'])}" + (f"  [{x['baslik']}]" if x["baslik"] else ""), file=sys.__stdout__, flush=True)


def bitir():
    bir_kez.acquire()  # bırakılmaz: olağan bitiş ile sürenin dolması çakışırsa sonuç bir kez yazılır
    print(f"\n=== Makine {MAKINE}, {time.strftime('%d.%m.%Y %H:%M', time.gmtime(time.time() + 3 * 3600))} İstanbul, site verisi {site['at']}", *satirlar, sep="\n", file=sys.__stdout__, flush=True)
    if os.environ.get("GITHUB_ACTIONS"):  # sonuç, çalışmanın sayfasında da görünsün
        print("::notice title=Makine " + MAKINE + "::" + "%0A".join(x.replace("%", "%25") for x in satirlar), file=sys.__stdout__, flush=True)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"### Makine {MAKINE}\n\n" + "".join(f"- {x}\n" for x in satirlar))


def dolunca():
    simdi = time.monotonic()
    satirlar.append(f"SÜRE DOLDU, {SURE} saniyede bitmedi. Yanıtı beklenen: " + (", ".join(f"{kisa(a)} ({simdi - b:.0f} sn)" for a, b in sorted(list(bekleyen.items()), key=lambda z: z[1])[:5]) or "yok"))
    satirlar.append("SONUÇ: yarım kaldı")
    bitir()
    os._exit(0)


def olc(adres, dosya, sure=None):
    bas = bekleyen[adres] = time.monotonic()
    tamam = asil(adres, dosya, sure)
    bekleyen.pop(adres, None)
    saniye, boy = time.monotonic() - bas, os.path.getsize(dosya) if os.path.exists(dosya) else 0
    baslik = ""
    if not tamam and boy:  # engel sayfası mı: başlığı neyin engellediğini söyler
        with open(dosya, encoding="utf-8", errors="replace") as f:
            baslik = (re.search(r"<title[^>]*>\s*(.*?)\s*</title>", f.read(20000), re.S | re.I) or ["", ""])[1][:60]
    istekler.append({"adres": adres, "kod": next((x for x in reversed(tahvil.gunluk) if x.startswith(adres + " -> ")), "-> ?").rsplit("-> ", 1)[-1], "saniye": saniye, "kb": boy / 1024, "baslik": baslik})
    yaz(istekler[-1])
    return tamam


tahvil.indir = olc  # gecmis.py aşağıda bunu alır
import gecmis  # noqa: E402


def calistir(program):
    """Programı olduğu gibi çalıştırır: (çıktısı, süresi)"""
    cikti, bas = io.StringIO(), time.monotonic()
    with contextlib.redirect_stdout(cikti), contextlib.suppress(SystemExit):
        program()
    return json.loads(cikti.getvalue()), time.monotonic() - bas


saat = threading.Timer(SURE, dolunca)
saat.daemon = True
saat.start()
print("İstekler (kod, saniye, KB, adres)", flush=True)
sitede = {x["name"]: x.get("value", x.get("price")) for x in site["bonds"] + site["rates"] + site["markets"]}

# 1. Tahviller: iki liste sayfası, ana sayfa ve PDF
t, sure = calistir(tahvil.main)
sayfalar = [x for x in tahvil.gunluk if x.startswith("liste ")]
tahviller = {b["name"]: b["price"] for b in t.get("bonds", [])}
ayni_t = sum(sitede.get(ad) == v for ad, v in tahviller.items())
satirlar.append(f"Gedik tahvil: {len(tahviller)}/3 okundu, {ayni_t} tanesi sitedekiyle aynı, bülten {t.get('yayin')}, kapanış {t.get('bultenGunu')} (sitede {site['bultenGunu']}), {sure:.0f} sn" + (f", HATA {t['hata']}" if t["hata"] else ""))
satirlar.append("Gedik sayfaları: " + "; ".join(sayfalar or ["hiçbiri açılmadı"]))

# 2. doviz.com'un yedi değeri
tahvil.gunluk.clear()
d, sure = calistir(gecmis.oku)
dovizden = {ad: v for ad, v in (d.get("degerler") or {}).items() if "kaynak" not in v}
farkli = [f"{ad} {v['value']} (sitede {sitede.get(ad)})" for ad, v in dovizden.items() if sitede.get(ad) != v["value"]]
satirlar.append(f"doviz.com: {len(dovizden)}/7 okundu, {len(dovizden) - len(farkli)} tanesi sitedekiyle aynı, {sure:.0f} sn" + (f", FARKLI {', '.join(farkli)}" if farkli else "") + (f", OKUNAMAYAN {d['okunamayan']}" if d.get("okunamayan") else ""))

# 3. doviz.com kapalı olsaydı: aynı beş değer Gedik'in Günlük Bülten'inden
bu, seriler = gecmis.bugun(), gecmis.ac()[0]
aranan = {ad: gecmis.onceki_gun(bu, gecmis.TAKVIM.get(ad, gecmis.tr_tatili)) for ad in gecmis.YEDEK}
bas = time.monotonic()
with tempfile.TemporaryDirectory() as klasor:
    yedek, aciklama = gecmis.yedekten_oku(aranan, seriler, bu, klasor)
satirlar.append(f"Gedik Günlük Bülten yedeği: {len(yedek)}/5 okundu, {time.monotonic() - bas:.0f} sn. {aciklama}. " + ", ".join(f"{ad} {v['value']} (sitede {sitede.get(ad)})" for ad, v in yedek.items()))

# 4. Haberlerin üç kaynağı: sitenin haber programı olduğu gibi çalışır, sonra sitedeki haberlerin kendi belgeleri birer kez açılır. Haberin kendisi yazılmaz
import haber  # noqa: E402  (tahvil.indir yukarıda değişti, haber.py de ölçülen indirmeyi alır)
asil_gazete, gazete = haber.gazete_al, []


def olc_gazete(adres, yol, bitis):
    """Resmî Gazete'nin sitesi isteklerin bir kısmını hiç yanıtlamaz, haber.py yineler: her adresin son kodu ve yanıtsız kalan istek sayısı.
    Programın süresi dolunca kalan adreslere istek gönderilmez: onlar "sırası gelmedi"dir, yanıtsız sayılmaz"""
    bas = bekleyen[adres] = time.monotonic()
    kod, yanitsiz = asil_gazete(adres, yol, bitis)
    bekleyen.pop(adres, None)
    x = {"adres": adres, "kod": str(kod or ("yanıt yok" if yanitsiz else "sırası gelmedi")), "saniye": time.monotonic() - bas, "kb": os.path.getsize(yol) / 1024 if kod == 200 and os.path.exists(yol) else 0, "baslik": f"{yanitsiz} yanıtsız" if yanitsiz else "", "yanitsiz": yanitsiz}
    gazete.append(x)
    if kod or yanitsiz:
        yaz(x)
    return kod, yanitsiz


haber.gazete_al = olc_gazete
tahvil.gunluk.clear()
with tempfile.TemporaryDirectory() as klasor:
    sys.argv = ["ag-dene", klasor]
    h, sure = calistir(haber.main)
    yanitli, kalan = [x for x in gazete if x["kod"] in ("200", "404")], sum(x["kod"] == "sırası gelmedi" for x in gazete)  # 404: o gün sayı veya mükerrer çıkmamış
    gazete_satiri = f"denenen {len(gazete) - kalan} adresin {len(yanitli)} tanesi yanıt verdi, " + (f"{kalan} adrese süre yetmedi, " if kalan else "") + f"{sum(x['yanitsiz'] for x in gazete)} istek yanıtsız kaldı, {sure:.0f} sn"
    gazete_tam = len(yanitli) >= 0.9 * len(gazete)
    belgeler = {"SPK": [0, 0], "Enerji Günlüğü": [0, 0], "Resmî Gazete": [0, 0]}
    for adres in dict.fromkeys(n["url"].split("#")[0] for n in site["news"]):
        ad = "SPK" if "//spk.gov.tr/" in adres else "Enerji Günlüğü" if ".enerjigunlugu.net/" in adres else "Resmî Gazete" if ".resmigazete.gov.tr/" in adres else None
        if ad:
            belgeler[ad][1] += 1
            belgeler[ad][0] += haber.gazete_al(adres, klasor + "/belge", time.monotonic() + 30)[0] == 200 if ad == "Resmî Gazete" else tahvil.indir(adres, klasor + "/belge")
sitedeki = {ad: f"sitedeki {n} belgenin {k} tanesi açıldı" if n else "sitede bu kaynaktan haber yok" for ad, (k, n) in belgeler.items()}
satirlar.append(f"SPK: {len(h.get('spk') or [])} bülten okundu ({', '.join(b['no'] for b in h.get('spk') or []) or 'yok'}), {sitedeki['SPK']}")
satirlar.append(f"Enerji Günlüğü: {len(h.get('enerji') or [])} haber listelendi, {sitedeki['Enerji Günlüğü']}")
satirlar.append(f"Resmî Gazete: {gazete_satiri}; {sitedeki['Resmî Gazete']}")
if h.get("hata"):
    satirlar.append("Haber programının hata satırı: " + h["hata"][:300])
tam = {"SPK": bool(h.get("spk")), "Enerji Günlüğü": bool(h.get("enerji")), "Resmî Gazete": gazete_tam}
acik = {ad: "açık" if tam[ad] and k == n else "KISMEN açık" if tam[ad] or k or ad == "Resmî Gazete" and any(x["kod"] == "200" for x in gazete) else "AÇILMADI" for ad, (k, n) in belgeler.items()}

kodlar = Counter((re.sub(r"^https://([^/]+).*", r"\1", x["adres"]), x["kod"][:3]) for x in istekler)
kodlar.update(("www.resmigazete.gov.tr", x["kod"]) for x in gazete)
satirlar.append("HTTP: " + ", ".join(f"{alan} {kod} x{kac}" for (alan, kod), kac in sorted(kodlar.items())))
satirlar.append(f"En yavaş istek: {max(x['saniye'] for x in istekler):.1f} sn")
satirlar.append(f"SONUÇ: programla okunan 10 değerin {ayni_t + len(dovizden) - len(farkli)} tanesi sitedekiyle aynı; haber kaynakları: " + ", ".join(f"{ad} {a}" for ad, a in acik.items()))

bitir()
