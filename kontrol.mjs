// data.json denetimi. Kullanım: node kontrol.mjs  (HATA varsa çıkış kodu 1)
import { readFileSync } from "node:fs";
import { execSync } from "node:child_process";
const hata = [], uyari = [], ham = readFileSync(new URL("data.json", import.meta.url), "utf8");
let d; try { d = JSON.parse(ham); } catch (e) { console.log("HATA: JSON okunamadı: " + e.message); process.exit(1); }
let once = null; try { once = JSON.parse(execSync("git show HEAD:data.json", { cwd: new URL(".", import.meta.url), stdio: ["ignore", "pipe", "ignore"] })); } catch {}
const h = (k, m) => { if (!k) hata.push(m); }, u = (k, m) => { if (!k) uyari.push(m); };
const sayi = v => Number(String(v).replace(/[%\s]|bp/g, "").replace(/\./g, "").replace(",", "."));
const bugun = new Date(Date.now() + 3 * 36e5).toISOString().slice(0, 10), gun = s => Math.round((Date.parse(bugun) - Date.parse(s)) / 864e5);
h(Object.keys(d).join() === "at,gun,bultenGunu,bonds,rates,news,markets", "Alanlar sırayla at, gun, bultenGunu, bonds, rates, news, markets olmalı");
h(ham.length < 16000, "Dosya 16000 karakteri aşıyor");
const at = Date.parse(d.at); h(/Z$/.test(d.at || "") && at <= Date.now() + 6e4 && at > Date.now() - 3 * 36e5, "at şu anın UTC zamanı olmalı: " + d.at);
// bultenGunu: tahvil fiyatlarının ait olduğu kapanış günü, bültenin yayımlandığı gün değil. Bugün olamaz
for (const k of ["gun", "bultenGunu"]) { h(/^\d{4}-\d\d-\d\d$/.test(d[k] || "") && gun(d[k]) >= 1, k + " geçmiş bir YYYY-AA-GG olmalı: " + d[k]); h(![0, 6].includes(new Date(d[k]).getUTCDay()), k + " hafta sonuna denk geliyor"); }
u(gun(d.gun) <= 4, "gun 4 günden eski: " + d.gun); u(gun(d.bultenGunu) <= 5, "Tahvil fiyatları 5 günden eski (" + d.bultenGunu + " kapanışı). Fiyatları silme, tarihleriyle kalırlar");
const adlar = (l, a) => JSON.stringify((l || []).map(x => x.name.replace(/^CDS \d\d\.\d\d$/, "CDS"))) === JSON.stringify(a);
h(adlar(d.bonds, ["GDZ Elektrik", "ADM Elektrik", "Aydem Yen."]), "Tahvil adları veya sırası yanlış");
h(adlar(d.rates, ["TLREF", "USD 5Y", "TL 2Y", "TL 10Y", "CDS"]), "Faiz adları veya sırası yanlış");
h(adlar(d.markets, ["BIST 100", "S&P 500", "USD/TRY", "Brent", "Altın"]), "Piyasa adları veya sırası yanlış");
const haberTuru=n=>{const y=(n.title||"")+" "+(n.note||""),u=n.url||"";return/\b(GDZ|ADM|Aydem|Gediz Elektrik)\b/i.test(y)?"sirket":/\b(Fitch|Moody.?s|JCR|S&P(?! 500| Global (?!Ratings)))\b/i.test(y)?"not":/^https:\/\/([\w-]+\.)*spk\.gov\.tr\//.test(u)?"spk":/^https:\/\/([\w-]+\.)*enerjigunlugu\.net\//.test(u)?"enerji":/^https:\/\/([\w-]+\.)*resmigazete\.gov\.tr\//.test(u)?"gazete":/eurobond/i.test(n.title||"")?"ihrac":""}; // bu satır index.html, widget-kodu.js ve kontrol.mjs içinde aynıdır
// Haberin türü simgesini ve sırasını belirler. SPK, Enerji Günlüğü ve Resmî Gazete haberi yalnız bu biçimdeki adresten olur. Resmî Gazete'ninki haber.py içindeki Fihrist kuralıyla aynı belgeleri kabul eder: htm, html veya pdf, büyük ya da küçük harfle
const ADRES = { spk: /^https:\/\/spk\.gov\.tr\/data\/[0-9a-f]+\/[\w.%-]+\.pdf(#page=\d+)?$/, enerji: /^https:\/\/www\.enerjigunlugu\.net\/\S+h\.htm$/, gazete: /^https:\/\/www\.resmigazete\.gov\.tr\/eskiler\/(\d{4})\/(\d\d)\/\1\2\d\d(M\d+)?-\d+\.(html?|pdf)(#page=\d+)?$/i };
const TURLER = { sirket: ["Şirket adı", 2], not: ["Kredi notu", 2], gazete: ["Resmî Gazete", 3], ihrac: ["Eurobond ihracı", 2], spk: ["SPK", 6], enerji: ["Enerji Günlüğü", 6] };
let gizle = [], kaynakOlmaz = []; try { const a = JSON.parse(readFileSync(new URL("haber-ayar.json", import.meta.url), "utf8")); gizle = a.gizle.map(String); kaynakOlmaz = a.kaynakOlmaz.map(String); } catch { uyari.push("haber-ayar.json okunamadı, gizlenen haber ve yasak kaynak denetlenmedi"); }
const kucuk = s => String(s || "").toLocaleLowerCase("tr"); // haber-ayar.json: şimdilik gösterilmeyecek konular
const eskisi = (k, ad) => (once?.[k] || []).find(x => x.name.slice(0, 5) === ad.slice(0, 5));
let bos = 0;
for (const b of d.bonds || []) {
  h(b.price === "" || /^\d{2,3},\d{3}$/.test(b.price), b.name + " fiyatı 74,597 biçiminde veya boş olmalı: " + b.price); if (!b.price) bos++;
  const e = eskisi("bonds", b.name); if (b.price && e?.price) u(Math.abs(sayi(b.price) - sayi(e.price)) < 4, b.name + " bir günde çok oynadı (" + e.price + " > " + b.price + "), satırı yeniden oku");
}
for (const [k, birim, bicim] of [["rates", " bp", /^\d+(,\d)? bp$/], ["markets", "%", /^%\d+,\d\d$/]]) for (const r of d[k] || []) {
  h(r.value === "–" || /^%?\d{1,3}(\.\d{3})*(,\d+)?$/.test(r.value), r.name + " değeri hatalı: " + r.value);
  h(r.change === "" || bicim.test(r.change), r.name + " değişimi hatalı: " + r.change); h(["up", "down", "flat"].includes(r.dir), r.name + " dir hatalı");
  const c = r.change ? sayi(r.change.replace(birim, "")) : 0; h((c === 0) === (r.dir === "flat"), r.name + " değişimi ile dir uyuşmuyor");
  if (r.value === "–") { bos++; h(r.change === "", r.name + " değeri yokken değişim yazılmış"); }
  if (k === "rates") h(r.name.startsWith("CDS") || r.value === "–" || r.value.startsWith("%"), r.name + " yüzde işareti eksik");
  const e = eskisi(k, r.name); if (e && sayi(e.value) && sayi(r.value)) u(Math.abs(sayi(r.value) / sayi(e.value) - 1) < 0.1, r.name + " bir günde %10'dan çok oynadı (" + e.value + " > " + r.value + "), kaynağı yeniden oku");
}
h(bos <= 6, "13 değerin " + bos + " tanesi boş: yayımlama");
h(Array.isArray(d.news) && d.news.length <= 12, "En çok 12 haber olmalı");
for (const n of d.news || []) {
  h(n.title && n.title.length <= 30, "Başlık 30 karakteri aşıyor veya boş (" + n.title?.length + "): " + n.title); h(n.note && n.note.length <= 90, "Not 90 karakteri aşıyor veya boş (" + n.note?.length + "): " + n.note);
  h(/^https:\/\/\S+$/.test(n.url || ""), "Haber adresi hatalı: " + n.title);
  const g = gizle.find(x => kucuk(n.title + " " + n.note).includes(kucuk(x))); h(!g, "Bu konu şimdilik gösterilmiyor (haber-ayar.json, " + g + "), haberi listeden çıkar: " + n.title);
  const tur = haberTuru(n), yer = haberTuru({ url: n.url }), site = (/^https:\/\/([^/]+)/.exec(n.url || "") || ["", ""])[1].toLowerCase();
  h(tur, "Haberin türü belli değil: kaynak SPK, Enerji Günlüğü veya Resmî Gazete olmalı; değilse başlıkta ya da notta GDZ, ADM, Aydem veya derecelendirme kuruluşunun adı, ihraçta başlıkta \"eurobond\" geçmeli: " + n.title);
  if (ADRES[yer]) h(ADRES[yer].test(n.url), TURLER[yer][0] + " adresi haberin kendisine gitmeli (bülten PDF'i, haber sayfası veya kararın belgesi): " + n.url);
  h(!kaynakOlmaz.some(x => site === x || site.endsWith("." + x)), "Bu site kaynak olarak kullanılamaz (haber-ayar.json, kaynakOlmaz): " + site);
}
const ayni = (d.news || []).map(n => kucuk(n.title).trim()), tekrar = ayni.filter((x, i) => ayni.indexOf(x) !== i); h(!tekrar.length, "Aynı başlık iki kez: " + tekrar.join(", "));
const adresler = (d.news || []).map(n => n.url || "").filter(x => !ADRES.spk.test(x) && !ADRES.gazete.test(x)); h(new Set(adresler).size === adresler.length, "Aynı haber sayfası iki kez kullanılmış");
// Sıra: önce şirket adı, sonra kredi notu; kalan kaynaklar tur tur, her turda birer haber. Widget ilk 1-4 haberi gösterdiği için hepsi görünür
const turler = (d.news || []).map(haberTuru), kacinci = turler.map((t, i) => t === "sirket" ? -2 : t === "not" ? -1 : turler.slice(0, i).filter(x => x === t).length);
h(kacinci.every((s, i) => !i || s >= kacinci[i - 1]), "Haber sırası yanlış. Önce şirket adı, sonra kredi notu, sonra kaynaklar birer birer (Resmî Gazete, SPK, enerji, Resmî Gazete, SPK, enerji): " + turler.join(", "));
for (const [k, [ad, cok]] of Object.entries(TURLER)) h(turler.filter(x => x === k).length <= cok, ad + " haberi en çok " + cok + " olmalı");
// takvim.json: hatası bülteni durdurmaz, yalnız uyarır. Tarih tahmin edilmez, resmî kaynaktan doğrulanınca eklenir
try {
  const t = JSON.parse(readFileSync(new URL("takvim.json", import.meta.url), "utf8")), l = t.tarihler, kalan = l.filter(x => x.gun >= bugun);
  for (const x of l) u(/^\d{4}-\d\d-\d\d$/.test(x.gun) && new Date(x.gun).toISOString().startsWith(x.gun) && x.ad && x.ad.length <= 16 && (x.not ?? "-").length <= 12 && t.kaynaklar[x.kaynak], "takvim.json satırı hatalı: " + JSON.stringify(x));
  u(l.every((x, i) => !i || x.gun >= l[i - 1].gun), "takvim.json tarih sırasında değil"); u(kalan.length >= 4, "takvim.json'da yalnız " + kalan.length + " tarih kaldı");
  u(kalan.some(x => x.ad === "Enflasyon"), "takvim.json'da sıradaki enflasyon günü yok: TÜİK'in veri takviminden doğrulanıp eklenmeli");
} catch (e) { uyari.push("takvim.json okunamadı: " + e.message); }
uyari.forEach(x => console.log("UYARI: " + x)); hata.forEach(x => console.log("HATA: " + x));
console.log(hata.length ? hata.length + " hata var, yayımlama." : "Denetim geçti" + (uyari.length ? ", uyarılara bak." : ".")); process.exit(hata.length ? 1 : 0);
