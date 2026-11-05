# install_env_loader.ps1 - PowerShell profile'a load_env.ps1'i kalici olarak
# ekler. Idempotent: birden fazla kez calistirilirsa duplicate eklemez.
#
# PowerShell 5.1 (Windows PowerShell) kullaniyorsaniz $PROFILE dizini
# otomatik olusmaz - once biz olusturuyoruz.
#
# Kullanim:
#   .\scripts\install_env_loader.ps1
#
# Kontrol:
#   Get-ChildItem Env:MATIAMOBILITY_ODOO_*        # env variable'lari gormeli
#
# Kaldirmak icin:
#   notepad $PROFILE                        # load_env satirini elle sil
#
# NOT: PowerShell 5.1'de New-Item / Add-Content bazen junction/symlink
# altindaki path'lerde sessizce basarisiz oluyor. Bu yuzden System.IO.File
# API'si kullaniliyor.

$loaderPath = "C:\work\20-projects\odoo\matiamobility\scripts\load_env.ps1"
$marker = "matiamobility\scripts\load_env.ps1"

$ps5ProfileDir = Join-Path $env:USERPROFILE "Documents\WindowsPowerShell"
$ps5Profile = Join-Path $ps5ProfileDir "Microsoft.PowerShell_profile.ps1"

if (!(Test-Path $loaderPath)) {
    Write-Error "load_env.ps1 bulunamadi: $loaderPath"
    exit 1
}

[System.IO.Directory]::CreateDirectory($ps5ProfileDir) | Out-Null

$alreadyInstalled = $false
if (Test-Path $ps5Profile) {
    $content = [System.IO.File]::ReadAllText($ps5Profile)
    $alreadyInstalled = $content -like "*$marker*"
}

if ($alreadyInstalled) {
    Write-Host "[install] Zaten kurulu - duplicate eklenmedi. Profil: $ps5Profile" -ForegroundColor Yellow
} else {
    $lineToAdd = "`n. `"$loaderPath`"`n"
    [System.IO.File]::AppendAllText($ps5Profile, $lineToAdd)
    Write-Host "[install] load_env.ps1 profile'a eklendi: $ps5Profile" -ForegroundColor Green
}

Write-Host ""
Write-Host "Test:" -ForegroundColor Cyan
Write-Host "  . `"$ps5Profile`""
Write-Host "  Get-ChildItem Env:MATIAMOBILITY_ODOO_URL"
Write-Host ""
Write-Host "Sonra OpenCode'u yeni terminalden yeniden baslat."
