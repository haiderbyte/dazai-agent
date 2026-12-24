$ErrorActionPreference = 'Stop'
$version = $env:DAZAI_APP_VERSION
$setup = $env:SETUP_FILE
if (-not $version -or -not $setup) { throw 'version or installer file missing' }
$tag = "v$version"
$repo = $env:GITHUB_REPOSITORY
$title = "Dazai Agent $version (Windows x64 installer)"
$notes = "Dazai Agent $version for Windows x64.`n`n- ${setup}: one-file installer - installs to %LOCALAPPDATA%\Programs\DazaiAgent, adds Start menu and desktop shortcuts with the Dazai icon, includes an uninstaller, and launches the app at the end.`n- DazaiAgent-win-x64.zip: portable build - extract and run win-unpacked\DazaiAgent.exe."
gh release view $tag --repo $repo *> $null
if ($LASTEXITCODE -ne 0) {
  gh release create $tag --repo $repo --target main --title $title --notes $notes
} else {
  gh release edit $tag --repo $repo --title $title --notes $notes
}
if ($LASTEXITCODE -ne 0) { throw 'gh release create/edit failed' }
gh release upload $tag --repo $repo --clobber $setup 'DazaiAgent-win-x64.zip'
if ($LASTEXITCODE -ne 0) { throw 'gh release upload failed' }
gh release view $tag --repo $repo --json url,assets --jq '{url: .url, assets: [.assets[] | {name: .name, size: .size, url: .url}]}'
