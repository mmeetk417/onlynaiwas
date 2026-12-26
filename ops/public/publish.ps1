# Run after building both x64 packages. Does not touch the private app or the database.
$ErrorActionPreference = 'Stop'
$target = 'mobman@100.124.27.124'
$sshOptions = @('-o','BatchMode=yes','-o','StrictHostKeyChecking=yes')
Push-Location "$PSScriptRoot\..\.."
try {
    $version = (Get-Content package.json -Raw | ConvertFrom-Json).version
    $files = @("OnlyNaiwas-$version-x64.exe","OnlyNaiwas-$version-portable-x64.exe")
    $stage = 'incoming-' + [guid]::NewGuid().ToString('N')
    $base = 'apps/onlynaiwas-public'
    $checks = foreach ($name in $files) {
        $hash = (Get-FileHash -LiteralPath "release/$name").Hash.ToLowerInvariant()
        "$hash  release/$name"
    }
    ssh.exe @sshOptions $target "cd $base && test -x cloudflared && umask 077 && mkdir -p $stage/release"
    if ($LASTEXITCODE) { throw 'Missing public origin or connector' }
    tar.exe -cf - dist ops/public "release/$($files[0])" "release/$($files[1])" |
        ssh.exe @sshOptions $target "cd $base/$stage && umask 077 && tar xf -"
    if ($LASTEXITCODE) { throw 'Transfer failed' }
    $script = @'
set -eu
cd ~/apps/onlynaiwas-public
umask 077
mkdir -p run release dist ops/public
(cd STAGE; echo 'HASH1' | sha256sum -c; echo 'HASH2' | sha256sum -c)
sed "s|@BASE@|$PWD|g; s|@APP@|$HOME/apps/onlynaiwas|g" STAGE/ops/public/nginx.conf >run/nginx.next
../onlynaiwas/bin/usr/sbin/nginx -p "$PWD/" -c run/nginx.next -t
cp -r STAGE/dist/assets dist/
cp STAGE/dist/icon.svg dist/
mv STAGE/release/*.exe release/
cp STAGE/ops/public/* ops/public/
install -m600 ops/public/*.service ~/.config/systemd/user/
mv run/nginx.next run/nginx.conf
systemctl --user daemon-reload
systemctl --user enable onlynaiwas-public
systemctl --user restart onlynaiwas-public
mv STAGE/dist/index.html dist/index.html
curl -fsS --retry 3 --retry-connrefused --noproxy '*' -H 'Host: onlynaiwas.top' -H 'X-Forwarded-Proto: https' http://127.0.0.1:18088/api/health
rm -r -- STAGE
'@
    $script.Replace('STAGE',$stage).Replace('HASH1',$checks[0]).Replace('HASH2',$checks[1]) |
        ssh.exe @sshOptions $target 'tr -d "\r" | bash -s'
    if ($LASTEXITCODE) { throw "Failed to publish $stage" }
} finally {
    Pop-Location
}
