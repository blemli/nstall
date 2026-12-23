#!/usr/bin/env python3
"""nstall it. on every platform the same - wraps brew, scoop, winget, snap, flatpak, apt, the app stores ..."""
import click, json, locale, os, shlex, shutil, subprocess, sys, threading, urllib.request, webbrowser

API = os.environ.get("NSTALL_API", "https://nstall.it/api")
MANAGERS = {  # manager: install, update, remove
    "brew": ("brew install {}", "brew upgrade {}", "brew uninstall {}"),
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
    "play": "https://play.google.com/store/apps/details?id={}",
    "fdroid": "https://f-droid.org/packages/{}",
    "msstore": "ms-windows-store://pdp/?ProductId={}",
}
ORDER = {  # first one that is installed and knows the app wins
    "macos": ["brew"],
    "windows": ["scoop", "winget", "choco", "msstore"],
    "linux": ["snap", "flatpak", "apt", "pacman", "dnf", "apk"],
    "freebsd": ["pkg"],
    "android": ["fdroid", "play"],
    "ios": ["appstore"],
}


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
        raise click.ClickException(f"{API}{path}: {e}")


def theme():
    if sys.platform == "darwin":
        return "dark" if subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True).returncode == 0 else "light"
    return "light"


def plan(app, action):
    """-> ("run", argv) or ("open", url) for the first usable manager"""
    packages = fetch("/" + app)["packages"]
    for manager in ORDER[system()]:
        if manager not in packages:
            continue
        if manager in STORES:
            return "open", STORES[manager].format(packages[manager])
        argv = shlex.split(MANAGERS[manager][action].format(packages[manager]))
        if argv[0] == "sudo" and not (shutil.which("sudo") and os.geteuid()):
            argv = argv[1:]
        if shutil.which(argv[0]):
            return "run", argv
    raise click.ClickException(f"no installer for {app} on {system()} (knows: {', '.join(packages) or 'nothing'})")


def do(apps, action, dry=False, echo=click.echo):
    for app in apps:
        kind, what = plan(app, action)
        echo(f"{app}: {what if kind == 'open' else shlex.join(what)}")
        if dry:
            continue
        if kind == "open":
            webbrowser.open(what)
        elif subprocess.run(what).returncode:
            raise click.ClickException(f"{app} failed")


class Default(click.Group):  # nstall firefox == nstall install firefox
    def resolve_command(self, ctx, args):
        return super().resolve_command(ctx, args if args[0] in self.commands else ["install"] + args)


dry = click.option("-n", "--dry-run", is_flag=True, help="only show what would run")
apps_arg = click.argument("apps", nargs=-1, required=True)


@click.group(cls=Default, help=__doc__)
def cli():
    pass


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


@cli.command()
@click.argument("app")
def info(app):
    a = fetch("/" + app)
    click.echo(f"{a['title']} - {a['slogan']}\n{a['homepage'] or ''}")
    for manager, package in a["packages"].items():
        click.echo(f"  {manager:9}{package}")


@cli.command("list")
def list_():
    click.echo("\n".join(fetch()))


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
