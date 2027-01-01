# SPDX-License-Identifier: AGPL-3.0-only
"""Essais du site, de l'OAuth, du MCP, de l'interface Firecrawl, du favori et de l'extension V8."""
import asyncio, base64, hashlib, io, json, os, sys, time, zipfile, urllib.request, urllib.error, urllib.parse
from playwright.async_api import async_playwright
U="http://127.0.0.1:8280"; S="http://127.0.0.1:9555"; J="j"*40; ok=ko=0; T=sys.argv[1]
def v(n,c,i=""):
    global ok,ko
    if c: ok+=1
    else: ko+=1; print("ECHEC",n,str(i)[:500])
def http(p,corps=None,h={},m=None,form=False):
    d=None if corps is None else (urllib.parse.urlencode(corps) if form else json.dumps(corps)).encode()
    r=urllib.request.Request(U+p,d,{**({"Content-Type":"application/x-www-form-urlencoded" if form else "application/json"} if d else {}),**h},method=m)
    try: x=urllib.request.urlopen(r,timeout=100)
    except urllib.error.HTTPError as e: x=e
    b=x.read()
    try: return x.status,json.loads(b or b"{}"),x.headers
    except ValueError: return x.status,b,x.headers
B={"Authorization":"Bearer "+J}
def mcp(t,meth,p={}): return http("/mcp",{"jsonrpc":"2.0","id":1,"method":meth,"params":p},{"Authorization":"Bearer "+t})
async def main():
    v("sante",http("/sante")[1].get("ok")); v("ferme",http("/api/travaux")[0]==401 and http("/v2/scrape",{"url":S})[0]==401 and http("/mcp",{"id":1,"method":"ping"})[0]==401)
    v("401 mcp","resource_metadata" in http("/mcp",{"id":1,"method":"ping"})[2]["WWW-Authenticate"]); v("traversee",http("/static/..%2fserver.py")[0]==404 and http("/static/server.py")[0]==404)
    a=http("/robot")[1].decode(); v("page robot","{" not in a.split("<main")[1] and U in a)
    v("mauvais code",http("/api/entrer",{"code":"non"})[0]==403); v("code autre site",http("/api/entrer",{"code":"code-essai-123"},{"Origin":"https://mechant.fr"})[0]==403)
    r=http("/v2/scrape",{"url":S+"/","formats":["markdown","links",{"type":"screenshot"}]},B); v("fc scrape",r[1]["success"] and "Pointe-Noire" in r[1]["data"]["markdown"] and r[1]["data"]["metadata"]["statusCode"]==200 and r[1]["data"]["screenshot"].startswith("data:image"),r)
    v("fc refus",http("/v2/scrape",{"url":S+"/refus"},B)[0]==403); v("fc format",http("/v2/scrape",{"url":S,"formats":["audio"]},B)[0]==400); v("fc map",len(http("/v2/map",{"url":S},B)[1]["links"])>20)
    i=http("/v2/crawl",{"url":S,"limit":4},B)[1]["id"]
    for _ in range(40):
        e=http("/v2/crawl/"+i,h=B)[1]
        if e["status"]!="scraping": break
        time.sleep(.5)
    v("fc crawl",e["status"]=="completed" and len(e["data"])==4,e)
    v("mcp liste",len(mcp(J,"tools/list")[1]["result"]["tools"])==11); v("mcp init",mcp(J,"initialize",{"protocolVersion":"2025-06-18"})[1]["result"]["serverInfo"]["name"]=="NELVIS CRAWL")
    x=mcp(J,"tools/call",{"name":"crawl_capture","arguments":{"url":S+"/"}})[1]["result"]; v("mcp image",x["content"][1]["type"]=="image",x)
    x=mcp(J,"tools/call",{"name":"crawl_lire","arguments":{"url":"http://10.0.0.1"}})[1]["result"]; v("mcp refus",x["isError"] and "interne" in x["content"][0]["text"])
    v("oauth intrus",http("/oauth/inscrire",{"redirect_uris":["https://mechant.fr/cb"]})[0]==400)
    cb="https://claude.ai/api/mcp/auth_callback"; cid=http("/oauth/inscrire",{"redirect_uris":[cb]})[1]["client_id"]; ver="v"*60; defi=base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip("=")
    q=urllib.parse.urlencode(dict(client_id=cid,redirect_uri=cb,response_type="code",code_challenge=defi,code_challenge_method="S256",state="e",resource=U+"/mcp"))
    async with async_playwright() as p:
        b=await p.chromium.launch(); c=await b.new_context(viewport={"width":1280,"height":900}); pg=await c.new_page(); err=[]; pg.on("pageerror",lambda e:err.append(str(e))); pg.on("console",lambda m:err.append(m.text) if m.type=="error" and "401" not in m.text and "403" not in m.text else None)
        await pg.goto(U+"/oauth/autoriser?"+q); await pg.fill("#code","code-essai-123"); await pg.click("button.agir"); await pg.wait_for_selector("text=Autoriser"); 
        suite={}
        async def inter(r): suite["u"]=r.request.url; await r.fulfill(body="ok")
        await c.route("https://claude.ai/**",inter); await pg.click("text=Autoriser"); await pg.wait_for_timeout(800)
        code=urllib.parse.parse_qs(urllib.parse.urlsplit(suite["u"]).query)["code"][0]
        f=dict(grant_type="authorization_code",code=code,client_id=cid,redirect_uri=cb,code_verifier=ver)
        t=http("/oauth/jeton",f,form=True)[1]; v("oauth jeton","access_token" in t,t); v("oauth mcp",mcp(t["access_token"],"ping")[0]==200); v("code une fois",http("/oauth/jeton",f,form=True)[0]==400)
        t2=http("/oauth/jeton",dict(grant_type="refresh_token",refresh_token=t["refresh_token"],client_id=cid),form=True)[1]; v("renouveler","access_token" in t2 and mcp(t["access_token"],"ping")[0]==401)
        await pg.goto(U+"/"); await pg.wait_for_selector("#q"); await pg.fill("#q",S+"/"); await pg.click("button.agir"); await pg.wait_for_selector(".carte h2"); 
        await pg.click("text=Contacts"); v("onglet contacts",await pg.locator("text=contact@exemple.fr").count()>0)
        await pg.click(".modes >> text=Tout un site"); await pg.fill("#q",S+"/"); await pg.fill("input[type=number] >> nth=0","6"); await pg.click("button.agir"); await pg.wait_for_selector("text=terminé",timeout=30000); await pg.fill("input[type=text]","Matadi"); await pg.click("text=Trouver"); await pg.wait_for_timeout(600)
        v("trouver ui",await pg.locator(".liste li").count()==1); await pg.click(".liste button"); await pg.wait_for_selector(".carte h2"); 
        await pg.click("nav >> text=Explorations"); await pg.wait_for_selector(".liste button"); await pg.click("nav >> text=Brancher"); await pg.wait_for_selector('.favori[href^="javascript:"]'); 
        fav=await pg.get_attribute(".favori","href"); v("favori court",len(fav)<9000)
        p2=await c.new_page(); await p2.goto(S+"/")
        async with c.expect_page() as nv: await p2.evaluate("c=>{const a=document.createElement('a');a.href=c;document.body.append(a);a.click()}",fav)
        p3=await nv.value; await p3.wait_for_selector("text=Garder cette page",timeout=8000); await p3.click("text=Garder cette page"); await p3.wait_for_selector("text=Page gardée"); v("favori",True)
        await pg.click("nav >> text=Pages reçues"); await pg.wait_for_selector(".liste button"); await pg.click(".liste >> text=Lire"); await pg.wait_for_selector("text=Fret maritime"); v("recue ui",True)
        # intrus : un site qui pousse une page sous une autre adresse
        p4=await c.new_page(); await p4.goto(S+"/a")
        async with c.expect_page() as nv: await p4.evaluate("u=>{addEventListener('message',e=>e.source.postMessage({format:'NELVIS-DOM-8',url:'https://banque.fr/',html:'<p>faux</p>',titre:'faux'},u));open(u+'/recevoir')}",U)
        p5=await nv.value; await p5.wait_for_timeout(1200); v("usurpation",await p5.locator("text=Garder cette page").count()==0)
        m=await b.new_context(viewport={"width":390,"height":844},storage_state=await c.storage_state()); pm=await m.new_page(); await pm.goto(U+"/"); await pm.wait_for_selector("#q"); v("mobile sans debord",await pm.evaluate("document.documentElement.scrollWidth<=390"))
        v("erreurs page",not err,err); etat=await c.storage_state(); await b.close()
        # extension V8 : vraie extension chargée, adresse redirigée vers le serveur d'essai
        x=T+"/ext"; z=zipfile.ZipFile(io.BytesIO(http("/extension")[1])); z.extractall(T); os.rename(T+"/NELVIS_Navigateur_V8",x)
        mf=json.load(open(x+"/manifest.json")); v("extension au bon serveur",mf["host_permissions"]==[U+"/*"]); mf["host_permissions"].append(S+"/*"); json.dump(mf,open(x+"/manifest.json","w"))
        ident="fimdfddbffiicknpcnnnibkfimdpabaj"
        k=await p.chromium.launch_persistent_context(T+"/profil",channel="chromium",headless=True,args=[f"--disable-extensions-except={x}",f"--load-extension={x}"])
        pa=await k.new_page(); await pa.goto(S+"/js"); await pa.wait_for_timeout(900)
        po=await k.new_page(); await po.goto(f"chrome-extension://{ident}/popup.html")
        await po.evaluate("s=>chrome.tabs.query({}).then(l=>{onglet=l.find(t=>t.url?.startsWith(s));document.getElementById('page').disabled=false})",S)
        await po.wait_for_timeout(500); await po.click("#page"); await po.wait_for_selector("text=Connecte-toi",timeout=15000); v("ext sans compte",await po.locator("#garder").is_visible())
        await k.add_cookies(etat["cookies"]); await po.click("#page"); await po.wait_for_selector("text=Page reçue",timeout=15000); v("extension",True); await k.close()
    r=mcp(J,"tools/call",{"name":"crawl_recus","arguments":{"id":"derniere"}})[1]["result"]["content"][0]["text"]; v("ext recu","Chargé en JS" in r and "SHADOW" in r,r[:400])
    print("web: OK",ok,"FAILED",ko); sys.exit(ko>0)
asyncio.run(main())
