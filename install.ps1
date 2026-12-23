# irm nstall.it | iex   installs nstall (powershell gets this script, a browser the page. always this script: /win)
& {  # a block: half a download runs nothing, and the settings below stay in here
    $ErrorActionPreference = "Stop"
    $env:Path = "$HOME\.local\bin;$env:Path"  # where uv lands. iex runs in this terminal, so uv and nstall work right away
    if (!(Get-Command uv -ErrorAction SilentlyContinue)) { irm https://astral.sh/uv/install.ps1 | iex }
    uv tool install --force "https://github.com/blemli/nstall/archive/main.zip#subdirectory=cli"
    $env:Path = "$(uv tool dir --bin);$env:Path"
    uv tool update-shell | Out-Null  # nstall on the PATH of every new terminal
}
