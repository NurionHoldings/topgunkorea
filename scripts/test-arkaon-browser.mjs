import {chromium} from "playwright";
import {spawn} from "node:child_process";
import {mkdir} from "node:fs/promises";
import assert from "node:assert/strict";
await mkdir("browser-evidence",{recursive:true});
const python=process.platform==="win32"?"python":"python3";
const port=4187;
const server=spawn(python,["-m","http.server",String(port),"--directory","out"],{stdio:"ignore"});
let browser;
try{
 let ready=false;
 for(let i=0;i<50;i++){try{if((await fetch(`http://127.0.0.1:${port}/`)).ok){ready=true;break}}catch{}await new Promise(r=>setTimeout(r,200))}
 if(!ready) throw new Error("static server did not start");
 browser=await chromium.launch();
 for(const width of [320,360,390,430]){
 const page=await browser.newPage({viewport:{width,height:844}});
 await page.goto(`http://127.0.0.1:${port}/`);
 const footer=page.locator("footer");
 await footer.scrollIntoViewIfNeeded();
 assert.match(await footer.innerText(),/법인 등록주소.*1층/);
 assert.match(await footer.innerText(),/실제 운영사무실.*2층/);
 assert.ok(await footer.evaluate(e=>[...e.querySelectorAll("p")].every(p=>p.scrollWidth<=p.clientWidth+1&&p.getBoundingClientRect().right<=innerWidth+1)));
 await footer.screenshot({path:"browser-evidence/footer-"+width+".png"});
 await page.close();
 }
 const page=await browser.newPage({viewport:{width:390,height:844}});
 await page.goto(`http://127.0.0.1:${port}/`);
 await page.locator('a[href^="/products/"]').first().click();
 await page.getByRole("button",{name:"아르카온 유사상품 추천"}).click();
 const panel=page.locator(".arkaon-assist");
 const text=await panel.innerText();
 assert.match(text,/국내 재고 미확인/);
 assert.match(text,/구매 가능 상품이 아닙니다/);
 assert.equal(text.includes("국내 판매 가능"),false);
 assert.equal(await panel.getByRole("button",{name:/결제|주문|구매하기|주문 변경/}).count(),0);
 assert.ok(await panel.locator('a[href^="/products/"]').count()>0);
 const detail=await page.locator("main").innerText();
 assert.match(detail,/승인된 국내 라이선스 대응 상품이 없습니다/);
 assert.equal(detail.includes("189,000"),false);
 assert.equal(detail.includes("1~3일"),false);
 await panel.screenshot({path:"browser-evidence/recommendations.png"});
 assert.match(text,/75%/);
 assert.match(text,/디자인 사용권/);
 const admin=await browser.newPage({viewport:{width:390,height:844}});
 await admin.goto(`http://127.0.0.1:${port}/admin/`);
 await admin.getByRole("button",{name:"라이선스"}).click();
 assert.match(await admin.locator(".facts").innerText(),/활성화하지 않습니다/);
 await admin.getByRole("button",{name:"생산",exact:true}).click();
 assert.match(await admin.locator(".facts").innerText(),/생산 지시를 내리지 않습니다/);
 await admin.getByRole("button",{name:"라벨",exact:true}).click();
 assert.match(await admin.locator(".facts").innerText(),/승인 없이/);
 await admin.getByRole("button",{name:"전환",exact:true}).click();
 assert.match(await admin.locator(".facts").innerText(),/미국 오리지널을 유지합니다/);
 await admin.getByRole("button",{name:"아르카온"}).click();
 assert.match(await admin.locator(".facts").innerText(),/연결되어 있지 않습니다/);
 await admin.close();
}finally{await browser?.close();server.kill()}
