// Siteyi gerçek dokunma, klavye, "hareketi azalt" ve eksik dosya durumlarıyla dener. Kullanım: node araclar/site-dene.mjs  (hata varsa çıkış kodu 1)
import{sunucu,tarayici}from"./ortak.mjs";
const t=await tarayici(),yayin=await sunucu(),URL_=yayin.adres;let hata=0;const bak=(ad,k,ek="")=>{if(!k)hata++;console.log((k?"  tamam  ":"  HATA   ")+ad+(ek!==""?"  → "+ek:""))};
const ac=async(oz={},yol,ek="")=>{const b=await t.newContext({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,isMobile:true,locale:"tr-TR",...oz});const s=await b.newPage();s.h=[];s.on("pageerror",e=>s.h.push(e.message));if(yol)await yol(s);await s.goto(URL_+ek,{waitUntil:"networkidle"});await s.waitForTimeout(400);s.c=await b.newCDPSession(s);return s};
const parmak=async(s,noktalar,{bekle=16,bitir=true,iptal=false}={})=>{const g=(type,p)=>s.c.send("Input.dispatchTouchEvent",{type,touchPoints:p?[{x:p[0],y:p[1]}]:[]});await g("touchStart",noktalar[0]);for(const p of noktalar.slice(1)){await s.waitForTimeout(bekle);await g("touchMove",p)}if(iptal)await g("touchCancel");else if(bitir)await g("touchEnd")};
const yol=(a,b,n)=>Array.from({length:n+1},(_,i)=>[a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n]);
const orta=async(s,q)=>{const k=await s.locator(q).first().boundingBox();return[k.x+k.width/2,k.y+k.height/2,k]};
const P=s=>s.evaluate(()=>p);

console.log("Dönem düğmesi");let s=await ac();
await s.evaluate(()=>{window.iz=[];const f=sahne;window.sahne=f;const kay=()=>{iz.push(p);if(iz.length<60)requestAnimationFrame(kay)};window.basla=()=>{iz=[];requestAnimationFrame(kay)}});
let[x,y]=await orta(s,"#donem label:nth-of-type(1)");await s.evaluate(()=>basla());await s.touchscreen.tap(x,y);await s.waitForTimeout(150);const ara1=await P(s);
let[x2,y2]=await orta(s,"#donem label:nth-of-type(2)");await s.touchscreen.tap(x2,y2);await s.waitForTimeout(30);const ara2=await P(s);await s.waitForTimeout(900);
const iz=await s.evaluate(()=>iz),sic=Math.max(...iz.slice(1).map((v,i)=>Math.abs(v-iz[i])));
bak("yarıda geri çevrilince kaldığı yerden döner",ara1>0&&ara1<1&&Math.abs(ara2-ara1)<.35&&sic<.25,`p ${ara1.toFixed(2)} iken döndü, en büyük kare farkı ${sic.toFixed(3)}`);bak("1 Ay'da durdu",await P(s)===1);
await parmak(s,yol([x2,y2],[x2-90,y2],8),{bitir:false});const sur=await P(s);bak("topuz parmağı birebir izler",Math.abs(sur-(1-(90-11)/(358/2)))<.08,`p=${sur.toFixed(2)}`);
await s.waitForTimeout(120);await s.c.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await s.waitForTimeout(900);bak("yarıyı geçmeden bırakınca geri döner",await P(s)===1&&await s.evaluate(()=>secili)===1);
await parmak(s,yol([x2,y2],[x2-60,y2],4),{bekle:8});await s.waitForTimeout(900);bak("hızlı savurunca 1 Hafta'ya geçer",await P(s)===0&&await s.locator("#donem input").first().isChecked());
bak("yazılar döneme uydu",(await s.locator("#faizler .fark").first().textContent()).startsWith("1 hafta"),await s.locator("#faizler .fark").nth(1).textContent());
await s.reload({waitUntil:"networkidle"});await s.waitForTimeout(300);bak("seçim hatırlanır",await P(s)===0);await s.evaluate(()=>sec(1));await s.waitForTimeout(700);

console.log("Tahvil grafiği");const[gx,gy,k]=await orta(s,"#tahvilGrafik");
await parmak(s,yol([gx+100,gy],[gx,gy],10),{bitir:false});const okunan=await s.locator(".tahvil").first().innerText();bak("parmak gezince o günün değeri okunur",!okunan.includes("puan"),okunan.replace(/\n/g," | "));
await s.c.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await s.waitForTimeout(100);bak("bırakınca son değere döner",(await s.locator(".tahvil").first().innerText()).includes("puan"));
const y0=await s.evaluate(()=>scrollY);await parmak(s,yol([gx,gy],[gx,gy-200],10));await s.waitForTimeout(500);bak("dikey hareket sayfayı kaydırır",await s.evaluate(()=>scrollY)>y0+80,await s.evaluate(()=>scrollY));bak("kaydırma sonrası imleç takılı kalmaz",(await s.locator(".tahvil").first().innerText()).includes("puan"));

console.log("Ayrıntı penceresi");await s.evaluate(()=>scrollTo(0,300));await s.waitForTimeout(200);const[rx,ry]=await orta(s,"#faizler .satir:has-text('TL 2Y')");await s.touchscreen.tap(rx,ry);await s.waitForTimeout(900);
bak("dokununca açılır",await s.evaluate(()=>document.querySelector("#ayrinti").open)&&(await s.locator("#aAd").textContent())==="TL 2Y");
const[tx,ty]=await orta(s,"#tutamac h2");await parmak(s,yol([tx,ty],[tx,ty+120],8),{bitir:false});await s.waitForTimeout(40);const yy=await s.evaluate(()=>y);bak("parmakla birebir iner",Math.abs(yy-120)<3,yy.toFixed(1));await s.waitForTimeout(120);await s.c.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await s.waitForTimeout(700);bak("az çekip bırakınca yerine döner",await s.evaluate(()=>y===0&&document.querySelector("#ayrinti").open));
await parmak(s,yol([tx,ty],[tx,ty-150],8),{bitir:false});const ust=await s.evaluate(()=>y);bak("yukarıda lastik gibi direnir",ust<-20&&ust>-110,ust.toFixed(1));await s.c.send("Input.dispatchTouchEvent",{type:"touchCancel",touchPoints:[]});await s.waitForTimeout(700);bak("dokunuş kesilince yerine döner",await s.evaluate(()=>y)===0);
await parmak(s,yol([tx,ty],[tx,ty+130],5),{bekle:10});await s.waitForTimeout(700);bak("aşağı savurunca kapanır",!(await s.evaluate(()=>document.querySelector("#ayrinti").open)));bak("odak satıra döner",(await s.evaluate(()=>document.activeElement.textContent)).includes("TL 2Y"));
bak("sayfa kaydırması açıldı",(await s.evaluate(()=>document.documentElement.style.overflow))==="");bak("JS hatası yok",!s.h.length,s.h.join());

console.log("Klavye (bilgisayar)");s=await ac({viewport:{width:1280,height:900},hasTouch:false,isMobile:false});await s.focus("#tahvilGrafik");await s.keyboard.press("ArrowLeft");await s.keyboard.press("ArrowLeft");bak("ok tuşu gün seçer",/: GDZ Elektrik \d/.test(await s.getAttribute("#tahvilGrafik","aria-valuetext")),await s.getAttribute("#tahvilGrafik","aria-valuetext"));
await s.focus("#donem input:checked");await s.keyboard.press("ArrowLeft");await s.waitForTimeout(700);bak("ok tuşu dönemi değiştirir",await P(s)===0);
await s.locator(".satir",{hasText:"Brent"}).focus();await s.keyboard.press("Enter");await s.waitForTimeout(600);bak("Enter açar",await s.evaluate(()=>document.querySelector("#ayrinti").open));await s.keyboard.press("Escape");await s.waitForTimeout(700);bak("Escape kapatır, odak döner",!(await s.evaluate(()=>document.querySelector("#ayrinti").open))&&(await s.evaluate(()=>document.activeElement.textContent)).includes("Brent"));
await s.locator(".satir",{hasText:"Brent"}).click();await s.waitForTimeout(600);await s.locator("summary").click();await s.waitForTimeout(200);const gunSay=await s.locator("details li").count();bak("bütün günler listelenir",gunSay>=2,gunSay+" gün");await s.mouse.click(20,20);await s.waitForTimeout(600);bak("dışına tıklayınca kapanır",!(await s.evaluate(()=>document.querySelector("#ayrinti").open)));bak("JS hatası yok",!s.h.length,s.h.join());

console.log("Hareketi azalt");s=await ac({reducedMotion:"reduce"});await s.evaluate(()=>sec(0));bak("geçiş anında olur",await P(s)===0);await s.locator(".satir").first().click();await s.waitForTimeout(60);bak("pencere anında açılır",await s.evaluate(()=>y===0&&document.querySelector("#ayrinti").open));await s.locator("#kapat").click();await s.waitForTimeout(60);bak("anında kapanır, ekranda kalmaz",!(await s.evaluate(()=>document.querySelector("#ayrinti").open)));

console.log("Eksik dosyalar");s=await ac({},p=>p.route("**/gecmis.json*",r=>r.fulfill({status:404,body:""})));bak("geçmiş yokken bülten yine görünür",await s.locator(".satir").count()===10&&!(await s.locator("#donem").isVisible())&&!(await s.locator("#tahvilGrafik").isVisible()));bak("JS hatası yok",!s.h.length,s.h.join());
s=await ac({},p=>p.route("**/gecmis.json*",r=>r.fulfill({status:200,body:"{bozuk"})));bak("bozuk geçmiş bülteni durdurmaz",await s.locator(".satir").count()===10&&!s.h.length,s.h.join());
s=await ac({},p=>p.route("**/*.json*",r=>r.abort()));bak("veri yokken açıklama yazar",(await s.locator("#saat").textContent()).startsWith("Bülten yüklenemedi"));
s=await ac({},p=>p.route("**/data.json*",async r=>{const j=await(await r.fetch()).json();j.rates[1]={name:"USD 5Y",value:"–",change:"",dir:"flat"};j.bonds.forEach(b=>b.price="");j.news=[];j.at="2026-12-18T04:50:00Z";await r.fulfill({json:j})}));bak("boş değer, boş haber ve eski bülten uyarısı",(await s.locator(".uyari").count())===1&&(await s.locator(".bos").count())===1&&!s.h.length,s.h.join());
for(const ad of["GDZ Elektrik","TL 2Y","S&P 500","Altın","CDS"]){s=await ac({},null,"#"+encodeURIComponent(ad));bak("widget'tan gelen adres açar: "+ad,await s.evaluate(()=>document.querySelector("#ayrinti").open))}
console.log(hata?hata+" HATA":"HEPSİ TAMAM");await t.close();yayin.kapat();process.exit(hata?1:0);
