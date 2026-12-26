#!/usr/bin/env python3
"""nstall it. on every platform the same - wraps brew, scoop, winget, snap, flatpak, apt, the app stores ..."""
import click, hashlib, json, locale, os, platform, re, shlex, shutil, subprocess, sys, tempfile, threading, urllib.error, urllib.request, webbrowser

API = os.environ.get("NSTALL_API", "https://nstall.it/api")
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
RELEASES = (  # github releases, for what no repository carries: file ending, the tool that takes it, install (also update), remove
    (".deb", "apt-get", "sudo apt-get install -y {file}", "sudo apt-get remove -y {name}"),
    (".rpm", "dnf", "sudo dnf install -y {file}", "sudo dnf remove -y {name}"),
    (".AppImage", "install", "install -D -m 755 {file} {bin}", "rm {bin}"),  # needs no installer at all: one file in ~/.local/bin
)
ARCHS = (("amd64", "x86_64", "x64"), ("arm64", "aarch64"))  # the names one processor goes by
ORDER = {  # first one that is installed and knows the app wins
    "macos": ["brew", "mas"],
    "windows": ["scoop", "winget", "choco", "msstore"],
    "linux": ["snap", "flatpak", "apt", "pacman", "dnf", "apk", "github"],
    "freebsd": ["pkg"],
    "android": ["fdroid", "play"],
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
    lang = (locale.getlocale()[0] or "en")[:2].lower()
    url = f"{API}{path}?os={system()}&lang={lang}&theme={theme()}"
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
    """the newest github release of owner/repo -> ("get", (address, sha256, argv)), ("run", argv) to remove, or None: nothing there fits this machine"""
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*", repo):
        raise click.ClickException(f"{repo}: not a github repository")
    try:
        token = os.environ.get("GITHUB_TOKEN")  # without one github answers 60 questions an hour
        request = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest", headers={"User-Agent": "nstall", **({"Authorization": "Bearer " + token} if token else {})})
        assets = json.load(urllib.request.urlopen(request, timeout=15))["assets"]
    except OSError as e:
        raise click.ClickException(f"github.com/{repo}: {e}")
    machine = platform.machine().lower()
    mine = next((names for names in ARCHS if machine in names), (machine,))
    others = [n for names in ARCHS if names != mine for n in names]
    for ending, tool, install, remove in RELEASES:
        fits = [a for a in assets if a["name"].endswith(ending) and not any(n in a["name"].lower() for n in others)]
        fits.sort(key=lambda a: not any(n in a["name"].lower() for n in mine))  # one that names this processor before one that names none
        if not fits or not shutil.which(tool):
            continue
        asset, bin = fits[0], os.path.expanduser(f"~/.local/bin/{app}")
        if not asset["browser_download_url"].startswith(f"https://github.com/{repo}/releases/download/"):
            raise click.ClickException(f"{asset['name']}: not a download of github.com/{repo}")
        name = re.split(r"_|-\d", asset["name"])[0]  # balena-etcher_2.1.12_amd64.deb, balena-etcher-2.1.12-1.x86_64.rpm: the package is balena-etcher
        argv = unsudo([a.format(file="{file}", name=name, bin=bin) for a in shlex.split(remove if action == 2 else install)])
        return ("run", argv) if action == 2 else ("get", (asset["browser_download_url"], (asset.get("digest") or "").removeprefix("sha256:"), argv))


def get(url, sha256, argv):
    """download a release file, check it against what github says it is, hand it to argv"""
    with tempfile.TemporaryDirectory() as folder:
        os.chmod(folder, 0o755)  # apt reads the file as its own user
        path = os.path.join(folder, url.rsplit("/", 1)[1])
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nstall"}), timeout=60) as response, open(path, "wb") as out:
            shutil.copyfileobj(response, out)
        if sha256 and hashlib.sha256(open(path, "rb").read()).hexdigest() != sha256:
            raise click.ClickException(f"{url}: not the file github lists (sha256 differs)")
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
                click.echo(f"{app}: {'nstall.it is not reachable' if isinstance(e, Offline) else 'not on nstall.it'}, falling back to {manager}", err=True)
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
    raise click.ClickException(f"no installer for {app} on {system()} (knows: {', '.join(packages) or 'nothing'})")


def do(apps, action, dry=False, echo=click.echo):
    for app in apps:
        kind, what = plan(app, action)
        echo(f"{app}: {what if kind == 'open' else shlex.join(what) if kind == 'run' else what[0] + ' -> ' + shlex.join(a.replace('{file}', what[0].rsplit('/', 1)[1]) for a in what[2])}")
        if dry:
            continue
        if kind == "open":
            webbrowser.open(what)
        elif get(*what) if kind == "get" else subprocess.run(what).returncode:
            raise click.ClickException(f"{app} failed")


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
        raise click.ClickException("nobody there to ask. add -y to go on without asking")


class Default(click.Group):  # nstall firefox == nstall install firefox
    def resolve_command(self, ctx, args):
        return super().resolve_command(ctx, args if args[0] in self.commands else ["install"] + args)


dry = click.option("-n", "--dry-run", is_flag=True, help="only show what would run")
apps_arg = click.argument("apps", nargs=-1, required=True)


@click.group(cls=Default, help=__doc__, invoke_without_command=True)
@click.option("-y", "--yes", is_flag=True, help="install a piped list without asking")
@click.pass_context
def cli(ctx, yes):
    if ctx.invoked_subcommand:
        return
    if sys.stdin.isatty():
        return click.echo(ctx.get_help())
    apps = piped()  # nstall < stack.yml
    do(apps, 0, dry=True)
    if apps and (yes or ask(f"install these {len(apps)}?")):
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


@cli.command("set")
@click.argument("name")
@click.argument("action", type=click.Choice(["install", "update", "remove"]), default="install")
@dry
@click.option("-y", "--yes", is_flag=True, help="don't ask")
def set_(name, action, dry_run, yes):
    """install, update or remove a whole set, as in nstall.it/sets/<name>"""
    apps, action = fetch("/sets/" + name), ["install", "update", "remove"].index(action)
    do(apps, action, dry=True)
    if not dry_run and (yes or ask(f"{['install', 'update', 'remove'][action]} these {len(apps)}?")):
        do(apps, action)


@cli.group("config", invoke_without_command=True)
@click.pass_context
def config_(ctx):
    """show or change the settings"""
    if not ctx.invoked_subcommand:
        click.echo(f"{CONFIG}\nfallback: {' '.join(config().get('fallback', [])) or '-'}")


@config_.command()
@click.argument("installers", nargs=-1, type=click.Choice(list(MANAGERS)))
@click.option("--off", is_flag=True, help="no fallback")
def fallback(installers, off):
    """installers to try, in this order, for a name nstall.it doesn't know: nstall config fallback brew"""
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
@click.option("--json", "as_json", is_flag=True, help="as a json array")
@click.option("--yml", "--yaml", "as_yml", is_flag=True, help="as a yaml list")
def list_(as_json, as_yml):
    names = fetch()
    click.echo(json.dumps(names) if as_json else "\n".join(("- " if as_yml else "") + n for n in names))


@cli.command()
def gui():
    """a window instead of a terminal"""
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
        ttk.Button(buttons, text=label, command=lambda action=action: background(act, action)).pack(side="left", padx=6)
    names.bind("<<ListboxSelect>>", lambda e: background(show, current()))
    for name in fetch():
        names.insert("end", name)
    names.selection_set(0)
    background(show, current())
    root.mainloop()


if __name__ == "__main__":
    cli()
