# OCD Docker CLI installation for Windows PowerShell 5.1 or PowerShell 7.
# Run interactively on the Windows computer that will host OCD.
$ErrorActionPreference = 'Stop'

function Get-Setting([string]$Name, [string]$Default) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrEmpty($value)) { return $Default }
    return $value
}

function Read-Default([string]$Prompt, [string]$Default) {
    $value = Read-Host "$Prompt [$Default]"
    if ([string]::IsNullOrEmpty($value)) { return $Default }
    return $value
}

function Confirm-Yes([string]$Prompt) {
    return ((Read-Host "$Prompt [y/N]") -match '^(y|yes)$')
}

function Invoke-Native([string]$Program, [string[]]$Arguments) {
    # Display both native streams, including Docker progress on stderr.
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $Program @Arguments 2>&1 | ForEach-Object { Write-Host "$_" }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previous }
    if ($code -ne 0) { throw "$Program failed (exit code $code)." }
}

function Find-Docker {
    $docker = Get-Command docker.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($docker) { return $docker.Source }
    foreach ($dir in @(
        "$env:ProgramFiles\Docker\Docker\resources\bin",
        "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin",
        "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker\resources\bin"
    )) {
        $candidate = Join-Path $dir 'docker.exe'
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    return $null
}

function Get-DockerEngine([string]$Docker) {
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $engine = & $Docker info --format '{{.OSType}}' 2>$null
        if ($LASTEXITCODE -eq 0) { return ("$engine").Trim() }
    } finally { $ErrorActionPreference = $previous }
    return $null
}

function Ensure-Docker {
    $docker = Find-Docker
    if (-not $docker) {
        Write-Host 'Docker is not installed or its CLI is not available.'
        Write-Host 'Docker Desktop requires a supported Windows version, hardware virtualization, and WSL 2 for its recommended backend.'
        Write-Host 'Installation may require administrator permission, acceptance of Docker terms, and a Windows restart.'
        if (-not (Confirm-Yes 'Install Docker Desktop using Windows Package Manager?')) {
            throw 'Docker installation declined. See https://docs.docker.com/desktop/setup/install/windows-install/'
        }
        $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
        if (-not $winget) {
            throw 'Windows Package Manager is unavailable. Install Docker Desktop from https://docs.docker.com/desktop/setup/install/windows-install/ and rerun this script.'
        }
        Invoke-Native $winget.Source @('install','--id','Docker.DockerDesktop','--exact','--source','winget','--interactive')
        $docker = Find-Docker
        if (-not $docker) {
            throw 'Installation completed. Open Docker Desktop, complete its setup and restart Windows if requested. Then reopen PowerShell and rerun this script.'
        }
    }
    $engine = Get-DockerEngine $docker
    if (-not $engine) {
        Write-Host 'Open Docker Desktop from the Start menu, complete its setup, and wait for the engine to start.'
        Write-Host 'If Docker requests WSL 2 configuration or a restart, complete that first and rerun this script.'
        [void](Read-Host 'Press Enter when Docker Desktop says the engine is running')
        $engine = Get-DockerEngine $docker
    }
    if (-not $engine) { throw 'Docker is not running or is inaccessible. Complete Docker Desktop setup and rerun this script.' }
    if ($engine -ne 'linux') { throw 'OCD requires Linux containers. Switch Docker Desktop to Linux containers and rerun this script.' }
    return $docker
}

function Check-Port([string]$Value) {
    if ($Value -notmatch '^[1-9][0-9]{0,4}$' -or [int]$Value -gt 65535) {
        throw 'Port must be between 1 and 65535.'
    }
}

function Main {
    if ($env:OS -ne 'Windows_NT') { throw 'Use the Bash installer on Linux.' }
    $docker = Ensure-Docker
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $docker container inspect ocd 2>$null | Out-Null
        $exists = $LASTEXITCODE -eq 0
    } finally { $ErrorActionPreference = $previous }
    if ($exists) { throw 'A container named ocd already exists. Back up your configuration before replacing it.' }

    Write-Host 'Select a dedicated local Windows directory for configuration and original-name backups.'
    $config = Read-Default 'Absolute host config directory' (Join-Path $env:LOCALAPPDATA 'OCD\config')
    if ($config -notmatch '^[A-Za-z]:\\' -or $config.Substring(2).Contains(':')) {
        throw 'Enter an absolute local drive path, such as C:\OCD\config.'
    }
    $config = [IO.Path]::GetFullPath($config)
    if ($config.TrimEnd('\') -eq [IO.Path]::GetPathRoot($config).TrimEnd('\')) {
        throw 'The configuration directory must not be a drive root.'
    }
    $receiver = Read-Host 'Onkyo receiver IP or hostname (leave blank to configure in WebUI)'
    if ($receiver -match '\s') { throw 'Enter a receiver IP or hostname without spaces, or leave blank.' }
    $uid = Read-Default 'PUID' (Get-Setting 'PUID' '1000')
    $gid = Read-Default 'PGID' (Get-Setting 'PGID' '100')
    foreach ($id in @($uid,$gid)) {
        if ($id -notmatch '^[1-9][0-9]{0,9}$' -or [long]$id -gt 2147483647) { throw 'PUID and PGID must be positive numeric IDs (maximum 2147483647).' }
    }
    $hostPort = Read-Default 'Host WebUI port' '8080'
    $webPort = Get-Setting 'WEBUI_PORT' '8080'
    Check-Port $hostPort
    Check-Port $webPort
    $null = New-Item -ItemType Directory -Path $config -Force
    $config = (Get-Item -LiteralPath $config).FullName
    if ((Get-Item -LiteralPath $config).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Choose a real, dedicated directory rather than a junction or symbolic link.'
    }
    $image = 'lamb0985/ocd:latest'
    Invoke-Native $docker @('pull', $image)
    $dockerArgs = @('run','-d','--name','ocd','--network','bridge',
        '--publish',"${hostPort}:${webPort}",'--restart','unless-stopped',
        '--env',"PUID=$uid",'--env',"PGID=$gid",
        '--env',("UMASK=" + (Get-Setting 'UMASK' '002')),
        '--env',("TZ=" + (Get-Setting 'TZ' 'UTC')),
        '--env',"ONKYO_IP=$receiver",'--env',"WEBUI_PORT=$webPort",
        '--env',("REQUIRE_AUTH=" + (Get-Setting 'REQUIRE_AUTH' 'True')),
        '--env',("AUTH_USER=" + (Get-Setting 'AUTH_USER' 'admin')),
        '--env',("AUTH_PSWD=" + (Get-Setting 'AUTH_PSWD' 'admin')),
        '--volume',"${config}:/config",$image)
    Invoke-Native $docker $dockerArgs
    Write-Host "WebUI: http://localhost:$hostPort (or the Windows computer's LAN IP from another device)."
    Write-Host 'Default login: admin / admin unless overridden. Change it in Settings (existing saved credentials take precedence).'
    Write-Host 'Keep Docker Desktop running. If the WebUI is unavailable, check the ocd container logs in Docker Desktop.'
}

# Display complete output and copy the transcript to the Windows clipboard.
$status = 0
$log = [IO.Path]::GetTempFileName()
$transcribing = $false
try {
    Start-Transcript -LiteralPath $log -Force | Out-Null
    $transcribing = $true
    Main
} catch {
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    $status = 1
} finally {
    try {
        if ($transcribing) {
            Stop-Transcript | Out-Null
            $output = Get-Content -LiteralPath $log -Raw
            try {
                if (-not (Get-Command Set-Clipboard -ErrorAction SilentlyContinue)) { throw 'Set-Clipboard unavailable' }
                Set-Clipboard -Value $output
                Write-Host 'Output copied to the Windows clipboard.'
            } catch {
                try {
                    $clip = Get-Command clip.exe -CommandType Application -ErrorAction SilentlyContinue
                    if (-not $clip) { throw 'clip.exe unavailable' }
                    $output | & $clip.Source
                    if ($LASTEXITCODE -ne 0) { throw 'clip.exe failed' }
                    Write-Host 'Output copied to the Windows clipboard.'
                } catch { Write-Warning 'Clipboard unavailable; output is displayed above.' }
            }
        } else { Write-Warning 'Transcript unavailable; clipboard capture failed.' }
    } finally { Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue }
}
exit $status
