# nstall

*nstall it.*

<img src="nstall.svg" alt="nstall" width="420pt">

on every platform the same: windows, linux, macos, android, iphone.

because we are using wikidata as our database, everyone profits!

```bash
curl -L nstall.it | sh   # windows: irm nstall.it | iex. the same address is the page in a browser
nstall firefox          # same as: nstall install firefox
nstall update firefox
nstall remove firefox
nstall firefox -n       # only show what would run
nstall info firefox
nstall list             # --json or --yml for scripts
nstall gui              # a window instead of a terminal
nstall < stack.yml      # a list (.txt, .yml, .json): shows the plan, asks, installs. -y skips the question
```

the first line installs nstall with uv and, where it is missing, the installer nstall asks first on that system, so that `nstall firefox` works right away: brew on macos (it asks for the password), snap on linux (where systemd runs and apt or dnf carry snapd), scoop on windows, with git and the buckets extras, nirsoft, sysinternals, java and blemli. where that fails nstall is there all the same and takes the next installer it finds.

## add an app

`./nstall.py Q698` prints what wikidata proposes for an item. review it, add what wikidata lacks (homebrew casks, scoop) and paste it into `apps.yml`. `title` and `slogan` override wikidata.

own screenshots go to `shots/<app>/<os>-<light|dark>-<lang>.png` (os: windows, macos, linux, android, ios). less specific names (`macos-dark.png`, `macos.png`, `dark.png`) are the fallback, then the wikidata picture.

## keys

`/` search, `j` `k` select, `enter` open, `+` into the cart, `-` out of it, `b` show the cart, `m` the map, `v` or `w` website, `a` alternatives and `d` wikidata in a new tab, `c` / `cmd+c` / `ctrl+c` copy the command, `shift+c` copy it with the install of nstall in front, `?` help. a key with nothing behind it shakes the page. next to the search are toggles: one per system, and all / free / paid. the cart on top collects apps into one `nstall a b c`.

`/about` shows which installers nstall wraps on which system.

## languages

the page speaks english and german, whichever the browser asks for first. the texts are in `translations/<lang>/LC_MESSAGES/messages.po` (flask-babel), english is what stands in `nstall.py`. after changing a text there:

```bash
pybabel extract -F babel.cfg --no-location -o translations/messages.pot .
pybabel update -d translations -i translations/messages.pot --no-location   # a new language: pybabel init -d translations -i translations/messages.pot -l fr
pybabel compile -d translations -f                                          # after editing a .po. the docker build does it too
```

names and slogans of the apps come from wikidata in any language. the cli brings its german along in `WORDS` in `cli/nstall.py`, and speaks what the terminal is set to (`LANG`).

## watching wikidata

every 6 hours the app compares wikidata's installer ids with what it saw last (`/data/watch.json`). an id that changed and stayed changed for two days is logged to logli as a warning, with what `apps.yml` pins next to it. nothing changes by itself.

## web apps

an app that lives in the browser gets `web:` with its address under `packages` (see pingen). it shows on every system, and `nstall pingen` opens it.

## github releases

an app no repository carries gets `github: owner/repo` under `packages` (see balena-etcher). after every real installer, `nstall balena-etcher` takes the newest release there that has a file for this machine (of the last ten, no pre-releases), the file for its processor. on linux the `.deb` where there is apt, the `.rpm` where there is dnf, the `.pkg.tar.zst` where there is pacman, else an `.AppImage` into `~/.local/bin`. on macos every app in the `.dmg` goes to `/Applications`, quarantined like any download, else the `.pkg` is installed. on windows the `.msi` is installed, else the setup `.exe` is started. on android the browser opens the `.apk`. what was downloaded is checked against the sha256 github lists. `nstall remove` works where something knows how: not for a `.pkg`, `.msi`, `.exe` or `.apk`. the page counts such an app for linux, macos and windows. on wikidata this is "distributed by" (P750) GitHub with the address of the releases as URL (P2699); `./nstall.py Q30068972` proposes it from there.

## fallback

`nstall config fallback brew` (or several: `scoop winget`) hands a name nstall.it doesn't know to that installer as it is. such a name is not pinned or reviewed by anyone, so it is off by default; `nstall config fallback --off` turns it off again, `nstall config` shows the settings.

## sets

`sets.yml` names apps that belong together. `/sets/stephan` shows them, and `nstall set stephan` shows the plan, asks, and installs them all (`-n` only shows, `-y` doesn't ask). `nstall set stephan remove` and `update` do the same for the whole set. on the page `+` and `-` put the whole set into the cart or take it out.

## developers

`/dev/mozilla` shows everything by one developer. who made what comes from wikidata (P178); the short names are in `devs.yml`, wikidata has none.

## map

`/map` (key `m`) pins every app where its developer sits, to find the ones nearby. the place is the most exact thing wikidata says about any developer of the app (P178): its own coordinates (P625), else its headquarters (P159), where it was founded (P740), residence (P551), the place it lies in (P131), its country (P17, P27). an app without a developer on wikidata stands in its country of origin (P495), one without that is not on the map: add the developer on wikidata. apps of one place share a pin. an app's page has a button with the flag of its country (the place's P297, else that of its P17): it opens `/map#<app>`, a little closer, with the app's pin bigger and purple. the map is maplibre on the vector tiles of openfreemap (openstreetmap data, no key), drawn in black and white with only land, water, borders, countries and the big cities, named in the visitor's language.

## api

- `/api` all app names
- `/api/dev/mozilla` app names of one developer
- `/api/firefox?lang=de&os=macos&theme=dark` title, slogan, picture, package id per installer
- `/api/sets/stephan` app names of one set
- `/api/map?lang=de` places with coordinates and the apps made there

try it with the bruno collection in `bruno/`.

## deploy

```bash
gh repo clone blemli/nstall
cd nstall
kd staging      # or: kd production. then kamal deploys there
kamal setup     # first time only, afterwards: kamal deploy
```

try the cli against staging: `NSTALL_API=https://staging.nstall.problem.li/api nstall firefox -n`

Secrets come from 1password (`op signin`), see `.kamal/secrets-common`. DNS: `nstall.it` A → webhost (185.66.109.77), staging: CNAME `staging.nstall.problem.li` → `webhost.problem.li`.

## architecture

- website: 131 lines in `nstall.py`, cli and gui: 193 lines in `cli/nstall.py`

- no database: `apps.yml`, `devs.yml` and `sets.yml` are all there is

- every name, slogan and picture comes from wikidata. a thread asks again every 10 minutes and keeps the answer in memory and in `/data/wikidata.json`: no page waits for wikidata, not even the first one after a restart

- fast: a page is rendered once per kind of visitor (language, system, cart), goes out gzipped with an etag and stays in the browser for 5 minutes. pictures come straight from wikimedia's image servers, in the size the screen needs, with their size in the html so nothing jumps. always as a thumbnail in one of wikimedia's own widths, never the original: those are throttled. chrome prerenders a page while the mouse is over its link

- os and language are read from the request, dark/light is a `<picture>` media query. an app without an installer for the visitor's os says "only on …" instead of a command

- a little javascript, for three things only: the glass around a screenshot follows the mouse, the terminal on the front page types the app under the mouse and lists what nstall runs for it on every system, and the keys

- the cart is a cookie with app names, nothing is stored on the server

- the cli only knows how to talk to installers; which package is which comes from the api

- gui is plain tkinter, no extra dependency

- package ids are pinned in `apps.yml`: wikidata is world-editable, so it only proposes, a human pastes

- rate-limited, lossy UDP logging to logli

  

  ### Roadmap

  - Inclue Openreviews: [mangrove.reviews](mangrove.reviews)

    

  
