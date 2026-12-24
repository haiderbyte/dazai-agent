$ErrorActionPreference = 'Stop'
$p86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
$candidates = @()
if ($p86) { $candidates += (Join-Path $p86 'Inno Setup 6\ISCC.exe') }
if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe') }
$iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
  choco install innosetup -y --no-progress
  $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
$version = $env:DAZAI_APP_VERSION
if (-not $version) { throw 'DAZAI_APP_VERSION is missing' }
$env:DAZAI_VERSION = $version
$env:DAZAI_SOURCE_DIR = (Resolve-Path 'apps/desktop/release/win-unpacked').Path
$env:DAZAI_ICON = (Resolve-Path 'apps/desktop/assets/icon.ico').Path
$env:DAZAI_OUTPUT_DIR = (New-Item -ItemType Directory -Force -Path (Join-Path (Get-Location) 'installer-output')).FullName
$setupName = "DazaiAgent-Setup-$version.exe"
$setupPath = Join-Path $env:DAZAI_OUTPUT_DIR $setupName
$built = $false
if ($iscc) {
  & $iscc (Resolve-Path '.github/scripts/dazai_setup.iss').Path
  if ($LASTEXITCODE -eq 0 -and (Test-Path $setupPath)) { $built = $true }
}
if (-not $built) {
  & (Join-Path $PSScriptRoot 'dazai_win_installer_nsis.ps1')
}
Copy-Item $setupPath (Join-Path (Get-Location) $setupName) -Force
$file = Get-Item (Join-Path (Get-Location) $setupName)
Write-Host "Built $($file.Name): $($file.Length) bytes"
"SETUP_FILE=$setupName" | Out-File -FilePath $env:GITHUB_ENV -Append -Encoding utf8
