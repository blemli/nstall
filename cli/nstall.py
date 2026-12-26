#!/usr/bin/env python3
"""nstall it. on every platform the same - wraps brew, scoop, winget, snap, flatpak, apt, the app stores ..."""
import click, hashlib, json, locale, os, platform, re, shlex, shutil, subprocess, sys, tempfile, threading, urllib.error, urllib.request, webbrowser

API = os.environ.get("NSTALL_API", "https://nstall.it/api")
WORDS = {  # english: german. what is not in here stays english
    "nstall it. on every platform the same - wraps brew, scoop, winget, snap, flatpak, apt, the app stores ...": "nstall it. auf jeder Plattform gleich - benutzt brew, scoop, winget, snap, flatpak, apt, die App Stores ...",
    "only show what would run": "nur zeigen, was laufen würde",
    "install a piped list without asking": "eine hereingereichte Liste ohne Frage installieren",
    "don't ask": "nicht fragen",
    "no fallback": "kein Fallback",
    "as a json array": "als JSON-Array",
    "as a yaml list": "als YAML-Liste",
    "install, update or remove a whole set, as in nstall.it/sets/<name>": "ein ganzes Set installieren, aktualisieren oder entfernen, wie auf nstall.it/sets/<name>",
    "show or change the settings": "Einstellungen zeigen oder ändern",
    "installers to try, in this order, for a name nstall.it doesn't know: nstall config fallback brew": "Installer, die der Reihe nach versucht werden, für einen Namen, den nstall.it nicht kennt: nstall config fallback brew",
    "a window instead of a terminal": "ein Fenster statt eines Terminals",
    "install": "installieren", "update": "aktualisieren", "remove": "entfernen",
    "install these {n}?": "diese {n} installieren?", "update these {n}?": "diese {n} aktualisieren?", "remove these {n}?": "diese {n} entfernen?",
    "nobody there to ask. add -y to go on without asking": "niemand da zum Fragen. mit -y geht es ohne Frage weiter",
    "{app} failed": "{app} fehlgeschlagen",
    "no installer for {app} on {system} (knows: {known})": "kein Installer für {app} auf {system} (kennt: {known})", "nothing": "nichts",
    "{app}: nstall.it is not reachable, falling back to {manager}": "{app}: nstall.it ist nicht erreichbar, weiche auf {manager} aus",
    "{app}: not on nstall.it, falling back to {manager}": "{app}: nicht auf nstall.it, weiche auf {manager} aus",
    "{repo}: not a github repository": "{repo}: kein GitHub-Repository",
    "{name}: not a download of github.com/{repo}": "{name}: kein Download von github.com/{repo}",
    "{app} came as a {ending} from github: remove it in the system settings": "{app} kam als {ending} von GitHub: in den Systemeinstellungen entfernen",
    "{url}: not the file github lists (sha256 differs)": "{url}: nicht die Datei, die GitHub aufführt (sha256 weicht ab)",
}


def language():
    """two letters: what the terminal is set to, on windows what the system speaks"""
    if os.name == "nt":
        import ctypes
        return (locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()) or "en")[:2].lower()
    return (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or locale.getlocale()[0] or "en")[:2].lower()


def _(text, **values):
    """a text in the user's language, with its {values} filled in"""
    return (WORDS.get(text, text) if language() == "de" else text).format(**values)

MANAGERS = {  # manager: install, update, remove
    "brew": ("brew install {}", "brew upgrade {}", "brew uninstall {}"),
    "mas": ("mas install {}", "mas upgrade {}", "mas uninstall {}"),  # mac app store, also iphone apps that run on a mac
    "scoop": ("scoop install {}", "scoop update {}", "scoop uninstall {}"),
    "winget": ("winget install -e --id {}", "winget upgrade -e --id {}", "winget uninstall -e --id {}"),
    "choco": ("choco install -y {}", "choco upgrade -y {}", "choco uninstall -y {}"),
    "snap": ("sudo snap install {}", "sudo snap refresh {}", "sudo snap remove {}"),
    "flatpak": ("flatpak install -y flathub {}", "flatpak update -y {}", "flatpak uninstall -y {}"),
    "apt": ("sudo apt-get install -y {}", "sudo apt-get install -y --only-upgrade {}", "sudo apt-get remove -y {}"),
    "pacman": ("sudo pacman -S --noconfirm {}", "sudo pacman -S --noconfirm {}", "sudo pacman -R --noconfirm {}"),
    "dnf": ("sudo dnf install -y {}", "sudo dnf upgrade -y {}", "sudo dnf remove -y {}"),
    "apk": ("sudo apk add {}", "sudo apk add --upgrade {}", "sudo apk del {}"),
    "pkg": ("sudo pkg install -y {}", "sudo pkg upgrade -y {}", "sudo pkg delete -y {}"),
}
STORES = {  # no command line there: open the store page
    "appstore": "https://apps.apple.com/app/id{}",
    "mas": "macappstore://apps.apple.com/app/id{}",  # without the mas command: the app store itself
    "play": "https://play.google.com/store/apps/details?id={}",
    "fdroid": "https://f-droid.org/packages/{}",
    "msstore": "ms-windows-store://pdp/?ProductId={}",
    "web": "{}",  # an app in the browser: its address
}
DMG = """sh -c 'xattr -w com.apple.quarantine "0081;$(printf %x $(date +%s));nstall;" "$1"; m=$(mktemp -d) && hdiutil attach "$1" -nobrowse -quiet -mountpoint "$m" || exit 1; bad=0; for app in "$m"/*.app; do to="/Applications/$(basename "$app")"; EACH || bad=1; done; hdiutil detach "$m" -quiet; exit $bad' sh {file}"""  # a disk image: EACH is what happens to every app in it. quarantined like any download, so macos checks the app at its first start
RELEASES = {  # github releases, for what no repository carries. per system, best first: file ending, the tool that takes it, install (also update), remove (none: nothing knows how)
    "linux": (
        (".deb", "apt-get", "sudo apt-get install -y {file}", "sudo apt-get remove -y {name}"),
        (".rpm", "dnf", "sudo dnf install -y {file}", "sudo dnf remove -y {name}"),
        (".pkg.tar.zst", "pacman", "sudo pacman -U --noconfirm {file}", "sudo pacman -R --noconfirm {name}"),
        (".AppImage", "install", "install -D -m 755 {file} {bin}", "rm {bin}"),  # needs no installer at all: one file in ~/.local/bin
    ),
    "macos": (
        (".dmg", "hdiutil", DMG.replace("EACH", 'rm -rf "$to" && cp -R "$app" "$to"'), DMG.replace("EACH", 'rm -r "$to"')),  # into /Applications, and out of it again
        (".pkg", "installer", "sudo installer -pkg {file} -target /", None),
    ),
    "windows": (
        (".msi", "msiexec", "msiexec /i {file} /passive /norestart", None),
        (".exe", "cmd", 'cmd /c start /wait "" {file}', None),  # the setup program itself. start, so that it may ask for admin rights
    ),
    "android": ((".apk", None, None, None),),  # no tool: the browser downloads it, android asks whether to install
}
ARCHS = (("amd64", "x86_64", "x86-64", "x64"), ("arm64", "arm-64", "aarch64"))  # the names one processor goes by
ORDER = {  # first one that is installed and knows the app wins
    "macos": ["brew", "mas", "github"],
    "windows": ["scoop", "winget", "choco", "msstore", "github"],
    "linux": ["snap", "flatpak", "apt", "pacman", "dnf", "apk", "github"],
    "freebsd": ["pkg"],
    "android": ["fdroid", "play", "github"],
    "ios": ["appstore"],
}


CONFIG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "nstall.json")


class Unknown(click.ClickException):  # nstall.it has no such app
    pass


class Offline(click.ClickException):  # nstall.it can't be reached
    pass


def config():
    try:
        return json.load(open(CONFIG))
    except (OSError, ValueError):
        return {}


def system():
    if hasattr(sys, "getandroidapilevel") or "ANDROID_ROOT" in os.environ:
        return "android"
    if sys.platform == "ios":
        return "ios"
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, "freebsd" if sys.platform.startswith("freebsd") else "linux")


def fetch(path=""):
    url = f"{API}{path}?os={system()}&lang={language()}&theme={theme()}"
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nstall"}), timeout=15))
    except OSError as e:
        kind = Offline if not isinstance(e, urllib.error.HTTPError) else Unknown if e.code == 404 else click.ClickException
        raise kind(f"{API}{path}: {e}")


def theme():
    if sys.platform == "darwin":
        return "dark" if subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True).returncode == 0 else "light"
    return "light"


def unsudo(argv):
    return argv[1:] if argv[0] == "sudo" and not (shutil.which("sudo") and os.geteuid()) else argv  # root needs no sudo, and often has none


def release(app, repo, action):
    """the newest github release of owner/repo that has a file for this machine -> ("get", (address, sha256, argv)), ("run", argv) where no download is needed, ("open", address) where the browser takes it, or None: nothing there fits this machine"""
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*", repo):
        raise click.ClickException(_("{repo}: not a github repository", repo=repo))
    try:
        token = os.environ.get("GITHUB_TOKEN")  # without one github answers 60 questions an hour
        request = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases?per_page=10", headers={"User-Agent": "nstall", **({"Authorization": "Bearer " + token} if token else {})})
        releases = [r for r in json.load(urllib.request.urlopen(request, timeout=15)) if not r["draft"] and not r["prerelease"]]  # newest first. not only the latest: some projects publish releases without builds in between
    except OSError as e:
        raise click.ClickException(f"github.com/{repo}: {e}")
    machine = platform.machine().lower()
    mine = next((names for names in ARCHS if machine in names), (machine,))
    others = [n for names in ARCHS if names != mine for n in names]
    for assets, (ending, tool, install, remove) in ((r["assets"], kind) for r in releases for kind in RELEASES.get(system(), ())):
        fits = [a for a in assets if a["name"].endswith(ending) and not any(n in a["name"].lower() for n in others)]
        fits.sort(key=lambda a: (not any(n in a["name"].lower() for n in mine), len(a["name"])))  # one that names this processor before one that names none, the plain one before its variants
        if not fits or tool and not shutil.which(tool):
            continue
        asset, bin = fits[0], os.path.expanduser(f"~/.local/bin/{app}")
        if not asset["browser_download_url"].startswith(f"https://github.com/{repo}/releases/download/"):
            raise click.ClickException(_("{name}: not a download of github.com/{repo}", name=asset["name"], repo=repo))
        if action == 2 and not remove:
            raise click.ClickException(_("{app} came as a {ending} from github: remove it in the system settings", app=app, ending=ending))
        if not tool:
            return "open", asset["browser_download_url"]
        name = re.split(r"_|-\d", asset["name"])[0]  # balena-etcher_2.1.12_amd64.deb, balena-etcher-2.1.12-1.x86_64.rpm: the package is balena-etcher
        argv = unsudo([a.format(file="{file}", name=name, bin=bin) for a in shlex.split(remove if action == 2 else install)])
        return ("get", (asset["browser_download_url"], (asset.get("digest") or "").removeprefix("sha256:"), argv)) if "{file}" in argv else ("run", argv)


def get(url, sha256, argv):
    """download a release file, check it against what github says it is, hand it to argv"""
    with tempfile.TemporaryDirectory() as folder:
        os.chmod(folder, 0o755)  # apt reads the file as its own user
        path = os.path.join(folder, url.rsplit("/", 1)[1])
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nstall"}), timeout=60) as response, open(path, "wb") as out:
            shutil.copyfileobj(response, out)
        if sha256 and hashlib.sha256(open(path, "rb").read()).hexdigest() != sha256:
            raise click.ClickException(_("{url}: not the file github lists (sha256 differs)", url=url))
        return subprocess.run([a.replace("{file}", path) for a in argv]).returncode


def plan(app, action):
    """-> ("run", argv), ("open", url) or ("get", (url, sha256, argv)) for the first usable manager"""
    try:
        packages = fetch("/" + app)["packages"]
    except (Unknown, Offline) as e:  # not on nstall.it, or no nstall.it: hand the bare name to the first fallback installer there is (nstall config fallback brew)
        for manager in config().get("fallback", []):
            argv = shlex.split(MANAGERS[manager][action].format(app)) if manager in MANAGERS and re.fullmatch(r"[a-z0-9][a-z0-9._+-]*", app) else ["-"]
            argv = argv[1:] if argv[0] == "sudo" and not (shutil.which("sudo") and os.geteuid()) else argv
            if shutil.which(next(a for a in argv if a != "sudo")):  # the installer itself, not sudo
                click.echo(_("{app}: nstall.it is not reachable, falling back to {manager}", app=app, manager=manager) if isinstance(e, Offline) else _("{app}: not on nstall.it, falling back to {manager}", app=app, manager=manager), err=True)
                return "run", argv
        raise
    for manager in ORDER[system()]:
        if manager not in packages:
            continue
        if manager in MANAGERS:
            package = packages[manager] if action != 2 else packages[manager].split(" --")[0]  # "code --classic": snap remove knows no flags
            argv = unsudo(shlex.split(MANAGERS[manager][action].format(package)))
            if shutil.which(next(a for a in argv if a != "sudo")):  # the installer itself, not sudo
                return "run", argv
        if manager in STORES:
            return "open", STORES[manager].format(packages[manager])
        if manager == "github" and (found := release(app, packages[manager], action)):
            return found
    if "web" in packages:  # runs in every browser
        return "open", packages["web"]
    raise click.ClickException(_("no installer for {app} on {system} (knows: {known})", app=app, system=system(), known=", ".join(packages) or _("nothing")))


def do(apps, action, dry=False, echo=click.echo):
    for app in apps:
        kind, what = plan(app, action)
        echo(f"{app}: {what if kind == 'open' else shlex.join(what) if kind == 'run' else what[0] + ' -> ' + shlex.join(a.replace('{file}', what[0].rsplit('/', 1)[1]) for a in what[2])}")
        if dry:
            continue
        if kind == "open":
            webbrowser.open(what)
        elif get(*what) if kind == "get" else subprocess.run([shutil.which(what[0]) or what[0], *what[1:]]).returncode:  # the whole path: scoop is a scoop.cmd, which windows doesn't find by its bare name
            raise click.ClickException(_("{app} failed", app=app))


def piped():
    """app names from a piped list: .txt (one per line), .yml (- name, or name: as in apps.yml) or .json (array, or object keys)"""
    text = sys.stdin.read()
    try:
        names = [str(n) for n in json.loads(text)]
    except (ValueError, TypeError):
        lines = [l.split("#")[0].rstrip() for l in text.splitlines()]
        names = [l.strip().lstrip("- ").strip("\"':, ") for l in lines if l.strip() and (l.lstrip().startswith("-") or not l[0].isspace())]
    return [n for n in names if n.replace("-", "").replace("_", "").isalnum()]


def ask(question):
    click.echo(question + " [y/N] ", nl=False)
    try:
        with open("CONIN$" if os.name == "nt" else "/dev/tty") as tty:  # stdin is the pipe, the person sits at the terminal
            return tty.readline().strip().lower() in ("y", "yes", "j", "ja")
    except OSError:
        raise click.ClickException(_("nobody there to ask. add -y to go on without asking"))


class Default(click.Group):  # nstall firefox == nstall install firefox
    def resolve_command(self, ctx, args):
        return super().resolve_command(ctx, args if args[0] in self.commands else ["install"] + args)


dry = click.option("-n", "--dry-run", is_flag=True, help=_("only show what would run"))
apps_arg = click.argument("apps", nargs=-1, required=True)


@click.group(cls=Default, help=_(__doc__), invoke_without_command=True)
@click.option("-y", "--yes", is_flag=True, help=_("install a piped list without asking"))
@click.pass_context
def cli(ctx, yes):
    if ctx.invoked_subcommand:
        return
    if sys.stdin.isatty():
        return click.echo(ctx.get_help())
    apps = piped()  # nstall < stack.yml
    do(apps, 0, dry=True)
    if apps and (yes or ask(_("install these {n}?", n=len(apps)))):
        do(apps, 0)


@cli.command()
@apps_arg
@dry
def install(apps, dry_run):
    do(apps, 0, dry_run)


@cli.command()
@apps_arg
@dry
def update(apps, dry_run):
    do(apps, 1, dry_run)


@cli.command()
@apps_arg
@dry
def remove(apps, dry_run):
    do(apps, 2, dry_run)


@cli.command("set", help=_("install, update or remove a whole set, as in nstall.it/sets/<name>"))
@click.argument("name")
@click.argument("action", type=click.Choice(["install", "update", "remove"]), default="install")
@dry
@click.option("-y", "--yes", is_flag=True, help=_("don't ask"))
def set_(name, action, dry_run, yes):
    apps, action = fetch("/sets/" + name), ["install", "update", "remove"].index(action)
    do(apps, action, dry=True)
    if not dry_run and (yes or ask(_(("install these {n}?", "update these {n}?", "remove these {n}?")[action], n=len(apps)))):
        do(apps, action)


@cli.group("config", invoke_without_command=True, help=_("show or change the settings"))
@click.pass_context
def config_(ctx):
    if not ctx.invoked_subcommand:
        click.echo(f"{CONFIG}\nfallback: {' '.join(config().get('fallback', [])) or '-'}")


@config_.command(help=_("installers to try, in this order, for a name nstall.it doesn't know: nstall config fallback brew"))
@click.argument("installers", nargs=-1, type=click.Choice(list(MANAGERS)))
@click.option("--off", is_flag=True, help=_("no fallback"))
def fallback(installers, off):
    if installers or off:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        json.dump({**config(), "fallback": list(installers)}, open(CONFIG, "w"), indent=1)
    click.echo("fallback: " + (" ".join(config().get("fallback", [])) or "-"))


@cli.command()
@click.argument("app")
def info(app):
    a = fetch("/" + app)
    click.echo(f"{a['title']} - {a['slogan']}\n{a['homepage'] or ''}")
    for manager, package in a["packages"].items():
        click.echo(f"  {manager:9}{package}")


@cli.command("list")
@click.option("--json", "as_json", is_flag=True, help=_("as a json array"))
@click.option("--yml", "--yaml", "as_yml", is_flag=True, help=_("as a yaml list"))
def list_(as_json, as_yml):
    names = fetch()
    click.echo(json.dumps(names) if as_json else "\n".join(("- " if as_yml else "") + n for n in names))


@cli.command(help=_("a window instead of a terminal"))
def gui():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("nstall")
    root.geometry("900x720")
    names = tk.Listbox(root, font=("", 15), width=14, activestyle="none", exportselection=False, borderwidth=0, highlightthickness=0)
    names.pack(side="left", fill="y", padx=12, pady=12)
    shot = tk.Label(root)
    shot.pack(pady=(16, 0))
    title = tk.Label(root, font=("", 44, "bold"))
    title.pack()
    slogan = tk.Label(root, wraplength=620, font=("", 15))
    slogan.pack()
    buttons = tk.Frame(root)
    buttons.pack(pady=14)
    status = tk.Label(root, wraplength=620, font=("Courier", 12))
    status.pack()
    current = lambda: names.get(names.curselection()[0])
    say = lambda text: root.after(0, lambda: status.config(text=text))
    background = lambda fn, *args: threading.Thread(target=fn, args=args, daemon=True).start()

    def show(app):
        a = fetch("/" + app)
        try:  # tk reads png and gif only - other pictures are lossily skipped
            data = urllib.request.urlopen(urllib.request.Request(a["image"].replace("width=1600", "width=640"), headers={"User-Agent": "nstall"}), timeout=15).read()
            image = tk.PhotoImage(data=data)
            image = image.subsample(max(1, -(-image.width() // 640)))
        except Exception:
            image = ""
        def paint():
            if app == current():
                shot.config(image=image)
                shot.image = image
                title.config(text=a["title"])
                slogan.config(text=a["slogan"])
        root.after(0, paint)

    def act(action):
        try:
            do([current()], action, echo=say)
            say("✓ " + current())
        except Exception as e:
            say(str(e))

    for label, action in (("install", 0), ("update", 1), ("remove", 2)):
        ttk.Button(buttons, text=_(label), command=lambda action=action: background(act, action)).pack(side="left", padx=6)
    names.bind("<<ListboxSelect>>", lambda e: background(show, current()))
    for name in fetch():
        names.insert("end", name)
    names.selection_set(0)
    background(show, current())
    root.mainloop()


if __name__ == "__main__":
    cli()
