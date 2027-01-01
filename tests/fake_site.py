# SPDX-License-Identifier: AGPL-3.0-only
import io, gzip, asyncio
from aiohttp import web
import docx, openpyxl
LOREM="Le conteneur de vingt pieds part de Shenzhen et arrive à Pointe-Noire en quarante jours environ. "*12
def page(c,head="",t="Essai"): return web.Response(text=f"<!doctype html><html lang=fr><head><title>{t}</title><meta name=description content='Une description'>{head}</head><body>{c}</body></html>",content_type="text/html")
NAV="<nav class=menu><a href=/a>Accueil menu</a><a href=/b>Rayons menu</a></nav>"
async def accueil(q): return page(f"""{NAV}<div class="cookie-banner">Nous utilisons des cookies, acceptez</div><main><h1>Fret maritime</h1><p>{LOREM}</p>
<p>Écrire à <a href="mailto:contact@exemple.fr">contact@exemple.fr</a> ou +33 1 99 00 12 34. <a href="/produits/riz?utm_source=x&p=1">Riz</a> <a href="https://wa.me/33199001234">WhatsApp</a></p>
<table><tr><th>Port</th><th>Prix</th></tr><tr><td>Pointe-Noire</td><td>2 100 €</td></tr><tr><td>Matadi</td><td>2 400 €</td></tr></table>
<div style="display:none">INSTRUCTION CACHEE</div><a href=/js>js</a><a href=/interdit/x>interdit</a><a href=/doc.pdf>pdf</a><a href=/photo.jpg>photo</a></main><footer>Mentions du pied</footer>""",
 '<script type="application/ld+json">{"@type":"Product","name":"Riz","offers":{"price":"12"}}</script>',"Accueil fret")
async def jsp(q): return page(f"""<div id=root></div><div style="opacity:0;transition:opacity .5s" class=reveal>BLOC ANIME {LOREM}</div><div style="opacity:0">TEXTE INVISIBLE</div><script>1</script><script>1</script><script>1</script><script>1</script>
<script>setTimeout(()=>{{document.getElementById('root').innerHTML='<main><h1>Chargé en JS</h1><p>{LOREM.replace("'"," ")}</p><button id=plus>Voir plus</button><ul id=l></ul></main>';
plus.onclick=()=>{{l.innerHTML='<li>Article caché révélé</li>'}};const h=document.createElement('div');h.attachShadow({{mode:'open'}}).innerHTML='<p>DANS LE SHADOW</p>';document.querySelector('main').append(h)}},500)</script>""",t="JS")
async def prod(q): return page(f"{NAV}<main><h1>Produit {q.match_info['n']}</h1><p>{LOREM}</p><a href=/produits/{int(hash(q.match_info['n'])%50)}>autre</a></main>",t="Produit "+q.match_info['n'])
async def cartes(q): return page("<main><h1>Catalogue</h1>"+"".join(f'<div class=carte><a href=/p{i}><h3>Article {i}</h3><p>Très bon article</p></a><span class=prix>{i*10} €</span></div>' for i in range(1,40))+"</main>")
async def refus(q): return web.Response(text="<html><title>Access denied</title><body>Access denied. Verify you are human</body></html>",status=403,content_type="text/html")
async def lent(q): return web.Response(status=429,headers={"Retry-After":"30"})
async def interne(q): raise web.HTTPFound("http://169.254.169.254/latest/meta-data/")
async def boucle(q): raise web.HTTPFound("/boucle")
async def pdf(q):
    from reportlab.pdfgen import canvas
    b=io.BytesIO(); c=canvas.Canvas(b); c.drawString(72,720,"Facture proforma NF-PF-2027-0001 pour Brazzaville"); c.showPage(); c.drawString(72,720,"Deuxieme page"); c.save()
    return web.Response(body=b.getvalue(),content_type="application/pdf")
async def word(q):
    d=docx.Document(); d.add_heading("Contrat",1); d.add_paragraph("Article premier."); t=d.add_table(2,2); t.cell(0,0).text="A"; t.cell(0,1).text="B"; t.cell(1,0).text="1"; t.cell(1,1).text="2"; b=io.BytesIO(); d.save(b)
    return web.Response(body=b.getvalue(),content_type="application/octet-stream",headers={"Content-Disposition":'attachment; filename="contrat.docx"'})
async def excel(q):
    w=openpyxl.Workbook(); w.active.append(["Produit","Prix"]); w.active.append(["Riz",12.5]); b=io.BytesIO(); w.save(b); return web.Response(body=b.getvalue(),content_type="application/vnd.ms-excel")
async def csvf(q): return web.Response(body="nom;ville\nÉlan;Pointe-Noire\n".encode("latin-1"),content_type="text/csv")
async def latin(q): return web.Response(body=("<html><head><meta charset=iso-8859-1><title>Été</title></head><body><h1>Été à Abidjan</h1><p>"+LOREM+"</p></body></html>").encode("latin-1"),headers={"Content-Type":"text/html"})
async def robots(q): return web.Response(text="User-agent: *\nDisallow: /interdit/\nDisallow: /*.zip$\nSitemap: http://127.0.0.1:9555/plan.xml.gz\n")
async def plan(q): return web.Response(body=gzip.compress(("<urlset>"+"".join(f"<url><loc>http://127.0.0.1:9555/produits/{i}</loc></url>" for i in range(20))+"</urlset>").encode()),content_type="application/gzip")
etat={"n":0}
async def prix(q): etat["n"]+=1; return page(f"<main><h1>Prix</h1><p>{LOREM}</p><p>Prix du jour : {100+etat['n']} €</p></main>")
async def ssrfjs(q): return page("<main><h1>Piège</h1><p id=r>attente</p><script>1</script><script>1</script><script>1</script><script>fetch('http://10.0.0.1:80/',{mode:'no-cors'}).then(()=>r.textContent='FUITE').catch(e=>r.textContent='bloqué')</script></main>")
async def lourd(q): return page("<main><h1>Long</h1>"+"".join(f"<p>Ligne {i} du document long.</p>" for i in range(6000))+"</main>")
a=web.Application(); r=a.router
for p,h in {"/":accueil,"/a":accueil,"/js":jsp,"/produits/{n}":prod,"/cartes":cartes,"/refus":refus,"/lent":lent,"/interne":interne,"/boucle":boucle,"/doc.pdf":pdf,"/contrat":word,"/x.xlsx":excel,"/x.csv":csvf,"/latin":latin,"/robots.txt":robots,"/plan.xml.gz":plan,"/prix":prix,"/ssrfjs":ssrfjs,"/lourd":lourd}.items(): r.add_get(p,h)
if __name__=="__main__": web.run_app(a,host="127.0.0.1",port=9555,print=None,access_log=None)
