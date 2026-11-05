# matiamobility Odoo Hub - SSH Connection Helper
# .env dosyasindaki SSH_* degiskenleriyle CloudPepper sunucusuna baglanir.
# Kullanim: powershell -ExecutionPolicy Bypass -File scripts/connect_ssh.ps1

$EnvFile = Join-Path $PSScriptRoot "..\.env"
$SSH_HOST = "199.247.4.124"
$SSH_USER = "root"
$SSH_PORT = "22"
$SSH_KEY = Join-Path $PSScriptRoot "..\.ssh\id_ed25519"

if (Test-Path $EnvFile) {
    foreach ($line in (Get-Content $EnvFile)) {
        $t = $line.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $idx = $t.IndexOf("=")
        if ($idx -le 0) { continue }
        $name = $t.Substring(0, $idx).Trim()
        $value = $t.Substring($idx + 1).Trim()
        switch ($name) {
            "SSH_HOST" { $SSH_HOST = $value }
            "SSH_USER" { $SSH_USER = $value }
            "SSH_PORT" { $SSH_PORT = $value }
            "SSH_KEY_PATH" { $SSH_KEY = $value }
        }
    }
}

Write-Host "Connecting to matiamobility CloudPepper server..." -ForegroundColor Cyan
Write-Host "Host: $SSH_HOST" -ForegroundColor Gray

ssh -i "$SSH_KEY" -p $SSH_PORT "$SSH_USER@$SSH_HOST"
