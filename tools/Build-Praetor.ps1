<#
.SYNOPSIS
Builds Praetor.dll, which carries the aircraft's bundle inside it, into build/. BUILD.md lists what it needs.

  pwsh -NoProfile -File tools/Build-Praetor.ps1         release build
  pwsh -NoProfile -File tools/Build-Praetor.ps1 -Dev    with the readout tests/agentic needs
  pwsh -NoProfile -File tools/Build-Praetor.ps1 -SkipUnity    reuse the bundle in build/

The last line is "PRAETOR PASS: ..." or "PRAETOR FAIL: ...".
#>
param([switch]$Dev, [switch]$SkipUnity)

$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$build = Join-Path $repo 'build'
function Fail([string]$why) { Write-Output "PRAETOR FAIL: $why"; exit 1 }

$config = Join-Path $PSScriptRoot 'local-paths.json'
if (-not (Test-Path -LiteralPath $config)) { Fail 'copy tools/local-paths.example.json to tools/local-paths.json and fill it in' }
$paths = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
foreach ($name in 'centurion', 'centurion_release', 'game', 'game_export', 'unity') {
    if (-not $paths.$name -or -not (Test-Path -LiteralPath $paths.$name)) { Fail "tools/local-paths.json: '$name' does not exist: $($paths.$name)" }
}
$centurionDll = Join-Path $paths.centurion_release 'Centurion.dll'
$centurionBundle = Get-ChildItem -LiteralPath $paths.centurion_release -Filter 'centurion_*.nobp' | Select-Object -First 1
if (-not (Test-Path -LiteralPath $centurionDll) -or -not $centurionBundle) { Fail "no Centurion.dll and centurion_<version>.nobp in $($paths.centurion_release)" }
$spec = Get-Content -LiteralPath (Join-Path $repo 'src/Praetor/PraetorSpec.cs') -Raw
$version = [regex]::Match($spec, 'Version = "([^"]+)"').Groups[1].Value
$bundle = Join-Path $build "praetor_$version.nobp"

if (-not $SkipUnity) {
    & python (Join-Path $PSScriptRoot 'export_manifest.py')
    if ($LASTEXITCODE -ne 0) { Fail 'the exports do not match art/export-manifest.json' }
    & python (Join-Path $repo 'art/panel_plan/sheetcheck.py') plan
    if ($LASTEXITCODE -ne 0) { Fail 'a panel line is broken; art/panel_plan/README.md says how to see it' }
    & python (Join-Path $PSScriptRoot 'paint_roundels.py') --game-export $paths.game_export --out (Join-Path $build 'liveries')
    if ($LASTEXITCODE -ne 0) { Fail 'the roundels could not be painted' }
    & python (Join-Path $PSScriptRoot 'letter_cockpit.py') --centurion $paths.centurion --out (Join-Path $build 'cockpit')
    if ($LASTEXITCODE -ne 0) { Fail 'the cockpit could not be lettered' }

    # The author is compiled into the Centurion's Unity project, so its files are copied there.
    $project = Join-Path $paths.centurion 'unity'
    if (-not (Test-Path -LiteralPath (Join-Path $project 'Assets/Plugins/Centurion.dll'))) { Fail "$($paths.centurion) has not been built; run its tools/Build-Centurion.ps1 first" }
    $editor = Join-Path $project 'Assets/Praetor/Editor'
    if (Test-Path -LiteralPath $editor) { Remove-Item -LiteralPath $editor -Recurse -Force }
    New-Item -ItemType Directory -Force $editor, (Join-Path $build 'logs') | Out-Null
    Copy-Item -Path (Join-Path $repo 'unity/Praetor/Editor/*') -Destination $editor
    Copy-Item -LiteralPath (Join-Path $repo 'src/Praetor/PraetorSpec.cs') -Destination $editor

    if (Test-Path -LiteralPath $bundle) { Remove-Item -LiteralPath $bundle }
    $env:PRAETOR_ROOT = $repo
    $log = Join-Path $build "logs/unity-$(Get-Date -Format yyyyMMdd-HHmmss).log"
    Write-Output "unity: log $log"
    $unity = Start-Process -FilePath $paths.unity -WindowStyle Hidden -PassThru -ArgumentList @(
        '-batchmode', '-quit', '-projectPath', "`"$project`"", '-executeMethod', 'Centurion.Editor.PraetorBuild.Build', '-logFile', "`"$log`"")
    $null = $unity.Handle # without it ExitCode reads back empty
    $unity.WaitForExit()
    Select-String -LiteralPath $log -Pattern '^\[Praetor\]' | ForEach-Object { $_.Line }
    if ($unity.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $bundle)) {
        Select-String -LiteralPath $log -Pattern 'error CS\d+|Exception:|No valid Unity Editor license' | Select-Object -First 8 | ForEach-Object { "  log: $($_.Line.Trim())" }
        Fail "Unity exited $($unity.ExitCode); log $log"
    }
}
if (-not (Test-Path -LiteralPath $bundle)) { Fail "no $bundle; build without -SkipUnity" }
& python (Join-Path $PSScriptRoot 'check_shared_assets.py') $bundle $centurionBundle.FullName
if ($LASTEXITCODE -ne 0) { Fail "the bundle does not fit $($centurionBundle.Name)" }

$env:NUCLEAR_OPTION_DIR = $paths.game
$kind = if ($Dev) { 'dev' } else { 'release' }
& dotnet build (Join-Path $repo 'src/Praetor/Praetor.csproj') -c Release --no-incremental --nologo -o (Join-Path $build $kind) "-p:PraetorDev=$([bool]$Dev)".ToLowerInvariant().Replace('praetordev', 'PraetorDev') "-p:CenturionDll=$centurionDll" "-p:Bundle=$bundle"
if ($LASTEXITCODE -ne 0) { Fail "dotnet build exited $LASTEXITCODE" }
$dll = Get-Item -LiteralPath (Join-Path $build "$kind/Praetor.dll")
Write-Output "PRAETOR PASS: build/$kind/Praetor.dll, version $version, $([math]::Round($dll.Length / 1MB, 1)) MB, $((Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash.Substring(0, 12).ToLowerInvariant())"
