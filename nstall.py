#!/usr/bin/env python3
import flask, flask_babel, flask_limiter, flask_limiter.util as util, functools, glob, gzip, hashlib, json, logging, logli, os, random, re, sys, threading, time, urllib.parse, urllib.request, yaml
from werkzeug.middleware.proxy_fix import ProxyFix

app = flask.Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # one hop: kamal-proxy. rate limit per visitor, not per proxy
logli.setup("nstall")
HOME = "/data" if os.access("/data", os.W_OK) else app.root_path  # the only place anything is written: wikidata.json and watch.json
DATA = {"items": {}, "pictures": {}, "at": 0}  # what wikidata and commons said last. pages only read this, none of them ever asks
PAGES, READY = {}, threading.Event()  # finished pages, thrown away at every refresh. ready: the first refresh is through
limiter = flask_limiter.Limiter(key_func=util.get_remote_address, app=app, storage_uri="memory://")
apps = yaml.safe_load(open(os.path.join(app.root_path, "apps.yml")))  # the whole "database"
devs = yaml.safe_load(open(os.path.join(app.root_path, "devs.yml")))  # short developer names
sets = yaml.safe_load(open(os.path.join(app.root_path, "sets.yml")))  # apps that belong together
PROPS = {  # only for proposals (./nstall.py Q698) - what gets installed is pinned in apps.yml
         "brew": "P8443", "winget": "P12025", "choco": "P10766", "msstore": "P5885", "snap": "P4435", "flatpak": "P4655", "apt": "P3473", "pacman": "P3454",
         "dnf": "P3463", "apk": "P9045", "pkg": "P7427", "appstore": "P3861", "play": "P3418", "fdroid": "P3597"}
PLATFORMS = {"macos": "brew mas github", "windows": "scoop winget choco msstore github", "linux": "snap flatpak apt pacman dnf apk github",
             "freebsd": "pkg", "android": "fdroid play", "ios": "appstore", "web": "web"}  # web: an app in the browser, its "package" is the address  # same order of preference as the cli. only the cli has github under android too: few releases carry an .apk, and the page can't tell which
SYSTEMS = tuple(PLATFORMS)
LINKS = {**PROPS, "mas": "P3861"}  # installer -> the wikidata property whose formatter url (P1630) is the address of a package's page there. the mac app store has the ids of the ios one
TABLE = {n: [next(([m, str(a["packages"][m])] for m in managers.split() if m in (a.get("packages") or {})), None) for managers in PLATFORMS.values()]
         for n, a in apps.items()}  # app -> per system the first installer that has it, and its package: what the terminal on the front page lists
LOGOS = {"brew": "Q11223506", "mas": "Q932688", "scoop": "Q116947690", "winget": "Q95225611", "choco": "Q16988239", "msstore": "Q135288", "snap": "Q22908866", "flatpak": "Q22661286",
         "apt": "Q230724", "pacman": "Q69952", "dnf": "Q18851353", "apk": "Q51821718", "fdroid": "Q1386210", "play": "Q79576", "appstore": "Q368215", "github": "Q364", "web": "Q466"}  # the installers themselves, for /about
COMMONS = "https://commons.wikimedia.org/wiki/Special:FilePath/"
STEPS = (120, 250, 330, 960, 1280, 1920)  # the widths wikimedia's image servers hand out freely, also of a smaller original (https://w.wiki/GHai). an original itself, or any other width, is throttled: 429
SPOTS = ("P159", "P740", "P551", "P131", "P17", "P27")  # where a developer is, from exact to vague: headquarters, founded in, residence, lies in, country, citizen of. one with an end date (P582) is over and left out: amsterdam was french once
KEPT = {"P18", "P8972", "P154", "P306", "P1630", "P856", "P178", "P9618", "P1324", "P275", "P495", "P625", "P297", *SPOTS, *PROPS.values()}  # the properties anything here reads. the rest of an item is not kept
UI = ["en", *sorted(l for l in os.listdir(os.path.join(app.root_path, "translations")) if "." not in l)]  # the languages the page itself speaks: english in the code, the others in translations/<lang>/LC_MESSAGES/messages.po
flask_babel.Babel(app, locale_selector=lambda: flask.request.accept_languages.best_match(UI))  # the browser's first choice among them. texts from wikidata come in any language
logging.info("boot")


def ask(api, **params):
    """one question to wikidata or commons. the answer travels gzipped"""
    req = urllib.request.Request(api, urllib.parse.urlencode({"format": "json", **params}).encode(), {"User-Agent": "nstall/1 (https://nstall.it)", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(gzip.decompress(r.read()) if r.headers.get("Content-Encoding") == "gzip" else r.read())


def wikidata(qids, props="labels|descriptions|claims"):
    """up to 50 items as Q1|Q2, straight from wikidata. only refresh() and ./nstall.py Q698 ask"""
    return ask("https://www.wikidata.org/w/api.php", action="wbgetentities", props=props, ids=qids)["entities"]


def item(qid):
    """one item as wikidata had it at the last refresh"""
    return DATA["items"].get(qid) or {"labels": {}, "descriptions": {}, "claims": {}}


def values(qid, prop):
    """what an item says for one property: preferred values first, deprecated ones left out"""
    found = sorted(item(qid)["claims"].get(prop, []), key=lambda c: c["rank"] != "preferred")
    return [c["mainsnak"]["datavalue"]["value"] for c in found if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"]]


def commons(qid, prop, width=1600):
    """an item's first picture for a property, as the commons address that redirects to it in that width"""
    return COMMONS + urllib.parse.quote(values(qid, prop)[0].replace(" ", "_")) + f"?width={width}" if values(qid, prop) else None


def sizes(files):
    """commons file names -> {name: (its thumbnail's address before the width, after the width, the original's width, height)}. 50 names per question"""
    found = {}
    for i in range(0, len(files), 50):
        answer = ask("https://commons.wikimedia.org/w/api.php", action="query", prop="imageinfo", iiprop="url|size", iiurlwidth=20, titles="|".join("File:" + f for f in files[i:i + 50]))["query"]
        alias = {n["to"]: n["from"] for n in answer.get("normalized", [])}  # commons may spell a name differently than it was asked
        for page in answer.get("pages", {}).values():
            for ii in page.get("imageinfo", []):
                head, cut, tail = ii.get("thumburl", "").rpartition("/20px-")  # the smallest thumbnail: the same address with another width is that thumbnail
                if cut and ii.get("width") and ii.get("height"):
                    grow = 3840 / ii["width"] if tail.split("?")[0].endswith(".svg.png") else 1  # a drawing is sharp in any size
                    found[alias.get(page["title"], page["title"])[5:]] = head, tail, round(ii["width"] * grow), round(ii["height"] * grow)
    return found


def direct(urls):
    """commons' redirecting addresses -> [address on the image servers, width, height, srcset]. the browser saves two redirects per picture and knows its size before it is there"""
    wanted = {u: (urllib.parse.unquote(u[len(COMMONS):u.rindex("?")]).replace("_", " "), int(u.rsplit("=", 1)[1])) for u in urls if u and u.startswith(COMMONS)}
    known, found = sizes(sorted({name for name, _ in wanted.values()})), {}
    for url, (name, width) in wanted.items():
        if name in known:
            head, tail, w, h = known[name]
            steps = [s for s in STEPS if s >= min(width, 960)]  # the big picture in up to three sizes: a phone loads a smaller one
            steps = [s for i, s in enumerate(steps) if not i or width == 1600 and steps[i - 1] < w]  # none bigger than the first that holds the whole original: more bytes, nothing more to see
            shown = min(w, steps[-1])  # never shown bigger than the original is
            found[url] = [f"{head}/{steps[-1]}px-{tail}", shown, round(shown * h / w), ", ".join(f"{head}/{s}px-{tail} {s}w" for s in steps) if len(steps) > 1 else ""]
    return found


def refresh():
    """wikidata's items and commons' pictures for everything in apps.yml, into DATA and onto disk. the only place that waits for either"""
    global DATA
    qids, found = sorted({a["qid"] for a in apps.values() if a.get("qid")} | set(LOGOS.values()) | set(LINKS.values()) | {q for qs in devs.values() for q in qs}), {}
    for i in range(0, len(qids), 50):  # wikidata answers 50 items per request
        found.update(wikidata("|".join(qids[i:i + 50])))
    more = sorted({c["mainsnak"]["datavalue"]["value"]["id"] for q in LOGOS.values() for c in found.get(q, {}).get("claims", {}).get("P306", []) if "datavalue" in c["mainsnak"]} - set(found))
    found.update(wikidata("|".join(more), "labels|claims") if more else {})  # the systems the installers belong to: one without a logo shows that of its system
    for props in (("P178", "P495"), SPOTS, ("P17",)):  # for the map, three rounds more: the developers of the apps, the places of the developers, the countries of the places
        more = sorted({c["mainsnak"]["datavalue"]["value"]["id"] for e in found.values() for p in props for c in e.get("claims", {}).get(p, []) if "datavalue" in c["mainsnak"]} - set(found))
        for i in range(0, len(more), 50):
            found.update(wikidata("|".join(more[i:i + 50]), "labels|claims"))
    slim = lambda c: {"rank": c["rank"], "mainsnak": {"datavalue": {"value": c["mainsnak"]["datavalue"]["value"]}} if "datavalue" in c["mainsnak"] else {}}  # no references, no qualifiers
    text = lambda e, kind: {l: t["value"] for l, t in e.get(kind, {}).items()}
    items = {e.get("redirects", {}).get("from", q): {"labels": text(e, "labels"), "descriptions": text(e, "descriptions"), "claims": {p: [slim(c) for c in cs if not (p in SPOTS and "P582" in c.get("qualifiers", {}))] for p, cs in e.get("claims", {}).items() if p in KEPT}} for q, e in found.items()}
    DATA = {**DATA, "items": items}  # the pictures are chosen from the new items
    urls = {commons(a.get("qid"), p, w) for a in apps.values() for p, w in (("P18", 1600), ("P8972", 256), ("P154", 256), ("P8972", 120), ("P154", 120))} | {m["logo"] for ms in installers().values() for m in ms} | set(ICONS.values())
    DATA = {"items": items, "pictures": direct(urls), "at": time.time()}
    with open(os.path.join(HOME, f"wikidata.json.{os.getpid()}"), "w") as f:
        json.dump(DATA, f)
    os.replace(f.name, os.path.join(HOME, "wikidata.json"))  # a restart starts from here, not from nothing


def keep():
    """in the background, every 10 minutes: ask wikidata and commons again. no visitor waits for them"""
    while True:
        try:
            refresh()
        except Exception:
            logging.exception("refresh")
        PAGES.clear()
        READY.set()
        time.sleep(600)


ICONS = {"macos": "Font_Awesome_5_brands_apple.svg", "windows": "Font_Awesome_5_brands_windows.svg", "linux": "Font_Awesome_5_brands_linux.svg", "freebsd": "Font_Awesome_5_brands_freebsd.svg",
         "ios": "Font_Awesome_5_brands_app-store-ios.svg", "web": "Font_Awesome_5_solid_globe.svg"}  # one-coloured commons files. wikidata only has wordmarks for systems
ICONS = {s: COMMONS + f + "?width=96" for s, f in ICONS.items()}


def installers():
    """system -> its installers with name and logo from wikidata, for /about"""
    def one(manager, system):
        entity = item(LOGOS.get(manager))
        files = [c["mainsnak"]["datavalue"]["value"] for p in ("P8972", "P154") for c in entity["claims"].get(p, []) if "datavalue" in c["mainsnak"]]
        files = files or [f for s in values(LOGOS.get(manager), "P306") for p in ("P8972", "P154") for f in values(s["id"], p)]  # none of its own: that of its operating system on wikidata, the preferred one first
        label = next((entity["labels"][l] for l in ("mul", "en") if l in entity["labels"]), manager)
        return {"name": manager, "label": label, "logo": COMMONS + urllib.parse.quote(files[0].replace(" ", "_")) + "?width=128" if files else ICONS.get(system)}  # wikidata has none: the icon of its row
    return {system: [one(m, system) for m in managers.split()] for system, managers in PLATFORMS.items()}


def logo(name, width=256):
    """an app's icon: apps.yml's own, else wikidata's small icon before its logo. none where apps.yml hides it"""
    conf = apps[name]
    return None if conf.get("icon") is False else conf.get("icon") or commons(conf.get("qid"), "P8972", width) or commons(conf.get("qid"), "P154", width)


def pile(names):
    """a cart's logos thrown into the basket of the big cart: (name, logo, style), row over row from the bottom, overlapping and askew. the same cart always falls the same way"""
    r, logos = random.Random(" ".join(names)), [(n, logo(n)) for n in names if logo(n)]
    def rows(u):  # in the units of the drawing: the basket is 10 wide at its bottom (y 15), 15 at its rim (y 7), and nothing lies higher than the rim. a logo is u wide, the next one starts .7 u further
        for y in (i * .7 * u for i in range(int((7.7 - u) / (.7 * u)) + 1)):
            left, right = 8.3 - (y + u / 2) / 4, 17.7 + 3 * (y + u / 2) / 8 - u
            k = int((right - left) / (.7 * u)) + 1
            yield [(left + (right - left) * (i / (k - 1) if k > 1 else .5), y) for i in range(k)]
    u = next((u / 10 for u in range(34, 5, -1) if sum(map(len, rows(u / 10))) >= len(logos)), .5)  # as big as they all still fit
    spots = []
    for row in rows(u):
        spots += row if len(spots) + len(row) <= len(logos) else r.sample(row, len(logos) - len(spots))  # the top row is not full: anywhere in it
    thrown = [(n, l, f"left: {(x + r.uniform(-.2, .2) * u - 1) / .22:.1f}%; top: {(12.65 - y - r.uniform(0, .12) * u - u) / .2:.1f}%; width: {u * r.uniform(.9, 1.2) / .22:.1f}%; rotate: {r.uniform(-32, 32):.0f}deg")
              for (n, l), (x, y) in zip(r.sample(logos, len(logos)), spots)]
    return r.sample(thrown, len(thrown))  # which one lies on top is chance too


def floaters():
    """every app's icon with a lane of its own and a random size, fade and pace: they drift up behind the front page, as on audiobeam's login"""
    logos = [l for l in (logo(n, 120) for n in apps) if l]
    lanes, r = random.sample(range(len(logos)), len(logos)), random.uniform
    return [(l, f"left: {1 + lane * 94 / len(logos) + r(0, 1.5):.1f}%; --top: {r(0, 85):.0f}%; --size: {r(2.5, 9):.2f}rem; --alpha: {r(.1, .22):.2f}; "
                f"animation-duration: {r(26, 40):.1f}s, {r(4, 8):.1f}s; animation-delay: -{r(0, 38):.1f}s, -{r(0, 6):.1f}s") for l, lane in zip(logos, lanes)]  # a delay before zero: already on its way when the page opens


def source(name):
    """where the code of an open source app lives: apps.yml's source, else wikidata's repository unless its only license is proprietary"""
    conf = apps[name]
    if "source" in conf:
        return conf["source"] or None
    claims = item(conf.get("qid"))["claims"]
    values = lambda prop: [c["mainsnak"]["datavalue"]["value"] for c in claims.get(prop, []) if "datavalue" in c["mainsnak"]]
    repos = [u for u in values("P1324") if str(u).startswith("https://")]
    if not repos or {v["id"] for v in values("P275")} == {"Q3238057"}:
        return None
    return next((u for u in repos if "github.com" in u), repos[0])


def by(dev):
    """names of the apps wikidata (P178 developer) or apps.yml attribute to this developer"""
    wanted = set(devs.get(dev) or flask.abort(404))
    made = lambda a: {c["mainsnak"]["datavalue"]["value"]["id"] for c in item(a.get("qid"))["claims"].get("P178", []) if "datavalue" in c["mainsnak"]}
    return sorted(n for n, a in apps.items() if a.get("dev") == dev or wanted & made(a))


def where(name):
    """where an app is made: (latitude, longitude, place, developer), the last two as wikidata items. the most exact thing wikidata says about any of its developers (P178):
    own coordinates, then headquarters, where it was founded, residence, the place it lies in, its country. no developer with a place: the app's country of origin"""
    conf = apps[name]
    makers = [v["id"] for v in values(conf.get("qid"), "P178")] + (devs.get(conf.get("dev")) or [])
    spots = [(d, d) for d in makers] + [(d, v["id"]) for p in SPOTS for d in makers for v in values(d, p)] + [(None, v["id"]) for v in values(conf.get("qid"), "P495")]
    return next(((c["latitude"], c["longitude"], place, dev) for dev, place in spots for c in values(place, "P625")[:1]), None)


def pins(lang="en"):
    """the map: every place with the apps made there, each with its developer and icon"""
    label = lambda qid: next((item(qid)["labels"][l] for l in (lang, "mul", "en") if l in item(qid)["labels"]), "")
    found = {}
    for name in sorted(apps):
        if spot := where(name):
            icon = logo(name, 120)
            found.setdefault(spot[2], {"at": spot[:2], "place": label(spot[2]), "apps": []})["apps"].append({"name": name, "by": label(spot[3]), "logo": (DATA["pictures"].get(icon) or [icon])[0]})
    return list(found.values())


def flag(name):
    """the flag of the country an app is made in, as emoji: from the two letters (P297) of its place on the map, else of the country (P17) that place lies in"""
    spot = where(name)
    lands = [spot[2]] + [v["id"] for v in values(spot[2], "P17")] if spot else []
    code = next((c for q in lands + [v["id"] for l in lands for v in values(l, "P17")] for c in values(q, "P297")), "")  # one country further: amsterdam lies in the netherlands, but NL belongs to the kingdom of the netherlands
    return "".join(chr(0x1F1A5 + ord(c)) for c in code.upper()) if len(code) == 2 and code.isascii() and code.isalpha() else None  # two regional indicators make a flag


def shot(name, system, theme, lang):
    """own screenshot shots/<app>/<os>-<theme>-<lang>.*, falling back to less specific ones"""
    for stem in (f"{system}-{theme}-{lang}", f"{system}-{theme}-en", f"{system}-{theme}", system, theme):
        hits = sorted(glob.glob(os.path.join(app.root_path, "shots", name, stem + ".*")))
        if hits:
            return f"/shots/{name}/{urllib.parse.quote(os.path.basename(hits[0]))}?{int(os.path.getmtime(hits[0]))}"  # a new file is a new address: the old one may be kept for good


def stores(name):
    """system -> the page of an app at the first installer there that has one: wikidata's formatter url of the installer's property, with the pinned package in it"""
    found = {}
    for system, managers in PLATFORMS.items():
        for m in managers.split():
            package, urls = str((apps[name].get("packages") or {}).get(m, "")), [u for u in values(LINKS.get(m), "P1630") if u.startswith("https://")]
            if package.startswith("https://") and m == "web":  # its package is the address
                found.setdefault(system, package)
            elif package and " " not in package and urls:  # with a flag (--cask): another kind of package than the property is for
                found.setdefault(system, urls[0].replace("$1", urllib.parse.quote(package, safe="/")))
    return found


def runs(name):
    """the systems an app has a pinned installer for"""
    return [s for s, managers in PLATFORMS.items() if set(managers.split()) & set(apps[name].get("packages") or {})]


def info(name, lang="en", system="linux", theme="light"):
    conf = apps.get(name) or flask.abort(404)
    qid = conf.get("qid")  # none: not on wikidata, apps.yml only
    entity, claims = item(qid), lambda prop: values(qid, prop)
    text = lambda kind: next((t[l] for t in [entity[kind]] for l in (lang, "mul", "en", *t) if l in t), "")  # mul = wikidata's "same in every language"
    slogan = conf.get("slogan") or {}  # one for all languages, or {de: ..., en: ...} where wikidata lacks one
    return {"name": name, "qid": conf.get("qid"), "title": conf.get("title") or text("labels"),
            "slogan": slogan if isinstance(slogan, str) else slogan.get(lang) or text("descriptions") or slogan.get("en", ""),
            "image": shot(name, system, theme, lang) or commons(qid, "P18"), # logo: wikidata's small icon before its logo, or what apps.yml says
            "logo": logo(name), "flag": flag(name),
            "homepage": next((u for u in [conf.get("homepage"), *claims("P856")] if str(u).startswith("http")), None),
            "dev": conf.get("dev") or next((d for d, qids in devs.items() if {v["id"] for v in claims("P178")} & set(qids)), None),
            "alternatives": next(("https://alternativeto.net/software/" + urllib.parse.quote(str(i), safe="") + "/" for i in [conf.get("alternativeto"), *claims("P9618")] if i), None),
            "source": source(name), "paid": conf.get("paid") is True, "freemium": conf.get("paid") == "freemium", "os": runs(name), "stores": stores(name), "packages": {m: str(p) for m, p in (conf.get("packages") or {}).items()}}  # pinned, never live from wikidata


def visitor():
    ua = flask.request.user_agent.string.lower()
    system = next((s for k, s in (("iphone", "ios"), ("ipad", "ios"), ("android", "android"), ("windows", "windows"), ("mac", "macos"), ("freebsd", "freebsd")) if k in ua), "linux")
    lang = (flask.request.accept_languages.best or "en")[:2].lower()
    return lang if lang.isalpha() else "en", system, system if any(k in ua for k in ("iphone", "ipad", "android", "windows", "mac", "freebsd", "linux", "x11")) else ""  # the toggle: the recognised system, else all


def show(**page):
    """a page, rendered once per address and kind of visitor (language, system, cart) and kept until the next refresh"""
    lang, system, chosen = visitor()
    key = flask.request.path, lang, str(flask_babel.get_locale()), system, chosen, *basket()  # lang: what wikidata answers in, any language. the locale: what the page itself speaks
    if key not in PAGES:
        if len(PAGES) > 2000:  # every language times every cart: not without end
            PAGES.clear()
        get = "irm nstall.it | iex" if system == "windows" else "curl -L nstall.it | sh"  # nstall itself
        PAGES[key] = flask.render_template(PAGE, lang=lang, system=system, get=get, runs=runs, code=source, pile=pile, icons=ICONS, paid=lambda n: {True: "paid", "freemium": "freemium"}.get(apps[n].get("paid"), ""), cart=basket(), systems=SYSTEMS, chosen=chosen,
                                           direct=lambda url: DATA["pictures"].get(url) or [url, 0, 0, ""],  # a picture straight from the image servers, with its size. unknown: as it is
                                           **page)
    return PAGES[key]


@functools.lru_cache(maxsize=512)
def squeeze(body):
    """an answer's etag and its gzipped form, worked out once"""
    return hashlib.md5(body).hexdigest(), gzip.compress(body, mtime=0)


@app.after_request
def quick(response):
    """pages and api answers go out gzipped, with an etag (a browser that still has the answer gets an empty 304), and may be kept for 5 minutes"""
    if response.status_code != 200 or response.direct_passthrough or flask.request.endpoint == "up":  # files look after themselves
        return response
    body = response.get_data()
    etag, zipped = squeeze(body)
    response.set_etag(etag, weak=True)
    response.headers["Cache-Control"] = "no-cache" if not DATA["items"] else "public, max-age=300" if response.is_json else "private, max-age=300, stale-while-revalidate=3600"
    response.vary.update(["Accept-Encoding"] if response.is_json else ["Accept-Encoding", "Accept-Language", "Cookie", "User-Agent"])  # a page is per visitor: the cart is a cookie
    if flask.request.accept_encodings.quality("gzip") and len(zipped) < len(body):
        response.set_data(zipped)
        response.headers["Content-Encoding"] = "gzip"
    return response.make_conditional(flask.request)


def drift(seen, now, t):
    """seen: what wikidata said so far. now: what it says. -> lines about ids that changed and stayed changed for two days"""
    news = []
    for key, ids in now.items():
        old = seen.setdefault(key, {"ids": ids})
        if ids == old["ids"]:
            seen[key] = {"ids": ids}
        elif old.get("new") != ids:
            old.update(new=ids, since=t)
        elif t - old["since"] >= 2 * 86400:
            news.append(f"{key}: {', '.join(old['ids']) or 'nothing'} -> {', '.join(ids) or 'nothing'}")
            seen[key] = {"ids": ids}
    return news


def watch():
    """every 6 hours: did wikidata change an installer id? what it said last is in watch.json, the only state there is"""
    path = os.path.join(HOME, "watch.json")
    while True:
        time.sleep(60)  # not for a short-lived import
        try:
            ids = lambda e, p: sorted(c["mainsnak"]["datavalue"]["value"] for c in e.get("claims", {}).get(p, []) if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"])
            if time.time() - DATA["at"] > 3600:
                raise RuntimeError("wikidata not reached for an hour, nothing to compare")
            now = {f"{n} {m}": ids(item(a["qid"]), p) for n, a in apps.items() if a.get("qid") for m, p in PROPS.items()}
            seen = json.load(open(path)) if os.path.exists(path) else {}
            news = drift(seen, now, time.time())
            json.dump(seen, open(path, "w"))
            if news:
                pinned = lambda line: (apps[line.split()[0]].get("packages") or {}).get(line.split()[1].rstrip(":"), "nothing")
                for l in news:
                    logging.warning("wikidata changed %s   (apps.yml pins: %s) - review and adjust apps.yml if wikidata is right", l, pinned(l))
        except Exception:
            logging.exception("watch")
        time.sleep(6 * 3600)


@app.route("/")
@limiter.limit("70/minute, 1000/hour")
def index():
    ua = flask.request.user_agent.string.lower()  # a terminal asks, not a browser: irm nstall.it | iex, curl -L nstall.it | sh
    script = "install.ps1" if "powershell" in ua else "install.sh" if ua.startswith(("curl/", "wget/")) else None
    response = installer(script) if script else flask.make_response(show(apps=sorted(apps), a=None, table=TABLE, floaters=floaters))
    response.headers["Vary"] = "User-Agent"  # one address, three answers: no cache may mix them up
    return response


@app.route("/<name>")
@limiter.limit("70/minute, 1000/hour")
def page(name):
    lang, system, _ = visitor()
    light, dark = info(name, lang, system, "light"), info(name, lang, system, "dark")
    return show(apps=sorted(apps), a=light, dark=dark["image"], more=bool(light["dev"]) and len(by(light["dev"])) > 1)  # a developer page with one app is no page


@app.route("/about")
@limiter.limit("70/minute, 1000/hour")
def about():
    return show(apps=[], a=None, dev="about", about=installers())


@app.route("/sets/<name>")
@limiter.limit("70/minute, 1000/hour")
def set_page(name):
    names = [n for n in sets.get(name) or flask.abort(404) if n in apps]
    return show(apps=names, a=None, dev=name, command=f"nstall set {name}", listing=True)


@app.route("/api/sets/<name>")
@limiter.limit("70/minute, 1000/hour")
def api_set(name):
    return flask.jsonify([n for n in sets.get(name) or flask.abort(404) if n in apps])


@app.route("/dev/<dev>")
@limiter.limit("70/minute, 1000/hour")
def dev_page(dev):
    return show(apps=by(dev), a=None, dev=dev)


@app.route("/map")
@limiter.limit("70/minute, 1000/hour")
def map_page():
    return show(apps=sorted(apps), a=None, dev="map", pins=pins(visitor()[0]))


@app.route("/api/map")
@limiter.limit("70/minute, 1000/hour")
def api_map():
    lang = flask.request.args.get("lang", "en")[:2].lower()
    return flask.jsonify(pins(lang if lang.isalpha() else "en"))


def basket():
    return [n for n in flask.request.cookies.get("cart", "").split() if n in apps][:50]


@app.route("/cart")
@limiter.limit("70/minute, 1000/hour")
def cart():
    names = basket()
    return show(apps=names, a=None, dev="cart", command="nstall " + " ".join(names) if names else None)


@app.route("/cart/<name>")
@limiter.limit("70/minute, 1000/hour")
def cart_toggle(name):
    """+ puts an app into the cart cookie or takes it out, /cart/clear empties it"""
    names = basket()
    names = [] if name == "clear" else [n for n in names if n != name] if name in names else names + [name] if name in apps else names
    back = urllib.parse.urlparse(flask.request.referrer or "")
    response = flask.redirect(back.path if back.netloc == flask.request.host and back.path.startswith("/") and not back.path.startswith("//") else "/")
    response.set_cookie("cart", " ".join(names), max_age=30 * 24 * 3600, samesite="Lax")
    return response


@app.route("/cart/set/<name>/<way>")
@limiter.limit("70/minute, 1000/hour")
def cart_set(name, way):
    """a whole set into the cart (add) or out of it (remove)"""
    members = [n for n in sets.get(name) or flask.abort(404) if n in apps]
    names = [n for n in basket() if n not in members] + (members if way == "add" else [])
    response = flask.redirect("/sets/" + name)
    response.set_cookie("cart", " ".join(names), max_age=30 * 24 * 3600, samesite="Lax")
    return response


@app.route("/api")
@limiter.limit("70/minute, 1000/hour")
def api_list():
    return flask.jsonify(sorted(apps))


@app.route("/api/dev/<dev>")
@limiter.limit("70/minute, 1000/hour")
def api_dev(dev):
    return flask.jsonify(by(dev))


@app.route("/api/<name>")
@limiter.limit("70/minute, 1000/hour")
def api(name):
    q = flask.request.args
    pick = lambda key, allowed, default: q.get(key) if q.get(key) in allowed else default
    lang = q.get("lang", "en")[:2].lower()
    a = info(name, lang if lang.isalpha() else "en", pick("os", SYSTEMS, "linux"), pick("theme", ("light", "dark"), "light"))
    if a["image"] and a["image"].startswith("/"):
        a["image"] = flask.request.url_root.rstrip("/") + a["image"]
    return flask.jsonify(a)


@app.route("/shots/<path:path>")
def shots(path):
    response = flask.send_from_directory(os.path.join(app.root_path, "shots"), path, max_age=365 * 86400 if flask.request.query_string else None)
    response.cache_control.immutable = bool(flask.request.query_string)  # shot() puts the file's date behind the address
    return response


@app.route("/favicon.svg")
@app.route("/nstall.svg")
def favicon():
    return flask.send_from_directory(app.root_path, "nstall.svg", max_age=7 * 86400)


@app.route("/win", defaults={"script": "install.ps1"})
@app.route("/sh", defaults={"script": "install.sh"})
@limiter.limit("70/minute, 1000/hour")
def installer(script):
    """nstall itself, with uv, and the installer it asks first where that is missing. / hands these out by user agent; /win and /sh are for where that guess is wrong"""
    return flask.send_from_directory(app.root_path, script, mimetype="text/plain")


@app.route("/up")
def up():
    return "OK", 200


PAGE = app.jinja_env.from_string("""<!doctype html><html lang="{{ lang }}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ 'nstall ' + a.name if a else {'cart': _('cart'), 'about': _('about'), 'map': _('map')}.get(dev, dev) or 'nstall it.' }}</title><link rel="icon" href="/favicon.svg">
<meta name="description" content="{{ a.slogan if a else _('on every platform the same') }}">
<script type="speculationrules">{"prerender": [{"where": {"and": [{"href_matches": "/*"}, {"not": {"href_matches": "/cart/*"}}]}, "eagerness": "moderate"}]}</script>
<style>
:root { color-scheme: light dark; --fg: #111; --bg: #fff; --dim: #777; --p: #8c1ac4; --term: #f6f4f8cc; --rim: #fff; --shade: #0003 }
@media (prefers-color-scheme: dark) { :root { --fg: #f5f5f7; --bg: #0b0b0d; --dim: #8b8b92; --p: #d05cf0; --term: #16161acc; --rim: #fff5; --shade: #000a } }
body { margin: 0; min-height: 100vh; box-sizing: border-box; position: relative; padding-bottom: 4.5em; display: flow-root; font: 18px/1.4 system-ui, sans-serif; color: var(--fg); background: var(--bg); text-align: center; overflow-x: hidden }
header { display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: center; gap: .45em; padding: .8em .9em 0 }
#q, header button { box-sizing: border-box; font: inherit; color: var(--fg); background: var(--bg); border: 1.5px solid var(--dim); border-radius: 99px; outline: 0 }
#q { width: min(100%, 16em); font-size: 1.15em; padding: .45em 1.1em } #q:focus { border-color: var(--p) }
header button { display: none; font-size: .8em; padding: .3em .8em; color: var(--dim); cursor: pointer } header button:hover { color: var(--p); border-color: var(--p) }
header:focus-within button { display: inline-block }  /* toggles only while searching */
header button svg, #src svg { height: 1em; width: 1em; vertical-align: -.12em }
header button.on { color: var(--bg); background: var(--p); border-color: var(--p) }
#cart { margin: 0; color: var(--p); font-weight: 700; display: flex; align-items: center; gap: .25em } #cart svg { width: 1.3em }
.stage { position: relative; display: inline-block; margin: 3vh auto 0; perspective: 1600px }
.glow { position: absolute; inset: 2%; z-index: -1; filter: blur(64px) saturate(2.2); opacity: .8; animation: breathe 6s ease-in-out infinite alternate;
  translate: calc(var(--x, 0) * -34px) calc(var(--y, 0) * -34px); background: conic-gradient(from 200deg, #8c1ac4, #fd8d33, #ba12d7, #3b6cf6, #8c1ac4) }
.glow img { width: 100%; height: 100%; display: block }
.glass { position: relative; padding: 9px; border-radius: 26px; background: linear-gradient(140deg, #fff5, #fff1 35%, #fff0 60%, #fff2); backdrop-filter: blur(22px) saturate(1.7); -webkit-backdrop-filter: blur(22px) saturate(1.7);
  box-shadow: inset 0 1px 1px var(--rim), inset 0 0 0 1px #fff2, inset 0 -1px 1px #0002, 0 34px 70px -18px var(--shade);
  transform: rotateY(calc(var(--x, 0) * 6deg)) rotateX(calc(var(--y, 0) * -6deg)); transition: transform .18s ease-out }
.glass::after { content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none; mix-blend-mode: soft-light;
  background: radial-gradient(60% 70% at calc(50% + var(--x, -.6) * 50%) calc(50% + var(--y, -.8) * 50%), #fffc, #fff0 70%) }
.shot { display: block; max-width: min(90vw, 1460px); max-height: 72vh; border-radius: 18px } img.shot { height: auto }  /* its width is set inline from the picture's size: room is kept before it loads */
#term { display: inline-block; width: min(90vw, 52ch); box-sizing: border-box; margin: 5vh 10px 0 0; padding: 1.5em 2ch 1.7em; text-align: left; font: clamp(.66rem, 2.85vw, 1.45rem)/1.55 ui-monospace, monospace;
  color: #f5f5f7; background: #0e0d10; border: 3px solid var(--fg); border-radius: 12px; box-shadow: 10px 10px 0 var(--p); overflow: hidden }  /* a terminal, dark in both themes */
#term em { font-style: normal; color: #fd8d33 } #term kbd { font: inherit }
#term u { display: inline-block; width: .6em; height: 1.1em; margin-left: .15em; vertical-align: -.2em; background: #d05cf0; animation: blink 1.1s steps(1) infinite }
#term span { display: block; overflow: hidden; text-overflow: ellipsis; color: #a5a3ad } #term span::before { content: ""; display: inline-block; width: 2ch; color: #d05cf0 }
#term span:first-of-type { margin-top: .6em } #term span.me { color: #fff } #term span.me::before { content: "✓" }  /* the visitor's own system */
#term span.no { color: #5d5b66 } #term span.me.no::before { content: "✗"; color: #e01b24 }
@keyframes blink { 50% { opacity: 0 } }
#bg { position: fixed; inset: 0; z-index: -1; overflow: hidden; pointer-events: none }  /* every app's icon drifts up behind the front page */
#bg img { position: absolute; top: 100%; width: var(--size); height: var(--size); object-fit: contain; filter: opacity(var(--alpha));
  animation: float 30s cubic-bezier(.3, .5, .65, 1) infinite, wiggle 6s ease-in-out infinite }  /* the rise is a translate, the wiggle a rotate: they add up without a wrapper */
@keyframes float { 0% { translate: 0 0; opacity: 0 } 8%, 80% { opacity: 1 } 100% { translate: 0 calc(-100vh - 12rem); opacity: 0 } }
@keyframes wiggle { 0%, 100% { rotate: -3deg } 50% { rotate: 3deg } }
@media (max-width: 639px) {  /* on a phone the drift reads oddly: a third of them pop up in place instead */
  #bg img { top: var(--top); width: min(var(--size), 5rem); height: min(var(--size), 5rem); animation-name: pop, wiggle } #bg img:nth-child(3n), #bg img:nth-child(3n + 2) { display: none } }
@keyframes pop { 0% { scale: .6; opacity: 0 } 12%, 80% { opacity: 1 } 100% { scale: 1.15; opacity: 0 } }
@keyframes shake { 20%, 60% { translate: -12px } 40%, 80% { translate: 12px } } body.shake { animation: shake .35s }  /* "no", as the macos login does */
@keyframes breathe { from { scale: .97; opacity: .6 } to { scale: 1.05; opacity: .9 } }
@media (prefers-reduced-motion: reduce) { #bg { display: none } .glow, body.shake { animation: none } .glass { transform: none } }
h1 { font-size: clamp(3rem, 10vw, 7.5rem); line-height: 1; letter-spacing: -.045em; margin: .45em 0 .1em }
h1 img { height: .78em; width: auto; max-width: 1.3em; object-fit: contain; vertical-align: -.06em; margin-right: .16em }
p { color: var(--dim); font-size: clamp(1.1rem, 2.6vw, 1.6rem); margin: 0 1em 1.4em }
code, #add, #out, #where { display: inline-block; font: 1.25rem ui-monospace, monospace; color: var(--p); border: 2px solid; border-radius: 99px; padding: .5em 1.3em; user-select: all }
#add, #out, #where { padding: .5em 0; width: 2.5em; margin-left: .5em; user-select: none } #add:hover, #out:hover, #where:hover, code:hover, code.lit { color: var(--bg); background: var(--p); border-color: var(--p) }  /* lit: copied with a key, it lights up as under the pointer */
#trolley { position: relative; width: min(92vw, 40rem); aspect-ratio: 22 / 20; margin: 1vh auto -2.5em; color: var(--p) }  /* the cart page: the cart itself, gigantic, with what is in it */
#trolley svg { position: absolute; inset: 0; pointer-events: none; width: 100%; height: 100%; fill: none; stroke: currentColor; stroke-width: .7; stroke-linecap: round; stroke-linejoin: round }
#trolley div { position: absolute; inset: 0; clip-path: polygon(17% 0, 99.5% 0, 77.3% 65%, 31.8% 65%) }  /* inside the basket: its walls cut off what would stick through, the drawing lies on top */
#trolley a { position: absolute; margin: 0; aspect-ratio: 1; transition: scale .15s } #trolley a:hover { scale: 1.25; z-index: 1 }  /* thrown in, not shelved: where and how askew, the server rolls */
#trolley img { width: 100%; height: 100%; object-fit: contain; filter: drop-shadow(0 2px 3px #0005) }
nav { margin: 3.5em auto 0; max-width: 46em; line-height: 2.2 }
a { color: inherit; text-decoration: none; margin: 0 .5em } a:hover, a.sel { color: var(--p) } a.no { color: var(--dim) } a.sel { text-decoration: underline 2px; text-underline-offset: .25em }
footer { position: absolute; bottom: 1.2em; left: 0; right: 0; font-size: .85em } footer, footer a { color: var(--dim) }  /* pinned to the bottom of the page */
i { display: inline-block; width: 1.15em; height: 1.15em; margin: 0 .35em; border-radius: 50%; font: 700 .62em/1.15em ui-rounded, system-ui; vertical-align: .22em; color: #fff; background: #e01b24 }  /* paid */
i.freemium { background: #ff7800 }  /* free, with paid extras */
nav i { margin: 0 0 0 .3em; font-size: .5em } nav a { white-space: nowrap }
table { margin: 2em auto 0; border-collapse: collapse; text-align: left } th, td { padding: .9em 1.2em; border-top: 1px solid #8884; vertical-align: middle } tr:first-child > * { border: 0 }
th { color: var(--dim); font-weight: 400 } td span { display: inline-flex; vertical-align: middle; min-height: 2.4em; align-items: center; gap: .45em; margin: .3em 1.4em .3em 0; font-family: ui-monospace, monospace }
.os { display: flex; justify-content: center; align-items: center; gap: .6em; margin: 1.1em 0 1.3em; font-size: .9rem } .os span { font-family: ui-monospace, monospace }
.os { color: var(--dim) } .os a { display: flex; color: inherit; text-decoration: none } .os a[href]:hover { color: var(--p) } .os a[href]:hover img { opacity: 1 } .os img, .os svg { height: 1.5em; width: 1.5em; object-fit: contain; opacity: .55 } .os svg { opacity: 1; vertical-align: middle }
@media (prefers-color-scheme: dark) { .os img { filter: invert(1) } }
td img { height: 2em; width: auto; max-width: 4em; object-fit: contain; background: #fff; border-radius: 7px; padding: 3px }
#map { height: min(72vh, 60rem); margin: 1vh max(2vw, 14px) 0; border: 3px solid var(--fg); box-shadow: 10px 10px 0 var(--p); background: var(--bg); font: inherit }  /* the map: black on white, square, nothing round */
#map .maplibregl-ctrl-group { border: 2px solid #111; border-radius: 0; box-shadow: none } #map .maplibregl-ctrl a { margin: 0 } #map .maplibregl-ctrl-attrib { border-radius: 0 }
.pin > div { position: absolute; bottom: 9px; translate: -50%; display: grid; gap: 2px; background: #111; border: 2px solid #111; box-shadow: 4px 4px 0 var(--p) }  /* stands on its place with a stem */
.pin > div::after { content: ""; position: absolute; top: 100%; left: calc(50% - 1px); width: 2px; height: 11px; background: var(--fg) }
.pin > div.lit { z-index: 1; scale: 1.7; transform-origin: 50% calc(100% + 11px); box-shadow: 4px 4px 0 var(--p), 0 0 0 3px var(--p) } .pin a.lit { background: var(--p) }  /* the app one came for: bigger, on its stem, and purple */
.pin a { display: block; margin: 0; padding: 4px; min-width: 28px; height: 28px; font: 11px/28px ui-monospace, monospace; color: #111; background: #fff } .pin a:hover { background: var(--p) } #map .pin img { display: block; width: 28px; height: 28px; object-fit: contain }  
#help { position: fixed; inset: 0; z-index: 9; background: #000a; display: grid; place-items: center } #help[hidden], #toast[hidden] { display: none }
#help div { background: var(--bg); border: 1px solid var(--dim); border-radius: 12px; padding: 20px 28px; display: grid; grid-template-columns: max-content max-content; gap: 8px 22px; text-align: left }
#help b { color: var(--p); font-family: ui-monospace, monospace }
#toast { position: fixed; bottom: 1.4em; left: 50%; translate: -50%; z-index: 9; background: var(--fg); color: var(--bg); border-radius: 99px; padding: .4em 1.1em; font-family: ui-monospace, monospace }
@media print { header, .glow, .glass::after, #bg, #home, #src, #alt, code, #add, #out, #where, nav, #help, #toast { display: none }  /* on paper: the app, without what one clicks and without the shade */
  .glass { padding: 0; background: none; box-shadow: none; backdrop-filter: none; -webkit-backdrop-filter: none; transform: none } #term { box-shadow: none } }
</style>
<header>{% for s in systems %}<button data-os="{{ s }}"{% if s == chosen %} class="on"{% endif %} title="{{ _('only apps for') }} {{ s }}">{{ s }}</button>{% endfor %}<button id="open" title="{{ _('only open source') }}"><svg viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8"/></svg></button><button id="pay" data-free="{{ _('free') }}" data-paid="{{ _('paid') }}" title="{{ _('all, free or paid') }}">$</button><input id="q" placeholder="/ {{ _('search') }}" aria-label="{{ _('search') }}" autocomplete="off">{% if cart %}<a id="cart" href="/cart" title="nstall {{ cart|join(' ') }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3h3l3 12h10l3-8H7"/><circle cx="9" cy="20" r="1.3"/><circle cx="17" cy="20" r="1.3"/></svg>{{ cart|length }}</a>{% endif %}</header>
{% macro dollar(n) %}{% if paid(n) %}<i class="{{ paid(n) }}" title="{{ _('paid') if paid(n) == 'paid' else _('free, with paid extras') }}">$</i>{% endif %}{% endmacro %}
{% macro picture(cls) %}{% set p = direct(a.image) %}<picture>{% if dark != a.image %}<source media="(prefers-color-scheme: dark)" srcset="{{ direct(dark).0 }}">{% endif %}<img class="{{ cls }}" src="{{ p.0 }}"{% if p.1 and dark == a.image %}{% set fit = "min(90vw, 1460px, %dpx, 72vh * %d / %d)"|format(p.1, p.1, p.2) %}{% if p.3 %} srcset="{{ p.3 }}" sizes="{{ fit }}"{% endif %} width="{{ p.1 }}" height="{{ p.2 }}"{% if cls %} style="width: {{ fit }}"{% endif %}{% endif %} fetchpriority="high" alt="{{ a.title if cls else '' }}"></picture>{% endmacro %}
{% if a %}
{% if a.image %}<div class="stage"><div class="glow">{{ picture('') }}</div><div class="glass">{{ picture('shot') }}</div></div>{% endif %}
<h1>{% set l = direct(a.logo) %}{% if a.logo and not l.1 > 1.35 * l.2 %}<img src="{{ l.0 }}"{% if l.1 %} width="{{ l.1 }}" height="{{ l.2 }}"{% else %} onload="if (naturalWidth > 1.35 * naturalHeight) this.remove()"{% endif %} alt="">{% endif %}{{ a.title }}</h1><p>{{ a.slogan }}{{ dollar(a.name) }}{% if a.dev or a.homepage or a.alternatives %}<br>{% endif %}
{% if a.dev and more %}<a href="/dev/{{ a.dev }}">{{ _('by') }} {{ a.dev }}</a>{% elif a.dev %}{{ _('by') }} {{ a.dev }} {% endif %}
{% if a.homepage %}<a id="home" href="{{ a.homepage }}" target="_blank" rel="noopener">{{ _('website') }}</a>{% endif %}{% if a.source %}<a id="src" href="{{ a.source }}" target="_blank" rel="noopener" title="{{ _('open source') }}"><svg viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8"/></svg></a>{% endif %}{% if a.alternatives %}<a id="alt" href="{{ a.alternatives }}" target="_blank" rel="noopener">{{ _('alternatives') }}</a>{% endif %}</p>
<p class="os">{% for s in a.os %}<a{% if a.stores[s] %} href="{{ a.stores[s] }}"{% endif %} title="{{ s }}">{% if icons[s] %}<img src="{{ direct(icons[s]).0 }}" alt="{{ s }}">{% elif s == "android" %}<span><svg viewBox="0 0 24 14" fill="currentColor" fill-rule="evenodd" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"><path stroke="none" d="M1 13.5a11 11 0 0 1 22 0zM7.5 7.6a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4zm9 0a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4z"/><path d="M6.3 3.6 4.4.8M17.7 3.6 19.6.8"/></svg></span>{% else %}<span>{{ s }}</span>{% endif %}</a>{% endfor %}</p>
{% if system in a.os or "web" in a.os %}<code>nstall {{ a.name }}</code><a id="add" href="/cart/{{ a.name }}" title="{{ _('remove from cart') if a.name in cart else _('add to cart') }}">{{ '−' if a.name in cart else '+' }}</a>{% elif a.os %}<p>{{ _('only on') }} {{ a.os|join(', ') }}</p>{% endif %}{% if a.flag %}<a id="where" href="/map#{{ a.name }}" title="{{ _('show on the map') }}">{{ a.flag }}</a>{% endif %}
{% elif about %}
<h1>nstall</h1><p>{{ _('nstall wraps the installers every system already has.') }}</p>
<table>{% for system, managers in about.items() %}<tr><th>{{ system }}</th><td>{% for m in managers %}<span title="{{ m.label }}">{% if m.logo %}{% set l = direct(m.logo) %}<img src="{{ l.0 }}"{% if l.1 %} width="{{ l.1 }}" height="{{ l.2 }}"{% endif %} alt="">{% endif %}{{ m.name }}</span>{% endfor %}</td></tr>{% endfor %}</table>
{% elif dev == "map" %}
<h1>{{ _('map') }}</h1><p>{{ _('where the developers sit') }}</p>
<link rel="stylesheet" href="https://unpkg.com/maplibre-gl@5.24.2/dist/maplibre-gl.css" integrity="sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK" crossorigin><script src="https://unpkg.com/maplibre-gl@5.24.2/dist/maplibre-gl.js" integrity="sha384-X6kbdejl82fAIaiA17OIV7LfhWyT6rQvwuUjE6h1+vcrMM+DMjVkzy6lgHDrNksF" crossorigin></script>
<div id="map"></div>
<script>(async () => {  // one pin per place: the icons of the apps made there, in a grid. built as elements, no text from wikidata is read as html
  const pins = {{ pins|tojson }}, want = decodeURIComponent(location.hash.slice(1))  // /map#firefox: from the flag on an app's page
  const dark = matchMedia("(prefers-color-scheme: dark)").matches, [land, sea, ink] = dark ? ["#1c1c1c", "#000", "#fff"] : ["#fff", "#d8d8d8", "#111"]
  const style = await (await fetch("https://tiles.openfreemap.org/styles/positron")).json()  // openstreetmap as vectors, so we choose what is drawn:
  style.layers = style.layers.filter(l => /^(background|water|boundary_2|label_country_[0-9]|label_city(_capital)?)$/.test(l.id))  // land, water, borders, countries and the big cities. no roads, woods, regions or towns
  for (const l of style.layers) {
    if (l.type == "symbol") { delete l.layout["icon-image"]; l.layout["text-field"] = ["coalesce", ["get", "name:" + document.documentElement.lang], ["get", "name:latin"], ["get", "name"]] }
    if (l.id == "label_city") l.filter = ["all", l.filter, ["<=", ["get", "rank"], 4]]
    l.paint = {background: {"background-color": land}, fill: {"fill-color": sea}, line: {"line-color": ink, "line-width": 1}, symbol: {"text-color": ink, "text-halo-color": land, "text-halo-width": 1.5}}[l.type]
  }
  const map = new maplibregl.Map({container: "map", style, minZoom: 1, dragRotate: false, touchPitch: false, center: [0, 20], zoom: 1})
  map.touchZoomRotate.disableRotation(); map.addControl(new maplibregl.NavigationControl({showCompass: false}), "top-left")
  for (const p of pins) {
    const stand = document.createElement("div"), pin = stand.appendChild(document.createElement("div")); stand.className = "pin"; pin.style.gridTemplateColumns = `repeat(${Math.ceil(Math.sqrt(p.apps.length))}, auto)`
    for (const a of p.apps) {
      const link = pin.appendChild(document.createElement("a")); link.href = "/" + a.name; link.title = [a.name, a.by, p.place].filter(Boolean).join(" · ")
      if (a.logo) Object.assign(link.appendChild(new Image()), {src: a.logo, alt: a.name}); else link.textContent = a.name
      if (a.name == want) { link.className = pin.className = "lit"; p.lit = true; stand.style.zIndex = 1 }
    }
    new maplibregl.Marker({element: stand}).setLngLat([p.at[1], p.at[0]]).addTo(map)
  }
  const lit = pins.find(p => p.lit), lons = pins.map(p => p.at[1]), lats = pins.map(p => p.at[0])
  if (lit) map.jumpTo({center: [lit.at[1], lit.at[0]], zoom: 4})  // its own pin: a little closer, about a country wide
  else if (pins.length) map.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], {padding: 50, animate: false})
})()</script>
{% elif dev %}
{% if dev == "cart" %}<div id="trolley"><div>{% for n, l, style in pile(apps) %}<a href="/{{ n }}" title="{{ n }}" style="{{ style }}"><img src="{{ direct(l).0 }}" alt="{{ n }}"></a>{% endfor %}</div><svg viewBox="1 2 22 20"><path d="M2 3h3l3 12h10l3-8H7"/><circle cx="9" cy="20" r="1.3"/><circle cx="17" cy="20" r="1.3"/></svg></div>{% endif %}
<h1>{{ _('cart') if dev == 'cart' else dev }}</h1><p>{{ ngettext('%(num)d app', '%(num)d apps', apps|length) }}</p>{% if command %}<code>{{ command }}</code>{% endif %}{% if listing %}<a id="add" href="/cart/set/{{ dev }}/add" title="{{ _('into the cart') }}">+</a><a id="out" href="/cart/set/{{ dev }}/remove" title="{{ _('out of the cart') }}">−</a>{% endif %}
{% else %}
<div id="bg" aria-hidden="true">{% for l, style in floaters() %}{% set d = direct(l) %}{% if not d.1 > 1.35 * d.2 %}<img src="{{ d.0 }}" style="{{ style }}" alt="" onload="if (naturalWidth > 1.35 * naturalHeight) this.remove()">{% endif %}{% endfor %}</div>
<pre id="term"><em>$</em> nstall <kbd>firefox</kbd><u></u>{% for s in systems %}{% set r = table.firefox[loop.index0] %}<span class="{{ 'me ' if s == system }}{{ 'no' if not r }}">{{ "%-9s"|format(s) }}{{ "%-10s"|format(r.0) ~ r.1 if r else "—" }}</span>{% endfor %}</pre>
<h1>nstall it.</h1><p>{{ _('on every platform the same') }}</p><code>{{ get }}</code>
{% endif %}
<nav>{% if a or dev %}<a href="/"><b>nstall</b></a>{% endif %}{% for n in apps %}<a href="/{{ n }}" data-n="{{ n }}" data-os="{{ runs(n)|join(' ') }}" data-paid="{{ paid(n) }}" data-open="{{ 1 if code(n) else 0 }}"{% if system not in runs(n) and "web" not in runs(n) %} class="no"{% endif %}>{{ n }}{{ dollar(n) }}</a> {% endfor %}</nav>
<footer>{% if about %}{{ _('data:') }} <a href="https://www.wikidata.org">wikidata</a>{% elif listing %}{{ _('data:') }} <a href="/api/sets/{{ dev }}">api</a>{% elif dev == "cart" %}{% if command %}<a href="/cart/clear">{{ _('empty the cart') }}</a>{% else %}{{ _('+ on an app puts it in here') }}{% endif %}{% elif dev %}{{ _('data:') }} <a href="https://www.wikidata.org/wiki/Property:P178">wikidata</a>{% elif a %}{% if a.qid %}{{ _('data:') }} <a id="wd" href="https://www.wikidata.org/wiki/{{ a.qid }}" target="_blank" rel="noopener">wikidata</a>{% endif %}{% else %}{{ _('data:') }} <a href="https://www.wikidata.org">wikidata</a> · <a href="/about">{{ _('about') }}</a> · <a href="/map">{{ _('map') }}</a> · <a href="/api">api</a> · <a href="https://github.com/blemli/nstall">github</a> · {{ _('? for keys') }}{% endif %}</footer>
<div id="help" hidden><div>{% for key, what in (('/', _('search')), ('j k', _('select an app')), ('enter', _('open it')), ('+', _('into the cart')), ('-', _('out of the cart')), ('b', _('show the cart')), ('m', _('map')), ('v w', _('website in a new tab')), ('a', _('alternatives in a new tab')), ('d', _('wikidata in a new tab')), ('g', _('source code in a new tab')), ('c', _('copy the command')), ('C', _('copy it with the install of nstall itself')), ('esc', _('back, then home')), ('?', _('this'))) %}<b>{{ key }}</b>{{ what }} {% endfor %}</div></div>
<div id="toast" hidden></div>
<script>
const $ = s => document.querySelector(s), q = $("#q"), all = [...document.querySelectorAll("nav a[data-n]")], links = () => all.filter(a => !a.hidden)
let sel = -1, home = false
document.onkeyup = e => { if (e.key == "Escape" && home) location = "/" }  // on keyup: firefox stops a page load that starts while esc is still down
const no = () => { const b = document.body; b.classList.remove("shake"); b.offsetWidth; b.classList.add("shake") }  // nothing there: shake the head
const go = s => $(s) ? $(s).click() : no()
const toast = t => { const e = $("#toast"); e.textContent = t; e.hidden = false; clearTimeout(e.t); e.t = setTimeout(() => e.hidden = true, 1600) }
const term = $("#term"), TABLE = {{ (table or {})|tojson }}, SYSTEMS = {{ systems|tojson }}, calm = matchMedia("(prefers-reduced-motion: reduce)").matches
let turn = 0, shown = "firefox"
const idle = term && !calm && setInterval(() => document.hidden || q.value || type(all[Math.floor(Math.random() * all.length)].dataset.n, true), 4200)  // left alone, it tries another app
const type = async (n, auto) => {  // the terminal on the front page types an app, then lists what nstall runs for it on every system
  if (!term || n == shown || !TABLE[n]) return
  if (!auto) clearInterval(idle)  // the visitor picks from here on
  const me = ++turn, wait = ms => calm ? 0 : new Promise(r => setTimeout(r, ms)), rows = [...term.querySelectorAll("span")]
  shown = n; rows.forEach(r => r.style.visibility = "hidden")  // hidden, not gone: the terminal keeps its size
  for (let i = 0; i <= n.length; i++) { term.querySelector("kbd").textContent = n.slice(0, i); await wait(38); if (me != turn) return }  // a newer one took over
  for (const [i, r] of rows.entries()) {
    const [m, p] = TABLE[n][i] || []
    r.textContent = SYSTEMS[i].padEnd(9) + (m ? m.padEnd(10) + p : "—"); r.classList.toggle("no", !m); r.style.visibility = ""
    await wait(55); if (me != turn) return
  }
}
all.forEach(a => a.onpointerenter = () => type(a.dataset.n))
const select = i => { const l = links(); all.forEach(a => a.classList.remove("sel")); sel = i < 0 ? -1 : Math.min(l.length - 1, i); l[sel]?.classList.add("sel"); l[sel]?.scrollIntoView({block: "nearest"}); l[sel] && type(l[sel].dataset.n) }
let os = "{{ chosen }}", pay = "", open = false  // the toggles: one system, and free or paid. freemium is both
const filter = () => {
  const s = q.value.trim().toLowerCase()
  all.forEach(a => a.hidden = !a.dataset.n.includes(s) || (os && !a.dataset.os.split(" ").some(s => s == os || (s == "web" && os != "web"))) || (pay == "free" && a.dataset.paid == "paid") || (pay == "paid" && !a.dataset.paid) || (open && a.dataset.open != "1"))
  select(s ? 0 : -1)
}
q.oninput = () => { filter(); if (q.value.trim() && links().length == 1) location = links()[0].href }  // one match left: go there
const systems = document.querySelectorAll("header button[data-os]")
systems.forEach(b => b.onclick = () => { os = os == b.dataset.os ? "" : b.dataset.os; systems.forEach(x => x.classList.toggle("on", x.dataset.os == os)); filter() })
$("#open").onclick = e => { open = !open; e.currentTarget.classList.toggle("on", open); filter() }
filter()
document.querySelectorAll("header button").forEach(b => b.onmousedown = e => e.preventDefault())  // a click on a toggle leaves the search selected
$("#pay").onclick = e => { pay = {"": "free", free: "paid", paid: ""}[pay]; e.target.textContent = pay ? e.target.dataset[pay] : "$"; e.target.classList.toggle("on", !!pay); filter() }
$("#help").onclick = () => $("#help").hidden = true
const GET = {{ get|tojson }}  // installs nstall itself, for the system of the visitor
const copy = full => {  // full (shift+c): first install nstall itself, then the apps
  if (!$("code")) return no()
  const cmd = $("code").textContent, sh = GET.endsWith("| sh") && cmd.startsWith("nstall ")  // sh hands the apps on to nstall, powershell runs it afterwards
  const text = !full || cmd == GET ? cmd : sh ? GET + " -s " + cmd.slice(7) : GET + "; " + cmd
  navigator.clipboard.writeText(text); toast("📋 " + text)
  const c = $("code"); c.classList.add("lit"); clearTimeout(c.t); c.t = setTimeout(() => c.classList.remove("lit"), 1600)  // as long as the toast
}
document.querySelectorAll("code").forEach(c => c.ondblclick = () => copy())
document.onkeydown = e => {  // logli style
  if (e.key == "Escape") {  // closes help, leaves the search, and from there goes home
    if (!$("#help").hidden || e.target == q || q.value || sel >= 0) { $("#help").hidden = true; q.value = ""; q.oninput(); return q.blur() }
    return location.pathname == "/" ? no() : (e.preventDefault(), home = true)
  }
  if (e.key == "Enter" && sel >= 0) return links()[sel].click()
  if (e.target == q || e.target.closest?.("#map")) return  // the map has keys of its own
  if (e.target.tagName == "BUTTON" && (e.key == " " || e.key == "Enter")) return  // a focused toggle keeps its own keys
  if (e.key == "C" && !e.metaKey && !e.ctrlKey && !e.altKey) return copy(true)
  if (e.key == "c" && !e.altKey && getSelection().isCollapsed) {  // c, cmd+c, ctrl+c. with a selection the browser copies that
    copy()
    return e.preventDefault()
  }
  if (e.metaKey || e.ctrlKey || e.altKey) return
  if (e.key == "/") q.focus()
  else if (e.key == "?") $("#help").hidden = !$("#help").hidden
  else if (e.key == "j") select(sel + 1)
  else if (e.key == "k") select(sel - 1)
  else if (e.key == "v") go("#home")
  else if (e.key == "a") go("#alt")
  else if (e.key == "d") go("#wd")
  else if (e.key == "w") go("#home")
  else if (e.key == "g") go("#src")
  else if (e.key == "+" || e.key == "-") {  // + only adds, - only removes. nothing to do: shake
    const set = {{ (apps if listing else [])|tojson }}, inside = set.filter(n => {{ cart|tojson }}.includes(n)).length  // on a set page, nothing selected: the whole set
    if (set.length && sel < 0) return (e.key == "+" ? inside < set.length : inside) ? location = "/cart/set/{{ dev if listing else '' }}/" + (e.key == "+" ? "add" : "remove") : no()
    const n = links()[sel]?.dataset.n || {{ (a.name if a and (system in a.os or "web" in a.os) else "")|tojson }}
    n && {{ cart|tojson }}.includes(n) == (e.key == "-") ? location = "/cart/" + n : no()
  }
  else if (e.key == "b") location = "/cart"
  else if (e.key == "m") location = $("#where")?.href || "/map"  // from an app: to its pin
  else return
  e.preventDefault()
}
addEventListener("pointermove", e => {  // the glass follows the mouse
  const s = $(".stage"); if (!s) return
  const r = s.getBoundingClientRect(), f = (v, a, l) => Math.max(-1, Math.min(1, (v - a) / l * 2 - 1))
  s.style.setProperty("--x", f(e.clientX, r.left, r.width)); s.style.setProperty("--y", f(e.clientY, r.top, r.height))
})
</script>
""")  # compiled once, not at every request

if __name__ != "__main__" or len(sys.argv) == 1:  # the app. not ./nstall.py Q698: that asks wikidata once and is gone
    try:
        DATA = {**DATA, **json.load(open(os.path.join(HOME, "wikidata.json")))}  # what wikidata said before the restart: quick from the first page on
    except (OSError, ValueError):
        pass
    threading.Thread(target=keep, daemon=True).start()
    threading.Thread(target=watch, daemon=True).start()
    DATA["items"] or READY.wait(20)  # the very first start has nothing on disk and waits for wikidata, but not forever

if __name__ == "__main__":
    if len(sys.argv) > 1:  # ./nstall.py Q698: what wikidata proposes for apps.yml. review it before pasting
        claims = next(iter(wikidata(sys.argv[1]).values()))["claims"]
        safe = re.compile(r"[A-Za-z0-9]([\w.+-]*[A-Za-z0-9])?(/[A-Za-z0-9]([\w.+-]*[A-Za-z0-9])?)?")  # nothing an installer could read as an option
        found = {m: [c["mainsnak"]["datavalue"]["value"] for c in sorted(claims.get(p, []), key=lambda c: c["rank"] != "preferred")
                     if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"]] for m, p in sorted(PROPS.items())}
        for m, ids in found.items():
            if len(ids) > 1 or any(not safe.fullmatch(i) or ("/" in i and m != "pkg") for i in ids):
                print(f"# {m}: check by hand, wikidata says {ids}")
        found = {m: [i for i in ids if safe.fullmatch(i) and ("/" not in i or m == "pkg")] for m, ids in found.items()}
        releases = [q["datavalue"]["value"] for c in claims.get("P750", []) if c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") == "Q364" for q in c.get("qualifiers", {}).get("P2699", []) if "datavalue" in q]
        found["github"] = [m.group(1) for u in releases if (m := re.fullmatch(r"https://github\.com/([A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*)/releases/?", u))]  # distributed by github, with the address of its releases
        print(yaml.safe_dump({"name": {"qid": sys.argv[1], "packages": {m: v[0] for m, v in found.items() if v}}}, sort_keys=False))
    else:
        app.run(port=8080, debug=True)
