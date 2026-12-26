# irm nstall.it | iex   installs nstall and, where it is missing, scoop: the installer nstall asks first, with git and the buckets (powershell gets this script, a browser the page. always this script: /win)
& {  # a block: half a download runs nothing, and the settings below stay in here
    $ErrorActionPreference = "Stop"
    $env:Path = "$HOME\.local\bin;$env:Path"  # where uv lands. iex runs in this terminal, so uv and nstall work right away
    if (!(Get-Command uv -ErrorAction SilentlyContinue)) { irm https://astral.sh/uv/install.ps1 | iex }
    uv tool install --force "https://github.com/blemli/nstall/archive/main.zip#subdirectory=cli"
    $env:Path = "$(uv tool dir --bin);$env:Path"
    uv tool update-shell | Out-Null  # nstall on the PATH of every new terminal
    $ErrorActionPreference = "Continue"  # nstall is there: what fails from here on stops nothing else
    if (!(Get-Command scoop -ErrorAction SilentlyContinue)) { irm https://get.scoop.sh | iex }  # where scoop's installer refuses (as administrator), it says why and ends this script
    if (!(Get-Command git -ErrorAction SilentlyContinue)) { scoop install git }  # a bucket is a git repository
    $have = (scoop bucket list).Name
    foreach ($bucket in "extras", "nirsoft", "sysinternals", "java", "blemli https://github.com/blemli/blemli-bucket") {  # main comes with scoop
        $add = -split $bucket
        if ($add[0] -notin $have) { scoop bucket add @add }
    }
}
