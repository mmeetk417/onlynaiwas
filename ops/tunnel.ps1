param([switch]$Stop,[switch]$Worker)
$ErrorActionPreference="Stop"
$run=Join-Path $PSScriptRoot '..\.cache'
[void](New-Item -ItemType Directory -Force -Path $run)
$pidFile=Join-Path $run "tunnel.pid"
$forward='127.0.0.1:18080:100.124.27.124:8080'
if($Worker){
 Start-Sleep -Milliseconds 500
 while(Test-Path $pidFile){
    if([int](Get-Content $pidFile -Raw) -ne $PID){break}
    foreach($target in @('mobman@192.168.20.64','mobman@100.124.27.124')){
        if(!(Test-Path $pidFile) -or [int](Get-Content $pidFile -Raw) -ne $PID){break}
        & ssh.exe -N -T -o StrictHostKeyChecking=yes -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ConnectTimeout=5 -L $forward $target
    }
    Start-Sleep -Seconds 8
 }
 return
}
if(Test-Path $pidFile){
 $old=[int](Get-Content $pidFile -Raw)
 $item=Get-CimInstance Win32_Process -Filter "ProcessId=$old"
 if($item -and $item.CommandLine -like "*tunnel.ps1*Worker*"){
    if(!$Stop){return}
    Remove-Item -LiteralPath $pidFile
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$old" | Where-Object {$_.Name -eq 'ssh.exe' -and $_.CommandLine.Contains($forward)} | ForEach-Object {Stop-Process -Id $_.ProcessId}
    Stop-Process -Id $old -ErrorAction SilentlyContinue
 }
}
if($Stop){return}
if(Get-NetTCPConnection -LocalPort 18080 -State Listen -ErrorAction SilentlyContinue){throw "Port 18080 busy"}
$process=Start-Process -FilePath "powershell.exe" -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'" -Worker') -WindowStyle Hidden -PassThru
Set-Content -LiteralPath $pidFile -Value $process.Id
