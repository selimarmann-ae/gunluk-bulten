// Günlük Bülten widget'ının tasarımı. Telefondaki kısa kod bu dosyayı siteden okur.
// Buradaki bir değişiklik telefona kendiliğinden ulaşır.
// Bir parça telefonda hata verirse bülten sade haliyle (grafik ve cümle olmadan) yine çizilir; hatanın adı başlıkta yazar, ekran görüntüsünden anlaşılır
async function bulten(veri, boy, site) {
  // Ana ekrandaki son dört çalışma telefona yazılır: başı, sonu, boyu, sonucu. Uygulamada açınca önizlemenin en altında görünür. Boy önemli:
  // telefonda birden çok bülten widget'ı olabilir, hepsi buraya yazar.
  // Kod sonuna kadar çalışmış ama ana ekran eski kalmışsa sorun kodda değil, çizimin ekrana gelmesindedir
  const fm = FileManager.local(), yol = fm.joinPath(fm.libraryDirectory(), "gunluk-bulten-iz"), iz = { bas: Date.now(), boy, ayar: args.widgetParameter || "" };
  const oncekiler = () => { try { return [].concat(fm.fileExists(yol) ? JSON.parse(fm.readString(yol)) : []).filter(z => z && z.bas && z.bas !== iz.bas); } catch (e) { return []; } };
  const not = ek => { if (config.runsInWidget) try { fm.writeString(yol, JSON.stringify([Object.assign(iz, ek), ...oncekiler()].slice(0, 4))); } catch (e) { console.error(e); } };
  const dene = async b => {
    try { return await ciz(veri, b, site, null, iz); } catch (e) { console.error(e); iz.hata = String(e.message || e).slice(0, 60); return ciz(veri, b, site, e, iz); }
  };
  // Uygulamada önizleme en uzun boyda açılır (iOS 27); widget'ın çizimi gerçek boyuyla denenmiş olur
  if (config.runsInApp && boy === "large") try {
    const w = await dene("extraLargePortrait");
    if (typeof w.presentExtraLargePortrait === "function") {
      const goster = async () => {
        try { await w.presentExtraLargePortrait(); } catch (e) { console.error(e); await (await dene("large")).presentLarge(); }
      };
      w.presentLarge = goster;
      if (w.presentLarge === goster) return w;
    }
  } catch (e) { console.error(e); }
  not({});
  const w = await dene(boy);
  not({ son: Date.now() });
  return w;
}
async function ciz(veri, boy, site, hata, iz) {
  const SAAT = 3600000, GUN = 24 * SAAT, iki = n => String(n).padStart(2, "0"), ist = t => new Date(t + 3 * SAAT); // İstanbul: UTC+3
  const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  // Apple'ın sistem renkleri. Yazıda koyu tonlar (okunaklılık), çizgide canlı tonlar kullanılır
  const renk = (a, k, ao = 1, ko = ao) => Color.dynamic(new Color(a, ao), new Color(k, ko));
  const ZEMIN = renk("#FFFFFF", "#1C1C1E"), YAZI = renk("#000000", "#FFFFFF"), GRI = renk("#6C6C70", "#98989F"), CIZGI = renk("#3C3C43", "#545458", 0.18, 0.6), SOLUK = renk("#3C3C43", "#EBEBF5", 0.3), MAVI = renk("#007AFF", "#0A84FF");
  const YAZI_RENGI = { up: renk("#1F7A36", "#30D158"), down: renk("#D70015", "#FF6961"), flat: GRI }, CIZGI_RENGI = { up: renk("#2DA44E", "#30D158"), down: renk("#FF3B30", "#FF453A"), flat: renk("#8E8E93", "#8E8E93"), notr: renk("#1C1C1E", "#F2F2F7") };
  const NOTR = ["TLREF", "USD 5Y", "TL 2Y", "TL 10Y", "CDS", "USD/TRY", "Brent", "Altın"]; // yükselmesi "iyi" olmayan değerler yeşil ve kırmızı kullanmaz, yönü ok söyler. Böylece alert renkleriyle çakışmaz: yeşil iyi, kırmızı kötü
  const yazi = v => (typeof v === "string" ? v.trim() : ""), liste = v => (Array.isArray(v) ? v.filter(x => x && typeof x === "object") : []);
  const d = veri || {}, tahviller = liste(d.bonds).slice(0, 3), faizler = liste(d.rates).slice(0, 5), haberler = liste(d.news), piyasalar = liste(d.markets).slice(0, 5);
  const at = Date.parse(d.at) || 0, simdi = Date.now(), gunu = t => ist(t).toISOString().slice(0, 10);

  // Son beklenen sabah: hafta içi 08:30'dan sonra o günün verisi gelmiş olmalı
  let beklenen = ist(simdi);
  if (beklenen.getUTCHours() * 60 + beklenen.getUTCMinutes() < 510) beklenen = new Date(+beklenen - GUN);
  while ([0, 6].includes(beklenen.getUTCDay())) beklenen = new Date(+beklenen - GUN);
  const eski = gunu(at) < beklenen.toISOString().slice(0, 10);

  // Grafiklerin geçmişi (gecmis.json). İnternet yoksa telefondaki son kopya; o da yoksa widget grafiksiz çizilir
  const fm = FileManager.local(), dosya = ad => fm.joinPath(fm.libraryDirectory(), "gunluk-bulten-" + ad);
  const oku = ad => { try { return fm.fileExists(dosya(ad)) ? fm.readString(dosya(ad)) : null; } catch (e) { return null; } }; // olmayan dosya: null
  let agVar = false;
  const oncekiAt = (() => { try { return Date.parse(JSON.parse(oku("veri")).at) || 0; } catch (e) { return 0; } })(); // telefonda saklanan son bülten (telefon-kodu.js yazar)
  const gecmis = hata ? null : await (async () => {
    const yol = dosya("gecmis"), coz = m => { const g = JSON.parse(m); if (!g.gunler.length || !g.seriler) throw 0; return g; };
    try {
      const r = new Request(site + "gecmis.json?t=" + simdi);
      r.timeoutInterval = 4;
      const m = await r.loadString(), g = coz(m);
      agVar = true;
      fm.writeString(yol, m);
      return g;
    } catch (e) { try { return coz(oku("gecmis")); } catch (e2) { return null; } }
  })();

  // gecmis.json'un ait olduğu bülten eldekinden yeniyse data.json inememiş demektir. data.json yenilendiyse gecmis.json inmese de siteye ulaşılmıştır
  const yarim = !!gecmis && [gecmis.cumle, gecmis.alertler].some(x => x && Date.parse(x.at) > at);
  agVar = (agVar || (!hata && !!oncekiAt && at > oncekiAt)) && !yarim;

  // Günün cümlesi ve tahvil getirileri. İkisi de yalnız bu bültene aitse gösterilir
  const cumle = gecmis && gecmis.cumle && gecmis.cumle.at === d.at ? [gecmis.cumle.metin, gecmis.cumle.not].map(yazi).filter(Boolean).join(" ") : "";
  const getiri = ad => { const v = gecmis && gecmis.getiriler && (gecmis.getiriler[ad] || [])[gecmis.gunler.indexOf(d.bultenGunu)]; return typeof v === "number" ? "%" + v.toFixed(2).replace(".", ",") : ""; };

  // Alert'ler. Sabah kuralla hesaplanır (gecmis.py, eşikler alert-ayar.json); burada yalnız çizilir. Sıra hazır gelir: önce red, sonra eşiğini en çok aşan.
  // Hesap bu bültene ait değilse veya bülten eskiyse alert gösterilmez, "alert yok" gibi de durmaz: not yazılır
  const hesap = !eski && gecmis && gecmis.alertler && gecmis.alertler.at === d.at ? gecmis.alertler : null;
  const alertler = liste(hesap && hesap.liste).filter(a => yazi(a.metin)), kontrolsuz = liste(hesap && hesap.kontrolsuz), alertli = alertler.length > 0;
  const alertOf = ad => alertler.find(a => a.metrik === ad), DOLU = { red: new Color("#D70015"), green: new Color("#1F7A36") }, BEYAZ = new Color("#FFFFFF");
  // "Kontrol edilemedi" notu, uzundan kısaya: yerine sığan ilki yazılır
  const notlar = (() => {
    if (!at) return [];
    if (!hesap) return ["Alert'ler kontrol edilemedi", "Alert kontrol edilemedi"];
    if (!kontrolsuz.length) return [];
    const adlar = kontrolsuz.map(x => yazi(x.metrik)), t = tahviller.map(b => yazi(b.name)), hepsi = t.length > 1 && t.every(x => adlar.includes(x)), n = kontrolsuz.length;
    const parcalar = farkli => [...(hepsi ? [t.length + " tahvil"] : []), ...kontrolsuz.filter(x => !hepsi || !t.includes(yazi(x.metrik))).map(x => yazi(x.metrik) + (farkli && x.fark ? " " + yazi(x.fark) : ""))].join(", ") + " kontrol edilemedi";
    return [parcalar(true), parcalar(false), ...(n > 1 ? [n + " metrik kontrol edilemedi", n + " kontrol edilemedi"] : [])];
  })();
  // Scriptable yazının enini ölçemez: harf enleri Inter ile ölçüldü, sonuç gerçeğinden biraz geniş çıkar
  const enOf = (metin, punto) => [...String(metin)].reduce((t, h) => t + (/[\s.,:'|ilıIj]/.test(h) ? 0.27 : /[ftr1()\/]/.test(h) ? 0.38 : /[mwMW%]/.test(h) ? 0.95 : /[A-ZÇĞİÖŞÜ+−]/.test(h) ? 0.68 : 0.61), 0) * punto;

  // Siteye son ulaşılan an. Bağlantı yoksa eskisi kalır; başlıkta yazar, oka basınca değiştiği için yenilendiği anlaşılır
  let bakis = agVar ? simdi : 0;
  try { if (agVar) fm.writeString(dosya("bakis"), String(simdi)); else bakis = Number(oku("bakis")) || 0; } catch (e) { console.error(e); }

  // Oka basıldı mı? iOS widget'ı istenen saatten önce kendiliğinden yenilemez: kod erken çalıştıysa biri istemiştir (args.widgetAction telefonda hep boş geliyor)
  const kayitYolu = dosya("istek-" + boy);
  let kayit = {}, mesaj = null;
  try { kayit = JSON.parse(oku("istek-" + boy)) || {}; } catch (e) { /* bozuk kayıt: ilk çizim gibi */ }
  if (!hata && config.runsInWidget && (args.widgetAction || simdi < kayit.istek - 3000)) {
    const kucukBoy = boy === "small", kayitAt = Date.parse(kayit.at) || 0, yeni = kayitAt && at > kayitAt, geri = at < kayitAt; // geri: sunucu eski kopya verdi
    mesaj = !agVar ? { m: kucukBoy ? "Ağ yok" : "Bağlantı yok", s: "wifi.slash", y: "flat" }
      : yeni ? { m: kucukBoy ? "Yeni" : "Yeni bülten", s: "checkmark", y: "up", yeni: true }
      : eski || geri ? { m: kucukBoy ? "Yeni yok" : "Yeni veri yok", s: "clock", y: "flat" }
      : { m: "Güncel", s: "checkmark", y: "up" };
    // Scriptable basınca kodu iki kez çalıştırabilir: birkaç saniye önceki "Yeni bülten" ikinci çalışmada "Güncel"e dönmesin
    if (mesaj.m === "Güncel" && kayit.mesaj && kayit.mesaj.yeni && simdi - kayit.an < 15000) mesaj = kayit.mesaj;
  }
  if (!hata) iz.sonuc = mesaj ? mesaj.m : agVar ? "tamam" : "ağ yok";

  const w = new ListWidget();
  w.backgroundColor = ZEMIN;
  w.url = site;
  // iOS'tan en erken yenileme isteği. iOS günde sınırlı sayıda yenileme verir, çoğu yeni verinin geldiği sabaha ayrılır (saatler İstanbul):
  // - bülten bekleniyorsa 15 dakika, 12:30'dan sonra ve hafta sonu 1 saat (o saatlerde görev çalışmaz)
  // - bugünün bülteni varsa saatte bir. Tahvil bülteni veya CDS eskiyse 09:45, 10:45 ve 11:45'te: görevin yayınları 40 geçe siteye çıkar
  // - 12:30'dan sonra 4 saatte bir. Gece ve hafta sonu bir sonraki iş günü 07:05'te
  const dk = ist(simdi).getUTCHours() * 60 + ist(simdi).getUTCMinutes(), haftaIci = ![0, 6].includes(ist(simdi).getUTCDay()), SABAH = 425, OGLEN = 750;
  const bekliyor = eski || yarim || (haftaIci && dk >= SABAH && dk < 600 && gunu(at) !== gunu(simdi));
  const cds = faizler.map(r => / (\d\d)\.(\d\d)$/.exec(yazi(r.name))).find(Boolean), eksik = yazi(d.bultenGunu) < gunu(simdi) || (!!cds && yazi(d.gun).slice(5) !== cds[2] + "-" + cds[1]);
  const sabah = (() => { let t = simdi - (dk - SABAH) * 60000 - simdi % 60000; if (t <= simdi) t += GUN; while ([0, 6].includes(ist(t).getUTCDay())) t += GUN; return t; })();
  const yayin = eksik && [585, 645, 705].find(t => t > dk + 2 && t - dk <= 60); // 09:45, 10:45, 11:45
  const ara = m => simdi + m * 60000;
  const istek = hata || (mesaj && !agVar) ? ara(15)
    : bekliyor ? ara(haftaIci && dk < OGLEN ? 15 : 60)
    : !haftaIci || dk < SABAH ? sabah
    : dk < OGLEN ? ara(yayin ? yayin - dk : 60)
    : ist(ara(240)).getUTCDay() === ist(simdi).getUTCDay() ? ara(240) : sabah;
  w.refreshAfterDate = new Date(istek);
  if (config.runsInWidget) try { fm.writeString(kayitYolu, JSON.stringify({ istek, at: d.at, mesaj, an: mesaj && mesaj === kayit.mesaj ? kayit.an : simdi })); } catch (e) { console.error(e); }

  // Yerleşim parçaları. Her kutunun ölçüsü bellidir, böylece hiçbir satır diğerini itmez
  const KALIN = { normal: "regularSystemFont", orta: "mediumSystemFont", yari: "semiboldSystemFont" };
  const koy = (yer, metin, punto, kalin = "normal", r = YAZI, kucul = 0.8) => {
    const t = yer.addText(String(metin));
    t.font = Font[KALIN[kalin]](punto); t.textColor = r; t.lineLimit = 1; t.minimumScaleFactor = kucul;
    return t;
  };
  const kutu = (yer, en, yuk, dikey) => { const s = yer.addStack(); s.size = new Size(en, yuk); s.spacing = 0; if (dikey) s.layoutVertically(); else { s.layoutHorizontally(); s.centerAlignContent(); } return s; };
  const hucre = (yer, en, yuk, metin, punto, kalin, r, sagda) => { const s = kutu(yer, en, yuk); if (sagda) s.addSpacer(); koy(s, metin, punto, kalin, r); if (!sagda) s.addSpacer(); };
  const cizgi = (en, bosluk) => { w.addSpacer(bosluk); const s = kutu(w, en, 1); s.backgroundColor = CIZGI; s.addSpacer(); w.addSpacer(bosluk); };
  const yonOf = r => (yazi(r.change) && (r.dir === "up" || r.dir === "down") ? r.dir : "flat");
  const etiketli = (yer, en, yuk, tur, sagda) => { // alert olan sayının arkasındaki dolu renk
    const s = kutu(yer, en, yuk); if (sagda) s.addSpacer();
    const e = s.addStack(), p = yuk > 15 ? 1 : 0; e.layoutHorizontally(); e.centerAlignContent(); e.setPadding(p, 3, p, 4); e.cornerRadius = 4; e.backgroundColor = DOLU[tur];
    if (!sagda) s.addSpacer();
    return e;
  };
  const degisim = (yer, en, yuk, metin, yon, punto, sagda, notr, uyari) => { // ok ve sayı
    if (uyari) {
      const e = etiketli(yer, en, yuk, uyari.tur, sagda);
      if (yon !== "flat") { const i = e.addImage(SFSymbol.named(yon === "up" ? "arrowtriangle.up.fill" : "arrowtriangle.down.fill").image); i.imageSize = new Size(7, 7); i.tintColor = BEYAZ; e.addSpacer(2); }
      koy(e, metin, Math.min(punto, (en - 25) / enOf(metin, 1)), "yari", BEYAZ); // "%13,29" dar sütunda da kesilmesin
      return;
    }
    const s = kutu(yer, en, yuk);
    if (sagda) s.addSpacer();
    if (yon !== "flat") {
      const i = s.addImage(SFSymbol.named(yon === "up" ? "arrowtriangle.up.fill" : "arrowtriangle.down.fill").image);
      i.imageSize = new Size(punto > 11 ? 8 : 7, punto > 11 ? 8 : 7); i.tintColor = notr ? GRI : YAZI_RENGI[yon];
      s.addSpacer(2);
    }
    koy(s, metin, punto, "orta", notr && yon !== "flat" ? YAZI : YAZI_RENGI[yon]);
    if (!sagda) s.addSpacer();
  };
  const kisa = v => { const n = Number(v.replace(/\./g, "").replace(",", ".")); return v.length > 6 && n ? String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ".") : v; };

  // Son günden geriye 7 gün ve 1 ay: [{ i, v }...]. İlk eleman dönemin başı: o tarihte geçerli olan son değer (tatilse bir önceki iş günü)
  const pencere = ad => {
    const s = gecmis && gecmis.seriler[ad];
    if (!Array.isArray(s)) return null;
    const n = s.map((v, i) => ({ i, v })).filter(x => typeof x.v === "number");
    if (n.length < 2) return null;
    const son = gecmis.gunler[n[n.length - 1].i], h = new Date(son), a = new Date(son), g = a.getUTCDate();
    h.setUTCDate(h.getUTCDate() - 7); a.setUTCMonth(a.getUTCMonth() - 1); if (a.getUTCDate() !== g) a.setUTCDate(0);
    const kes = t => { const k = n.filter(q => gecmis.gunler[q.i] <= t.toISOString().slice(0, 10)).length - 1; return n.slice(Math.max(0, Math.min(k, n.length - 2))); };
    return { hafta: kes(h), ay: kes(a) };
  };
  const kok = ad => ad.replace(/ \d\d\.\d\d$/, ""); // "CDS 21.12" > "CDS"
  const puan = l => { const f = l[l.length - 1].v - l[0].v, m = Math.round(Math.abs(f) * 100 + 1e-6) / 100; return { yon: !m ? "flat" : f > 0 ? "up" : "down", metin: m.toFixed(2).replace(".", ",") }; };
  // Dikey eksenin en küçük aralığı: küçük oynamalar büyük görünmesin. Sayı doğrudan, oran değere göre
  const EN_AZ = { "GDZ Elektrik": 3, "ADM Elektrik": 3, "Aydem Yen.": 3, "TLREF": 0.6, "USD 5Y": 0.12, "TL 2Y": 0.6, "TL 10Y": 0.6, "CDS": 10 }, ORAN = { "USD/TRY": 0.012, "Brent": 0.03 };
  const yalnizHafta = /^\s*1?\s*h/i.test(String(args.widgetParameter || "")); // widget ayarında Parameter: 1H

  // Küçük grafik: bir aylık çizgi soluk, son hafta renkli. İki parça yan yana durur, rengi tintColor verir (açık ve koyu temada doğru kalsın)
  const grafik = (yer, ad, en, yuk) => {
    const s = kutu(yer, en, yuk), p = pencere(ad);
    if (!p) { s.addSpacer(); return; }
    try { grafikCiz(s, p, ad, en, yuk); } catch (e) { console.error(e); } // çizilemeyen grafik bülteni durdurmaz
  };
  const grafikCiz = (s, p, ad, en, yuk) => {
    const l = yalnizHafta ? p.hafta : p.ay, ilk = l[0].i, son = l[l.length - 1].i, UC = 2, KALINLIK = 1.5;
    let lo = Math.min(...l.map(q => q.v)), hi = Math.max(...l.map(q => q.v));
    const enAz = EN_AZ[ad] || hi * (ORAN[ad] || 0.02);
    if (hi - lo < enAz) { const o = (hi + lo) / 2; lo = o - enAz / 2; hi = o + enAz / 2; }
    const n = l.map(q => [1 + (q.i - ilk) / (son - ilk) * (en - UC - 2), UC + 0.5 + (hi - q.v) / (hi - lo) * (yuk - 2 * UC - 1)]);
    const bol = yalnizHafta ? 0 : Math.round(n[l.findIndex(q => q.i === p.hafta[0].i)][0]);
    // noktalardan geçen, aralarında taşmayan eğri (monoton kübik)
    const m = [], e = n.slice(1).map((b, i) => (b[1] - n[i][1]) / (b[0] - n[i][0]));
    n.forEach((_, i) => { const a = e[i - 1], b = e[i]; m.push(a === undefined ? b : b === undefined ? a : a * b <= 0 ? 0 : 3 * (n[i + 1][0] - n[i - 1][0]) / ((2 * n[i + 1][0] - n[i][0] - n[i - 1][0]) / a + (n[i + 1][0] + n[i][0] - 2 * n[i - 1][0]) / b)); });
    const parca = (x0, genislik, hex, uc) => {
      const c = new DrawContext(), yol = new Path(), P = (x, y) => new Point(x - x0, y);
      c.size = new Size(genislik, yuk); c.opaque = false; c.respectScreenScale = true;
      yol.move(P(n[0][0], n[0][1]));
      for (let i = 0; i < n.length - 1; i++) { const u = (n[i + 1][0] - n[i][0]) / 3; yol.addCurve(P(n[i + 1][0], n[i + 1][1]), P(n[i][0] + u, n[i][1] + m[i] * u), P(n[i + 1][0] - u, n[i + 1][1] - m[i + 1] * u)); }
      c.setStrokeColor(new Color(hex)); c.setLineWidth(KALINLIK); c.addPath(yol); c.strokePath();
      if (uc) { const [x, y] = n[n.length - 1]; c.setFillColor(new Color(hex)); c.fillEllipse(new Rect(x - x0 - UC, y - UC, 2 * UC, 2 * UC)); }
      return c.getImage();
    };
    const ekle = (resim, genislik, r) => { const i = s.addImage(resim); i.imageSize = new Size(genislik, yuk); i.tintColor = r; };
    const f = p.hafta[p.hafta.length - 1].v - p.hafta[0].v, yon = f > 0 ? "up" : f < 0 ? "down" : "flat";
    if (bol > 0) ekle(parca(0, bol, "#8E8E93"), bol, SOLUK);
    ekle(parca(bol, en - bol, yon === "up" ? "#30B050" : yon === "down" ? "#FF3B30" : "#8E8E93", true), en - bol, CIZGI_RENGI[NOTR.includes(ad) ? "notr" : yon]);
  };
  const adres = ad => site + "#" + encodeURIComponent(kok(ad)); // dokununca site o değerin grafiğiyle açılır

  // Kilit Ekranı
  const ilkFaiz = faizler[0];
  if (boy === "accessoryInline") { w.addText(ilkFaiz ? yazi(ilkFaiz.name) + " " + yazi(ilkFaiz.value) : "Günlük Bülten"); return w; }
  if (boy === "accessoryCircular") {
    w.addAccessoryWidgetBackground = true;
    const a = w.addText(ilkFaiz ? yazi(ilkFaiz.name) : "Bülten"), b = w.addText(ilkFaiz ? yazi(ilkFaiz.value).replace("%", "") : "–");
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
  const e = Device.screenSize(), boyu = Math.max(e.width, e.height), [, kucuk, genis, buyuk] = OLCU.find(o => o[0] <= boyu) || OLCU[OLCU.length - 1];
  // iOS 27'nin ekstra büyük boyu: 4×6 kare, büyük boyla aynı ende. iPhone 390×844'te 342×552 ölçüldü
  const uzun = boy === "extraLargePortrait", yuksek = uzun ? 2 * buyuk - kucuk : buyuk;
  const IC = 16, USTU = 14, SERIT_ALERT = uzun ? 44 : boy === "small" ? 34 : 36, UST = alertli ? 5 : IC; // alert şeridinin üstü ve boyu; başlığın üstündeki boşluk
  const SERIT_YERI = alertli ? USTU + SERIT_ALERT + UST - IC : 0; // şeridin başlıktan önce kapladığı ek yer
  const tarih = at ? ist(at).getUTCDate() + " " + AYLAR[ist(at).getUTCMonth()] : "Bülten";
  const onizleme = config.runsInApp && uzun;
  w.setPadding(0, IC, onizleme ? 3 : IC, IC); // üst boşluk başlığın içinde: düğmenin dokunma alanı widget'ın kenarına kadar uzar
  const notYaz = (yer, en, punto) => { const m = notlar.find(m => enOf(m, punto) <= en) || notlar[notlar.length - 1]; koy(yer, m, Math.max(8, Math.min(punto, en / enOf(m, 1))), "normal", GRI, 0.8); };
  const dipNot = (en, yuk) => { const s = kutu(w, en, yuk); s.bottomAlignContent(); notYaz(s, en - 8, 10); s.addSpacer(); };
  // Alert şeridi, widget'ın en üstünde: önce toplam ve dağılım, altında metrikler. Sığmayanlar "+2" diye yazılır, toplam her zaman doğrudur.
  // Red ve green yalnız renkle ayrılmaz: yazı ve işaret de vardır
  const alertSeridi = en => {
    const kucuk_ = boy === "small", kirmizi = alertler.filter(a => a.tur === "red").length, yesil = alertler.length - kirmizi, ana = kirmizi ? "red" : "green";
    const R = { red: YAZI_RENGI.down, green: YAZI_RENGI.up }, p1 = uzun ? 14 : 13, p2 = uzun ? 13 : 12, y1 = p1 + 4, y2 = p2 + 4, KENAR = 10, ic = en - 2 * KENAR, pay = (SERIT_ALERT - y1 - y2) / 2;
    const s = kutu(w, en, SERIT_ALERT, true); s.cornerRadius = 10; s.backgroundColor = kirmizi ? renk("#FF3B30", "#FF453A", 0.11, 0.22) : renk("#34C759", "#30D158", 0.14, 0.2);
    if (!kucuk_) s.url = adres(yazi(alertler[0].metrik));
    const isaret = (yer, tur, b) => { const i = yer.addImage(SFSymbol.named(tur === "red" ? "exclamationmark.triangle.fill" : "checkmark.circle.fill").image); i.imageSize = new Size(b, b); i.tintColor = R[tur]; };
    const satir = yuk => { const dis = kutu(s, en, yuk); dis.addSpacer(KENAR); const o = kutu(dis, ic, yuk); dis.addSpacer(KENAR); return o; };
    s.addSpacer(pay);
    const a = satir(y1); isaret(a, ana, p1 - 1); a.addSpacer(5);
    if (kucuk_) koy(a, alertler.length + " alert", p1, "yari");
    else {
      koy(a, alertler.length + " alert:", p1, "yari"); a.addSpacer(4);
      if (kirmizi) koy(a, kirmizi + " red", p1, "yari", R.red);
      if (kirmizi && yesil) { koy(a, ",", p1, "yari"); a.addSpacer(4); }
      if (yesil) koy(a, yesil + " green", p1, "yari", R.green);
    }
    a.addSpacer();
    if (!kucuk_ && notlar.length) notYaz(a, ic - p1 - 4 - 8 - enOf(alertler.length + " alert: " + (kirmizi ? kirmizi + " red" : "") + (kirmizi && yesil ? ", " : "") + (yesil ? yesil + " green" : ""), p1), 10);
    const b = satir(y2);
    if (kucuk_) koy(b, yazi(alertler[0].metin).replace(" Yen.", "").replace(" puan", ""), p2, "orta", R[alertler[0].tur], 0.7);
    else {
      let bos = ic, n = 0, once = "";
      for (const x of alertler) { // kaçı sığar
        const yer = enOf(x.metin, p2) + (x.tur !== once ? (n ? 7 : 0) + p2 + 1 : 4 + enOf(",", p2));
        if (n && bos - yer < (n + 1 < alertler.length ? 6 + enOf("+9", p2) : 0)) break;
        bos -= yer; once = x.tur; n++;
      }
      once = "";
      alertler.slice(0, n).forEach((x, i) => {
        if (x.tur !== once) { if (i) b.addSpacer(7); isaret(b, x.tur, p2 - 2); b.addSpacer(3); }
        const devam = i + 1 < n && alertler[i + 1].tur === x.tur;
        koy(b, yazi(x.metin) + (devam ? "," : ""), p2, "orta", R[x.tur]); if (devam) b.addSpacer(4);
        once = x.tur;
      });
      if (alertler.length > n) { b.addSpacer(6); koy(b, "+" + (alertler.length - n), p2, "yari", GRI); }
    }
    b.addSpacer();
    s.addSpacer(pay);
  };
  if (alertli) { w.addSpacer(USTU); alertSeridi((boy === "small" ? kucuk : genis) - 2 * IC); }
  // Yazılan fiyat geçmişin son değeri mi? Değilse geçmiş geride kalmıştır: fark bu fiyata ait değildir, yazılmaz
  const tutuyor = (l, fiyat) => !!l && Math.abs(l[l.length - 1].v - Number(fiyat.replace(",", "."))) < 0.0006;
  // Başlık: bültenin günü, yenile oku, siteye son bakılan saat. Tamamı yenile düğmesidir (Scriptable 1.8).
  // setAction yalnız ölçülü ve arka planlı kutuda çalışır
  const baslik = (yer, en, yuk) => {
    const dis = kutu(yer, en, UST + yuk, true), o = uzun ? 13 : 11, notu = !alertli && notlar.length && boy === "medium" && !(eski && mesaj); // not başlığa yalnız orta boyda yazılır; kırmızı "eski" ve sonuç varken sığmaz
    dis.backgroundColor = new Color("#FFFFFF", 0.01); // görünmez
    dis.addSpacer(UST);
    const s = kutu(dis, en, yuk);
    const gunAdi = notu && mesaj ? tarih.replace(/( \S{3})\S+$/, "$1") : tarih; // orta boyda not ve sonuç bir aradaysa "23 Ara"
    koy(s, gunAdi, uzun ? 15 : 12, "yari");
    if (eski) { s.addSpacer(4); koy(s, "eski", uzun ? 12 : 11, "yari", YAZI_RENGI.down); }
    // Saat ve ok: küçük ve en uzun boyda sağ üstte, diğerlerinde tarihin yanında (sağda sütun başlıkları var). İkisi de hiç kalkmaz.
    // Oka basılınca saatin önüne sonuç gelir ("Güncel 13:53"): iOS sonraki yenilemeyi geciktirse de yazı doğru kalır
    const sagda = boy === "small" || (uzun && en > 200), p = uzun ? 12 : 11, sonuc = mesaj && uzun ? mesaj.m + (agVar ? "" : ", son") : "";
    const an = bakis ? iki(ist(bakis).getUTCHours()) + ":" + iki(ist(bakis).getUTCMinutes()) : "";
    const ok = () => { // düğme desteklenmiyorsa ok çizilmez, saat yine yazar
      try {
        if (typeof dis.setAction !== "function") return;
        dis.setAction("Bülteni yenile", { id: "yenile" });
        const isaret = SFSymbol.named("arrow.clockwise"); isaret.applySemiboldWeight();
        if (sagda) s.addSpacer(5);
        const i = s.addImage(isaret.image); i.imageSize = new Size(o, o); i.tintColor = MAVI;
        if (!sagda) s.addSpacer(3);
      } catch (e) { console.error(e); }
    };
    if (hata) { s.addSpacer(6); if (!sagda) ok(); koy(s, "hata: " + String(hata.message || hata).slice(0, 80), 10, "normal", YAZI_RENGI.down, 0.6); s.addSpacer(); if (sagda) ok(); return; }
    if (sagda) s.addSpacer(); else { s.addSpacer(6); ok(); }
    const isaretli = mesaj && !(notu && en < 165); // dar ekranda sonucu yalnız renk gösterir
    if (isaretli) {
      const im = SFSymbol.named(mesaj.s); im.applySemiboldWeight();
      const i = s.addImage(im.image); i.imageSize = new Size(p - 2, p - 2); i.tintColor = YAZI_RENGI[mesaj.y]; s.addSpacer(3);
      if (sonuc) { koy(s, sonuc, p, "yari", YAZI_RENGI[mesaj.y]); s.addSpacer(4); }
    }
    if (an) koy(s, an, p, mesaj ? "yari" : "normal", mesaj ? YAZI_RENGI[mesaj.y] : GRI);
    if (sagda) { ok(); return; }
    s.addSpacer();
    if (notu) notYaz(s, en - 8 - enOf(gunAdi, 12) - 9 - o - (isaretli ? p + 1 : 0) - enOf(an, p) - (eski ? 4 + enOf("eski", 11) : 0), 10);
  };

  if (boy === "small") {
    const en = kucuk - 2 * IC, dip = notlar.length ? 12 : 0, sat = Math.floor((en - 18 - SERIT_YERI - dip) / 3);
    baslik(w, en, 15); w.addSpacer(3);
    if (alertli) for (const b of tahviller) { // şeride yer açmak için ad ve fiyat tek satır, grafik yok
      const s = kutu(w, en, sat), u = alertOf(yazi(b.name));
      hucre(s, en - 64, sat, yazi(b.name).replace(/ (Elektrik|Yen\.)$/, ""), 12, "orta", GRI);
      if (u) koy(etiketli(s, 64, sat, u.tur, true), yazi(b.price) || "–", 13, "yari", BEYAZ); else hucre(s, 64, sat, yazi(b.price) || "–", 14, "yari", YAZI, true);
    } else for (const b of tahviller) {
      const s = kutu(w, en, sat), sol = kutu(s, en - 48, sat, true);
      const dar = sat < 30; sol.addSpacer(); hucre(sol, en - 48, dar ? 12 : 14, yazi(b.name).replace(/ (Elektrik|Yen\.)$/, ""), dar ? 10 : 11, "orta", GRI); hucre(sol, en - 48, dar ? 16 : 18, yazi(b.price) || "–", dar ? 13 : 15, "yari", YAZI); sol.addSpacer();
      grafik(s, yazi(b.name), 48, Math.min(24, sat - 6));
    }
    if (dip) dipNot(en, dip);
    return w;
  }

  // Yazı boyları: [ad, değer, değişim] satır yükseklikleriyle. Esnek boşluk telefonda en az 8 birim yer tutar, sütunlar buna göre geniş
  const Y = uzun ? { bas: 20, t: 14, f: 12, ad: 11, d: 14, sat: [15, 19, 16], h: 15, n: 12, hs: [19, 16] } : { bas: 15, t: 13, f: 11, ad: 11, d: 13, sat: [14, 17, 14], h: 13, n: 12, hs: [16, 15] };
  const SERIT = Y.sat[0] + Y.sat[1] + Y.sat[2];
  // En uzun boyda başlığın altında günün cümlesi, tahvil adının altında getirisi durur. Alert varsa cümle yerini şeride bırakır; cümle yoksa yalnız onun yeri kapanır
  const cumleVar = uzun && !!cumle && !alertli, CUMLE = cumle.length > 38 ? 40 : 21;
  // Tahvil tablosu: ad, grafik, alış fiyatı, 1 haftalık ve 1 aylık fark (puan)
  const en = genis - 2 * IC, varMi = tahviller.some(b => pencere(yazi(b.name)));
  const tahvilTablosu = sat => {
    const [AD, FIYAT, HAFTA, SON] = uzun ? [98, 58, 47, 52] : [92, 54, 45, 50], orta = en - SON - HAFTA - FIYAT - AD, ust = kutu(w, en, UST + Y.bas), gunu_ = /^\d{4}-(\d\d)-(\d\d)$/.exec(d.bultenGunu || ""), basliklar = [[uzun && gunu_ ? "Alış " + gunu_[2] + "." + gunu_[1] : "Alış", uzun ? 66 : 36], ...(varMi ? [["1 hafta", HAFTA], ["1 ay", SON]] : [])];
    ust.bottomAlignContent();
    if (uzun) {
      baslik(ust, en, Y.bas);
      if (cumleVar) {
        w.addSpacer(3);
        const s = kutu(w, en, CUMLE); s.topAlignContent();
        koy(s, cumle, 15, "yari", YAZI, 0.85).lineLimit = 2; s.addSpacer();
        w.addSpacer(5);
      }
      const alt = kutu(w, en, 15); if (notlar.length && !alertli) notYaz(alt, en - 66 - HAFTA - SON - 8, 10); alt.addSpacer(); // "kontrol edilemedi" notu sütun başlıklarının solunda
      for (const [m, g] of basliklar) hucre(alt, g, 15, m, Y.ad, "normal", GRI, true);
      w.addSpacer(2);
    } else {
      baslik(ust, en - basliklar.reduce((t, b) => t + Number(b[1]), 0), Y.bas);
      for (const [m, g] of basliklar) hucre(ust, g, Y.bas, m, Y.ad, "normal", GRI, true);
    }
    w.addSpacer(2);
    for (const b of tahviller) {
      const ad = yazi(b.name), p = yazi(b.price) ? pencere(ad) : null, s = kutu(w, en, sat); // fiyat yoksa fark da yazılmaz
      s.url = adres(ad);
      if (uzun && p && getiri(ad)) { // iki satır: ad ve getiri
        const c = kutu(s, AD, sat, true), dar = sat < 32;
        hucre(c, AD, dar ? 15 : 18, ad, dar ? 13 : Y.t, "yari", YAZI); hucre(c, AD, dar ? 13 : 14, "getiri " + getiri(ad), dar ? 10 : 11, "normal", GRI);
      } else hucre(s, AD, sat, ad, Y.t, "yari", YAZI);
      grafik(s, ad, orta, sat - (uzun ? 8 : 4));
      const u = alertOf(ad), g = varMi ? FIYAT : FIYAT + HAFTA + SON;
      if (u) koy(etiketli(s, g, sat, u.tur, true), yazi(b.price) || "–", Y.t - 1, "yari", BEYAZ); else hucre(s, g, sat, yazi(b.price) || "–", Y.t, "yari", YAZI, true);
      if (varMi) for (const [l, g] of [[p && p.hafta, HAFTA], [p && p.ay, SON]]) { const f = p && tutuyor(l, yazi(b.price)) ? puan(l) : { yon: "flat", metin: "–" }; degisim(s, g, sat, f.metin, f.yon, Y.f, true); }
    }
  };
  // Beşli şerit: ad, değer, günlük değişim, grafik
  const serit = (l, grafikBoyu) => {
    const yuk = SERIT + (grafikBoyu ? grafikBoyu + 3 : 0), s = kutu(w, en, yuk), k = Math.floor(en / 5), son = en - 4 * k;
    l.forEach((r, i) => {
      const g = i < 4 ? k : son, c = kutu(s, g, yuk, true);
      c.url = adres(yazi(r.name));
      hucre(c, g, Y.sat[0], yazi(r.name), Y.ad, "normal", GRI); hucre(c, g, Y.sat[1], kisa(yazi(r.value)) || "–", Y.d, "yari", YAZI); degisim(c, g, Y.sat[2], yazi(r.change).replace(" bp", "") || "–", yonOf(r), Y.f, false, NOTR.includes(kok(yazi(r.name))), alertOf(kok(yazi(r.name))));
      if (grafikBoyu) { c.addSpacer(3); const alt = kutu(c, g, grafikBoyu); grafik(alt, kok(yazi(r.name)), k - 9, grafikBoyu); alt.addSpacer(g - k + 9); }
    });
  };

  if (boy === "medium") {
    if (alertli) { tahvilTablosu(Math.min(23, Math.floor((kucuk - 2 * IC - 17 - SERIT_YERI) / 3))); return w; } // faiz satırı yerini şeride bırakır
    const sat = Math.floor((kucuk - 2 * IC - 17 - 45 - 11) / 3);
    tahvilTablosu(Math.min(22, sat)); cizgi(en, 5); serit(faizler, 0);
    return w;
  }

  // Büyük boy. Ölçüler: [tahvil satırı, grafik, aralık]. İki haber sığmıyorsa kademe kademe küçülür, biraz küçülmek bir haber daha sığdırıyorsa o seçilir
  const DIP = notlar.length && !alertli && !uzun ? 13 : 0, enAzHaber = alertli && !uzun ? 1 : 2; // büyük boyda alert günü iki haberden biri kalkar
  const HABER = uzun ? 40 : 31.5, ic = yuksek - 2 * IC - DIP, kalan = (sat, g, b) => ic - SERIT_YERI - (uzun ? 17 : 0) - (cumleVar ? CUMLE + 8 : 0) - Y.bas - 2 - 3 * sat - 2 * (SERIT + (g ? g + 3 : 0)) - 3 * (2 * b + 1);
  const aday = (cumleVar || alertli && uzun ? [[34, 24, 8], [32, 22, 8], [30, 20, 7], [28, 18, 7]] : uzun ? [[36, 28, 9], [34, 26, 9], [32, 22, 8], [28, 18, 7]] : [[22, 16, 7], [21, 15, 6], [20, 14, 6], [19, 13, 5], ...(alertli ? [[19, 0, 5]] : [])]).map(o => (gecmis ? o : [o[0], 0, o[2]])), sigan = o => Math.floor(kalan(...o) / HABER);
  let olcu = sigan(aday[1]) > sigan(aday[0]) ? aday[1] : aday[0];
  if (sigan(olcu) < enAzHaber) olcu = aday.find(o => sigan(o) >= enAzHaber) || aday[aday.length - 1]; // en küçük telefonda alert günü grafikler de kalkar
  const alan = kalan(...olcu), sayi = Math.max(1, Math.min(4, Math.floor(alan / HABER))), pay = Math.floor(alan / sayi);
  tahvilTablosu(olcu[0]); cizgi(en, olcu[2]); serit(faizler, olcu[1]); cizgi(en, olcu[2]);
  const orta = kutu(w, en, alan, true);
  if (!haberler.length) hucre(orta, en, 18, "Yeni haber yok", 13, "normal", GRI);
  // Haberin başındaki simge kaynağını söyler: SPK bülteni veya Enerji Günlüğü. Sitedeki KAYNAK listesiyle aynı olmalı
  const KAYNAK = [[/^https:\/\/([\w-]+\.)*spk\.gov\.tr\//, "building.columns.fill", "#0A72E8"], [/^https:\/\/([\w-]+\.)*enerjigunlugu\.net\//, "bolt.fill", "#C27400"], [/(?:)/, "newspaper.fill", "#6C6C70"]];
  const SIMGE = uzun ? 28 : 24, ARA = uzun ? 10 : 9;
  const kaynakSimgesi = (yer, adresi) => {
    const [, ad, zemin] = KAYNAK.find(k => k[0].test(adresi)), k = kutu(yer, SIMGE, SIMGE);
    k.cornerRadius = uzun ? 7 : 6; k.backgroundColor = new Color(zemin);
    try { const i = k.addImage(SFSymbol.named(ad).image); i.imageSize = new Size(SIMGE * 0.58, SIMGE * 0.58); i.tintColor = BEYAZ; } catch (e) { console.error(e); } // simge yoksa renkli kutu yine ayırt eder
  };
  for (const n of haberler.slice(0, sayi)) {
    const s = kutu(orta, en, pay), yz = Y.hs[0] + Y.hs[1], g = en - SIMGE - ARA;
    s.topAlignContent();
    const sol = kutu(s, SIMGE, yz); kaynakSimgesi(sol, n.url || ""); s.addSpacer(ARA);
    const sag = kutu(s, g, yz, true);
    hucre(sag, g, Y.hs[0], yazi(n.title), Y.h, "yari", YAZI);
    const alt = kutu(sag, g, Y.hs[1]); koy(alt, yazi(n.note), Y.n, "normal", GRI, 0.9); alt.addSpacer();
    if (/^https:\/\//.test(n.url || "")) s.url = n.url;
  }
  cizgi(en, olcu[2]); serit(piyasalar, olcu[1]);
  if (DIP) dipNot(en, DIP);
  if (onizleme) { // alt boşlukta: ana ekranın son yenilemeleri
    let z = [];
    try { z = [].concat(JSON.parse(oku("iz")) || []).filter(x => x && x.bas).sort((a, b) => b.bas - a.bas); } catch (e) { /* bozuk kayıt */ }
    const an = t => [ist(t).getUTCHours(), ist(t).getUTCMinutes(), ist(t).getUTCSeconds()].map(iki).join(":"), ayri = new Set(z.map(x => x.ayar || "")).size > 1;
    const s = kutu(w, en, 13);
    koy(s, "Ana ekran: " + (z.map(x => an(x.bas) + (x.boy && x.boy !== boy ? " " + x.boy : "") + (ayri ? " [" + (x.ayar || "") + "]" : "") + " " + (x.hata ? "hata: " + x.hata : x.son ? x.sonuc || "tamam" : "yarıda kaldı")).join(", ") || "kayıt yok"), 9, "normal", GRI, 0.5);
    s.addSpacer();
  }
  return w;
}
