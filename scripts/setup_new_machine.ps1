# Yeni makine / klasör taşıma sonrası kurulum script'i (idempotent, tekrar çalıştırılabilir).
#
# Yaptıkları:
#   1. Gerekli araçları kontrol eder (opencode, node/npx, uvx, gh).
#   2. MEM0_API_KEY + GITHUB_PAT + MATIAMOBILITY_ODOO_* + MATIA_ODOO_* kullanıcı
#      ortam değişkenlerini kontrol eder, yoksa ister ve kalıcı kaydeder.
#   3. Proje opencode.json içindeki makineye-özel mutlak yolları (fs roots, SSH key)
#      bu klasöre göre düzeltir.
#   4. Global config'de Mem0 girdisini kontrol eder (V2: ~/.config/opencode/plugins/mem0.ts).
#   5. Global error-memory skill'ini repo'daki kanonik kopyadan kurar (.agents/bootstrap/).
#   6. Global AGENTS.md'ye memory ritüelini ekler (yoksa, marker ile).
#   7. .env yoksa .env.example'dan oluşturur (içini doldurman gerekir).
#   8. Ortak Odoo 19 havuzunu (odoo19-core) opencode.json'daki yola klonlar/gunceller.
#
# Kullanım (yeni makinede, repo kökünde):
#   powershell -ExecutionPolicy Bypass -File scripts/setup_new_machine.ps1
# Sadece kontrol (değişiklik yapmadan):
#   powershell -ExecutionPolicy Bypass -File scripts/setup_new_machine.ps1 -DryRun

[CmdletBinding()]
param(
  [string]$RepoRoot = "",
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$failures = @()

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
  $invPath = $MyInvocation.MyCommand.Path
  if (-not [string]::IsNullOrWhiteSpace($invPath)) { $RepoRoot = Split-Path -Parent (Split-Path -Parent $invPath) }
  else { $RepoRoot = (Get-Location).Path }
}

function Step($msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }
function Ok($msg) { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  [!!] $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "  [XX] $msg" -ForegroundColor Red; $script:failures += $msg }

if ($DryRun) { Write-Host "(DRY-RUN: değişiklik yapılmayacak)" -ForegroundColor Magenta }

# --- 1. Araç kontrolleri ---
Step "1/8 Araçlar"
foreach ($tool in @("opencode", "node", "npx", "uvx")) {
  if (Get-Command $tool -ErrorAction SilentlyContinue) { Ok "$tool bulundu" }
  else { Fail "$tool bulunamadı (PATH'te yok)" }
}
if (Get-Command "gh" -ErrorAction SilentlyContinue) { Ok "gh bulundu" }
else { Warn "gh yok (opsiyonel: GitHub MCP remote calisir, sadece `gh pr` kisayolu olmaz)" }

# --- 2. Ortam değişkenleri (makine-seviyesi, repo DIŞI) ---
# Normal Desktop acilisinda opencode {env:MATIAMOBILITY_*} degerlerini User env'den
# okur; load_env gerekmez (yalnizca terminal/XML-RPC scriptleri .env kullanir).
Step "2/8 Ortam değişkenleri"
foreach ($name in @("MEM0_API_KEY", "GITHUB_PAT", "MATIAMOBILITY_ODOO_URL", "MATIAMOBILITY_ODOO_DB", "MATIAMOBILITY_ODOO_USERNAME", "MATIAMOBILITY_ODOO_PASSWORD", "MATIAMOBILITY_ODOO_TRANSPORT", "MATIA_ODOO_URL", "MATIA_ODOO_DB", "MATIA_ODOO_USERNAME", "MATIA_ODOO_PASSWORD")) {
  $val = [Environment]::GetEnvironmentVariable($name, "User")
  if ([string]::IsNullOrWhiteSpace($val)) { $val = [Environment]::GetEnvironmentVariable($name, "Machine") }
  if ([string]::IsNullOrWhiteSpace($val)) { $val = [Environment]::GetEnvironmentVariable($name, "Process") }
  if ([string]::IsNullOrWhiteSpace($val)) {
    if ($DryRun) { Warn "$name yok (DryRun: sorulmadı)" }
    else {
      $entered = Read-Host "  $name bulunamadı, yapıştır (boş bırakılabilir)"
      if (-not [string]::IsNullOrWhiteSpace($entered)) {
        [Environment]::SetEnvironmentVariable($name, $entered.Trim(), "User")
        [Environment]::SetEnvironmentVariable($name, $entered.Trim(), "Process")
        Ok "$name kullanıcı ortamına kaydedildi"
      }
      else { Fail "$name boş bırakıldı - ilgili özellik çalışmaz" }
    }
  }
  else { Ok "$name tanımlı (değeri gösterilmiyor)" }
}

# --- 2b. Mem0 canlı doğrulama (read-only, secret yazdırmaz) ---
Step "2b/8 Mem0 canlı doğrulama"
$checkMem0 = Join-Path $RepoRoot "scripts/check_mem0.ps1"
if (-not (Test-Path -LiteralPath $checkMem0)) { Warn "check_mem0.ps1 yok - canli dogrulama atlandi" }
elseif ($DryRun) { Warn "canli Mem0 dogrulamasi calistirilirdi (check_mem0.ps1)" }
else {
  try {
    & $checkMem0
    if ($LASTEXITCODE -eq 0) { Ok "Mem0 canli (auth gecerli)" }
    elseif ($LASTEXITCODE -eq 2) { Fail "MEM0_API_KEY process env'de yok - load_env.ps1 calistir + opencode'u bu shell'den baslat" }
    else { Fail "Mem0 auth basarisiz (401) - anahtari https://app.mem0.ai/dashboard/api-keys adresinden yenile" }
  }
  catch { Fail "Mem0 dogrulama calismadi: $($_.Exception.Message)" }
}

# --- 3. Proje opencode.json makine yolları ---
Step "3/8 Proje opencode.json yolları"
$projConfig = Join-Path $RepoRoot "opencode.json"
if (-not (Test-Path -LiteralPath $projConfig)) { Fail "opencode.json bulunamadı: $projConfig" }
else {
  $raw = Get-Content -LiteralPath $projConfig -Raw
  $newRootFwd = ($RepoRoot -replace "\\", "/")
  $m = [regex]::Match($raw, "[A-Za-z]:/[^`"]*?/matiamobility")
  if ($m.Success -and $m.Value -ne $newRootFwd) {
    $oldRoot = $m.Value
    if ($DryRun) { Warn "yollar güncellenirdi: $oldRoot -> $newRootFwd" }
    else {
      $raw = $raw -replace [regex]::Escape($oldRoot), $newRootFwd
      Set-Content -LiteralPath $projConfig -Value $raw -Encoding UTF8
      Ok "mutlak yollar güncellendi: $oldRoot -> $newRootFwd"
    }
  }
  else { Ok "yollar zaten bu makineye uygun ($newRootFwd)" }
  try {
    # JSONC tolerant: OpenCode // yorumlarini kabul eder, ConvertFrom-Json etmez.
    # Dogrulama icin tam-satir // yorumlarini ele.
    $jsonOnly = ($raw -split "`r?`n" | Where-Object { $_ -notmatch "^\s*//" }) -join "`n"
    $null = $jsonOnly | ConvertFrom-Json
    Ok "opencode.json gecerli JSON/JSONC"
  }
  catch { Fail "opencode.json JSON hatasi: $($_.Exception.Message)" }
}
$sshKey = Join-Path $RepoRoot ".ssh/id_ed25519"
if (Test-Path -LiteralPath $sshKey) { Ok "SSH key mevcut (.ssh/id_ed25519)" }
else { Fail "SSH key yok (.ssh/id_ed25519) - sunucu erisimi calismaz" }
foreach ($d in @(".opencode/plugins", ".opencode/commands", ".opencode/agents", ".agents/skills", ".agents/workflows")) {
  if (Test-Path -LiteralPath (Join-Path $RepoRoot $d)) { Ok "$d mevcut" }
  else { Fail "$d eksik (repo tam kopyalanmamis olabilir)" }
}

# --- 4. Global opencode.json(c) Mem0 kontrolu (V2: yerel plugins/mem0.ts) ---
Step "4/8 Global config (Mem0 plugin)"
$globalConfig = $null
foreach ($cand in @((Join-Path $HOME ".config/opencode/opencode.jsonc"), (Join-Path $HOME ".config/opencode/opencode.json"))) {
  if (Test-Path -LiteralPath $cand) { $globalConfig = $cand; break }
}
if ($null -eq $globalConfig) { Fail "global config yok (~/.config/opencode/opencode.jsonc) (opencode en az bir kez calismali)" }
elseif ((Get-Content -LiteralPath $globalConfig -Raw) -match "mem0") { Ok "Mem0 girdisi mevcut ($globalConfig)" }
else { Warn "global config'de mem0 yok - V2 yerel plugin kullan: ~/.config/opencode/plugins/mem0.ts (bkz global config ornegi)" }

# --- 5. Global error-memory skill (kanonik kopya repo'dan) ---
Step "5/8 Global error-memory skill"
$canon = Join-Path $RepoRoot ".agents/bootstrap/error-memory-SKILL.md"
$destDir = Join-Path $HOME ".config/opencode/skills/error-memory"
$dest = Join-Path $destDir "SKILL.md"
if (-not (Test-Path -LiteralPath $canon)) { Fail "kanonik skill yok: $canon" }
else {
  $srcRaw = Get-Content -LiteralPath $canon -Raw
  $needsCopy = $true
  if (Test-Path -LiteralPath $dest) {
    $needsCopy = (Get-Content -LiteralPath $dest -Raw) -ne $srcRaw
  }
  if (-not $needsCopy) { Ok "skill güncel" }
  elseif ($DryRun) { Warn "skill kopyalanırdı: $dest" }
  else {
    if (-not (Test-Path -LiteralPath $destDir)) { New-Item -ItemType Directory -Path $destDir | Out-Null }
    Set-Content -LiteralPath $dest -Value $srcRaw -Encoding UTF8
    Ok "skill kuruldu/güncellendi"
  }
}

# --- 6. Global AGENTS.md ritüeli ---
Step "6/8 Global AGENTS.md ritüeli"
$ritualSrc = Join-Path $RepoRoot ".agents/bootstrap/global-memory-ritual.md"
$globalAgents = Join-Path $HOME ".config/opencode/AGENTS.md"
if (-not (Test-Path -LiteralPath $ritualSrc)) { Fail "ritüel şablonu yok: $ritualSrc" }
elseif (-not (Test-Path -LiteralPath $globalAgents)) { Fail "global AGENTS.md yok: $globalAgents" }
elseif ((Get-Content -LiteralPath $globalAgents -Raw) -match "ODOO-HUB-MEMORY-RITUAL-START") { Ok "ritüel zaten mevcut" }
else {
  if ($DryRun) { Warn "ritüel global AGENTS.md sonuna eklenirdi" }
  else {
    Add-Content -LiteralPath $globalAgents -Value ("`n" + (Get-Content -LiteralPath $ritualSrc -Raw)) -Encoding UTF8
    Ok "ritüel eklendi"
  }
}

# --- 7. .env ---
Step "7/8 .env"
$envFile = Join-Path $RepoRoot ".env"
$envExample = Join-Path $RepoRoot ".env.example"
if (Test-Path -LiteralPath $envFile) { Ok ".env mevcut" }
elseif (-not (Test-Path -LiteralPath $envExample)) { Fail ".env.example yok" }
elseif ($DryRun) { Warn ".env, .env.example'dan oluşturulurdu (içini doldur)" }
else {
  Copy-Item -LiteralPath $envExample -Destination $envFile
  Warn ".env oluşturuldu - DEĞERLERİ DOLDURMAN GEREKİR"
}
# .env içindeki mutlak yollar taşınmışsa düzelt (SSH_KEY_PATH + MCP_SSH_KEY_PATH)
if ((Test-Path -LiteralPath $envFile) -and (-not $DryRun)) {
  $envLines = Get-Content -LiteralPath $envFile -Encoding UTF8
  $newKeyPath = ($RepoRoot -replace "\\", "/") + "/.ssh/id_ed25519"
  $fixed = $false
  $envLines = $envLines | ForEach-Object {
    if ($_ -match "^(MCP_)?SSH_KEY_PATH=") {
      $k = $_.Substring(0, $_.IndexOf("="))
      $want = "$k=$newKeyPath"
      if ($_ -ne $want) { $fixed = $true; $want } else { $_ }
    }
    else { $_ }
  }
  if ($fixed) {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($envFile, $envLines, $utf8NoBom)
    Ok "SSH key yollari yeni konuma guncellendi"
  }
}

# --- 8. Ortak Odoo 19 havuzu (odoo19-core) ---
Step "8/8 odoo19-core havuzu"
$coreDir = ""
try {
  $m = [regex]::Match($raw, '"path"\s*:\s*"([^"]*odoo19-core[^"]*)"')
  if ($m.Success) { $coreDir = $m.Groups[1].Value -replace "/", "\" }
} catch { $coreDir = "" }
if ([string]::IsNullOrWhiteSpace($coreDir)) {
  $coreDir = Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $RepoRoot))) "40-resources/odoo19-core"
  $coreDir = $coreDir -replace "/", "\"
}
if ($DryRun) { Warn "havuz kontrol edilirdi: $coreDir" }
elseif (-not (Test-Path -LiteralPath (Join-Path $coreDir "INDEX.md"))) {
  if (Test-Path -LiteralPath (Join-Path $coreDir ".git")) { Fail "havuz bozuk (INDEX.md yok): $coreDir" }
  elseif (Get-Command "gh" -ErrorAction SilentlyContinue) {
    try {
      $parent = Split-Path -Parent $coreDir
      if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
      & gh repo clone ecanidemir/odoo19-core $coreDir -- --quiet 2>$null
      if ($LASTEXITCODE -eq 0) { Ok "havuz klonlandi: $coreDir" } else { Fail "havuz klonlanamadi (gh auth? `gh auth login`)" }
    } catch { Fail "havuz klonlanamadi: $($_.Exception.Message)" }
  }
  else { Fail "havuz yok ($coreDir) ve gh yok - manuel klonla: gh repo clone ecanidemir/odoo19-core" }
}
else {
  try {
    & git -C $coreDir pull --ff-only 2>$null
    if ($LASTEXITCODE -eq 0) { Ok "havuz guncel: $coreDir" } else { Warn "havuz pull yapilmadi (offline olabilir) - mevcut kopya kullanilir" }
  } catch { Warn "havuz pull atlandi: $($_.Exception.Message)" }
}

# NOT: postgres tüneli bu projede YOK (tek instance; ORM dışı SQL ihtiyacı yok).
# Ileride gerekirse argerobotik modelindeki tunnel + wrapper eklenir.

Write-Host ""
if ($failures.Count -eq 0) { Write-Host "TAMAM - kurulum sağlıklı." -ForegroundColor Green }
else {
  Write-Host "EKSİKLER ($($failures.Count)):" -ForegroundColor Red
  $failures | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
  exit 1
}
