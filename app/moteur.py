# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026-2027 NELVIS ASSURANCES ET CRÉDIT
"""NELVIS CRAWL 8 - moteur de lecture : adresses filtrées, lecture rapide, navigateur, documents, mise en forme."""
import asyncio, base64, csv, gzip, io, ipaddress, json, os, re, socket, threading, time, zipfile
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver
from bs4 import BeautifulSoup, Comment
from markdownify import MarkdownConverter
from yarl import URL

ICI = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("NCRAWL_URL", "http://127.0.0.1:8280").rstrip("/")
AGENT = f"Mozilla/5.0 (compatible; NELVISCrawl/8.1; +{BASE}/robot)"
ENTETES = {"User-Agent": AGENT, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.7",
           "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7", "Accept-Encoding": "gzip, deflate"}
PORTS = {80, 443, 8080, 8443}
MES_IP = set(os.environ.get("NCRAWL_MES_IP", "").split())
ESSAI = os.environ.get("NCRAWL_ESSAI") == "1"  # essais sur la machine du développeur, jamais en production
INTERDITS = [ipaddress.ip_network(x) for x in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32")]
MAXI_PAGE, MAXI_DOC = 12_000_000, 30_000_000
REFUS = re.compile(r"security checkpoint|just a moment|verify (that )?you.{0,12}(human|not a robot)|access denied|attention required|"
                   r"captcha|vérification de votre navigateur|are you a robot|unusual traffic|pardon our interruption|checking your browser|vérification de sécurité en cours|trafic inhabituel|faites glisser pour v|êtes un humain|pas un robot", re.I)


class Refus(Exception):
    """Message que l'on peut montrer tel quel."""


# ---------- adresses : jamais de réseau interne ----------
def ip_ok(ip, port):
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    if ESSAI and a.is_loopback: return True
    if a.version == 6 and any(a in r for r in INTERDITS): return False
    if str(a) in MES_IP: return port in (80, 443)
    return a.is_global and not a.is_multicast


async def resoudre(hote, port):
    try: infos = await asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError): raise Refus("Site introuvable : ce nom de domaine n'existe pas ou ne répond pas.")
    ips = list(dict.fromkeys(i[4][0] for i in infos))
    bons = [i for i in ips if ip_ok(i, port)]
    if not bons: raise Refus("Adresse interne : lecture interdite.")
    return sorted(bons, key=lambda i: ":" in i)


class Resolveur(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        try: ips = await resoudre(host, port)
        except Refus as e: raise OSError(str(e))
        return [{"hostname": host, "host": i, "port": port, "family": socket.AF_INET6 if ":" in i else socket.AF_INET, "proto": 0, "flags": socket.AI_NUMERICHOST} for i in ips]

    async def close(self): pass


def adresse(u):
    """Rend l'adresse vérifiée, ou refuse."""
    u = str(u or "").strip()
    if not u or len(u) > 4000: raise Refus("Adresse vide ou trop longue.")
    if not re.match(r"^[a-z][a-z0-9+.-]*:", u, re.I) or re.match(r"^[\w.-]+:\d+(/|$)", u): u = "https://" + u.lstrip("/")
    try:
        y = URL(u); port = y.port
    except (ValueError, TypeError): raise Refus("Adresse invalide.")
    if y.scheme not in ("http", "https") or not y.host: raise Refus("Adresse invalide : il faut une page http ou https.")
    if y.user or y.password: raise Refus("Adresse refusée : elle contient un identifiant ou un mot de passe.")
    if port not in PORTS and not ESSAI: raise Refus("Port non autorisé.")
    try: lit = ipaddress.ip_address(y.host)
    except ValueError: lit = None
    if lit is None and re.fullmatch(r"[\d.]+|0x[\da-fx.]+", y.host, re.I): raise Refus("Adresse interne : lecture interdite.")
    if lit is not None and not ip_ok(str(lit), port): raise Refus("Adresse interne : lecture interdite.")
    return y.with_fragment(None)


PISTAGE = re.compile(r"^(utm_\w+|fbclid|gclid|msclkid|mc_[ce]id|igshid|yclid|_ga|ref_src)$", re.I)


def normaliser(u):
    """Une seule écriture par page, pour ne pas lire deux fois la même."""
    y = adresse(u)
    q = [(k, v) for k, v in y.query.items() if not PISTAGE.match(k)]
    return str(y.with_query(q) if len(q) != len(y.query) else y)


class Filtre:
    """Petit relais local : tout ce que charge le navigateur passe ici, les adresses internes sont bloquées."""
    async def demarrer(self):
        self.s = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self.s.sockets[0].getsockname()[1]
        return self

    async def _client(self, r, w):
        w2 = None
        try:
            tete = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 30)
            l1, reste = tete.split(b"\r\n", 1)
            methode, cible, version = l1.decode("latin-1").split(" ")
            if methode == "CONNECT": hote, _, port = cible.rpartition(":"); port = int(port)
            else: u = urlsplit(cible); hote, port = u.hostname, u.port or 80
            if port not in PORTS and not ESSAI: raise Refus("port")
            ips = await resoudre(hote.strip("[]"), port)
            for n, ip in enumerate(ips[:3]):
                try: r2, w2 = await asyncio.wait_for(asyncio.open_connection(ip, port), 12); break
                except (OSError, asyncio.TimeoutError):
                    if n == len(ips[:3]) - 1: raise
            if methode == "CONNECT": w.write(b"HTTP/1.1 200 OK\r\n\r\n"); await w.drain()
            else:
                lignes = [l for l in reste.split(b"\r\n") if l and not re.match(rb"(proxy-|connection:)", l, re.I)]
                chemin = (u.path or "/") + ("?" + u.query if u.query else "")
                w2.write(f"{methode} {chemin} {version}\r\n".encode("latin-1") + b"\r\n".join(lignes) + b"\r\nConnection: close\r\n\r\n"); await w2.drain()

            async def tuyau(a, b):
                try:
                    while (m := await a.read(65536)): b.write(m); await b.drain()
                except (OSError, asyncio.IncompleteReadError): pass
                finally:
                    try: b.close()
                    except OSError: pass
            await asyncio.gather(tuyau(r, w2), tuyau(r2, w))
        except Exception: pass  # refus ou panne : on raccroche, la page ne peut pas faire la différence
        finally:
            for x in (w, w2):
                if x:
                    try: x.close()
                    except Exception: pass


# ---------- lecture rapide ----------
class Lecteur:
    """Télécharge sans navigateur. Chaque redirection est revérifiée."""
    async def demarrer(self):
        self.c = aiohttp.TCPConnector(resolver=Resolveur(), use_dns_cache=False, limit=24, limit_per_host=4)
        return self

    async def fermer(self): await self.c.close()

    async def prendre(self, url, maxi=MAXI_DOC, delai=25, entetes=None):
        y = adresse(url)
        async with aiohttp.ClientSession(connector=self.c, connector_owner=False, cookie_jar=aiohttp.CookieJar(), max_line_size=16384, max_field_size=32768) as s:
            for _ in range(10):
                try:
                    async with s.get(y, allow_redirects=False, headers={**ENTETES, **(entetes or {})}, timeout=aiohttp.ClientTimeout(total=delai, connect=12)) as r:
                        if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                            y = adresse(urljoin(str(y), r.headers["Location"])); continue
                        corps, coupe = bytearray(), False
                        async for m in r.content.iter_chunked(65536):
                            corps += m
                            if len(corps) > maxi: coupe = True; break
                        return {"statut": r.status, "url": str(y), "type": (r.headers.get("Content-Type") or "").lower(), "corps": bytes(corps), "coupe": coupe,
                                "attente": r.headers.get("Retry-After", ""), "nom": r.headers.get("Content-Disposition", "")}
                except asyncio.TimeoutError: raise Refus("Le site a mis trop de temps à répondre.")
                except aiohttp.ClientError as e:
                    t = f"{e} {getattr(e, 'os_error', '')} {e.__cause__}"
                    if "interne" in t: raise Refus("Adresse interne : lecture interdite.")
                    if "introuvable" in t: raise Refus("Site introuvable : ce nom de domaine n'existe pas ou ne répond pas.")
                    raise Refus("Connexion impossible : " + ("certificat de sécurité invalide." if "ertificate" in t else "le site n'a pas répondu correctement."))
            raise Refus("Trop de redirections.")


def decoder(corps, typ=""):
    m = re.search(r"charset=[\"']?([\w-]+)", typ) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", corps[:4096], re.I)
    noms = [m[1].decode() if m and isinstance(m[1], bytes) else m[1]] if m else []
    for n in noms + ["utf-8"]:
        try: return corps.decode(n)
        except (LookupError, UnicodeDecodeError): pass
    if len(corps) < 3000: return corps.decode("cp1252", "replace")
    from charset_normalizer import from_bytes
    b = from_bytes(corps[:200_000]).best()
    return corps.decode(b.encoding if b else "latin-1", "replace")


# ---------- navigateur ----------
LECTURE = open(os.path.join(ICI, "lecture.js"), encoding="utf-8").read()
CACHER = ("#onetrust-consent-sdk,#CybotCookiebotDialog,#didomi-host,#tarteaucitronRoot,.cc-window,#cookie-law-info-bar,#axeptio_overlay,.cky-consent-container,"
          "#usercentrics-root,.fc-consent-root,#qc-cmp2-container{display:none!important}")


class Navigateur:
    def __init__(self, filtre, places=3): self.f, self.sem, self.v, self.b, self.n, self.occupes = filtre, asyncio.Semaphore(places), asyncio.Lock(), None, 0, 0

    async def _pret(self):
        from playwright.async_api import async_playwright
        async with self.v:
            if self.b and self.b.is_connected() and (self.n < 150 or self.occupes > 1): return self.b
            await self.fermer()
            self.p = await async_playwright().start()
            self.b = await self.p.chromium.launch(args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-dev-shm-usage", "--mute-audio"],
                                                  proxy={"server": f"http://127.0.0.1:{self.f.port}", "bypass": "<-loopback>"}, **({"executable_path": os.environ["NCRAWL_CHROME"]} if os.environ.get("NCRAWL_CHROME") else {}))
            self.n = 0
            return self.b

    async def fermer(self):
        for x, m in ((self.b, "close"), (getattr(self, "p", None), "stop")):
            if x:
                try: await asyncio.wait_for(getattr(x, m)(), 10)
                except Exception: pass
        self.b = self.p = None

    async def ouvrir(self, url, attendre=0, selecteur="", actions=(), mobile=False, capture="", defiler=True):
        u = str(adresse(url))
        async with self.sem:
            self.occupes += 1
            try:
                async with asyncio.timeout(95): return await self._ouvrir(u, attendre, selecteur, actions, mobile, capture, defiler)
            except TimeoutError: raise Refus("La page est trop longue à charger dans le navigateur.")
            except Refus: raise
            except Exception as e:
                print("navigateur:", type(e).__name__, str(e)[:200].replace("\n", " "), flush=True); self.n = 999
                raise Refus("Le navigateur n'a pas pu lire cette page.")
            finally: self.occupes -= 1

    async def _ouvrir(self, u, attendre, selecteur, actions, mobile, capture, defiler):
        b = await self._pret(); self.n += 1
        forme = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2} if mobile else {"viewport": {"width": 1280, "height": 900}}
        ctx = await b.new_context(locale="fr-FR", timezone_id="Europe/Paris", service_workers="block", accept_downloads=False, **forme)
        try:
            page = await ctx.new_page()
            page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
            if not capture:
                async def tri(r): await (r.abort() if r.request.resource_type in ("image", "media", "font") else r.continue_())
                await ctx.route("**/*", tri)
            try: rep = await page.goto(u, timeout=35000, wait_until="domcontentloaded")
            except Exception as e:
                t = str(e)
                if "Download is starting" in t or "ERR_ABORTED" in t: raise Refus("TELECHARGEMENT")
                if "ERR_TUNNEL" in t or "ERR_NAME" in t or "ERR_PROXY" in t: raise Refus("Le site ne répond pas.")
                raise Refus("Ouverture impossible : " + ("délai dépassé." if "Timeout" in t else (re.findall(r"ERR_\w+", t) or ["page non chargée"])[0] + "."))
            try: await page.wait_for_load_state("networkidle", timeout=6000)
            except Exception: pass
            if selecteur:
                try: await page.wait_for_selector(selecteur, timeout=15000)
                except Exception: pass
            await page.wait_for_timeout(min(max(int(attendre or 0), 400), 20000))
            notes = []
            for a in list(actions or [])[:15]:
                try:
                    if a.get("type") == "clic": await page.click(str(a.get("selecteur")), timeout=6000); await page.wait_for_timeout(1200)
                    elif a.get("type") == "defiler": await page.mouse.wheel(0, int(a.get("pixels") or 1500)); await page.wait_for_timeout(600)
                    elif a.get("type") == "attendre": await page.wait_for_timeout(min(int(a.get("ms") or 1000), 10000))
                    else: notes.append(f"action inconnue : {a.get('type')}")
                except Exception: notes.append(f"action sans effet : {a.get('type')} {a.get('selecteur', '')}".strip())
            if defiler:
                for _ in range(25):
                    fin = await page.evaluate("()=>{window.scrollBy(0,innerHeight*1.5);return scrollY+innerHeight>=document.documentElement.scrollHeight-5}")
                    await page.wait_for_timeout(180)
                    if fin: break
                await page.evaluate("()=>window.scrollTo(0,0)")
            images = []
            if capture:
                await page.add_style_tag(content=CACHER)
                await page.wait_for_timeout(300)
                large, pas = (390, 1500) if mobile else (1280, 1600)
                if capture == "entiere":
                    haut = await page.evaluate("()=>document.documentElement.scrollHeight")
                    for i in range(min(6, max(1, -(-haut // pas)))):
                        images.append(await page.screenshot(type="jpeg", quality=68, full_page=True, scale="css", clip={"x": 0, "y": i * pas, "width": large, "height": min(pas, haut - i * pas)}))
                    if haut > 6 * pas: notes.append("page très longue : les 6 premières parties sont rendues")
                else: images.append(await page.screenshot(type="jpeg", quality=72, scale="css"))
            d = await page.evaluate(LECTURE + "\n;__nelvisLire({complet:true})")
            return {"statut": rep.status if rep else 200, "url": page.url, "html": d["html"], "titre": d["titre"], "coupe": d["tronque"], "images": images, "notes": notes,
                    "type": (rep.headers.get("content-type", "") if rep else "").lower(), "attente": (rep.headers.get("retry-after", "") if rep else "")}
        finally:
            try: await asyncio.wait_for(ctx.close(), 8)
            except Exception: self.n = 999


# ---------- documents ----------
_pdf = threading.Lock()


def _zip_sain(o):
    z = zipfile.ZipFile(io.BytesIO(o))
    if sum(i.file_size for i in z.infolist()) > 250_000_000: raise Refus("Document trop volumineux une fois ouvert.")
    return z


def _cellule(v): return str("" if v is None else v).replace("|", "\\|").replace("\n", " ").strip()


def _tableau(lignes):
    lignes = [l for l in lignes if any(_cellule(c) for c in l)]
    if not lignes: return ""
    n = max(len(l) for l in lignes)
    lignes = [[_cellule(c) for c in l] + [""] * (n - len(l)) for l in lignes]
    return "\n".join(["| " + " | ".join(lignes[0]) + " |", "|" + " --- |" * n] + ["| " + " | ".join(l) + " |" for l in lignes[1:]])


def document(o, typ, url, nom=""):
    """Rend (genre, markdown, notes) pour un fichier qui n'est pas une page web, ou None."""
    ext = (re.search(r"\.(\w{2,5})(?:[?\"';]|$)", (nom or "") + " " + urlsplit(url).path) or [0, ""])[1].lower()
    if o[:5] == b"%PDF-" or "application/pdf" in typ:
        import pypdfium2 as pdfium
        with _pdf:
            try: d = pdfium.PdfDocument(o)
            except Exception: raise Refus("PDF illisible ou protégé par un mot de passe.")
            n = len(d); morceaux = []
            for i in range(min(n, 400)):
                t = d[i].get_textpage(); x = t.get_text_bounded().replace("\r\n", "\n").strip(); t.close()
                morceaux.append(f"## Page {i + 1}\n\n{x}")
            d.close()
        notes = ["PDF scanné : il contient des images de pages, sans texte à lire"] if sum(len(m) for m in morceaux) < 40 * max(1, min(n, 400)) else []
        if n > 400: notes.append(f"{n} pages : les 400 premières sont lues")
        return "PDF", "\n\n".join(morceaux), notes
    if o[:4] == b"PK\x03\x04":
        z = _zip_sain(o); noms = set(z.namelist())
        if "word/document.xml" in noms:
            import docx
            d = docx.Document(io.BytesIO(o)); s = []
            for e in d.iter_inner_content():
                if hasattr(e, "rows"): s.append(_tableau([[c.text for c in r.cells] for r in e.rows]))
                elif e.text.strip():
                    m = re.match(r"(?:Heading|Titre) (\d)", e.style.name or "")
                    s.append(("#" * int(m[1]) + " " if m else "- " if "List" in (e.style.name or "") else "") + e.text.strip())
            return "Word", "\n\n".join(s), []
        if "xl/workbook.xml" in noms:
            import openpyxl
            w = openpyxl.load_workbook(io.BytesIO(o), read_only=True, data_only=True); s = []
            for f in w.worksheets[:40]:
                l = [r for _, r in zip(range(3000), f.iter_rows(values_only=True))]
                s.append(f"## {f.title}\n\n{_tableau(l)}")
            return "Excel", "\n\n".join(s), []
        if "ppt/presentation.xml" in noms:
            from lxml import etree
            p = etree.XMLParser(resolve_entities=False, no_network=True); s = []
            for i in range(1, 400):
                if f"ppt/slides/slide{i}.xml" not in noms: break
                x = etree.fromstring(z.read(f"ppt/slides/slide{i}.xml"), p)
                t = ["".join(a.itertext()).strip() for a in x.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}p")]
                s.append(f"## Diapositive {i}\n\n" + "\n\n".join(a for a in t if a))
            return "PowerPoint", "\n\n".join(s), []
        raise Refus("Archive ou format de fichier non pris en charge.")
    if "html" in typ: return None
    debut = o[:600].lstrip().lower()
    if (debut.startswith((b"<!doctype html", b"<html")) or b"<html" in debut) and "xml" not in typ.replace("xhtml", ""): return None
    if "csv" in typ or ext == "csv":
        t = decoder(o, typ)
        try: sep = csv.Sniffer().sniff(t[:4000], ",;\t|").delimiter
        except csv.Error: sep = ","
        return "CSV", _tableau([r for _, r in zip(range(5000), csv.reader(io.StringIO(t), delimiter=sep))]), []
    if "json" in typ or ext == "json":
        t = decoder(o, typ)
        try: t = json.dumps(json.loads(t), ensure_ascii=False, indent=1)
        except ValueError: pass
        return "JSON", t, []
    if "xml" in typ or ext in ("xml", "rss"):
        s = BeautifulSoup(o, "xml"); art = s.find_all(["item", "entry"])[:300]
        if art:
            f = lambda a, *n: next((x.get_text(" ", strip=True) or x.get("href", "") for x in (a.find(k) for k in n) if x), "")
            return "Flux", "\n\n".join(f"- [{f(a, 'title')}]({f(a, 'link', 'guid')}) {f(a, 'pubDate', 'published', 'updated')}\n  " + BeautifulSoup(f(a, "description", "summary"), "lxml").get_text(" ", strip=True)[:400] for a in art), []
        return "XML", decoder(o, typ), []
    if typ.startswith("text/") or not typ: return "Texte", decoder(o, typ), []
    if typ.startswith(("image/", "video/", "audio/", "font/")): raise Refus("Ce lien mène à une image, un son ou une vidéo, pas à une page à lire.")
    raise Refus("Format de fichier non pris en charge.")


# ---------- mise en forme ----------
JETER = "script,style,noscript,template,iframe,svg,canvas,object,embed,video,audio,input,button,select,textarea,dialog,link,meta"
BRUIT = re.compile(r"(^|[\s_-])(cookie|consent|gdpr|rgpd|newsletter|popup|modal|overlay|breadcrumbs?|sidebar|side-bar|navbar|nav|menu|social|share|sharing|advert|ads?|banner-ad|"
                   r"related-posts|skip-link|toolbar|lang-selector|footer|site-header|back-to-top)([\s_-]|$)", re.I)


def _texte(n): return re.sub(r"\s+", " ", n.get_text(" ", strip=True)) if n else ""


def soupe(html): return BeautifulSoup(html, "lxml")


def nettoyer(s, principal=True, inclure="", exclure=""):
    """Rend le noeud utile de la page. Modifie la soupe reçue."""
    for c in s.find_all(string=lambda x: isinstance(x, Comment)): c.extract()
    for n in s.select(JETER): n.decompose()
    for n in s.find_all(lambda t: t.has_attr("hidden") or t.get("aria-hidden") == "true" or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", t.get("style") or "")):
        if not n.decomposed: n.decompose()
    corps = s.body or s
    if exclure:
        for n in corps.select(exclure):
            if not n.decomposed: n.decompose()
    if inclure:
        boite = s.new_tag("div")
        for n in corps.select(inclure): boite.append(n.extract())
        return boite
    if not principal: return corps
    tout = len(_texte(corps))
    mains = [m for m in corps.select("main,[role=main]") if len(_texte(m)) > 250]
    if len(mains) == 1 and len(_texte(mains[0])) > 0.2 * tout: zone = mains[0]
    else: zone = corps
    avant = len(_texte(zone))
    for n in zone.find_all(["nav", "footer", "aside", "header", "div", "section", "ul", "form"]):
        if n.decomposed: continue
        dans_article = n.find_parent(["article", "main"]) is not None
        gros = n.find(["main", "article"]) is not None or (n.find("h1") is not None and n.name != "nav")
        marque = BRUIT.search(" ".join(n.get("class") or []) + " " + (n.get("id") or "")) is not None
        vise = n.name in ("nav", "footer") or n.get("role") in ("navigation", "contentinfo", "banner", "dialog") or (n.name in ("header", "aside") and not dans_article) or marque
        if vise and not gros and len(_texte(n)) < (0.25 if marque and n.name in ("div", "section", "ul", "form") else 0.5) * max(avant, 1): n.decompose()
    return zone if len(_texte(zone)) >= 120 or avant < 120 else corps


class Forme(MarkdownConverter):
    def convert_a(self, el, text, parent_tags=None, **k):
        t = re.sub(r"(^|\s)#{1,6}\s+", r"\1", re.sub(r"\s+", " ", text or "")).strip(); h = el.get("href") or ""
        if not t: return ""
        if not h.startswith(("http", "mailto:", "tel:")): return " " + t + " " if text[:1].isspace() else t
        colle = getattr(el.next_sibling, "name", None) in ("a", "span", "button")  # liens collés dans la page : on les sépare
        return ("" if not text[:1].isspace() else " ") + f"[{t}]({h})" + (" " if text[-1:].isspace() or colle else "")

    def convert_img(self, el, text, parent_tags=None, **k):
        src, alt = el.get("src") or "", re.sub(r"\s+", " ", el.get("alt") or "").strip()
        return f"![{alt}]({src})" if self.options.get("images") and src.startswith("http") else ""


def _absolu(n, base):
    for a in n.find_all("a", href=True):
        h = a["href"].strip()
        try: a["href"] = h if h.startswith(("mailto:", "tel:")) else "" if h.startswith(("javascript:", "#", "data:")) else urljoin(base, h)
        except ValueError: a["href"] = ""
    for i in n.find_all("img"):
        src = i.get("src") or ""
        if not src or src.startswith("data:"): src = i.get("data-src") or i.get("data-lazy-src") or (i.get("srcset") or i.get("data-srcset") or "").split(" ")[0]
        try: i["src"] = urljoin(base, src) if src and not src.startswith("data:") else ""
        except ValueError: i["src"] = ""


def markdown(n, images=False):
    t = Forme(heading_style="ATX", bullets="-", table_infer_header=True, images=images, escape_asterisks=False, escape_underscores=False, escape_misc=False).convert_soup(n)
    t = "\n".join(l.rstrip() for l in t.replace("\u00a0", " ").replace("\u200b", "").split("\n"))
    t = re.sub(r"(?m)^\s*(-|\d+\.|#{1,6}|\|(?:\s*\|)+)\s*$\n?", "", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def meta(s, url=""):
    m = {}
    def v(*c):
        for x in c:
            e = s.select_one(x)
            if e and (e.get("content") or e.get("href") or "").strip(): return re.sub(r"\s+", " ", (e.get("content") or e.get("href")).strip())[:600]
    m["titre"] = (_texte(s.title)[:300] if s.title else "") or v('meta[property="og:title"]') or _texte(s.h1)[:300]
    m["description"] = v('meta[name="description"]', 'meta[property="og:description"]')
    m["langue"] = (s.html.get("lang") if s.html else None) or None
    m["canonique"] = v('link[rel="canonical"]')
    m["image"] = v('meta[property="og:image"]')
    m["publie"] = v('meta[property="article:published_time"]', 'meta[name="date"]', 'meta[itemprop="datePublished"]')
    m["modifie"] = v('meta[property="article:modified_time"]')
    m["auteur"] = v('meta[name="author"]', 'meta[property="article:author"]')
    m["site"] = v('meta[property="og:site_name"]')
    return {k: x for k, x in m.items() if x}


MAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,24}(?![\w-])", re.I)
TEL = re.compile(r"(?<![\w/=.-])(?:\+|00)\d{1,3}[\s().-]?(?:\d[\s().-]{0,2}){6,12}\d(?!\w)")


def contacts(s):
    t = _texte(s.body or s)
    mails = {a["href"][7:].split("?")[0].strip().lower() for a in s.select('a[href^="mailto:"]')} | {m.lower() for m in MAIL.findall(t)}
    tels = {re.sub(r"[^\d+]", "", a["href"][4:]) for a in s.select('a[href^="tel:"]')} | {re.sub(r"[^\d+]", "", x) for x in TEL.findall(t)}
    res = sorted({a["href"].split("?")[0] for a in s.select("a[href]") if re.match(r"https?://(www\.|[a-z]{2}-[a-z]{2}\.)?(facebook|linkedin|instagram|x|twitter|youtube|tiktok)\.com/[^/?]+", a["href"] or "") and "/share" not in a["href"]}
                 | {a["href"] for a in s.select("a[href]") if re.match(r"https?://(wa\.me|api\.whatsapp\.com)/", a["href"] or "")})
    return {"emails": sorted(m for m in mails if MAIL.fullmatch(m) and not re.search(r"\.(png|jpe?g|gif|webp|svg)$", m))[:100], "telephones": sorted(x for x in tels if 8 <= len(x) <= 17)[:100], "reseaux": res[:40]}


def tableaux(n):
    r = []
    for t in n.find_all("table"):
        if t.find("table"): continue
        l = [[_texte(c) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]
        l = [x for x in l if any(x)]
        if len(l) >= 2 and max(map(len, l)) >= 2: r.append({"titre": _texte(t.caption) if t.caption else "", "lignes": l[:2000]})
    return r[:40]


def structure(html):
    r = []
    for s in BeautifulSoup(html, "lxml").select('script[type="application/ld+json"]'):
        try: d = json.loads(re.sub(r"^\s*<!--|-->\s*$", "", s.string or s.get_text()), strict=False)
        except (ValueError, TypeError): continue
        for x in d if isinstance(d, list) else [d]:
            if isinstance(x, dict): r += x["@graph"] if isinstance(x.get("@graph"), list) else [x]
    return r[:60]


def regles(s, r, base):
    """Extraction par sélecteurs : {"nom": "h1"}, {"lien": "a.produit@href"}, {"articles": {"selecteur": ".carte", "champs": {...}}}"""
    def un(n, c):
        sel, _, att = str(c).rpartition("@") if "@" in str(c) else (str(c), "", "")
        e = n.select_one(sel) if sel else n
        if e is None: return None
        x = e.get(att) if att else _texte(e)
        x = " ".join(x) if isinstance(x, list) else x
        return urljoin(base, x) if att in ("href", "src") and x else x
    out = {}
    for k, c in r.items():
        try:
            if isinstance(c, dict):
                ns = s.select(c["selecteur"])[:1000]; ch = c.get("champs")
                out[k] = [{a: un(n, b) for a, b in ch.items()} if ch else _texte(n) for n in ns]
            else: out[k] = un(s, c)
        except Exception: out[k] = "sélecteur invalide"
    return out


VIDE = re.compile(r"<(?:div|main|section)\b[^>]*\bid=[\"']?(?:root|app|__next|__nuxt|___gatsby|react-root|main-content|svelte)[\"']?[^>]*>\s*(?:<!--.*?-->\s*)*</", re.I)


def utile(html):
    """(texte utile, nombre de scripts) : sert à savoir s'il faut le vrai navigateur."""
    s = soupe(html); n = len(s.find_all("script"))
    return len(_texte(nettoyer(s))), n


def presenter(p, formats=("markdown",), principal=True, images=False, inclure="", exclure="", champs=None):
    """Transforme une page obtenue en ce qui est demandé."""
    r = {k: p[k] for k in ("url", "statut", "voie", "lu") if k in p}
    r["notes"] = list(p.get("notes") or [])
    if p.get("doc"):
        r.update(genre=p["doc"], titre=p.get("titre") or "", markdown=p["md"], meta={})
        if "texte" in formats: r["texte"] = p["md"]
        return r
    html, base = p["html"], p["url"]
    s = soupe(html); b = s.find("base", href=True)
    if b:
        try: base = urljoin(base, b["href"])
        except ValueError: pass
    r.update(genre="page", meta=meta(s)); r["titre"] = p.get("titre") or r["meta"].get("titre", "")
    if {"liens", "images", "contacts", "champs"} & set(formats): _absolu(s, base)
    if "liens" in formats:
        vus = {}
        for a in s.select("a[href]"):
            h = (a["href"] or "").split("#")[0]
            if h.startswith("http") and (h not in vus or not vus[h]): vus[h] = _texte(a)[:160] or (a.get("title") or "")[:160]
        r["liens"] = [{"url": u, "texte": t} for u, t in vus.items()]
    if "images" in formats: r["images"] = list({i["src"]: {"url": i["src"], "texte": i.get("alt") or ""} for i in s.find_all("img") if (i.get("src") or "").startswith("http")}.values())
    if "contacts" in formats: r["contacts"] = contacts(s)
    if "structure" in formats: r["structure"] = structure(html)
    if "html" in formats: r["html"] = html
    if "champs" in formats and champs: r["champs"] = regles(s, champs, base)
    if {"markdown", "texte", "tableaux", "html_propre"} & set(formats):
        n = nettoyer(s, principal, inclure, exclure); _absolu(n, base)
        if "tableaux" in formats: r["tableaux"] = tableaux(n)
        if "html_propre" in formats: r["html_propre"] = str(n)
        if "markdown" in formats: r["markdown"] = markdown(n, images)
        if "texte" in formats: r["texte"] = re.sub(r"\n\s*\n+", "\n", n.get_text("\n", strip=True))
    return r
