$ErrorActionPreference = 'Stop'
$desktopPkg = Get-Content 'apps/desktop/package.json' -Raw | ConvertFrom-Json
$version = $desktopPkg.devDependencies.electron
$appVersion = $desktopPkg.version
Write-Host "Electron version: $version / Dazai Agent version: $appVersion"
$zipName = "electron-v$version-win32-x64.zip"
$url = "https://github.com/electron/electron/releases/download/v$version/$zipName"
$release = Resolve-Path 'apps/desktop' | ForEach-Object { Join-Path $_ 'release' }
$out = Join-Path $release 'win-unpacked'
Remove-Item -Recurse -Force $release -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $out | Out-Null
Invoke-WebRequest -Uri $url -OutFile $zipName
Expand-Archive -Path $zipName -DestinationPath $out -Force
if (-not (Test-Path "$out/electron.exe")) { throw 'electron.exe missing after extract' }
Rename-Item "$out/electron.exe" 'DazaiAgent.exe'
$app = Join-Path $out 'resources/app'
New-Item -ItemType Directory -Force -Path $app | Out-Null
Copy-Item -Recurse -Force 'apps/desktop/dist' (Join-Path $app 'dist')
if (-not (Test-Path (Join-Path $app 'dist/electron-main.mjs'))) { throw 'dist/electron-main.mjs missing' }
Copy-Item -Force 'apps/desktop/assets/icon.ico' (Join-Path $out 'resources/icon.ico')
if (Test-Path 'apps/desktop/build/install-stamp.json') { Copy-Item 'apps/desktop/build/install-stamp.json' (Join-Path $out 'resources/install-stamp.json') }
foreach ($extra in @('apps/desktop/scripts/update-relaunch-waiter.ps1','apps/desktop/scripts/stage-mix-update.ps1')) {
  if (Test-Path $extra) { Copy-Item $extra (Join-Path $out 'resources') }
}
Remove-Item -Force (Join-Path $out 'resources/default_app.asar') -ErrorAction SilentlyContinue
$pkg = [ordered]@{ name='dazai-agent'; productName='Dazai Agent'; version=$appVersion; private=$true; type='module'; main='dist/electron-main.mjs' } | ConvertTo-Json
Set-Content -Path (Join-Path $app 'package.json') -Value $pkg -Encoding utf8
Compress-Archive -Path $out -DestinationPath 'DazaiAgent-win-x64.zip'
Get-Item 'DazaiAgent-win-x64.zip' | Select-Object FullName, Length
"DAZAI_APP_VERSION=$appVersion" | Out-File -FilePath $env:GITHUB_ENV -Append -Encoding utf8
