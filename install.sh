#!/bin/sh
# curl -L nstall.it | sh              installs nstall and, where it is missing, the installer nstall asks first: brew on macos, snap on linux (curl and wget get this script, a browser the page. always this script: /sh)
# curl -L nstall.it | sh -s firefox   installs nstall, then firefox with it
set -eu
first() {  # the installer nstall asks first on this system. its steps hang together with &&: one that fails ends this, not the script
    case "$(uname -s)" in
    Darwin)
        command -v brew >/dev/null && return
        script="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" &&
            echo "nstall installs with brew, which is missing: installing it. the password is for that" &&
            sudo -v &&  # piped, brew's installer asks for no password and gives up: asked here, it holds there
            NONINTERACTIVE=1 /bin/bash -c "$script"
        ;;
    Linux)
        command -v snap >/dev/null && return
        [ -d /run/systemd/system ] || return 0  # snap needs systemd: not in a container, not on android
        [ "$(id -u)" -eq 0 ] && sudo= || sudo=sudo
        if command -v apt-get >/dev/null; then $sudo apt-get update && $sudo apt-get install -y snapd
        elif command -v dnf >/dev/null; then $sudo dnf install -y snapd && { [ -e /snap ] || $sudo ln -s /var/lib/snapd/snap /snap; }  # the link: where classic snaps (code, blender) look
        else return 0; fi &&  # nobody else carries it
            $sudo systemctl enable --now snapd.socket &&
            $sudo systemctl restart snapd.service &&  # awake from now on: with no snap installed yet snapd dozes off after 5 seconds, and drops what is asked of it right then
            $sudo snap wait system seed.loaded &&
            $sudo snap install snapd  # the newest snapd, and a first snap: with one installed it stays awake, ready for nstall
        ;;
    esac
}
main() {  # a function: half a download runs nothing
    export PATH="$HOME/.local/bin:$PATH:/opt/homebrew/bin"  # where uv lands, and brew on a mac
    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
    uv tool install --force "https://github.com/blemli/nstall/archive/main.zip#subdirectory=cli"
    uv tool update-shell >/dev/null 2>&1 || true  # nstall on the PATH of every new terminal
    first || echo "nstall is there, its first installer is not: see above" >&2
    [ $# -eq 0 ] || exec "$(uv tool dir --bin)/nstall" "$@"
}
main "$@"
