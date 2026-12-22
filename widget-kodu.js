// Günlük Bülten widget'ının tasarımı. Telefondaki kısa kod bu dosyayı siteden okur.
// Buradaki bir değişiklik telefona kendiliğinden ulaşır.
async function bulten(veri, boy, site) {
  const SAAT = 3600000, GUN = 24 * SAAT, iki = n => String(n).padStart(2, "0"), ist = t => new Date(t + 3 * SAAT); // İstanbul: UTC+3
  const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  const renk = (a, k, ao = 1, ko = 1) => Color.dynamic(new Color(a, ao), new Color(k, ko));
  const ZEMIN = renk("#FFFFFF", "#141B26"), YAZI = renk("#14233A", "#EDF2F9"), GRI = renk("#14233A", "#EDF2F9", 0.72, 0.7), CIZGI = renk("#14233A", "#EDF2F9", 0.15, 0.18);
  const ARTIS = renk("#1B7A35", "#5BD67E"), DUSUS = renk("#C22A2A", "#FF8A80");
  const yazi = v => (typeof v === "string" ? v.trim() : ""), liste = v => (Array.isArray(v) ? v.filter(x => x && typeof x === "object") : []);
  const d = veri || {}, tahviller = liste(d.bonds).slice(0, 3), faizler = liste(d.rates).slice(0, 5), haberler = liste(d.news), piyasalar = liste(d.markets).slice(0, 5);
  const at = Date.parse(d.at) || 0, simdi = Date.now(), gunu = t => ist(t).toISOString().slice(0, 10);

  // Son beklenen sabah: hafta içi 08:30'dan sonra o günün verisi gelmiş olmalı
  let beklenen = ist(simdi);
  if (beklenen.getUTCHours() * 60 + beklenen.getUTCMinutes() < 510) beklenen = new Date(+beklenen - GUN);
  while ([0, 6].includes(beklenen.getUTCDay())) beklenen = new Date(+beklenen - GUN);
  const eski = gunu(at) < beklenen.toISOString().slice(0, 10);

  const w = new ListWidget();
  w.backgroundColor = ZEMIN;
  w.url = site;
  // iOS'tan en erken yenileme isteği: sabah 07:45-10:00 arası ve veri eskiyken 15 dakika, diğer saatlerde 1 saat
  const dk = ist(simdi).getUTCHours() * 60 + ist(simdi).getUTCMinutes(), haftaIci = ![0, 6].includes(ist(simdi).getUTCDay());
  const bekliyor = eski || (haftaIci && dk >= 465 && dk < 600 && gunu(at) !== gunu(simdi));
  w.refreshAfterDate = new Date(simdi + (bekliyor ? 15 : 60) * 60000);

  const koy = (yer, metin, punto, kalin, r = YAZI, kucul = 0.8) => {
    const t = yer.addText(String(metin));
    t.font = kalin ? Font.semiboldSystemFont(punto) : Font.regularSystemFont(punto);
    t.textColor = r; t.lineLimit = 1; t.minimumScaleFactor = kucul;
    return t;
  };
  const kutu = (yer, en, yuk, dikey) => {
    const s = yer.addStack();
    s.size = new Size(en, yuk);
    if (dikey) s.layoutVertically(); else s.layoutHorizontally();
    return s;
  };
  const satir = (yer, en, yuk) => { const s = kutu(yer, en, yuk); s.centerAlignContent(); return s; };
  const kisa = v => { const n = Number(v.replace(/\./g, "").replace(",", ".")); return v.length > 6 && n ? String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ".") : v; };
  const degisim = (yer, r, en) => {
    const s = satir(yer, en, 16), c = yazi(r.change).replace(" bp", ""), yon = c && (r.dir === "up" || r.dir === "down") ? r.dir : "", rk = yon === "up" ? ARTIS : yon === "down" ? DUSUS : GRI;
    koy(s, c || "–", 13, false, rk);
    if (yon) {
      s.addSpacer(3);
      const i = s.addImage(SFSymbol.named(yon === "up" ? "arrowtriangle.up.fill" : "arrowtriangle.down.fill").image);
      i.imageSize = new Size(8, 8); i.tintColor = rk;
    }
    s.addSpacer();
  };
  const hucre = (yer, metin, punto, kalin, r, en, yuk) => { const s = satir(yer, en, yuk); koy(s, metin, punto, kalin, r); s.addSpacer(); };
  const tahvilSeridi = en => {
    const s = kutu(w, en, 36), k = Math.floor(en / 3);
    for (const b of tahviller) { const c = kutu(s, k, 36, true); hucre(c, yazi(b.name), 13, true, YAZI, k - 6, 17); c.addSpacer(2); hucre(c, yazi(b.price) || "Fiyat –", 13, false, GRI, k - 6, 17); }
    s.addSpacer();
  };
  const serit = (l, en) => {
    const s = kutu(w, en, 52), k = Math.floor(en / 5);
    for (const r of l) { const c = kutu(s, k, 52, true); hucre(c, yazi(r.name), 12, false, GRI, k - 3, 16); c.addSpacer(2); hucre(c, kisa(yazi(r.value)) || "–", 13, true, YAZI, k - 3, 16); c.addSpacer(2); degisim(c, r, k - 3); }
    s.addSpacer();
  };
  const cizgi = (en, bosluk = 5) => { w.addSpacer(bosluk); const s = kutu(w, en, 1); s.backgroundColor = CIZGI; s.addSpacer(); w.addSpacer(bosluk); };

  // Kilit Ekranı
  const ilk = faizler[0];
  if (boy === "accessoryInline") { w.addText(ilk ? yazi(ilk.name) + " " + yazi(ilk.value) : "Günlük Bülten"); return w; }
  if (boy === "accessoryCircular") {
    w.addAccessoryWidgetBackground = true;
    const a = w.addText(ilk ? yazi(ilk.name) : "Bülten"), b = w.addText(ilk ? yazi(ilk.value).replace("%", "") : "–");
    a.font = Font.regularSystemFont(10); b.font = Font.semiboldSystemFont(16);
    for (const t of [a, b]) { t.centerAlignText(); t.lineLimit = 1; t.minimumScaleFactor = 0.6; }
    return w;
  }
  if (boy === "accessoryRectangular") {
    tahviller.forEach((b, i) => { const t = w.addText(yazi(b.name) + " " + (yazi(b.price) || "–")); t.font = i ? Font.regularSystemFont(14) : Font.semiboldSystemFont(14); t.lineLimit = 1; t.minimumScaleFactor = 0.7; });
    return w;
  }

  // Ekran yüksekliğine göre widget ölçüsü (Apple'ın tablosu): [ekran, küçük, orta ve büyük boyun eni, büyük boyun yüksekliği]
  const OLCU = [[956, 170, 364, 382], [932, 170, 364, 382], [926, 170, 364, 382], [912, 170, 364, 382], [896, 169, 360, 379], [874, 162, 342, 358], [852, 158, 338, 354], [844, 158, 338, 354], [812, 155, 329, 345], [736, 157, 348, 351], [667, 148, 321, 324], [568, 141, 292, 311]];
  const e = Device.screenSize(), boyu = Math.max(e.width, e.height), [, kucuk, genis, yuksek] = OLCU.find(o => o[0] <= boyu) || OLCU[OLCU.length - 1];
  const IC = 16, basTarih = at ? ist(at).getUTCDate() + " " + AYLAR[ist(at).getUTCMonth()] : "", saat = at ? iki(ist(at).getUTCHours()) + ":" + iki(ist(at).getUTCMinutes()) : "";
  w.setPadding(IC, IC, IC, IC);

  if (boy === "small") {
    const en = kucuk - 2 * IC, bas = satir(w, en, 18);
    koy(bas, basTarih || "Bülten", 13, true); bas.addSpacer(); koy(bas, eski ? "Eski" : saat, 11, false, eski ? DUSUS : GRI);
    cizgi(en, 4);
    for (const b of tahviller) { w.addSpacer(); const s = satir(w, en, 20); koy(s, yazi(b.name).replace(/ (Elektrik|Yen\.)$/, ""), 13, false, GRI); s.addSpacer(); koy(s, yazi(b.price) || "–", 15, true); }
    return w;
  }

  const en = genis - 2 * IC;
  tahvilSeridi(en); cizgi(en); serit(faizler, en);
  if (boy === "medium") { w.addSpacer(); return w; }
  cizgi(en);

  const BAS = 22, alan = yuksek - 2 * IC - 36 - 52 - 52 - 3 * 11, sayi = Math.max(2, Math.min(4, Math.floor((alan - BAS) / 36))), pay = Math.floor((alan - BAS) / sayi);
  const orta = kutu(w, en, alan, true), bas = satir(orta, en, BAS);
  koy(bas, basTarih + " haberleri", 15, true); bas.addSpacer(8); bas.addSpacer();
  koy(bas, eski ? "Güncel değil" : "Güncelleme " + saat, 11, false, eski ? DUSUS : GRI);
  if (!haberler.length) { orta.addSpacer(6); hucre(orta, "Yeni haber yok", 13, false, GRI, en, 18); }
  for (const n of haberler.slice(0, sayi)) {
    const s = kutu(orta, en, pay, true);
    s.addSpacer();
    hucre(s, yazi(n.title), 13, true, YAZI, en, 16);
    const alt = satir(s, en, 16); koy(alt, yazi(n.note), 12, false, GRI, 0.9); alt.addSpacer();
    s.addSpacer();
    if (/^https:\/\//.test(n.url || "")) s.url = n.url;
  }
  orta.addSpacer();
  cizgi(en); serit(piyasalar, en);
  return w;
}
