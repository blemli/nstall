# nstall

*nstall it.*

<img src="nstall.svg" alt="nstall" width="420pt">

on every platform the same: windows, linux, macos, android, iphone.

```bash
uv tool install git+https://github.com/blemli/nstall#subdirectory=cli
nstall firefox          # same as: nstall install firefox
nstall update firefox
nstall remove firefox
nstall firefox -n       # only show what would run
nstall info firefox
nstall list
nstall gui              # a window instead of a terminal
```

## add an app

`./nstall.py Q698` prints what wikidata proposes for an item. review it, add what wikidata lacks (homebrew casks, scoop) and paste it into `apps.yml`. `title` and `slogan` override wikidata.

own screenshots go to `shots/<app>/<os>-<light|dark>-<lang>.png` (os: windows, macos, linux, android, ios). less specific names (`macos-dark.png`, `macos.png`, `dark.png`) are the fallback, then the wikidata picture.

## api

- `/api` all app names
- `/api/firefox?lang=de&os=macos&theme=dark` title, slogan, picture, package id per installer

## deploy

```bash
gh repo clone blemli/nstall
cd nstall
kamal setup   # first time only, afterwards: kamal deploy
```

Secrets come from 1password (`op signin`), see `.kamal/secrets`. DNS: `nstall.it` A → webhost (185.66.109.77).

## architecture

- website: 131 lines in `nstall.py`, cli and gui: 193 lines in `cli/nstall.py`
- no database: `apps.yml` is all there is
- every name, slogan and picture comes live from wikidata, cached in memory for 10 minutes
- no javascript: os and language are read from the request, dark/light is a `<picture>` media query
- the cli only knows how to talk to installers; which package is which comes from the api
- gui is plain tkinter, no extra dependency
- package ids are pinned in `apps.yml`: wikidata is world-editable, so it only proposes, a human pastes
- rate-limited, lossy UDP logging to logli
