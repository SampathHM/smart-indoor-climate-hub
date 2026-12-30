# Climate Hub V10 - Windows PowerShell 5.1+; Docker Desktop (Linux containers) required.
[CmdletBinding()]
param(
    [string]$ExistingProject,
    [switch]$Fresh,
    [switch]$EditEnv,
    [switch]$SkipFirewall,
    [switch]$NoBrowser,
    [switch]$BuildApk,
    [switch]$DoubleClick
)
$ErrorActionPreference = 'Stop'
function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
if ($DoubleClick) {
    if (-not (Test-IsAdministrator)) {
        try {
            Write-Host 'Approve the Windows administrator prompt to start Climate Hub setup.' -ForegroundColor Cyan
            $exe = Join-Path $PSHOME 'powershell.exe'
            $arguments = '-NoLogo -NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Fresh -DoubleClick'
            $child = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -Verb RunAs -Wait -PassThru
            exit $child.ExitCode
        } catch {
            Write-Host ('Administrator launch failed or was cancelled: ' + $_.Exception.Message) -ForegroundColor Red
            Write-Host 'No installation was started by this launcher. Double-click setup.bat again and approve UAC.'
            [void](Read-Host 'Press Enter to close')
            exit 1
        }
    }
    $Host.UI.RawUI.WindowTitle = 'Climate Hub - Administrator Setup'
    $status = 0
    try {
        & $PSCommandPath -Fresh
        Write-Host 'Setup finished. Review any warnings above. Docker services remain running.' -ForegroundColor Green
    } catch {
        $status = 1
        Write-Host ('Setup failed: ' + $_.Exception.Message) -ForegroundColor Red
        Write-Host 'Fix the error and double-click setup.bat again. Do not delete database volumes.' -ForegroundColor Yellow
    }
    [void](Read-Host 'Press Enter to close this setup window')
    exit $status
}
$source = $PSScriptRoot
if ($Fresh -and $ExistingProject) { throw 'Use -Fresh or -ExistingProject, not both.' }
$target = $source
if ($ExistingProject) {
    $target = (Resolve-Path -LiteralPath $ExistingProject).Path
}
$target = (Resolve-Path -LiteralPath $target).Path
$source = (Resolve-Path -LiteralPath $source).Path
$migrate = $target -ne $source
$dockerDir = Join-Path $target 'docker'
$envPath = Join-Path $dockerDir '.env'
Write-Host "Climate Hub V10 | Project: $target" -ForegroundColor Cyan
if ($migrate) {
    Write-Host 'Existing installation detected. Its Compose project name, credentials and volumes will be reused.'
    if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) { throw 'Existing project has no .env. Restore its original credentials before migrating.' }
}
foreach ($f in @('docker\compose.yaml','docker\compose.web.yaml','docker\node-red\flows.json','docker\nginx\default.conf','docker\nginx\entrypoint.sh','web_app\index.html','web_app\style.css','web_app\app.js','firmware\smart_climate_sender.py','firmware\smart_climate_receiver.py')) {
    if (-not (Test-Path "$source\$f" -PathType Leaf)) { throw "Extract the complete project first. Missing: $f" }
}
function New-Secret([int]$count) {
    $bytes = New-Object byte[] $count
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant())
}
function Test-Docker {
    & docker info --format '{{.OSType}}' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}
function Ensure-Docker {
    Write-Host '[1/6] Checking Docker Desktop...' -ForegroundColor Cyan
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker CLI not found. Install Docker Desktop for Windows, finish its first-run setup, then rerun this script.'
    }
    if (-not (Test-Docker)) {
        $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
        if (Test-Path $desktop) { Start-Process -FilePath $desktop }
        Write-Host 'Waiting for the Docker engine. Complete any Docker Desktop prompts if shown.'
        $deadline = (Get-Date).AddMinutes(3)
        do { Start-Sleep -Seconds 3; if (Test-Docker) { break } } while ((Get-Date) -lt $deadline)
        if (-not (Test-Docker)) { throw 'Docker engine unavailable. Open Docker Desktop, select Linux containers, and rerun.' }
    }
    $os = & docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or $os -ne 'linux') { throw 'Switch Docker Desktop to Linux containers.' }
    & docker compose version
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose v2 is required.' }
}
function Run-Compose {
    $cli = $script:ComposeArgs
    & docker @cli @args
    if ($LASTEXITCODE -ne 0) { throw ('Docker Compose failed: ' + ($args -join ' ')) }
}
function Wait-Check([string]$label, [scriptblock]$check, [int]$seconds=120) {
    $end = (Get-Date).AddSeconds($seconds)
    do {
        try { if (& $check) { Write-Host "  OK: $label" -ForegroundColor Green; return } } catch { }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $end)
    throw "Readiness check failed: $label. See troubleshooting in SETUP_GUIDE.md. Existing data has not been deleted."
}
function Test-LocalTcp([int]$port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1',$port); return $client.Connected } catch { return $false } finally { $client.Dispose() }
}
function Setup-Firewall {
    if ($SkipFirewall) { Write-Host '  Firewall setup skipped.'; return }
    # Only add LAN rules on the Private profile. Never change profile automatically.
    if (-not (Get-Command Get-NetConnectionProfile -ErrorAction SilentlyContinue)) { Write-Warning 'Windows network cmdlets unavailable. Configure firewall manually.'; return }
    if (-not (Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Private')) {
        Write-Warning 'No Private network profile detected. LAN rules will not be added. If this is your own trusted router, set the active network to Private, then rerun.'
        return
    }
    $commands = @'
$ErrorActionPreference='Stop'
try {
    foreach ($port in @(1883,8080)) {
        $name="ClimateHubV10-LAN-$port"
        $rule=Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue
        if (-not $rule) {
            New-NetFirewallRule -Name $name -DisplayName "Climate Hub LAN TCP $port" -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow -Profile Private -RemoteAddress LocalSubnet | Out-Null
        } else {
            Set-NetFirewallRule -Name $name -Enabled True -Direction Inbound -Action Allow -Profile Private -RemoteAddress LocalSubnet -Protocol TCP -LocalPort $port | Out-Null
        }
    }
    exit 0
} catch { Write-Error $_; exit 1 }
'@
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($commands))
    try {
        $exe = Join-Path $PSHOME 'powershell.exe'
        if (Test-IsAdministrator) {
            & $exe -NoProfile -EncodedCommand $encoded
            if ($LASTEXITCODE -ne 0) { throw 'Firewall command failed.' }
        } else {
            $process = Start-Process -FilePath $exe -ArgumentList @('-NoProfile','-EncodedCommand',$encoded) -Verb RunAs -Wait -PassThru
            if ($process.ExitCode -ne 0) { throw 'Firewall command failed.' }
        }
        Write-Host '  Private LAN firewall rules ready (1883 and 8080).' -ForegroundColor Green
    } catch { Write-Warning 'Firewall setup was not completed. Localhost works independently; allow LAN ports 1883 and 8080 manually if needed.' }
}
$restore = @{}
$keys = @('INFLUX_PASSWORD','INFLUX_TOKEN','API_KEY','WEB_AUTO_AUTH','COMPOSE_PROJECT_NAME')
$locationPushed = $false
try {
    Ensure-Docker
    Write-Host '[2/6] Preparing .env...' -ForegroundColor Cyan
    $newEnv = -not (Test-Path -LiteralPath $envPath -PathType Leaf)
    if ($newEnv) {
        $lines = @(
            '# Climate Hub private configuration. Keep this file private.',
            ('INFLUX_PASSWORD=' + (New-Secret 16)),
            ('INFLUX_TOKEN=' + (New-Secret 32)),
            ('API_KEY=' + (New-Secret 32)),
            'WEB_AUTO_AUTH=true',
            ('COMPOSE_PROJECT_NAME=climatehub_v10_' + (New-Secret 4))
        )
        [IO.File]::WriteAllLines($envPath, [string[]]$lines, [Text.Encoding]::ASCII)
        Write-Host 'Created .env with generated credentials. You may keep them or edit them in Notepad.'
    }
    if ($newEnv -or $EditEnv) {
        if (-not $newEnv) { Write-Warning 'Existing InfluxDB password/token must stay valid for its stored database. Changing .env does not reset them.' }
        Start-Process -FilePath notepad.exe -ArgumentList ('"' + $envPath + '"')
        [void](Read-Host 'Save and close .env in Notepad, then press Enter here')
    } else { Write-Host 'Using existing .env (not overwritten). Use -EditEnv to open it.' }
    if ($env:COMPOSE_PROJECT_NAME -and -not (Select-String -LiteralPath $envPath -Pattern '^\s*COMPOSE_PROJECT_NAME\s*=' -Quiet)) {
        throw 'Shell COMPOSE_PROJECT_NAME is set but .env has no project name. Put the existing project name in .env explicitly before rerunning.'
    }
    foreach ($k in $keys) {
        $restore[$k] = [Environment]::GetEnvironmentVariable($k,'Process')
        [Environment]::SetEnvironmentVariable($k,$null,'Process')
    }
    Push-Location $dockerDir; $locationPushed = $true
    $baseFile = Join-Path $dockerDir 'compose.yaml'
    if (-not (Test-Path -LiteralPath $baseFile -PathType Leaf)) { throw 'Existing project is missing docker/compose.yaml.' }
    if ($migrate -and ((Get-FileHash -LiteralPath $baseFile).Hash -ne (Get-FileHash -LiteralPath (Join-Path $source 'docker\compose.yaml')).Hash)) {
        Write-Warning 'Existing base Compose differs from supplied V8 base; it will be preserved. Readiness checks expect the standard ports/services.'
    }
    $newOverlay = Join-Path $source 'docker\compose.web.yaml'
    $previewArgs = @('compose','--env-file',$envPath,'-f',$baseFile,'-f',$newOverlay)
    $raw = & docker @previewArgs config --format json
    if ($LASTEXITCODE -ne 0) { throw 'Invalid Compose configuration. Check your .env and Compose files.' }
    $cfg = ($raw -join "`n") | ConvertFrom-Json
    $raw = $null
    $projectName = [string]$cfg.name
    if (-not $projectName) { throw 'Compose project name unavailable. Update Docker Compose.' }
    $api = [string]$cfg.services.'node-red'.environment.API_KEY
    $token = [string]$cfg.services.influxdb.environment.DOCKER_INFLUXDB_INIT_ADMIN_TOKEN
    $password = [string]$cfg.services.influxdb.environment.DOCKER_INFLUXDB_INIT_PASSWORD
    $auto = [string]$cfg.services.web.environment.WEB_AUTO_AUTH
    if ($api -notmatch '^[A-Za-z0-9._~-]+$' -or $api -eq 'replace-with-local-app-key') { throw 'Set API_KEY to a non-placeholder URL-safe token in .env.' }
    if ([string]::IsNullOrWhiteSpace($token) -or $token -eq 'replace-with-long-random-influx-token') { throw 'Set a valid INFLUX_TOKEN in .env.' }
    if ($password.Length -lt 8 -or $password -eq 'climate-demo-password-change-me') { throw 'Set INFLUX_PASSWORD to a non-placeholder password of at least 8 characters.' }
    if ($auto -cnotin @('true','false')) { throw 'WEB_AUTO_AUTH must be exactly true or false.' }
    if ($cfg.services.web.environment.API_KEY -cne $api -or $cfg.services.'node-red'.environment.INFLUX_TOKEN -cne $token) { throw 'Compose credential mismatch between services.' }
    if ($auto -eq 'true') { Write-Warning 'Automatic web access is enabled. Anyone reaching port 8080 can control devices. Use a trusted isolated LAN only.' }
    Write-Host "  Compose project: $projectName"
    $ids = @(& docker ps -aq --filter 'label=com.docker.compose.project')
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing Docker containers.' }
    foreach ($id in $ids) {
        if (-not $id) { continue }
        $labels = & docker inspect --format '{{json .Config.Labels}}' $id
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect existing Compose project.' }
        $labels = $labels | ConvertFrom-Json
        $working = [string]$labels.'com.docker.compose.project.working_dir'
        $existingName = [string]$labels.'com.docker.compose.project'
        $sameDir = $working.Replace('/','\').TrimEnd('\') -eq $dockerDir.Replace('/','\').TrimEnd('\')
        if ($existingName -eq $projectName -and -not $sameDir) {
            throw "Compose name collision with a different directory: $working. Run setup with -ExistingProject pointing to that project, or choose a unique COMPOSE_PROJECT_NAME for a separate installation. No containers were changed."
        }
        if ($sameDir -and $existingName -ne $projectName) {
            throw "Existing containers in this directory use project name '$existingName'. Restore that COMPOSE_PROJECT_NAME in .env to keep their volumes. No containers were changed."
        }
    }
    Write-Host '[3/6] Preparing project files...' -ForegroundColor Cyan
    $script:ComposeArgs = @('compose','--env-file',$envPath,'-p',$projectName,'-f',$baseFile,'-f',(Join-Path $dockerDir 'compose.web.yaml'))
    if ($migrate) {
        $ignore = Join-Path $target '.gitignore'
        if (-not (Test-Path $ignore) -or -not (Select-String -LiteralPath $ignore -SimpleMatch 'v*_backup_*/' -Quiet)) {
            Add-Content -LiteralPath $ignore -Value "`nv*_backup_*/"
        }
        $paths = @('docker\compose.web.yaml','docker\nginx\default.conf','docker\nginx\entrypoint.sh','docker\node-red\flows.json','web_app\index.html','web_app\style.css','web_app\app.js','firmware\smart_climate_sender.py','firmware\smart_climate_receiver.py','docker\.env.example','SETUP_GUIDE.md','README.md','TEST_RESULTS.md','V8_REFERENCE_GUIDE.md','V4_BACKEND_GUIDE.md','setup.ps1','setup.bat')
        if (-not (Test-Path "$target\android_app\app\build.gradle")) {
            $paths += @(Get-ChildItem "$source\android_app" -File -Recurse | ForEach-Object { $_.FullName.Substring($source.Length+1) })
        }
        $changed = @($paths | Where-Object {
            $old = Join-Path $target $_; $new = Join-Path $source $_
            if (-not (Test-Path -LiteralPath $old -PathType Leaf)) { $true }
            elseif ($_ -like 'firmware\*.py') {
                $pattern = '(?m)^(WIFI_SSID|WIFI_PASSWORD|MQTT_BROKER|MQTT_PORT)[ \t]*=[^\r\n]*'
                $a = [regex]::Replace([IO.File]::ReadAllText($old),$pattern,'$1 = <configured>').Replace("`r`n","`n")
                $b = [regex]::Replace([IO.File]::ReadAllText($new),$pattern,'$1 = <configured>').Replace("`r`n","`n")
                $a -cne $b
            } else { (Get-FileHash -LiteralPath $old).Hash -ne (Get-FileHash -LiteralPath $new).Hash }
        })
        if ($changed.Count -gt 0) {
            $backup = Join-Path $target ('v10_backup_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
            foreach ($f in $changed) {
                $old = Join-Path $target $f
                if (Test-Path -LiteralPath $old -PathType Leaf) {
                    $saved = Join-Path $backup $f
                    New-Item -ItemType Directory -Force -Path (Split-Path $saved) | Out-Null
                    Copy-Item -LiteralPath $old -Destination $saved
                }
            }
            Write-Host "  Backup of replaced files (if any): $backup"
            if ($changed -contains 'docker\node-red\flows.json') {
                Write-Warning 'Replacing Node-RED flow. Any custom edits are in the backup and must be merged manually.'
                & docker @previewArgs -p $projectName stop node-red
                if ($LASTEXITCODE -ne 0) { throw 'Could not stop Node-RED; no project files replaced.' }
            }
            foreach ($f in $changed) {
                $dest = Join-Path $target $f
                New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
                Copy-Item -LiteralPath (Join-Path $source $f) -Destination $dest -Force
                if ($f -like 'firmware\*.py' -and (Test-Path (Join-Path $backup $f))) {
                    $oldText = [IO.File]::ReadAllText((Join-Path $backup $f))
                    $newText = [IO.File]::ReadAllText($dest)
                    foreach ($var in @('WIFI_SSID','WIFI_PASSWORD','MQTT_BROKER','MQTT_PORT')) {
                        $pattern = '(?m)^' + $var + '[ \t]*=[^\r\n]*'
                        $match = [regex]::Match($oldText,$pattern)
                        if ($match.Success) {
                            $value = $match.Value
                            $newText = [regex]::Replace($newText,$pattern,[System.Text.RegularExpressions.MatchEvaluator]{param($m) $value})
                        }
                    }
                    [IO.File]::WriteAllText($dest,$newText,(New-Object Text.UTF8Encoding($false)))
                }
            }
        } else { Write-Host '  Project files already up to date.' }
    }
    Run-Compose config --quiet
    Write-Host '[4/6] Starting HiveMQ, InfluxDB, Node-RED and Nginx...' -ForegroundColor Cyan
    Run-Compose up -d hivemq influxdb node-red
    Run-Compose up -d --no-deps --force-recreate web
    Run-Compose ps
    Write-Host '[5/6] Checking service readiness and credentials...' -ForegroundColor Cyan
    Wait-Check 'HiveMQ TCP port 1883' { Test-LocalTcp 1883 }
    Wait-Check 'InfluxDB health' { (Invoke-RestMethod 'http://127.0.0.1:8086/health' -TimeoutSec 5).status -eq 'pass' }
    Wait-Check 'InfluxDB token and IoT-Ex4 bucket' {
        $b = Invoke-RestMethod 'http://127.0.0.1:8086/api/v2/buckets?name=IoT-Ex4' -Headers @{Authorization="Token $token"} -TimeoutSec 5
        @($b.buckets | Where-Object name -eq 'IoT-Ex4').Count -gt 0
    } 45
    Wait-Check 'Node-RED authenticated snapshot' {
        $s = Invoke-RestMethod 'http://127.0.0.1:1880/api/snapshot' -Headers @{'x-api-key'=$api} -TimeoutSec 5
        $null -ne $s.config
    }
    Wait-Check 'Node-RED to InfluxDB history query' {
        $r = Invoke-WebRequest 'http://127.0.0.1:1880/api/history?range=1h&mode=ALL' -Headers @{'x-api-key'=$api} -UseBasicParsing -TimeoutSec 10
        $r.StatusCode -eq 200 -and ([string]$r.Content).TrimStart().StartsWith('[')
    }
    Wait-Check 'Nginx website' {
        (Invoke-WebRequest 'http://127.0.0.1:8080/' -UseBasicParsing -TimeoutSec 5).Content -match 'Climate Hub'
    }
    Wait-Check 'Website API proxy' {
        $h = @{'x-climate-hub'='web'}
        if ($auto -eq 'false') { $h['x-api-key'] = $api }
        $s = Invoke-RestMethod 'http://127.0.0.1:8080/api/snapshot' -Headers $h -TimeoutSec 5
        $null -ne $s.config
    }
    Write-Host '[6/6] Local network and dashboard...' -ForegroundColor Cyan
    try { Setup-Firewall } catch { Write-Warning 'Firewall configuration unavailable. Localhost is ready; configure LAN rules manually if needed.' }
    Write-Host 'Backend and website checks passed.' -ForegroundColor Green
    Write-Host '  Website:  http://localhost:8080'
    Write-Host '  Node-RED: http://localhost:1880'
    Write-Host '  InfluxDB: http://localhost:8086 (username: climateadmin)'
    Write-Host '  LAN IPv4 candidates (verify the adapter shared with your Picos):'
    Get-NetIPConfiguration -ErrorAction SilentlyContinue | Where-Object {$_.IPv4Address -and $_.NetAdapter.Status -eq 'Up'} | ForEach-Object {
        foreach ($addr in $_.IPv4Address) {
            if ($addr.IPAddress -notmatch '^(127\.|169\.254\.)') { Write-Host ("    {0}: {1}  -> http://{1}:8080" -f $_.InterfaceAlias,$addr.IPAddress) }
        }
    }
    if ($auto -eq 'false') { Write-Host 'Automatic auth disabled; enter API_KEY from .env in website Settings.' }
    Write-Host 'Pico firmware upload and real sensor/receiver checks are separate. See SETUP_GUIDE.md.'
    if (-not $NoBrowser) { Start-Process 'http://localhost:8080/' }
    if ($BuildApk) {
        Write-Host 'Building optional Android APK (Android Studio/SDK 36/JDK prerequisites)...'
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target 'android_app\build-apk.ps1')
        if ($LASTEXITCODE -ne 0) { throw 'APK build failed; Docker and website are still running.' }
    }
} catch {
    Write-Host 'Setup did not finish. Do not delete Docker volumes. Check the error and rerun after fixing it.' -ForegroundColor Yellow
    throw
} finally {
    if ($locationPushed) { Pop-Location }
    foreach ($k in $restore.Keys) { [Environment]::SetEnvironmentVariable($k,$restore[$k],'Process') }
}
