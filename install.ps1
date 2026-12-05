# Social Autopilot installer for Windows.
# Run in PowerShell:  irm https://raw.githubusercontent.com/Nithium27/artifical-influencer/main/install.ps1 | iex
$ErrorActionPreference = "Stop"
$Source = "social-autopilot-mcp @ git+https://github.com/Nithium27/artifical-influencer@main#subdirectory=social-autopilot/mcp-server"
$Home_  = Join-Path $env:USERPROFILE ".social-autopilot"
$Venv   = Join-Path $Home_ "venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"

function Find-Python {
    foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
        if (Get-Command $cand[0] -ErrorAction SilentlyContinue) {
            $a = @($cand | Select-Object -Skip 1) + @("-c", "import sys; print(sys.version_info >= (3, 10))")
            $ok = & $cand[0] @a 2>$null
            if ($ok -eq "True") { return ,$cand }
        }
    }
    return $null
}

Write-Host "Installing Social Autopilot..." -ForegroundColor Cyan
$py = Find-Python
if (-not $py) {
    Write-Host "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again." -ForegroundColor Yellow
    return
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Git not found. Install it from https://git-scm.com/download/win, then run this again." -ForegroundColor Yellow
    return
}

if (-not (Test-Path $VenvPy)) {
    New-Item -ItemType Directory -Force -Path $Home_ | Out-Null
    $pre = @($py | Select-Object -Skip 1)
    & $py[0] @pre -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Python environment in $Venv" }
}
& $VenvPy -m pip install --quiet --upgrade pip
& $VenvPy -m pip install --quiet $Source
if ($LASTEXITCODE -ne 0) { throw "Install failed (see the pip output above)." }
& $VenvPy -m pip install --quiet --force-reinstall --no-deps $Source   # always take the latest from GitHub
if ($LASTEXITCODE -ne 0) { throw "Install failed (see the pip output above)." }

Write-Host "Installed. Starting the setup wizard..." -ForegroundColor Green
& $VenvPy -m social_mcp.setup
Write-Host "`nRe-run the wizard any time:  & '$VenvPy' -m social_mcp.setup"
