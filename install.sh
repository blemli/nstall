#!/bin/sh
# curl -L nstall.it | sh              installs nstall (curl and wget get this script, a browser the page. always this script: /sh)
# curl -L nstall.it | sh -s firefox   installs nstall, then firefox with it
set -eu
main() {  # a function: half a download runs nothing
    export PATH="$HOME/.local/bin:$PATH"  # where uv lands
    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
    uv tool install --force "https://github.com/blemli/nstall/archive/main.zip#subdirectory=cli"
    uv tool update-shell >/dev/null 2>&1 || true  # nstall on the PATH of every new terminal
    [ $# -eq 0 ] || exec "$(uv tool dir --bin)/nstall" "$@"
}
main "$@"
