param([switch]$Setup,[switch]$Package)
$ErrorActionPreference='Stop'
Set-Location (Resolve-Path "$PSScriptRoot\..")
$remote='mobman@100.124.27.124'
& "$PSScriptRoot\usage.ps1" -LocalOnly -Reserve 4500000000
$env:npm_config_cache="$PWD\.cache\npm"
$env:npm_config_maxsockets='2'
$env:ELECTRON_BUILDER_CACHE="$PWD\.cache\builder"
$env:CSC_IDENTITY_AUTO_DISCOVERY='false'
if($Setup -or !(Test-Path node_modules)){npm.cmd ci --no-audit --no-fund;if($LASTEXITCODE){throw 'npm ci failed'}}
if(!(Test-Path 'node_modules\electron\dist\electron.exe')){node node_modules/electron/install.js;if($LASTEXITCODE){throw 'electron failed'}}
npm.cmd run build
if($LASTEXITCODE){throw 'Build failed'}
if($Package){
 Copy-Item -LiteralPath art/icon.ico -Destination desktop/icon.ico -Force
 .\node_modules\.bin\electron-builder.cmd --win nsis --x64 --config.electronDist=node_modules/electron/dist --config.npmRebuild=false
 if($LASTEXITCODE){throw 'Package failed'}
}
$cmd='set -e; umask 077; mkdir -p ~/apps/onlynaiwas; cd ~/apps/onlynaiwas; test "$(df -B1 --output=avail .|tail -1)" -gt 6000000000; test "$(du -s -B1 .|cut -f1)" -lt 68000000000; tar xf -; '
if($Setup){$cmd+='bash ops/bootstrap.sh; '}
$cmd+='bash ops/start.sh'
tar.exe --exclude='__pycache__' -cf - app ops requirements.txt dist compose.yaml Dockerfile .dockerignore tests/test_core.py | ssh -T -o StrictHostKeyChecking=yes -o BatchMode=yes $remote $cmd
if($LASTEXITCODE){throw 'Deploy failed'}
if($Package){& "$PSScriptRoot\publish.ps1"}
& "$PSScriptRoot\tunnel.ps1"
& "$PSScriptRoot\usage.ps1"
