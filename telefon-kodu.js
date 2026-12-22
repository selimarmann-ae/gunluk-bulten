// Günlük Bülten: Scriptable'a bir kez yapıştırılır. Veri ve tasarım siteden gelir.
const SITE = "https://selimarmann-ae.github.io/gunluk-bulten/";
const fm = FileManager.local();
const yol = ad => fm.joinPath(fm.libraryDirectory(), "gunluk-bulten-" + ad);
const oku = ad => (fm.fileExists(yol(ad)) ? fm.readString(yol(ad)) : null);
async function indir(ad) {
  try {
    const r = new Request(SITE + ad + "?t=" + Date.now());
    r.timeoutInterval = 10;
    const metin = await r.loadString();
    return r.response.statusCode === 200 ? metin : null;
  } catch (e) { return null; }
}
const ciz = (kod, veri) => new Function(kod + "\nreturn bulten;")()(JSON.parse(veri), config.widgetFamily || "large", SITE);

const [yeniVeri, yeniKod] = await Promise.all([indir("data.json"), indir("widget-kodu.js")]);
let widget = null;
// Önce yeni olan denenir. Çalışmazsa telefondaki son sağlam kopya kullanılır.
for (const [kod, veri] of [[yeniKod, yeniVeri], [oku("kod"), yeniVeri], [yeniKod, oku("veri")], [oku("kod"), oku("veri")]]) {
  if (!kod || !veri) continue;
  try {
    widget = await ciz(kod, veri);
    fm.writeString(yol("kod"), kod);
    fm.writeString(yol("veri"), veri);
    break;
  } catch (e) { console.error(e); }
}
if (!widget) {
  widget = new ListWidget();
  widget.addText("Bülten yüklenemedi. İnternet bağlantısı gelince kendiliğinden yenilenir.").font = Font.systemFont(13);
  widget.url = SITE;
  widget.refreshAfterDate = new Date(Date.now() + 15 * 60000);
}
if (config.runsInWidget || config.runsInAccessoryWidget) Script.setWidget(widget);
else await widget.presentLarge();
Script.complete();
