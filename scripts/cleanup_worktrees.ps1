# cleanup_worktrees.ps1 - report stale git worktrees and optionally remove them.
#
# Default is a dry run: nothing is deleted. Add -Apply to actually clean up.
#
# A worktree is removable when its branch is already merged into origin/main
# and it is not the main checkout, the current directory, or an OpenCode-owned
# session worktree. Uncommitted work is stashed first, never discarded.
#
# Usage:
#   pwsh -File scripts/cleanup_worktrees.ps1            # report only
#   pwsh -File scripts/cleanup_worktrees.ps1 -Apply     # remove stale worktrees
#   pwsh -File scripts/cleanup_worktrees.ps1 -Apply -NoFetch

[CmdletBinding()]
param(
    [switch]$Apply,
    [switch]$NoFetch
)

$ErrorActionPreference = "Stop"

function Invoke-Git {
    param([string[]]$Arguments, [string]$WorkDir)
    if ($WorkDir) {
        $out = & git -C $WorkDir @Arguments 2>&1
    } else {
        $out = & git @Arguments 2>&1
    }
    return @{ Code = $LASTEXITCODE; Output = @($out) }
}

$top = (Invoke-Git -Arguments @("rev-parse", "--show-toplevel")).Output
if (-not $top) {
    Write-Error "Not inside a git repository."
    exit 1
}

if (-not $NoFetch) {
    Write-Host "Fetching origin..." -ForegroundColor DarkGray
    Invoke-Git -Arguments @("fetch", "origin", "--prune", "--quiet") | Out-Null
}

$mergedResult = Invoke-Git -Arguments @("branch", "--merged", "origin/main", "--format=%(refname:short)")
$merged = @{}
foreach ($line in $mergedResult.Output) {
    if ($line) { $merged[$line.Trim()] = $true }
}

$porcelain = (Invoke-Git -Arguments @("worktree", "list", "--porcelain")).Output
$entries = @()
$current = $null
foreach ($line in $porcelain) {
    if ($line -like "worktree *") {
        if ($current) { $entries += $current }
        $current = [ordered]@{ Path = $line.Substring(9); Branch = $null; Locked = $false }
    } elseif ($line -like "branch refs/heads/*") {
        $current.Branch = $line.Substring(18)
    } elseif ($line -like "detached") {
        $current.Branch = "(detached)"
    } elseif ($line -like "locked*") {
        $current.Locked = $true
    }
}
if ($current) { $entries += $current }

$cwd = ((Get-Location).Path -replace '/', '\').TrimEnd('\')
$rows = @()
$index = 0
foreach ($entry in $entries) {
    $index++
    $path = $entry.Path
    $pathNormalized = ($path -replace '/', '\').TrimEnd('\')
    $branch = $entry.Branch
    $isPrimary = ($index -eq 1)
    $isCurrent = ($pathNormalized -ieq $cwd)
    $isOpenCodeSession = ($pathNormalized -like "*\.local\share\opencode\worktree\*")

    if ($isPrimary) {
        $action = "keep (main checkout)"
    } elseif ($isCurrent) {
        $action = "keep (current directory)"
    } elseif ($isOpenCodeSession) {
        $action = "keep (OpenCode session worktree)"
    } elseif (-not $branch -or $branch -eq "(detached)") {
        $action = "keep (detached)"
    } elseif (-not $merged.ContainsKey($branch)) {
        $action = "keep (not merged into origin/main)"
    } else {
        $dirty = 0
        if (Test-Path $path) {
            $status = (Invoke-Git -Arguments @("status", "--porcelain") -WorkDir $path).Output
            $dirty = @($status | Where-Object { $_ }).Count
        }
        if ($entry.Locked) {
            $action = "remove (unlock first)"
        } elseif ($dirty -gt 0) {
            $action = "remove (stash $dirty changed paths first)"
        } else {
            $action = "remove"
        }
    }

    $rows += [pscustomobject]@{
        Action = $action
        Branch = $branch
        Path   = $path
    }
}

$rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Host

$removable = @($rows | Where-Object { $_.Action -like "remove*" })
$unregistered = @()
$parent = Split-Path -Parent $top
foreach ($dir in Get-ChildItem -Path $parent -Directory -Filter "wt-*" -ErrorAction SilentlyContinue) {
    $dirNormalized = ($dir.FullName -replace '/', '\').TrimEnd('\')
    if (-not ($rows | Where-Object { (($_.Path -replace '/', '\').TrimEnd('\')) -ieq $dirNormalized })) {
        $unregistered += $dir.FullName
    }
}
if ($unregistered.Count -gt 0) {
    Write-Host "Loose directories (no longer registered as worktrees, delete manually):" -ForegroundColor Yellow
    $unregistered | ForEach-Object { Write-Host "  $_" }
}

Write-Host ("Removable: {0}  Kept: {1}" -f $removable.Count, ($rows.Count - $removable.Count))

if ($removable.Count -eq 0) {
    exit 0
}
if (-not $Apply) {
    Write-Host "Dry run. Re-run with -Apply to remove the worktrees above." -ForegroundColor Yellow
    exit 0
}

foreach ($row in $removable) {
    $path = $row.Path
    $branch = $row.Branch
    if ($row.Action -like "remove (unlock first)") {
        Invoke-Git -Arguments @("worktree", "unlock", $path) | Out-Null
    }
    if ($row.Action -like "remove (stash*") {
        Write-Host "Stashing changes in $path" -ForegroundColor DarkGray
        Invoke-Git -Arguments @("stash", "push", "-m", "cleanup: $branch before worktree removal") -WorkDir $path | Out-Null
    }
    $removed = Invoke-Git -Arguments @("worktree", "remove", $path)
    if ($removed.Code -eq 0) {
        Write-Host "Removed worktree: $path" -ForegroundColor Green
        $deleted = Invoke-Git -Arguments @("branch", "-d", $branch)
        if ($deleted.Code -eq 0) {
            Write-Host "Deleted branch: $branch" -ForegroundColor Green
        } else {
            Write-Host ("Kept branch {0}: {1}" -f $branch, ($deleted.Output -join " ")) -ForegroundColor Yellow
        }
    } else {
        Write-Host ("Could not remove {0}: {1}" -f $path, ($removed.Output -join " ")) -ForegroundColor Red
    }
}
