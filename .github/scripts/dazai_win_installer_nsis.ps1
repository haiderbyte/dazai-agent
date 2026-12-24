$ErrorActionPreference = 'Stop'
$version = $env:DAZAI_VERSION
$source = $env:DAZAI_SOURCE_DIR
$outDir = $env:DAZAI_OUTPUT_DIR
if (-not $version -or -not $source -or -not $outDir) { throw 'installer env vars missing' }
$setupPath = Join-Path $outDir "DazaiAgent-Setup-$version.exe"
Write-Host 'Inno Setup unavailable or failed; falling back to NSIS'
choco install nsis -y --no-progress
$makensis = 'C:\Program Files (x86)\NSIS\makensis.exe'
if (-not (Test-Path $makensis)) { throw 'NSIS makensis.exe not found' }
$nsi = Join-Path $outDir 'dazai_setup.nsi'
$lines = @(
  '!include "MUI2.nsh"',
  'Name "Dazai Agent"',
  "OutFile `"$setupPath`"",
  'InstallDir "$LOCALAPPDATA\Programs\DazaiAgent"',
  'RequestExecutionLevel user',
  '!insertmacro MUI_PAGE_DIRECTORY',
  '!insertmacro MUI_PAGE_INSTFILES',
  '!insertmacro MUI_LANGUAGE "English"',
  'Section "Dazai Agent"',
  '  SetOutPath "$INSTDIR"',
  "  File /r `"$source\*`"",
  '  CreateShortCut "$SMPROGRAMS\Dazai Agent.lnk" "$INSTDIR\DazaiAgent.exe" "" "$INSTDIR\resources\icon.ico"',
  '  CreateShortCut "$DESKTOP\Dazai Agent.lnk" "$INSTDIR\DazaiAgent.exe" "" "$INSTDIR\resources\icon.ico"',
  '  WriteUninstaller "$INSTDIR\Uninstall.exe"',
  '  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\DazaiAgent" "DisplayName" "Dazai Agent"',
  '  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\DazaiAgent" "UninstallString" "$INSTDIR\Uninstall.exe"',
  'SectionEnd',
  'Section "Uninstall"',
  '  Delete "$DESKTOP\Dazai Agent.lnk"',
  '  Delete "$SMPROGRAMS\Dazai Agent.lnk"',
  '  RMDir /r "$INSTDIR"',
  '  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\DazaiAgent"',
  'SectionEnd'
)
Set-Content -Path $nsi -Value $lines -Encoding ASCII
& $makensis $nsi
if ($LASTEXITCODE -ne 0) { throw 'NSIS build failed' }
if (-not (Test-Path $setupPath)) { throw 'NSIS did not produce the installer' }
