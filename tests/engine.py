# SPDX-License-Identifier: AGPL-3.0-only
import asyncio, os, sys, time, json
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","app"))
import moteur as m, outils
from travaux import Crawl, Robots
B="http://127.0.0.1:9555"; ok=ko=0
def v(n,c,info=""):
    global ok,ko
    if c: ok+=1
    else: ko+=1; print("ECHEC",n,str(info)[:900])
async def go(c,nom,**a):
    try: return (await outils.executer(c,nom,a))
    except m.Refus as e: return [{"text":"REFUS "+str(e)}]
async def main():
    c=await Crawl().demarrer(); t=lambda r:r[0]["text"]
    x=t(await go(c,"crawl_lire",url=B+"/",contacts=True,liens=True))
    v("accueil",all(s in x for s in("# Fret maritime","| Pointe-Noire | 2 100 € |","lecture rapide","contact@exemple.fr","+33199001234","wa.me")),x)
    v("propre",not any(s in x.split("---\n")[1] for s in("INSTRUCTION CACHEE","Nous utilisons","Accueil menu","Mentions du pied")),x)
    x=t(await go(c,"crawl_lire",url=B+"/js")); v("js",all(s in x for s in("# Chargé en JS","vrai navigateur","DANS LE SHADOW")) and "TEXTE INVISIBLE" not in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/js",principal=False)); v("anime","BLOC ANIME" in x and "TEXTE INVISIBLE" not in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/js",actions=[{"type":"clic","selecteur":"#plus"}])); v("clic","Article caché révélé" in x,x)
    for u,s in(("/doc.pdf","NF-PF-2027-0001"),("/contrat","# Contrat"),("/x.xlsx","| Riz | 12.5 |"),("/x.csv","| Élan | Pointe-Noire |"),("/latin","Été à Abidjan")):
        x=t(await go(c,"crawl_lire",url=B+u)); v(u,s in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/refus")); v("refus","refuse les robots" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/lent")); v("429","ralentir" in x and "30" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/rien")); v("404","introuvable" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/interne")); v("redirection interne","interdite" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/interne",rendu="navigateur")); v("redirection interne nav","REFUS" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/boucle")); v("boucle","REFUS" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/ssrfjs",rendu="navigateur")); v("fetch interne","FUITE" not in x and "bloqué" in x,x)
    for u in("http://10.0.0.1/","http://169.254.169.254/","http://[::ffff:10.0.0.1]/","http://[64:ff9b::a00:1]/","file:///etc/passwd","ftp://a.b/","http://u:p@exemple.fr/","javascript:alert(1)","http://192.168.1.1:443/",""):
        x=t(await go(c,"crawl_lire",url=u)); v("interdit "+u,"REFUS" in x,x)
    x=t(await go(c,"crawl_lire",url=B+"/lourd",max_caracteres=5000)); v("suite","debut=" in x and len(x)<6500,x[-200:])
    d=int(x.rsplit("debut=",1)[1].split("]")[0]); y=t(await go(c,"crawl_lire",url=B+"/lourd",debut=d,max_caracteres=5000)); v("suite2",y.startswith("\nLigne") or "Ligne" in y[:20],y[:100])
    x=t(await go(c,"crawl_extraire",url=B+"/cartes",champs={"h":"h1","p":{"selecteur":".carte","champs":{"n":"h3","prix":".prix","l":"a@href"}},"faux":"[["}))
    j=json.loads(x); v("champs",len(j["champs"]["p"])==39 and j["champs"]["p"][0]=={"n":"Article 1","prix":"10 €","l":B+"/p1"} and j["champs"]["faux"]=="sélecteur invalide",x)
    x=t(await go(c,"crawl_lire",url=B+"/cartes")); v("cartes","[Article 1 Très bon article]" in x and "10 €" in x,x[:600])
    x=json.loads(t(await go(c,"crawl_extraire",url=B+"/"))); v("extraire",x["structure"][0]["name"]=="Riz" and x["tableaux"][0]["lignes"][1][1]=="2 100 €" and x["contacts"]["emails"]==["contact@exemple.fr"],x)
    x=t(await go(c,"crawl_plan_site",url=B)); v("plan","/produits/19" in x and "photo.jpg" not in x and "utm_source" not in x,x)
    x=t(await go(c,"crawl_plan_site",url=B,chercher="riz")); v("plan filtre","1 adresses" in x,x)
    t0=time.time(); x=t(await go(c,"crawl_explorer",url=B+"/",limite=12)); v("explorer","12 pages lues" in x and "terminé" in x,x[:600]); pass
    i=x.split("Travail ")[1][:10]; x=t(await go(c,"crawl_resultats",id=i,motif="Matadi")); v("motif","1 pages contenant" in x and "2 400" in x,x[:600])
    x=t(await go(c,"crawl_explorer",url=B+"/interdit/x")); v("robots","robots.txt" in x and "REFUS" in x,x)
    x=t(await go(c,"crawl_explorer",url=B+"/",limite=5,inclure="^/(interdit|doc)",profondeur=1)); v("exclue","1 interdites" in x and "NF-PF" in x,x[:900])
    x=t(await go(c,"crawl_lot",urls=[B+"/doc.pdf",B+"/rien","http://10.0.0.1/"])); v("lot","Adresses refusées : http://10.0.0.1/" in x and "1 pages lues, 1 en erreur" in x,x[:600])
    x=t(await go(c,"crawl_comparer",url=B+"/prix")); v("repere","Première lecture" in x,x)
    x=t(await go(c,"crawl_comparer",url=B+"/prix")); v("change","+ Prix du jour : 102" in x and "- Prix du jour : 101" in x,x)
    x=await go(c,"crawl_capture",url=B+"/cartes",entiere=True,mobile=True); v("capture",len(x)>=3 and x[1]["type"]=="image",len(x))
    r=c.recevoir({"format":"NELVIS-DOM-4","url":"https://prive.exemple/x","html":"<html><title>Ma page</title><body><h1>Privé</h1><p>texte</p></body></html>"}); x=t(await go(c,"crawl_recus",id="derniere")); v("recu","# Ma page" in x and "Privé" in x,x)
    R=Robots("User-agent: gptbot\nUser-agent: *\nDisallow: /\nAllow: /pub/\nCrawl-delay: 2\n\nUser-agent: nelviscrawl\nDisallow: /x*y$"); v("groupe",R.permis("http://a/b") and not R.permis("http://a/xzzy") and R.permis("http://a/xzzyb"))
    R=Robots("User-agent: *\nDisallow: /\nAllow: /pub/\nCrawl-delay: 2"); v("longueur",R.permis("http://a/pub/1") and not R.permis("http://a/b") and R.delai==2)
    m.ESSAI=False; v("prod loopback",not m.ip_ok("127.0.0.1",80) and not m.ip_ok("::1",80) and not m.ip_ok("172.18.0.1",80) and m.ip_ok("1.1.1.1",443)); m.MES_IP.add("1.0.0.1"); v("ip serveur",not m.ip_ok("1.0.0.1",8080) and m.ip_ok("1.0.0.1",443))
    for u in("http://127.0.0.1/","http://localhost/","http://2130706433/","http://0x7f.1/","http://0/","https://exemple.fr:22/"):
        x=t(await go(c,"crawl_lire",url=u,rendu="rapide")); v("prod "+u,"REFUS" in x and ("interdite" in x or "Port" in x),x)
    await c.fermer(); print("engine: OK",ok,"FAILED",ko); sys.exit(ko>0)
asyncio.run(main())
