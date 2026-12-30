#!/usr/bin/env python3
"""GEÇİCİ, yalnız devamlilik-dene dalında: Gedik ve doviz.com bu makineden okunabiliyor mu?
Sitenin kendi programlarını (tahvil.py, gecmis.py) çalıştırır, her isteğin kodunu ve süresini ölçer, okunan değerleri sitedeki data.json ile karşılaştırır.
Yalnız kendisine verilen klasördeki geçici kopyaya yazar; repoya ve siteye hiçbir şey göndermez.
Kullanım: python3 ag-dene.py REPO_KLASÖRÜ [MAKİNE]     Çıkış kodu hep 0'dır, sonuç çıktıda yazar: başarısız çalışma alarm e-postasıyla karışmasın."""
import contextlib, io, json, os, re, sys, tempfile, time
from collections import Counter

REPO, MAKINE = os.path.abspath(sys.argv[1]), (sys.argv[2:] or ["yerel"])[0]
sys.argv = ["ag-dene"]  # tahvil.py ilk argümanı dosya adı sanmasın
sys.path.insert(0, REPO)
sys.dont_write_bytecode = True
import tahvil  # noqa: E402

asil, istekler = tahvil.indir, []


def olc(adres, dosya, sure=None):
    bas = time.monotonic()
    tamam = asil(adres, dosya, sure)
    saniye, boy = time.monotonic() - bas, os.path.getsize(dosya) if os.path.exists(dosya) else 0
    baslik = ""
    if not tamam and boy:  # engel sayfası mı: başlığı neyin engellediğini söyler
        with open(dosya, encoding="utf-8", errors="replace") as f:
            baslik = (re.search(r"<title[^>]*>\s*(.*?)\s*</title>", f.read(20000), re.S | re.I) or ["", ""])[1][:60]
    istekler.append({"adres": adres, "kod": tahvil.gunluk[-1].rsplit(" -> ", 1)[-1], "saniye": saniye, "kb": boy / 1024, "baslik": baslik})
    return tamam


tahvil.indir = olc  # gecmis.py aşağıda bunu alır
import gecmis  # noqa: E402


def calistir(program):
    """Programı olduğu gibi çalıştırır: (çıktısı, süresi)"""
    cikti, bas = io.StringIO(), time.monotonic()
    with contextlib.redirect_stdout(cikti), contextlib.suppress(SystemExit):
        program()
    return json.loads(cikti.getvalue()), time.monotonic() - bas


def kisa(adres):
    ad = re.sub(r"^https://|/tarihsel-veri$|\?.*$", "", adres)
    return ad if len(ad) < 62 else ad[:26] + "…" + ad[-34:]


with open(os.path.join(REPO, "data.json"), encoding="utf-8") as f:
    site = json.load(f)
sitede = {x["name"]: x.get("value", x.get("price")) for x in site["bonds"] + site["rates"] + site["markets"]}
satirlar = []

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

kodlar = Counter((re.sub(r"^https://([^/]+).*", r"\1", x["adres"]), x["kod"][:3]) for x in istekler)
satirlar.append("HTTP: " + ", ".join(f"{alan} {kod} x{kac}" for (alan, kod), kac in sorted(kodlar.items())))
satirlar.append(f"En yavaş istek: {max(x['saniye'] for x in istekler):.1f} sn")
satirlar.append(f"SONUÇ: programla okunan 10 değerin {ayni_t + len(dovizden) - len(farkli)} tanesi sitedekiyle aynı")

print(f"=== Makine {MAKINE}, {time.strftime('%d.%m.%Y %H:%M', time.gmtime(time.time() + 3 * 3600))} İstanbul, site verisi {site['at']}")
print(*satirlar, sep="\n")
print("\nİstekler (kod, saniye, KB, adres)")
for x in istekler:
    print(f"  {x['kod'][:60]:<4} {x['saniye']:5.1f} {x['kb']:7.0f}  {kisa(x['adres'])}" + (f"  [{x['baslik']}]" if x["baslik"] else ""))
if os.environ.get("GITHUB_ACTIONS"):  # sonuç, çalışmanın sayfasında da görünsün
    print("::notice title=Makine " + MAKINE + "::" + "%0A".join(x.replace("%", "%25") for x in satirlar))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(f"### Makine {MAKINE}\n\n" + "".join(f"- {x}\n" for x in satirlar))
