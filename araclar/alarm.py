#!/usr/bin/env python3
"""Canlı sitedeki bülten güncel mi? Değilse çıkış kodu 1 olur, GitHub Actions "başarısız" der ve e-posta gider.
Kullanım: python3 araclar/alarm.py sabah|öğle [data.json adresi veya yolu]
sabah: bugünün bülteni sitede olmalı. öğle: buna ek olarak CDS ve tahvil fiyatları da son iş gününün kapanışı olmalı."""
import datetime as dt, json, os, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.dont_write_bytecode = True
from gecmis import bugun, onceki_gun, tahvil_tatili, tr_tatili  # noqa: E402


def oku(yer):
    if not yer.startswith("https://"):
        with open(yer, encoding="utf-8") as f:
            return json.load(f)
    for deneme in range(3):
        try:
            with urllib.request.urlopen(f"{yer}?t={int(time.time())}", timeout=30) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            hata = e
            time.sleep(20)
    raise SystemExit(f"::error::Site açılmadı: {hata}")


def sorunlar(d, vakit, bu):
    """bu: İstanbul'da bugünün tarihi"""
    son_gun, liste = onceki_gun(bu, tr_tatili), []
    if bugun(d["at"]) < bu:
        return [f"Bugünün bülteni sitede yok, son bülten {bugun(d['at']):%d.%m.%Y}"]
    if d["gun"] < son_gun:
        liste.append(f"Veri günü eski: {d['gun']}, beklenen {son_gun}")
    if vakit == "öğle":
        cds = next((r for r in d["rates"] if r["name"].startswith("CDS")), {"name": "", "value": "–"})
        # Türkiye'de tatil olan gün BMD notu çıkmaz: son notun taşıdığı gün, yani bir önceki iş günü yeterlidir
        cds_gunu = [son_gun] + ([onceki_gun(dt.date.fromisoformat(son_gun), tr_tatili)] if tr_tatili(bu) else [])
        if cds["value"] == "–" or cds["name"] not in [f"CDS {g[8:]}.{g[5:7]}" for g in cds_gunu]:
            liste.append(f"CDS eski veya boş: {cds['name']} {cds['value']}, beklenen gün {cds_gunu[-1]}")
        # Bu sabah çıkan Gedik bülteni son iş gününün (son_gun) kapanışını taşır. Türkiye'de tatil olan gün bülten çıkmaz, eldeki son bülten yeterlidir.
        # Londra'nın kapalı olduğu günün fiyatı beklenmez
        tahvil = onceki_gun(dt.date.fromisoformat(son_gun) if tr_tatili(bu) else bu, tahvil_tatili)
        if d["bultenGunu"] < tahvil or not all(b["price"] for b in d["bonds"]):
            liste.append(f"Tahvil fiyatları eski veya boş: eldeki {d['bultenGunu']} kapanışı, beklenen {tahvil}. Gedik bülteni gelmemiş olabilir")
    return liste


if __name__ == "__main__":
    sahip, _, repo = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    yer = sys.argv[2] if len(sys.argv) > 2 else f"https://{sahip}.github.io/{repo}/data.json"
    s = sorunlar(oku(yer), sys.argv[1], bugun())
    for x in s:
        print("::error::" + x)
    print("Alarm var" if s else "Bülten güncel")
    sys.exit(1 if s else 0)
