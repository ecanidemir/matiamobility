#Requires -Version 5.1
<#
.SYNOPSIS
    Wait for the latest odoo19-tests workflow run on a branch to finish.
.DESCRIPTION
    Polls `gh run list` for the given branch until the run completes or
    the timeout expires. Exit 0 only when conclusion is success.
    Intended as the merge gate: push the feature branch first (no deploy
    happens there), wait green, then merge to main (deploy happens only
    on main). Waiting is safe because staging/prod pull only from main.
.EXAMPLE
    powershell -File scripts/wait_ci.ps1 -Branch qc-ci-green-gate
.EXAMPLE
    powershell -File scripts/wait_ci.ps1 -Branch main -TimeoutSec 1200
#>
param(
    [string]$Branch = "",
    [int]$TimeoutSec = 900,
    [int]$IntervalSec = 30
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($Branch)) {
    $Branch = (git branch --show-current).Trim()
}
if ([string]::IsNullOrWhiteSpace($Branch)) {
    throw "Branch could not be determined; pass -Branch explicitly."
}

$repo = "ecanidemir/matiamobility"
$deadline = (Get-Date).AddSeconds($TimeoutSec)

Write-Output "wait_ci: watching latest run on branch '$Branch' (timeout ${TimeoutSec}s)."

while ($true) {
    $json = gh run list --repo $repo --branch $Branch --limit 1 --json databaseId,status,conclusion,displayTitle,workflowName 2>&1 | Out-String
    $runs = $json | ConvertFrom-Json
    if (-not $runs -or $runs.Count -eq 0) {
        Write-Output "wait_ci: no runs found yet for '$Branch', retrying..."
    } else {
        $run = $runs[0]
        Write-Output ("wait_ci: run {0} [{1}] status={2} conclusion={3} :: {4}" -f `
            $run.databaseId, $run.workflowName, $run.status, $run.conclusion, $run.displayTitle)
        if ($run.status -eq "completed") {
            if ($run.conclusion -eq "success") {
                Write-Output "wait_ci: GREEN, merge to main is allowed."
                exit 0
            }
            Write-Output ("wait_ci: NOT GREEN (conclusion={0}), do not merge." -f $run.conclusion)
            exit 1
        }
    }
    if ((Get-Date) -ge $deadline) {
        Write-Output "wait_ci: TIMEOUT after ${TimeoutSec}s, do not merge."
        exit 2
    }
    Start-Sleep -Seconds $IntervalSec
}
