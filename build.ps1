$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python 'prepare_release.py'
if ($LASTEXITCODE -ne 0) { throw 'Release metadata and license preparation failed' }
$appName = python 'src/version.py' --basename
if ($LASTEXITCODE -ne 0 -or -not $appName) { throw 'Cannot determine release name' }
$versionInfo = Join-Path $PSScriptRoot 'build/version-info.txt'
$notices = Join-Path $PSScriptRoot 'build/notices'
$buildOptions = @(
    '--noconfirm', '--windowed', '--onefile', '--name', $appName,
    '--distpath', 'release', '--workpath', 'build/runtime', '--specpath', 'build',
    '--version-file', $versionInfo, '--add-data', "${notices}:notices",
    '--paths', 'src', '--hidden-import', 'tree_sitter_javascript._binding',
    '--exclude-module', 'tkinter', '--exclude-module', 'numpy', '--exclude-module', 'pytest',
    'src/main.py'
)
python -m PyInstaller @buildOptions
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
