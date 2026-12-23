#!/usr/bin/env python3
import flask, flask_caching, flask_limiter, flask_limiter.util as util, glob, json, logging, logli, os, re, sys, urllib.parse, urllib.request, yaml
from werkzeug.middleware.proxy_fix import ProxyFix

app = flask.Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # one hop: kamal-proxy. rate limit per visitor, not per proxy
logli.setup("nstall")
cache = flask_caching.Cache(app, config={"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 600})  # 10 minutes
limiter = flask_limiter.Limiter(key_func=util.get_remote_address, app=app, storage_uri="memory://")
apps = yaml.safe_load(open(os.path.join(app.root_path, "apps.yml")))  # the whole "database"
PROPS = {  # only for proposals (./nstall.py Q698) - what gets installed is pinned in apps.yml
         "brew": "P8443", "winget": "P12025", "choco": "P10766", "msstore": "P5885", "snap": "P4435", "flatpak": "P4655", "apt": "P3473", "pacman": "P3454",
         "dnf": "P3463", "apk": "P9045", "pkg": "P7427", "appstore": "P3861", "play": "P3418", "fdroid": "P3597"}
SYSTEMS = ("windows", "macos", "linux", "freebsd", "android", "ios")
COMMONS = "https://commons.wikimedia.org/wiki/Special:FilePath/"
logging.info("boot")


@cache.memoize()
def wikidata(qid):
    url = "https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=labels|descriptions|claims&ids=" + qid
    req = urllib.request.Request(url, headers={"User-Agent": "nstall/1 (https://nstall.it)"})
    return json.load(urllib.request.urlopen(req, timeout=10))["entities"][qid]


def shot(name, system, theme, lang):
    """own screenshot shots/<app>/<os>-<theme>-<lang>.*, falling back to less specific ones"""
    for stem in (f"{system}-{theme}-{lang}", f"{system}-{theme}-en", f"{system}-{theme}", system, theme):
        hits = sorted(glob.glob(os.path.join(app.root_path, "shots", name, stem + ".*")))
        if hits:
            return f"/shots/{name}/{os.path.basename(hits[0])}"


def info(name, lang="en", system="linux", theme="light"):
    conf = apps.get(name) or flask.abort(404)
    entity = wikidata(conf["qid"])
    text = lambda kind: next((t[l]["value"] for t in [entity[kind]] for l in (lang, "mul", "en", *t) if l in t), "")  # mul = wikidata's "same in every language"
    def claims(prop):
        found = sorted(entity["claims"].get(prop, []), key=lambda c: c["rank"] != "preferred")
        return [c["mainsnak"]["datavalue"]["value"] for c in found if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"]]
    commons = lambda prop: COMMONS + urllib.parse.quote(claims(prop)[0].replace(" ", "_")) + "?width=1600" if claims(prop) else None
    return {"name": name, "qid": conf["qid"], "title": conf.get("title") or text("labels"), "slogan": conf.get("slogan") or text("descriptions"),
            "image": shot(name, system, theme, lang) or commons("P18"), "logo": commons("P154"), "homepage": (claims("P856") or [None])[0],
            "packages": {m: str(p) for m, p in (conf.get("packages") or {}).items()}}  # pinned, never live from wikidata


def visitor():
    ua = flask.request.user_agent.string.lower()
    system = next((s for k, s in (("iphone", "ios"), ("ipad", "ios"), ("android", "android"), ("windows", "windows"), ("mac", "macos")) if k in ua), "linux")
    lang = (flask.request.accept_languages.best or "en")[:2].lower()
    return lang if lang.isalpha() else "en", system


@app.route("/")
@limiter.limit("70/minute, 1000/hour")
def index():
    lang, system = visitor()
    return flask.render_template_string(PAGE, lang=lang, apps=sorted(apps), a=None)


@app.route("/<name>")
@limiter.limit("70/minute, 1000/hour")
def page(name):
    lang, system = visitor()
    light, dark = info(name, lang, system, "light"), info(name, lang, system, "dark")
    return flask.render_template_string(PAGE, lang=lang, apps=sorted(apps), a=light, dark=dark["image"])


@app.route("/api")
@limiter.limit("70/minute, 1000/hour")
def api_list():
    return flask.jsonify(sorted(apps))


@app.route("/api/<name>")
@limiter.limit("70/minute, 1000/hour")
@cache.cached(query_string=True)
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
    return flask.send_from_directory(os.path.join(app.root_path, "shots"), path)


@app.route("/favicon.svg")
@app.route("/nstall.svg")
def favicon():
    return flask.send_from_directory(app.root_path, "nstall.svg")


@app.route("/up")
def up():
    return "OK", 200


PAGE = """<!doctype html><html lang="{{ lang }}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ 'nstall ' + a.name if a else 'nstall it.' }}</title><link rel="icon" href="/favicon.svg">
<meta name="description" content="{{ a.slogan if a else 'on every platform the same' }}">
<style>
:root { color-scheme: light dark; --fg: #111; --bg: #fff; --dim: #777; --p: #8c1ac4; --term: #f3f1f5 }
@media (prefers-color-scheme: dark) { :root { --fg: #f5f5f7; --bg: #0b0b0d; --dim: #8b8b92; --p: #d05cf0; --term: #18181c } }
body { margin: 0 0 4em; font: 18px/1.4 system-ui, sans-serif; color: var(--fg); background: var(--bg); text-align: center }
.shot { display: block; margin: 3vh auto 0; max-width: min(94vw, 1500px); max-height: 76vh; border-radius: 14px; filter: drop-shadow(0 24px 48px #0004) }
pre.shot { width: min(94vw, 1100px); box-sizing: border-box; padding: 2.2em 1.4em 2.6em; background: var(--term); text-align: left; font: clamp(1.1rem, 4.2vw, 3rem)/1.5 ui-monospace, monospace; overflow: hidden }
pre.shot::before { content: "● ● ●"; display: block; font-size: .35em; color: var(--dim); margin: -3em 0 3em }
pre b { color: var(--p) }
h1 { font-size: clamp(3rem, 10vw, 7.5rem); line-height: 1; letter-spacing: -.045em; margin: .45em 0 .1em }
p { color: var(--dim); font-size: clamp(1.1rem, 2.6vw, 1.6rem); margin: 0 1em 1.4em }
code { display: inline-block; font: 1.25rem ui-monospace, monospace; color: var(--p); border: 2px solid; border-radius: 99px; padding: .5em 1.3em; user-select: all }
nav { margin: 3.5em auto 0; max-width: 46em; line-height: 2.2 }
a { color: inherit; text-decoration: none; margin: 0 .5em } a:hover { color: var(--p) }
small, small a { color: var(--dim) }
</style>
{% if a %}
{% if a.image %}<picture>{% if dark != a.image %}<source media="(prefers-color-scheme: dark)" srcset="{{ dark }}">{% endif %}<img class="shot" src="{{ a.image }}" alt="{{ a.title }}"></picture>{% endif %}
<h1>{{ a.title }}</h1><p>{{ a.slogan }}</p><code>nstall {{ a.name }}</code>
{% else %}
<pre class="shot">$ nstall firefox
<b>✓</b> firefox</pre>
<h1>nstall it.</h1><p>on every platform the same</p><code>uv tool install git+https://github.com/blemli/nstall#subdirectory=cli</code>
{% endif %}
<nav>{% if a %}<a href="/"><b>nstall</b></a>{% endif %}{% for n in apps %}<a href="/{{ n }}">{{ n }}</a> {% endfor %}</nav>
<p><small>data: {% if a %}<a href="https://www.wikidata.org/wiki/{{ a.qid }}">wikidata</a>{% else %}<a href="https://www.wikidata.org">wikidata</a> · <a href="/api">api</a> · <a href="https://github.com/blemli/nstall">github</a>{% endif %}</small></p>
"""

if __name__ == "__main__":
    if len(sys.argv) > 1:  # ./nstall.py Q698: what wikidata proposes for apps.yml. review it before pasting
        claims = wikidata(sys.argv[1])["claims"]
        safe = re.compile(r"[A-Za-z0-9]([\w.+-]*[A-Za-z0-9])?(/[A-Za-z0-9]([\w.+-]*[A-Za-z0-9])?)?")  # nothing an installer could read as an option
        found = {m: [c["mainsnak"]["datavalue"]["value"] for c in sorted(claims.get(p, []), key=lambda c: c["rank"] != "preferred")
                     if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"]] for m, p in sorted(PROPS.items())}
        for m, ids in found.items():
            if len(ids) > 1 or any(not safe.fullmatch(i) or ("/" in i and m != "pkg") for i in ids):
                print(f"# {m}: check by hand, wikidata says {ids}")
        found = {m: [i for i in ids if safe.fullmatch(i) and ("/" not in i or m == "pkg")] for m, ids in found.items()}
        print(yaml.safe_dump({"name": {"qid": sys.argv[1], "packages": {m: v[0] for m, v in found.items() if v}}}, sort_keys=False))
    else:
        app.run(port=8080, debug=True)
