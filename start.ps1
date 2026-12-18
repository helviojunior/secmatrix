# SecMatrix start script (Windows / PowerShell)
#
# One-line install (downloads everything into the current directory):
#   irm https://raw.githubusercontent.com/helviojunior/secmatrix/main/start.ps1 | iex
#
# Or run it locally:
#   .\start.ps1                 bring the stack up (docker compose up -d)
#   .\start.ps1 --build         extra arguments are passed through to
#                               `docker compose up -d` as-is
#
# It operates in the CURRENT working directory (so it also works when piped to
# iex, where there is no script file), and does, in order:
#   1. Make sure docker-compose.yml and .env.example exist here — download them
#      from the public repo when they do not.
#   2. Create .env from .env.example if it is missing.
#   3. Verify the REQUIRED secrets (SECRET_KEY, POSTGRES_PASSWORD) are set;
#      generate a strong value for any that is still empty and write it to .env.
#   4. docker compose up -d (passing through any extra arguments).

param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = 'Stop'

$Base        = 'https://raw.githubusercontent.com/helviojunior/secmatrix/main'
$EnvFile     = '.env'
$ExampleFile = '.env.example'
$ComposeFile = 'docker-compose.yml'

# Backend service name and how long to wait (seconds) for the one-time setup
# token to show up in its logs on a fresh install.
$BackendService  = 'backend'
$TokenMarker     = 'Setup token for the /setup page'
$TokenWaitSeconds = 180

function Die([string]$msg) {
    Write-Error "[start] $msg"
    exit 1
}

function Need-Cmd([string]$name) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        Die "'$name' is required but was not found in PATH."
    }
}

# Download $relPath (under $Base) to local file $dest — fallback when missing.
function Download([string]$relPath, [string]$dest) {
    Write-Host "[start] $dest not found locally - downloading from the repo..."
    try {
        Invoke-WebRequest -Uri "$Base/$relPath" -OutFile $dest -UseBasicParsing
    } catch {
        Die "failed to download $dest from $Base/$relPath"
    }
}

# A strong, URL/.env/Postgres-safe token: alphanumeric only, length $len.
function New-RandomToken([int]$len) {
    $chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
    $bytes = New-Object 'System.Byte[]' $len
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

# Current value of $key in the .env file ('' if unset or blank).
function Get-EnvValue([string]$key) {
    if (-not (Test-Path -LiteralPath $EnvFile)) { return '' }
    foreach ($line in Get-Content -LiteralPath $EnvFile) {
        if ($line -match "^$([regex]::Escape($key))=(.*)$") {
            return $Matches[1].Trim()
        }
    }
    return ''
}

# Fill $key with a freshly generated token of length $len when it is empty.
function Ensure-Var([string]$key, [int]$len) {
    if (-not [string]::IsNullOrWhiteSpace((Get-EnvValue $key))) { return }

    $val = New-RandomToken $len
    $lines = @(Get-Content -LiteralPath $EnvFile)
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^$([regex]::Escape($key))=") {
            $lines[$i] = "$key=$val"
            $found = $true
            break
        }
    }
    if ($found) {
        Set-Content -LiteralPath $EnvFile -Value $lines
    } else {
        Add-Content -LiteralPath $EnvFile -Value "$key=$val"
    }
    Write-Host "[start] generated a value for $key and wrote it to $EnvFile."
}

Need-Cmd docker

# 1. Local files (download when missing) ----------------------------------
if (-not (Test-Path -LiteralPath $ComposeFile)) { Download $ComposeFile $ComposeFile }

# 2. .env (create from the example, downloading the example if needed) -----
if (-not (Test-Path -LiteralPath $EnvFile)) {
    if (-not (Test-Path -LiteralPath $ExampleFile)) { Download $ExampleFile $ExampleFile }
    Copy-Item -LiteralPath $ExampleFile -Destination $EnvFile
    Write-Host "[start] created $EnvFile from $ExampleFile."
}

# 3. Required secrets ------------------------------------------------------
Ensure-Var 'SECRET_KEY' 64
Ensure-Var 'POSTGRES_PASSWORD' 32

$missing = @()
foreach ($v in 'SECRET_KEY', 'POSTGRES_PASSWORD') {
    if ([string]::IsNullOrWhiteSpace((Get-EnvValue $v))) { $missing += $v }
}
if ($missing.Count -gt 0) { Die "missing required variables in ${EnvFile}: $($missing -join ', ')" }

# 4. Bring the stack up ----------------------------------------------------
docker compose version *> $null
if ($LASTEXITCODE -ne 0) {
    Die "Docker Compose is not available (need 'docker compose')."
}

$extra = @($Rest | Where-Object { $_ })
Write-Host "[start] starting the stack: docker compose up -d $($extra -join ' ')"
docker compose up -d @extra
if ($LASTEXITCODE -ne 0) { Die "docker compose failed to start the stack." }

# Where the app is served (https; port from .env, default 443).
$httpsPort = Get-EnvValue 'HTTPS_PORT'
if ([string]::IsNullOrWhiteSpace($httpsPort)) { $httpsPort = '443' }

# Poll the backend logs until the one-time setup token appears, or we time out.
# On an install that is already set up the token never appears, so we also stop
# as soon as the backend has finished booting (uWSGI worker spawned).
Write-Host "[start] waiting up to $TokenWaitSeconds s for the initial setup token..."
$token = ''
$booted = $false
$elapsed = 0
while ($elapsed -lt $TokenWaitSeconds) {
    $logs = (docker compose logs --no-color $BackendService 2>$null | Out-String)
    $m = [regex]::Match($logs, [regex]::Escape($TokenMarker) + ':\s*(\S+)')
    if ($m.Success) { $token = $m.Groups[1].Value; break }
    if ($logs -match 'spawned uWSGI worker') { $booted = $true; break }
    Start-Sleep -Seconds 3
    $elapsed += 3
}

Write-Host ''
if ($token) {
    Write-Host '========================================================================'
    Write-Host "  Initial setup required - open:  https://127.0.0.1:$httpsPort/setup"
    Write-Host "  Setup token: $token"
    Write-Host '========================================================================'
    Write-Host '  The token is valid only until the admin password is set, and changes'
    Write-Host '  on every backend restart.'
} elseif ($booted) {
    Write-Host '[start] Backend is up and setup is already completed.'
    Write-Host "[start] Open: https://127.0.0.1:$httpsPort/"
} else {
    Write-Host "[start] Timed out waiting for the setup token after $TokenWaitSeconds s."
    Write-Host '[start] The backend may still be starting. Check manually with:'
    Write-Host "        docker compose logs -f $BackendService | Select-String '$TokenMarker'"
}
