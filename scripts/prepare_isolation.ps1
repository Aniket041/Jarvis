# Enable WSL prerequisites without rebooting. Run as Windows administrator.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$statusPath = Join-Path $projectRoot '.cache\isolation-setup.json'
New-Item -ItemType Directory -Path (Split-Path $statusPath) -Force | Out-Null
$result = [ordered]@{ stage = 'starting'; restart_needed = $false; features = @(); error = $null }
function Save-SetupStatus { $result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $statusPath -Encoding UTF8 }
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run this script from an Administrator PowerShell window.'
    }
    Save-SetupStatus
    foreach ($featureName in @('VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux')) {
        $feature = Get-WindowsOptionalFeature -Online -FeatureName $featureName
        if ($feature.State -ne 'Enabled') {
            $enabled = Enable-WindowsOptionalFeature -Online -FeatureName $featureName -All -NoRestart
            if ($enabled.RestartNeeded) { $result.restart_needed = $true }
        }
        $result.features += @{ name = $featureName; state = [string](Get-WindowsOptionalFeature -Online -FeatureName $featureName).State }
        Save-SetupStatus
    }
    if ($result.restart_needed) {
        $result.stage = 'restart_required'
    } else {
        $result.stage = 'installing_wsl'
        Save-SetupStatus
        & "$env:SystemRoot\System32\wsl.exe" --install --no-distribution
        if ($LASTEXITCODE -ne 0) { throw "WSL installation returned exit code $LASTEXITCODE" }
        $result.stage = 'wsl_install_command_completed'
    }
} catch {
    $result.stage = 'failed'
    $result.error = $_.Exception.Message
} finally {
    Save-SetupStatus
}
