# lint_error_log.ps1 - Hata hafiza dosyalarinin makine-kontrollu saglik taramasi.
#
# Kontrol eder (degisiklik YAPMAZ, sadece raporlar):
#   1. errors-log.md satir formati: `YYYY-MM-DD | parmakizi | kok neden -> cozum`
#      (toleransli: basinda `- ` bullet olabilir)
#   2. Kurate edilmemis [auto] satirlar: tarihi bugunden eskiyse veya gelecekteyse satir basina FAIL,
#      bugunku ise WARNING (yarin FAIL olur). Tarih prefixi asagidaki $data filtresiyle garantili;
#      parse edilemeyen satir data sayilmaz, bu yuzden ayrica WARNING dali yok.
#   3. Secret deseni taramasi - MASKELI raporlar (eslesme bicilmis haliyle gosterilir,
#      deger ASLA loga dusmez)
#   4. Mukerrer parmak izi (ayni iz 2+ kez -> FAIL; eski satir guncellenmeli)
#   5. HOT.md satir siniri (<=30 veri satiri)
#   6. HOT terfi adayi: ayni parmakizi basi >=3 satirda geciyor ama HOT.md'de yoksa uyari (FAIL degil)
#   7. HOT yas uyarisi: tarihi 30 gunu gecen satir -> uyari (FAIL degil)
#   8. Kurasyon uzunluk uyarisi: cause <20 veya fix <10 kr -> uyari (FAIL degil, toplu)
#
# Kullanim: her commit oncesi calistir (pre-commit kapi 3 de kosar). Cikis 0 = temiz, 1 = sorun var.
#   powershell -ExecutionPolicy Bypass -File scripts/lint_error_log.ps1

[CmdletBinding()]
param(
  # AutoWarnAt: bugunku [auto] satirlari icin uyari esigi (bugunku sayi >= esikse WARNING).
  # Eski veya gelecek tarihli [auto] satirlari bu esige bakilmaksizin FAIL olur.
  [int]$AutoWarnAt = 1,
  [int]$HotMaxLines = 30
)

$ErrorActionPreference = "Stop"
$failures = @()
$warnings = @()

$repoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if ([string]::IsNullOrWhiteSpace($repoRoot)) { $repoRoot = (Get-Location).Path }
$logFile = Join-Path $repoRoot ".agents/memory/errors-log.md"
$hotFile = Join-Path $repoRoot ".agents/memory/HOT.md"

if (-not (Test-Path -LiteralPath $logFile)) { $failures += "errors-log.md bulunamadi: $logFile" }
else {
  $lines = Get-Content -LiteralPath $logFile -Encoding UTF8
  $data = @($lines | Where-Object { $_ -match "^\s*(?:-\s*)?\d{4}-\d{2}-\d{2} \|" })
  $auto = @($data | Where-Object { $_ -match "\[auto\]" })
  # [auto] tarih disiplini: tarihi bugunden (UTC, pluginler UTC yazar) eskiyse veya gelecekteyse satir basina FAIL; bugunku WARNING.
  $today = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd")
  $todayAuto = 0
  foreach ($a in $auto) {
    $m = [regex]::Match($a, "^\s*(?:-\s*)?(\d{4}-\d{2}-\d{2}) \|")
    $d = $m.Groups[1].Value
    if ($d -lt $today) { $failures += ("eski tarihli kurate edilmemis [auto] satir (" + $d + " < " + $today + "): " + $a.Substring(0, [Math]::Min(100, $a.Length))) }
    elseif ($d -gt $today) { $failures += ("gelecek tarihli kurate edilmemis [auto] satir (" + $d + " > " + $today + "): " + $a.Substring(0, [Math]::Min(100, $a.Length))) }
    else { $todayAuto++ }
  }
  if ($todayAuto -ge $AutoWarnAt) { $warnings += ("bugun tarihli kurate edilmemis [auto] satir: " + $todayAuto + " - /log-error ile isle; yarin FAIL olur") }
  $badFormat = @($data | Where-Object { $_ -notmatch "^\s*(?:-\s*)?\d{4}-\d{2}-\d{2} \| [^|]+ \| .+ -> .+" })
  foreach ($b in $badFormat) { $failures += ("format disi satir: " + $b.Substring(0, [Math]::Min(100, $b.Length))) }
  $fps = @($data | ForEach-Object { ($_ -split "\|", 3)[1].Trim().ToLowerInvariant() } | Where-Object { $_ -ne "" })
  $dupes = @($fps | Group-Object | Where-Object { $_.Count -gt 1 })
  foreach ($d in $dupes) { $failures += ("mukerrer parmak izi x" + $d.Count + ": " + $d.Name + " - eski satiri guncelle, /log-error kuralı") }
  # Kurasyon uzunluk uyarisi: curate satirda cause <20 veya fix <10 kr -> placeholder suphesi (WARNING, toplu tek satir).
  $shallow = @()
  foreach ($l in $data) {
    if ($l -match "\[auto\]") { continue }
    $parts = $l -split "\|", 3
    if ($parts.Count -lt 3) { continue }
    $rest = $parts[2]; $arrow = $rest.IndexOf("->")
    if ($arrow -lt 0) { continue }
    $causeLen = $rest.Substring(0, $arrow).Trim().Length
    $fixLen = $rest.Substring($arrow + 2).Trim().Length
    if ($causeLen -lt 20 -or $fixLen -lt 10) {
      $fpTrim = $parts[1].Trim() -replace "(?i)(m0-[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,})", "***" -replace "(?i)((?:password|passwd|api[_-]?key|token|secret|bearer)\s*[=:]\s*)\S+", '$1***'
      $shallow += ($fpTrim.Substring(0, [Math]::Min(40, $fpTrim.Length)) + " (cause " + $causeLen + "kr fix " + $fixLen + "kr)")
    }
  }
  if ($shallow.Count -gt 0) { $warnings += ("Sig kurasyon: " + $shallow.Count + " satir cause<20/fix<10 - ornekler: " + (($shallow | Select-Object -First 3) -join "; ")) }
  # HOT terfi adayi: ayni parmakizi basi (ilk kelime) >=3 satirda geciyor ama HOT.md'de yoksa uyari.
  $hotText = ""
  if (Test-Path -LiteralPath $hotFile) { $hotText = ((Get-Content -LiteralPath $hotFile -Encoding UTF8) -join "`n").ToLowerInvariant() }
  # Yalniz kurate satirlardan say: [auto] tool-error satirlari ayni gun birikip sahte 'tool-error' adayi uretir.
  $heads = @($data | Where-Object { $_ -notmatch "\[auto\]" } | ForEach-Object { (((($_ -split "\|", 3)[1].Trim()) -split "\s+")[0]) } | Where-Object { $_ -ne "" })
  # Yalniz slug-benzeri basliklar (>=10 kr): kisa konu kelimeleri (ncr/qc/mfg) gurultu olur.
  $headGroups = @($heads | Group-Object | Where-Object { $_.Count -ge 3 -and $_.Name.Length -ge 10 })
  foreach ($g in $headGroups) {
    if ($hotText -notlike ("*" + $g.Name.ToLowerInvariant() + "*")) {
      $warnings += ("HOT terfi adayi: '" + $g.Name + "' x" + $g.Count + " - HOT.md'ye terfi dusun, sonra tekrar saymayi onlemek icin eski satirlari guncelle")
    }
  }
  # Secret taramasi: eslesen SATIR maskeli raporlanir (tespit sizintiyi buyutmemeli).
  $secretHits = @($lines | Where-Object { $_ -match "(?i)m0-[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,}|(password|passwd|api[_-]?key|token|secret|bearer)\s*[=:]\s*\S+" })
  foreach ($s in $secretHits) {
    $masked = $s -replace "(?i)(m0-[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,})", "***" -replace "(?i)((?:password|passwd|api[_-]?key|token|secret|bearer)\s*[=:]\s*)\S+", '$1***'
    $failures += ("SECRET SUPHESI (maskeli): " + $masked.Substring(0, [Math]::Min(120, $masked.Length)))
  }
  Write-Host ("[lint] errors-log.md: " + $data.Count + " veri satiri, " + $auto.Count + " [auto]")
}

if (-not (Test-Path -LiteralPath $hotFile)) { $warnings += "HOT.md bulunamadi" }
else {
  $hot = @((Get-Content -LiteralPath $hotFile -Encoding UTF8) | Where-Object { $_ -match "^\s*(?:-\s*)?\d{4}-\d{2}-\d{2} \|" })
  if ($hot.Count -gt $HotMaxLines) { $failures += ("HOT.md satir siniri asildi: " + $hot.Count + " > " + $HotMaxLines) }
  # HOT yas uyarisi: 30 gunden eski satir (tarih = son gorulme / yeniden teyit tarihi) -> buda veya tazele.
  $hotCutoff = (Get-Date).ToUniversalTime().AddDays(-30).ToString('yyyy-MM-dd')
  foreach ($hl in $hot) {
    if ($hl -match '^\s*(?:-\s*)?(\d{4}-\d{2}-\d{2}) \|') {
      if ($Matches[1] -lt $hotCutoff) {
        $fp = (($hl -split '\|')[1].Trim())
        $warnings += ("HOT bayat satir (" + $Matches[1] + "): " + $fp.Substring(0, [Math]::Min(40, $fp.Length)) + " - buda veya yeniden teyit edip tarihi tazele")
      }
    }
  }
  Write-Host ("[lint] HOT.md: " + $hot.Count + " desen satiri")
}

foreach ($w in $warnings) { Write-Host ("[lint] [!!] " + $w) -ForegroundColor Yellow }
foreach ($f in $failures) { Write-Host ("[lint] [XX] " + $f) -ForegroundColor Red }
if ($failures.Count -eq 0) { Write-Host "[lint] [OK] temiz" -ForegroundColor Green; exit 0 }
exit 1
