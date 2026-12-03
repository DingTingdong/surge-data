"""網站 UI 驗收（對照專案文件「網頁UI工具庫與標準」）

用法：先 python build_site.py 產生未加密的 docs/index.html，再
  python tools/ui_audit.py [html 路徑]
檢查：淺色／深色 × 320／390px × 每個分頁
  ① 文字對比（一般 4.5:1、大字 3:1；半透明底色會誤報 1.x，需人工確認）
  ② 字級 < 12px ③ 手機輸入框 < 16px ④ 按鈕／連結高度 < 44px（有 ::after 擴大範圍的可忽略）
  ⑤ 頁面左右超出畫面、橫向捲動列也能上下滑 ⑥ 頁面錯誤
並把每個分頁截圖存到 /tmp/ui_audit/。
"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright

JS = r"""
() => {
 const L=c=>{const m=c.match(/[\d.]+/g).map(Number);const f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(m[0])+.7152*f(m[1])+.0722*f(m[2])};
 const solid=b=>b&&!/rgba\(.*,\s*0(\.\d+)?\)$/.test(b)&&b!=='transparent';
 const bgOf=e=>{while(e){const b=getComputedStyle(e).backgroundColor;if(solid(b))return b;e=e.parentElement}return getComputedStyle(document.body).backgroundColor};
 const out={small:{},contrast:{},taps:{},inputs:[]};
 for(const e of document.querySelectorAll('body *')){
   const r=e.getBoundingClientRect(); if(!r.width||!r.height) continue;
   const cs=getComputedStyle(e); if(cs.visibility==='hidden'||cs.display==='none') continue;
   const own=[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
   const key=(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:e.tagName.toLowerCase());
   if(own){const fs=parseFloat(cs.fontSize); if(fs<12) out.small[key+' '+fs]=(out.small[key+' '+fs]||0)+1;
     const l1=L(cs.color),l2=L(bgOf(e)); const cr=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05); const need=(fs>=18.66||(fs>=14&&+cs.fontWeight>=700))?3:4.5;
     if(cr<need) out.contrast[key+' '+cs.color]=Math.round(cr*100)/100;}
   if(/^(BUTTON|A|SELECT|INPUT)$/.test(e.tagName)){
     const ex=getComputedStyle(e,'::after').content!=='none';
     if(r.height<44&&!ex&&!['checkbox','radio'].includes(e.type)) out.taps[key+' '+Math.round(r.height)]=(out.taps[key+' '+Math.round(r.height)]||0)+1;
     if(e.tagName!=='BUTTON'&&e.tagName!=='A'&&!['checkbox','radio'].includes(e.type)&&parseFloat(cs.fontSize)<16) out.inputs.push(key+' '+cs.fontSize);}
 }
 out.inputs=[...new Set(out.inputs)];
 out.overflowX=document.documentElement.scrollWidth-document.documentElement.clientWidth;
 out.vScrollStrips=[...document.querySelectorAll('*')].filter(e=>{const c=getComputedStyle(e);return (c.overflowX==='auto'||c.overflowX==='scroll')&&c.overflowY!=='hidden'&&e.scrollHeight>e.clientHeight+1}).map(e=>String(e.className||e.tagName));
 return out;}
"""

async def main(path):
    os.makedirs("/tmp/ui_audit", exist_ok=True); bad = 0
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for scheme in ("light", "dark"):
            for w in (320, 390):
                pg = await b.new_page(viewport={"width": w, "height": 844}, device_scale_factor=2, color_scheme=scheme)
                errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
                await pg.goto("file://" + os.path.abspath(path)); await pg.wait_for_timeout(1500)
                tabs = await pg.evaluate("[...document.querySelectorAll('button[data-r]')].map(e=>'r:'+e.dataset.r)") or [""]
                navs = await pg.evaluate("[...document.querySelectorAll('nav button')].map((e,i)=>'n:'+(i+1))")
                for r in tabs + navs[1:]:
                    if r.startswith("r:"): await pg.evaluate("document.querySelector('nav button')&&document.querySelector('nav button').click()"); await pg.click(f'button[data-r="{r[2:]}"]'); await pg.wait_for_timeout(400)
                    elif r.startswith("n:"): await pg.evaluate(f"scrollTo(0,0);document.querySelector('nav button:nth-child({r[2:]})').click()"); await pg.wait_for_timeout(500)
                    o = await pg.evaluate(JS)
                    await pg.screenshot(path=f"/tmp/ui_audit/{scheme}_{w}_{(r or 'page').replace(':','')}.png")
                    issues = {k: v for k, v in o.items() if v}
                    if errs: issues["errors"] = errs
                    if issues: bad += 1; print(f"[{scheme} {w}px {r}]", json.dumps(issues, ensure_ascii=False))
                await pg.close()
        await b.close()
    print("UI 驗收：" + ("沒有問題" if not bad else f"{bad} 個畫面有待確認項目（截圖在 /tmp/ui_audit/）"))

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "docs/index.html"))
