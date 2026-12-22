# Keeps the AI calling line up: Cloudflare tunnel (fixed address), OpenLine gateway, Kavach call worker.
# Any of the three that stops is restarted within ~10 s. Started at logon by the "Dukaan Kavach calling"
# scheduled task (see install-autostart.ps1); safe to run by hand too: a second copy exits at once.
#
#   pwsh -File calling\kavach-calling.ps1          run in the foreground
#   pwsh -File calling\kavach-calling.ps1 -Stop    stop the supervisor and all three processes

param([switch]$Stop)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Logs = Join-Path $PSScriptRoot "logs"
$Gateway = Join-Path $PSScriptRoot "openline\server"
$Api = Join-Path $Root "apps\api"
New-Item -ItemType Directory -Force $Logs | Out-Null

$Cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$Node = (Get-Command node -ErrorAction SilentlyContinue).Source ?? "C:\Program Files\nodejs\node.exe"
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source ?? "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
$TunnelConfig = Join-Path $env:USERPROFILE ".cloudflared\kavach-gateway.yml"

$Services = @(
    @{ Name = "tunnel";  Match = "kavach-gateway";  Exe = $Cloudflared; Dir = $Gateway
       Args = @("tunnel", "--no-autoupdate", "--config", "`"$TunnelConfig`"", "run", "kavach-gateway") },
    @{ Name = "gateway"; Match = "dist[\\/]index\.js"; Exe = $Node; Dir = $Gateway
       Args = @("--disable-warning=ExperimentalWarning", "--env-file=.env", "dist/index.js") },
    @{ Name = "worker";  Match = "-m app\.calling(\s|$)"; Exe = $Python; Dir = $Api
       Args = @("-u", "-m", "app.calling") }
)

function Find-Service($svc) {
    Get-CimInstance Win32_Process -Filter "Name = '$([IO.Path]::GetFileName($svc.Exe))'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match $svc.Match }
}

function Write-Log($msg) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $msg
    Add-Content -Path (Join-Path $Logs "supervisor.log") -Value $line
    Write-Host $line
}

if ($Stop) {
    Get-CimInstance Win32_Process -Filter "Name = 'pwsh.exe'" | Where-Object {
        $_.CommandLine -match "kavach-calling\.ps1" -and $_.CommandLine -notmatch "-Stop" -and $_.ProcessId -ne $PID
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    foreach ($svc in $Services) {
        Find-Service $svc | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    Write-Log "stopped"
    exit 0
}

$mutex = [System.Threading.Mutex]::new($false, "Global\DukaanKavachCalling")
if (-not $mutex.WaitOne(0)) { Write-Host "already running"; exit 0 }

$env:PYTHONUNBUFFERED = "1"
$env:PYTHONIOENCODING = "utf-8"
Write-Log "supervisor started (pid $PID)"

while ($true) {
    foreach ($svc in $Services) {
        if (Find-Service $svc) { continue }
        $out = Join-Path $Logs "$($svc.Name).log"
        $err = Join-Path $Logs "$($svc.Name).err.log"
        foreach ($f in @($out, $err)) {
            if (Test-Path $f) { Move-Item -Force $f ($f -replace "\.log$", ".prev.log") }
        }
        try {
            Start-Process -FilePath $svc.Exe -ArgumentList $svc.Args -WorkingDirectory $svc.Dir -WindowStyle Hidden `
                -RedirectStandardOutput $out -RedirectStandardError $err | Out-Null
            Write-Log "started $($svc.Name)"
        } catch {
            Write-Log "could not start $($svc.Name): $_"
        }
        if ($svc.Name -eq "tunnel") { Start-Sleep -Seconds 2 }  # let the tunnel come up before the gateway
    }
    Start-Sleep -Seconds 10
}
