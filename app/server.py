#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026-2027 NELVIS ASSURANCES ET CRÉDIT
"""NELVIS CRAWL 8 - site, interface de programmation (compatible Firecrawl v2) et connecteur MCP. Prévu pour un seul utilisateur."""
import asyncio, base64, hashlib, hmac, html, io, ipaddress, json, os, re, secrets, sys, time, zipfile
from urllib.parse import urlencode, urlsplit

from aiohttp import web

import moteur as m
import outils
from moteur import Refus
from travaux import Crawl

E = os.environ.get
BASE = E("NCRAWL_URL", "http://127.0.0.1:8280").rstrip("/")
PORT = int(E("NCRAWL_PORT", "8280"))
CODE, SECRET, JETON = E("NCRAWL_CODE", ""), E("NCRAWL_SECRET", "").encode(), E("NCRAWL_JETON", "")
EXT = "chrome-extension://" + E("NCRAWL_EXT", "fimdfddbffiicknpcnnnibkfimdpabaj")  # identifiant fixé par la clé du manifeste
OPERATEUR, CONTACT, SOURCE = E("NCRAWL_OPERATEUR", ""), E("NCRAWL_CONTACT", ""), E("NCRAWL_SOURCE", "")
RELAIS = [ipaddress.ip_network(x) for x in E("NCRAWL_RELAIS", "127.0.0.0/8 ::1/128").split()]  # serveurs web placés devant, dont on croit l'en-tête X-Forwarded-For
IA = {"claude.ai": "Claude", "claude.com": "Claude", "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT"}
STATIC = os.path.join(m.ICI, "static")
TYPES = {"html": "text/html", "js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "png": "image/png"}
CSP = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
ESSAIS = {}
sha = lambda b: hashlib.sha256(b).hexdigest()
mac = lambda *p: hmac.new(SECRET, "|".join(p).encode(), hashlib.sha256).hexdigest()


class Erreur(Exception):
    def __init__(self, msg, code=400, **k): super().__init__(msg); self.code, self.k = code, k


def limiter(cle, maxi, duree):
    t = time.time()
    if len(ESSAIS) > 5000:
        for k in [k for k, v in ESSAIS.items() if t - v[-1] > 3600]: del ESSAIS[k]
    l = [x for x in ESSAIS.get(cle, []) if t - x < duree]
    if len(l) >= maxi: raise Erreur("Trop d'essais. Réessaie dans quelques minutes.", 429)
    ESSAIS[cle] = l + [t]


def ip(q):
    r = q.remote or "?"
    try: cru = any(ipaddress.ip_address(r) in n for n in RELAIS)
    except ValueError: cru = False
    return (q.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or r)[:45] if cru else r

def rep(d, code=200, **h): return web.Response(text=json.dumps(d, ensure_ascii=False), status=code, content_type="application/json", headers=h)


def session(q):
    exp, _, s = q.cookies.get("ncrawl", "").partition(".")
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(s, mac("session", CODE, exp))


def porteur(q):
    b = q.headers.get("Authorization", "")
    return b[7:] if b.startswith("Bearer ") else ""


def outil(q): return len(JETON) >= 32 and hmac.compare_digest(porteur(q).encode(), JETON.encode())


def entrer(q, extension=False):
    """Seulement la personne connectée (et depuis ce site), ou un outil muni de la clé du serveur."""
    if outil(q): return
    if not session(q): raise Erreur("Entre d'abord ton code d'accès.", 401)
    if q.method not in ("GET", "HEAD") and q.headers.get("Origin", "") not in ((BASE, EXT) if extension else (BASE,)): raise Erreur("Demande refusée : elle vient d'un autre site.", 403)


async def js(q):
    if not q.content_type == "application/json": raise Erreur("Format invalide.", 415)
    try: j = await q.json()
    except ValueError: raise Erreur("Données invalides.")
    if not isinstance(j, dict): raise Erreur("Données invalides.")
    return j


@web.middleware
async def cadre(request, handler):
    try: r = await handler(request)
    except Erreur as e: r = rep({"success": False, "error": str(e), **e.k}, e.code)
    except Refus as e: r = rep({"success": False, "error": str(e)}, 422)
    except web.HTTPException as e:
        if e.status < 400: raise
        r = rep({"success": False, "error": {404: "Page introuvable.", 405: "Méthode refusée.", 413: "Envoi trop lourd."}.get(e.status, "Demande refusée.")}, e.status)
    except (asyncio.CancelledError, ConnectionError): raise
    except Exception as e: print("erreur:", type(e).__name__, str(e)[:300], file=sys.stderr, flush=True); r = rep({"success": False, "error": "Erreur interne."}, 500)
    for k, v in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"), ("X-Robots-Tag", "noindex"), ("Content-Security-Policy", CSP), ("Cache-Control", "no-store")): r.headers.setdefault(k, v)
    return r


def fichier(nom):
    async def f(q):
        n = nom or q.match_info["nom"]; p = os.path.join(STATIC, n)
        if not re.fullmatch(r"[\w-]+\.(html|js|css|svg|png)", n) or not os.path.isfile(p): raise Erreur("Page introuvable.", 404)
        return web.Response(body=open(p, "rb").read(), content_type=TYPES[n.rsplit(".", 1)[1]], charset="utf-8", headers={"Cache-Control": "no-cache"})
    return f


async def robot(q):
    t = open(os.path.join(STATIC, "robot.html"), encoding="utf-8").read(); h = html.escape
    t = t.replace("{OPERATEUR}", h(OPERATEUR or "l'exploitant de " + BASE)).replace("{OPERATOR}", h(OPERATEUR or "the operator of " + BASE))
    return web.Response(text=t.replace("{CONTACT}", f'<a href="mailto:{h(CONTACT)}">{h(CONTACT)}</a>' if CONTACT else h(BASE)), content_type="text/html")


async def lecture(q): return web.Response(text=m.LECTURE, content_type="text/javascript", headers={"Cache-Control": "no-cache"})


# ---------- accès ----------
async def api_entrer(q):
    limiter("code" + str(ip(q)), 8, 900); limiter("code", 60, 900)
    j = await js(q)
    if q.headers.get("Origin", BASE) != BASE: raise Erreur("Demande refusée.", 403)
    if not hmac.compare_digest(str(j.get("code", "")).strip().encode(), CODE.encode()): raise Erreur("Code incorrect.", 403)
    exp = str(int(time.time()) + 90 * 86400); r = rep({"ok": True})
    r.set_cookie("ncrawl", exp + "." + mac("session", CODE, exp), max_age=90 * 86400, httponly=True, samesite="Lax", secure=BASE.startswith("https"), path="/")
    return r


async def api_sortir(q): entrer(q); r = rep({"ok": True}); r.del_cookie("ncrawl", path="/"); return r
async def api_moi(q): return rep({"connecte": session(q), "source": SOURCE})
async def sante(q): C(q).db.execute("SELECT 1"); return rep({"ok": True, "service": "NELVIS CRAWL", "version": "8.1.0"})
def C(q): return q.app["crawl"]


# ---------- interface du site ----------
async def api_lire(q):
    entrer(q); j = await js(q)
    r = await C(q).lire(j.get("url"), formats=("markdown", "liens", "contacts", "tableaux", "structure"), principal=j.get("principal") is not False, rendu=j.get("rendu") if j.get("rendu") in ("rapide", "navigateur") else "auto", age_max=0 if j.get("frais") else 3600)
    return rep(r)


async def api_capture(q):
    entrer(q); j = await js(q)
    r = await C(q).obtenir(j.get("url"), capture="entiere" if j.get("entiere") else "ecran", mobile=bool(j.get("mobile")))
    return rep({"titre": r.get("titre"), "url": r["url"], "erreur": r.get("erreur"), "captures": ["data:image/jpeg;base64," + base64.b64encode(i).decode() for i in r.get("captures", [])]})


async def api_chercher(q): entrer(q); j = await js(q); return rep(await C(q).chercher(j.get("q"), 20, "fr", j.get("periode") or ""))
async def api_plan(q): entrer(q); j = await js(q); return rep(await C(q).plan(j.get("url"), str(j.get("chercher") or ""), 1000))


async def api_explorer(q):
    entrer(q); j = await js(q)
    u = [x for x in str(j.get("urls") or "").split() if x]
    t = C(q).lot(u)[0] if u else await C(q).explorer(j.get("url"), int(j.get("limite") or 30), int(j.get("profondeur") or 3), str(j.get("inclure") or ""), str(j.get("exclure") or ""))
    return rep(C(q).etat(t))


async def api_travaux(q): entrer(q); return rep([C(q).etat(x["id"]) for x in C(q).db.execute("SELECT id FROM travaux ORDER BY cree DESC LIMIT 50").fetchall()])
async def api_travail(q): entrer(q); i = q.match_info["id"]; return rep({**C(q).etat(i), **C(q).pages(i, int(q.query.get("depuis", 0)), 100, q.query.get("motif", ""), False)})
async def api_page(q):
    entrer(q); x = C(q).db.execute("SELECT md,titre,url FROM file WHERE travail=? AND url=?", (q.match_info["id"], q.query.get("url", ""))).fetchone()
    if not x: raise Erreur("Page introuvable.", 404)
    from travaux import ouvre
    return rep({"titre": x["titre"], "url": x["url"], "markdown": ouvre(x["md"])})
async def api_annuler(q): entrer(q); return rep(C(q).annuler(q.match_info["id"]))


async def api_export(q):
    entrer(q); i = q.match_info["id"]; e = C(q).etat(i); p = C(q).pages(i, 0, 100000)["pages"]
    if q.query.get("format") == "jsonl":
        return web.Response(text="\n".join(json.dumps({k: x[k] for k in ("url", "titre", "statut", "markdown")}, ensure_ascii=False) for x in p if x["etat"] == "fait"), content_type="application/x-ndjson", charset="utf-8", headers={"Content-Disposition": f'attachment; filename="nelvis-crawl-{i}.jsonl"'})
    t = f"# {e['titre']}\n\n" + "\n\n".join(f"---\n\n# {x['titre'] or x['url']}\n\n{x['url']}\n\n{x['markdown']}" for x in p if x["etat"] == "fait")
    return web.Response(text=t, content_type="text/markdown", charset="utf-8", headers={"Content-Disposition": f'attachment; filename="nelvis-crawl-{i}.md"'})


async def api_recevoir(q): entrer(q, True); limiter("recu", 300, 3600); return rep(C(q).recevoir(await js(q)))
async def api_recus(q): entrer(q); return rep(C(q).recus(100))
async def api_recu(q):
    entrer(q); i = q.match_info["id"]
    if q.method == "DELETE": return rep({"ok": C(q).oublier(i) == 1})
    return rep(C(q).recu(i, formats=("markdown", "contacts", "tableaux", "liens")))
async def api_bilan(q): entrer(q); return rep(C(q).bilan())


async def extension(q):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(os.listdir(os.path.join(m.ICI, "extension"))):
            o = open(os.path.join(m.ICI, "extension", n), "rb").read()
            if n in ("manifest.json", "popup.js", "popup.html"): o = o.replace(b"https://crawl.nelvis.app", BASE.encode())  # l'extension parle au serveur qui la distribue
            z.writestr("NELVIS_Navigateur_V8/" + n, o)
        z.write(os.path.join(m.ICI, "lecture.js"), "NELVIS_Navigateur_V8/lecture.js")
    return web.Response(body=b.getvalue(), content_type="application/zip", headers={"Content-Disposition": 'attachment; filename="NELVIS_Navigateur_V8.zip"'})


# ---------- interface compatible Firecrawl v2 ----------
def _fc(r):
    me = r.get("meta") or {}
    d = {"metadata": {"title": r.get("titre"), "description": me.get("description"), "language": me.get("langue"), "ogImage": me.get("image"), "sourceURL": r["url"], "url": r["url"], "statusCode": r.get("statut"), "proxyUsed": "basic", "cacheState": "hit" if r.get("cache") else "miss"}}
    for a, b in (("markdown", "markdown"), ("html_propre", "html"), ("html", "rawHtml"), ("structure", "structuredData")):
        if a in r: d[b] = r[a]
    if "liens" in r: d["links"] = [x["url"] for x in r["liens"]]
    if "images" in r: d["images"] = [x["url"] for x in r["images"]]
    if "contacts" in r: d["emails"], d["phoneNumbers"] = r["contacts"]["emails"], r["contacts"]["telephones"]
    if r.get("captures"): d["screenshot"] = "data:image/jpeg;base64," + base64.b64encode(r["captures"][0]).decode()
    if r.get("erreur"): d["metadata"]["error"] = r["erreur"]
    return d


def _fopt(j):
    f = [x if isinstance(x, str) else str(x.get("type", "")) for x in j.get("formats") or ["markdown"]]
    c = {"markdown": "markdown", "html": "html_propre", "rawHtml": "html", "links": "liens", "images": "images", "emails": "contacts", "phoneNumbers": "contacts"}
    k = dict(formats=list(dict.fromkeys(c[x] for x in f if x in c)) or ["markdown"], principal=j.get("onlyMainContent") is not False, inclure=",".join(j.get("includeTags") or []), exclure=",".join(j.get("excludeTags") or []),
             attendre=int(j.get("waitFor") or 0), mobile=bool(j.get("mobile")), age_max=int(j.get("maxAge", 172800000)) // 1000)
    if any(x.startswith("screenshot") for x in f): k["capture"] = "entiere" if "screenshot@fullPage" in f or any(isinstance(x, dict) and x.get("fullPage") for x in j.get("formats") or []) else "ecran"
    inconnus = [x for x in f if x not in c and not x.startswith("screenshot")]
    if inconnus: raise Erreur("Format non pris en charge par NELVIS CRAWL : " + ", ".join(inconnus))
    return k


async def fc_scrape(q):
    entrer(q); j = await js(q); r = await C(q).lire(j.get("url"), **_fopt(j))
    if r.get("erreur") and r["voie"] == "refus": return rep({"success": False, "error": r["erreur"], "code": "SITE_REFUSE"}, 403)
    return rep({"success": True, "data": _fc(r)})


async def fc_map(q):
    entrer(q); j = await js(q); r = await C(q).plan(j.get("url"), str(j.get("search") or ""), min(int(j.get("limit") or 5000), 20000), j.get("includeSubdomains") is not False)
    return rep({"success": True, "links": [{"url": x["url"], "title": x["texte"]} for x in r["adresses"]]})


async def fc_search(q):
    entrer(q); j = await js(q); tb = {"qdr:d": "day", "qdr:w": "week", "qdr:m": "month", "qdr:y": "year"}.get(j.get("tbs"), "")
    n = min(int(j.get("limit") or 10), 30); r = await C(q).chercher(j.get("query"), n, str(j.get("lang") or "fr"), tb, lire=5 if j.get("scrapeOptions") else 0)
    return rep({"success": True, "data": {"web": [{"url": x["url"], "title": x["titre"], "description": x["extrait"], "position": i, **({"markdown": x["contenu"]} if x.get("contenu") else {})} for i, x in enumerate(r["resultats"], 1)]}})


async def fc_crawl(q):
    entrer(q); j = await js(q); ex = "|".join(j.get("excludePaths") or []); inc = "|".join(j.get("includePaths") or [])
    t = await C(q).explorer(j.get("url"), int(j.get("limit") or 100), int(j.get("maxDiscoveryDepth") or 5), inc, ex, bool(j.get("allowSubdomains")), j.get("sitemap") != "skip")
    return rep({"success": True, "id": t, "url": f"{BASE}/v2/crawl/{t}"})


async def fc_lot(q):
    entrer(q); j = await js(q); t, faux = C(q).lot([str(x) for x in j.get("urls") or []])
    return rep({"success": True, "id": t, "url": f"{BASE}/v2/batch/scrape/{t}", "invalidURLs": faux})


async def fc_etat(q):
    entrer(q); i = q.match_info["id"]
    if q.method == "DELETE": C(q).annuler(i); return rep({"status": "cancelled"})
    e, d = C(q).etat(i), int(q.query.get("skip", 0)); p = C(q).pages(i, d, 50); suite = d + 50
    return rep({"success": True, "status": {"en cours": "scraping", "terminé": "completed", "annulé": "cancelled"}.get(e["etat"], "failed"), "total": e["lues"] + e["erreurs"] + e["en_attente"], "completed": e["lues"], "creditsUsed": 0,
                "data": [{"markdown": x["markdown"], "metadata": {"title": x["titre"], "sourceURL": x["url"], "statusCode": x["statut"]}} for x in p["pages"] if x["etat"] == "fait"], **({"next": f"{BASE}{q.path}?skip={suite}"} if suite < p["total"] else {})})


# ---------- OAuth 2.1 (Claude, ChatGPT) ----------
def ia_de(u):
    u = urlsplit(str(u))
    return IA.get(u.hostname or "") if u.scheme == "https" and not u.port and not u.username and not u.fragment else None


def oerr(e, d, code=400): return rep({"error": e, "error_description": d}, code)
async def wk_ressource(q): return rep({"resource": BASE + "/mcp", "authorization_servers": [BASE], "scopes_supported": ["crawl"], "bearer_methods_supported": ["header"], "resource_name": "NELVIS CRAWL"})
async def wk_serveur(q):
    return rep({"issuer": BASE, "authorization_endpoint": BASE + "/oauth/autoriser", "token_endpoint": BASE + "/oauth/jeton", "registration_endpoint": BASE + "/oauth/inscrire", "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"], "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"], "scopes_supported": ["crawl"], "authorization_response_iss_parameter_supported": True})


async def o_inscrire(q):
    limiter("ins" + str(ip(q)), 60, 3600); j = await js(q); u = j.get("redirect_uris"); db = C(q).db
    if not isinstance(u, list) or not 0 < len(u) <= 10 or not all(isinstance(x, str) and len(x) < 500 and ia_de(x) for x in u): return oerr("invalid_redirect_uri", "Seuls Claude et ChatGPT sont acceptés.")
    db.execute("DELETE FROM oclients WHERE at<? AND id NOT IN (SELECT client FROM ojetons)", (time.time() - 7 * 86400,))
    if db.execute("SELECT COUNT(*) FROM oclients").fetchone()[0] > 500: return oerr("temporarily_unavailable", "Trop d'inscriptions.")
    i = secrets.token_hex(16); db.execute("INSERT INTO oclients VALUES(?,?,?,?)", (i, ia_de(u[0]), json.dumps(u), time.time()))
    return rep({"client_id": i, "client_id_issued_at": int(time.time()), "redirect_uris": u, "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"], "client_name": str(j.get("client_name", ""))[:100]}, 201)


def demande(db, d):
    c = db.execute("SELECT * FROM oclients WHERE id=?", (str(d.get("client_id", "")),)).fetchone()
    if not c or d.get("redirect_uri") not in json.loads(c["uris"]): raise Erreur("Demande de connexion inconnue. Recommence depuis Claude ou ChatGPT.")
    if d.get("response_type") != "code" or d.get("code_challenge_method") != "S256" or not re.fullmatch(r"[\w-]{43}", str(d.get("code_challenge", ""))): raise Erreur("Demande de connexion non sécurisée.")
    if d.get("resource") and str(d["resource"]).rstrip("/") not in (BASE, BASE + "/mcp"): raise Erreur("Cette demande vise un autre service.")
    return ia_de(d["redirect_uri"])


async def o_demande(q): return rep({"ia": demande(C(q).db, dict(q.query)), "connecte": session(q)})


async def o_accorder(q):
    entrer(q); j = await js(q); d = j.get("demande") if isinstance(j.get("demande"), dict) else {}; db = C(q).db; demande(db, d)
    r = {"state": str(d["state"])} if d.get("state") else {}
    if j.get("oui") is True:
        r["code"] = secrets.token_urlsafe(32); db.execute("DELETE FROM ocodes WHERE exp<?", (time.time(),))
        db.execute("INSERT INTO ocodes VALUES(?,?,?,?,?)", (sha(r["code"].encode()), d["client_id"], d["redirect_uri"], d["code_challenge"], time.time() + 300))
    else: r["error"] = "access_denied"
    r["iss"] = BASE
    return rep({"suite": d["redirect_uri"] + ("&" if "?" in d["redirect_uri"] else "?") + urlencode(r)})


async def o_jeton(q):
    limiter("jet" + str(ip(q)), 600, 3600); f = dict(await q.post()); db, t, a, r = C(q).db, time.time(), secrets.token_urlsafe(40), secrets.token_urlsafe(40)
    if f.get("grant_type") == "authorization_code":
        h = sha(f.get("code", "").encode()); x = db.execute("SELECT * FROM ocodes WHERE h=?", (h,)).fetchone(); db.execute("DELETE FROM ocodes WHERE h=?", (h,))
        defi = base64.urlsafe_b64encode(hashlib.sha256(f.get("code_verifier", "").encode()).digest()).decode().rstrip("=")
        if not x or x["exp"] < t or x["client"] != f.get("client_id") or x["uri"] != f.get("redirect_uri") or not hmac.compare_digest(x["defi"], defi): return oerr("invalid_grant", "Code refusé.")
        db.execute("DELETE FROM ojetons WHERE refresh_exp<?", (t,))
        db.execute("INSERT INTO ojetons VALUES(?,?,?,?,?,?,?,?)", (secrets.token_hex(8), x["client"], sha(a.encode()), t + 43200, sha(r.encode()), t + 180 * 86400, t, t))
    elif f.get("grant_type") == "refresh_token":
        n = db.execute("UPDATE ojetons SET acces=?,acces_exp=?,refresh=?,refresh_exp=?,vu=? WHERE refresh=? AND client=? AND refresh_exp>?",
                       (sha(a.encode()), t + 43200, sha(r.encode()), t + 180 * 86400, t, sha(f.get("refresh_token", "").encode()), f.get("client_id", ""), t)).rowcount
        if n != 1: return oerr("invalid_grant", "Connexion expirée.")
    else: return oerr("unsupported_grant_type", "Type inconnu.")
    return rep({"access_token": a, "token_type": "Bearer", "expires_in": 43200, "refresh_token": r, "scope": "crawl"})


async def mcp(q):
    p = porteur(q); ok = outil(q) or (bool(p) and C(q).db.execute("UPDATE ojetons SET vu=? WHERE acces=? AND acces_exp>?", (time.time(), sha(p.encode()), time.time())).rowcount == 1)
    if not ok: return rep({"error": "invalid_token"}, 401, **{"WWW-Authenticate": f'Bearer resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp", scope="crawl"'})
    if q.method != "POST": return rep({"error": "POST seulement"}, 405, Allow="POST")
    j = await js(q)
    if "id" not in j or "method" not in j: return web.Response(status=202)
    meth, a = j["method"], j.get("params") if isinstance(j.get("params"), dict) else {}
    if meth == "initialize":
        v = a.get("protocolVersion")
        r = {"protocolVersion": v if v in ("2025-03-26", "2025-06-18", "2025-11-25") else "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "NELVIS CRAWL", "version": "8.0"}, "instructions": outils.INSTRUCTIONS}
    elif meth == "tools/list": r = {"tools": outils.OUTILS}
    elif meth == "ping": r = {}
    elif meth == "tools/call":
        if a.get("name") not in outils.NOMS: return rep({"jsonrpc": "2.0", "id": j["id"], "error": {"code": -32602, "message": "Outil inconnu"}})
        try: r = {"content": await outils.executer(C(q), a["name"], a.get("arguments") if isinstance(a.get("arguments"), dict) else {}), "isError": False}
        except Refus as e: r = {"content": [{"type": "text", "text": str(e)}], "isError": True}
        except Exception as e:
            print("mcp:", a["name"], type(e).__name__, str(e)[:300], file=sys.stderr, flush=True)
            r = {"content": [{"type": "text", "text": "Lecture impossible : erreur interne, notée sur le serveur."}], "isError": True}
    else: return rep({"jsonrpc": "2.0", "id": j["id"], "error": {"code": -32601, "message": "Méthode inconnue"}})
    return rep({"jsonrpc": "2.0", "id": j["id"], "result": r})


def application():
    if len(CODE) < 10 or len(SECRET) < 32: sys.exit("Définir NCRAWL_CODE (10 caractères ou plus) et NCRAWL_SECRET (32 ou plus).")
    os.umask(0o077)
    app = web.Application(middlewares=[cadre], client_max_size=10_000_000)
    async def vie(a):
        a["crawl"] = await Crawl().demarrer(); yield; await a["crawl"].fermer()
    app.cleanup_ctx.append(vie); R = app.router
    for p, f in (("/", "app.html"), ("/recevoir", "recevoir.html"), ("/oauth/autoriser", "oauth.html")): R.add_get(p, fichier(f))
    R.add_get("/robot", robot)
    R.add_get("/static/{nom}", fichier("")); R.add_get("/lecture.js", lecture); R.add_get("/sante", sante); R.add_get("/extension", extension)
    for p, h in (("entrer", api_entrer), ("sortir", api_sortir), ("lire", api_lire), ("capture", api_capture), ("chercher", api_chercher), ("plan", api_plan), ("explorer", api_explorer), ("recevoir", api_recevoir), ("travaux/{id}/annuler", api_annuler)): R.add_post("/api/" + p, h)
    for p, h in (("moi", api_moi), ("travaux", api_travaux), ("travaux/{id}", api_travail), ("travaux/{id}/page", api_page), ("travaux/{id}/export", api_export), ("recus", api_recus), ("recus/{id}", api_recu), ("bilan", api_bilan)): R.add_get("/api/" + p, h)
    R.add_delete("/api/recus/{id}", api_recu)
    for v in ("/v1", "/v2"):
        for p, h in (("/scrape", fc_scrape), ("/map", fc_map), ("/search", fc_search), ("/crawl", fc_crawl), ("/batch/scrape", fc_lot)): R.add_post(v + p, h)
        for p in ("/crawl/{id}", "/batch/scrape/{id}"): R.add_get(v + p, fc_etat); R.add_delete(v + p, fc_etat)
    for x in ("", "/mcp"): R.add_get("/.well-known/oauth-protected-resource" + x, wk_ressource); R.add_get("/.well-known/oauth-authorization-server" + x, wk_serveur)
    R.add_post("/oauth/inscrire", o_inscrire); R.add_get("/oauth/demande", o_demande); R.add_post("/oauth/accorder", o_accorder); R.add_post("/oauth/jeton", o_jeton)
    R.add_route("*", "/mcp", mcp)
    return app


if __name__ == "__main__": web.run_app(application(), host=E("NCRAWL_HOTE", "127.0.0.1"), port=PORT, access_log=None, print=None)
