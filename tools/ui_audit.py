"""網站 UI 驗收（對照專案文件「網頁UI工具庫與標準」）

用法：先 python build_site.py 產生未加密的 docs/index.html，再
  python tools/ui_audit.py [html 路徑]
檢查：淺色／深色 × 320／390px × 每個分頁
  ① 文字對比（一般 4.5:1、大字 3:1；半透明底色會誤報 1.x，需人工確認）
  ② 字級 < 12px ③ 手機輸入框 < 16px ④ 按鈕／連結高度 < 44px（有 ::after 擴大範圍的可忽略）
  ⑤ 頁面左右超出畫面、橫向捲動列也能上下滑 ⑥ 頁面錯誤
  ⑦（12/16 加）負號用了「-」不是「−」 ⑧ 短句（≤40 字）最後一行只剩 1～3 個字
  ⑨ 4 個以內的小標籤／按鈕排不成一排 ⑩ 分頁讀不到資料（「讀不到」「載入失敗」字樣） ⑪ 文字互相重疊
12/16 起用頁面攔截代替 file://，隔夜頁的 json 真的讀得到；另外模擬隔夜頁 4 種狀態
（進場日 13:35 前／後、結算日、週四不做）。截圖存到 /tmp/ui_audit/。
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
 // ⑦ 負號
 const tw=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n,minus=new Set(),orph=new Set(),miss=new Set();
 const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;for(let x=e;x;x=x.parentElement){const c=getComputedStyle(x);if(c.display==='none'||c.visibility==='hidden')return false;if(x.tagName==='DETAILS'&&!x.open&&!e.closest('summary'))return false}return true};
 while(n=tw.nextNode()){const t=n.textContent;if(!t.trim()||!vis(n.parentElement))continue;if(/(^|[^\w\-\/.:])-\d/.test(t))minus.add(t.trim().slice(0,30));if(/讀不到|載入失敗|無法讀取/.test(t))miss.add(t.trim().slice(0,30))}
 out.minus=[...minus].slice(0,6); out.missing=[...miss].slice(0,4);
 // ⑧ 短句孤字
 for(const e of document.querySelectorAll('body *')){const cs=getComputedStyle(e);if(!vis(e)||!/block|flex|grid|list-item/.test(cs.display))continue;
   const tx=e.innerText||'';if(tx.length<4||tx.length>40||e.children.length>3)continue;
   const rg=document.createRange();rg.selectNodeContents(e);const rs=[...rg.getClientRects()].filter(r=>r.width>0);if(!rs.length)continue;
   const fs=parseFloat(cs.fontSize),LN=[];for(const r of [...rs].sort((a,b)=>a.bottom-b.bottom)){const l=LN.find(x=>Math.abs(x.b-r.bottom)<fs*0.7);if(l)l.w+=r.width;else LN.push({b:r.bottom,w:r.width})}
   if(LN.length>=2&&LN[LN.length-1].w<fs*3.2)orph.add(tx.replace(/\s+/g,' ').slice(-12))}
 out.orphan=[...orph].slice(0,6);
 // ⑨ 小組標籤排不成一排
 const rows=new Set();
 for(const e of document.querySelectorAll('body *')){const cs=getComputedStyle(e);if(!vis(e)||!/flex|grid/.test(cs.display))continue;const ch=[...e.children].filter(vis);
   if(/\b(l2|ind|tags|tks|tg)\b/.test(typeof e.className==='string'?e.className:''))continue;   if(ch.length<2||ch.length>4||ch.some(c=>(c.innerText||'').length>14||c.children.length>2))continue;if(cs.flexDirection&&cs.flexDirection.startsWith('column'))continue;if(cs.display.includes('grid')&&cs.gridTemplateColumns.split(' ').length<ch.length)continue;
   const bs=ch.map(c=>c.getBoundingClientRect());if(bs.some(r=>r.top>=bs[0].bottom-2||r.bottom<=bs[0].top+2))rows.add((e.className||e.tagName)+'：'+ch.map(c=>(c.innerText||'').trim()).join('｜').slice(0,40))}
 out.chipRows=[...rows].slice(0,6);
 // ⑪ 文字重疊：同一層的兄弟元素互相蓋到
 const ov=new Set();
 for(const e of document.querySelectorAll('body *')){if(!vis(e))continue;const ch=[...e.children].filter(c=>vis(c)&&(c.innerText||'').trim()&&!/absolute|fixed/.test(getComputedStyle(c).position)&&getComputedStyle(c).display!=='inline');if(ch.length<2||ch.length>12)continue;
   const R=ch.map(c=>c.getBoundingClientRect());for(let i=0;i<R.length;i++)for(let j=i+1;j<R.length;j++){const w=Math.min(R[i].right,R[j].right)-Math.max(R[i].left,R[j].left),h=Math.min(R[i].bottom,R[j].bottom)-Math.max(R[i].top,R[j].top);if(w>2&&h>2)ov.add((ch[i].innerText||'').trim().slice(0,10)+' ⟷ '+(ch[j].innerText||'').trim().slice(0,10))}}
 out.overlap=[...ov].slice(0,6);
 out.overflowX=document.documentElement.scrollWidth-document.documentElement.clientWidth;
 out.vScrollStrips=[...document.querySelectorAll('*')].filter(e=>{const c=getComputedStyle(e);return (c.overflowX==='auto'||c.overflowX==='scroll')&&c.overflowY!=='hidden'&&e.scrollHeight>e.clientHeight+1}).map(e=>String(e.className||e.tagName));
 return out;}
"""

import mimetypes, copy, datetime as _dt
def _today(): return (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=8)).strftime("%Y-%m-%d")
def scenarios(docs):
    """隔夜頁要測的狀態：改 overnight.json / tonight.json 的內容（只在記憶體裡，不動檔案）"""
    try: O = json.load(open(os.path.join(docs, "overnight.json"), encoding="utf-8"))
    except Exception: return {}
    td = _today(); T0 = {"d": "2000-01-01", "hist": []}
    def mk(a, why, tn):
        J = copy.deepcopy(O); c = next((c for c in J.get("cal", []) if c["d"] == td), None)
        if c is None: c = {"d": td, "w": "一"}; J.setdefault("cal", []).insert(0, c)
        c.update(a=a, why=why, c="202701" if a == "進場" else "", x=td if a == "進場" else "")
        J.setdefault("ivf", {})[td] = {"iv": 0.41, "thr": 0.17, "hth": 0.205, "low": False, "high": True, "ivd": td}
        return {"overnight.json": json.dumps(J, ensure_ascii=False), "tonight.json": json.dumps(tn, ensure_ascii=False)}
    T1 = {"d": td, "t": "13:34", "ld": 27, "S": 36000, "F": 35900, "b": -27.8, "pts": -100, "b10": -22.0, "ptsx": -79, "hist": []}
    return {"進場前": mk("進場", "", T0), "進場後": mk("進場", "", T1), "結算日": mk("不進場", "結算日（近月 13:30 到期）", T1), "週四": mk("不進場", "週四", T0)}

async def main(path):
    os.makedirs("/tmp/ui_audit", exist_ok=True); bad = 0
    docs = os.path.dirname(os.path.abspath(path)); entry = os.path.basename(path)
    async def serve(route, over):
        u = route.request.url.split("radar.local/", 1)[1].split("?")[0] or entry
        if u in over: return await route.fulfill(body=over[u], content_type="application/json")
        f = os.path.join(docs, u)
        if os.path.exists(f): return await route.fulfill(path=f, content_type=mimetypes.guess_type(f)[0] or "application/octet-stream")
        await route.fulfill(status=404, body="")
    async def check(pg, label, errs, shot):
        nonlocal bad
        o = await pg.evaluate(JS)
        await pg.screenshot(path=f"/tmp/ui_audit/{shot}.png")
        issues = {k: v for k, v in o.items() if v}
        if errs: issues["errors"] = list(errs)
        if issues: bad += 1; print(f"[{label}]", json.dumps(issues, ensure_ascii=False))
    SC = scenarios(docs)
    async with async_playwright() as p:
        try: b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        except Exception: b = await p.chromium.launch()
        for scheme in ("light", "dark"):
            for w in (320, 390):
                for sc, over in [("", {})] + list(SC.items()):
                    pg = await b.new_page(viewport={"width": w, "height": 844}, device_scale_factor=2, color_scheme=scheme)
                    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
                    await pg.route("https://radar.local/**", (lambda ov: (lambda route: serve(route, ov)))(over))
                    await pg.goto("https://radar.local/" + entry); await pg.wait_for_timeout(1800)
                    if sc:   # 隔夜頁的不同狀態，只看第一個分頁
                        await check(pg, f"{scheme} {w}px 隔夜・{sc}", errs, f"{scheme}_{w}_隔夜_{sc}"); await pg.close(); continue
                    tabs = await pg.evaluate("[...document.querySelectorAll('button[data-r]')].map(e=>'r:'+e.dataset.r)") or [""]
                    navs = await pg.evaluate("[...document.querySelectorAll('nav button')].map((e,i)=>'n:'+(i+1))")
                    for r in tabs + navs[1:]:
                        if r.startswith("r:"): await pg.evaluate("document.querySelector('nav button')&&document.querySelector('nav button').click()"); await pg.click(f'button[data-r="{r[2:]}"]'); await pg.wait_for_timeout(400)
                        elif r.startswith("n:"): await pg.evaluate(f"scrollTo(0,0);document.querySelector('nav button:nth-child({r[2:]})').click()"); await pg.wait_for_timeout(500)
                        await check(pg, f"{scheme} {w}px {r}", errs, f"{scheme}_{w}_{(r or 'page').replace(':','')}")
                    await pg.close()
        await b.close()
    print("UI 驗收：" + ("沒有問題" if not bad else f"{bad} 個畫面有待確認項目（截圖在 /tmp/ui_audit/）"))

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "docs/index.html"))
