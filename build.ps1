param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if ($Clean) {
    $targets = @(
        (Join-Path $ProjectRoot "build"),
        (Join-Path $ProjectRoot "dist"),
        (Join-Path $ProjectRoot "TodoWidget.spec")
    )

    foreach ($target in $targets) {
        if (Test-Path -LiteralPath $target) {
            Remove-Item -LiteralPath $target -Recurse -Force
        }
    }
}

py -m pip install -r requirements.txt

pyinstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name TodoWidget `
    --collect-all customtkinter `
    --collect-submodules windows_toasts `
    --hidden-import=PIL._tkinter_finder `
    main.py

Write-Host ""
Write-Host "Build finished: $ProjectRoot\\dist\\TodoWidget"

