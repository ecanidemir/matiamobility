#Requires -Version 5.1
<#
.SYNOPSIS
    Repo git hook'larini bu makineye baglar (bir kez calistirilir).
.DESCRIPTION
    core.hooksPath'i repo icindeki scripts/githooks dizinine sabitler
    (mutlak yol). Yeni klon/kopya sonrasi tekrar calistirin.
    Dogrulama: kuruluma ragmen `git commit` oncesi hook calismazsa
    bu scripti yeniden calistirin.
#>
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$hooks = Join-Path $repo "scripts/githooks"
if (-not (Test-Path (Join-Path $hooks "pre-commit"))) {
    throw "Beklenen hook bulunamadi: $hooks/pre-commit"
}
git config core.hooksPath $hooks
Write-Output ("core.hooksPath = " + (git config --get core.hooksPath))
Write-Output "Kurulum tamam: pre-commit artik her committe lint_i18n --strict kosar."
