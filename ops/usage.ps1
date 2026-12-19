param([switch]$LocalOnly,[long]$Reserve=0)
$ErrorActionPreference='Stop'
$base=(Resolve-Path "$PSScriptRoot\..").Path
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetPathRoot($base)
$disk=[System.IO.DriveInfo]::new($root)
if(!$disk.IsReady){throw "Cannot verify storage"}
$paths=@{}
foreach($item in Get-ChildItem -LiteralPath $base -Force){$paths[$item.Name]=$item.FullName}
$paths['installed']="$env:LOCALAPPDATA\Programs\OnlyNaiwas-V1"
$paths['userData']="$env:APPDATA\onlynaiwas"
$paths['installerCache']="$env:LOCALAPPDATA\onlynaiwas-updater"
$paths['secretConfig']="$env:LOCALAPPDATA\OnlyNaiwas"
if(Test-Path "$env:LOCALAPPDATA\electron\Cache"){
  foreach($file in Get-ChildItem "$env:LOCALAPPDATA\electron\Cache" -File -Recurse -Filter 'electron-v39.2.7-win32-x64.zip'){$paths['electronCache']=$file.FullName}
}
$amount=[ordered]@{}
[long]$total=0
foreach($key in $paths.Keys){
 $path=$paths[$key]
 if(!(Test-Path -LiteralPath $path)){continue}
 [long]$bytes=0
 if([IO.Directory]::Exists($path)){
    foreach($file in [IO.Directory]::EnumerateFiles($path,'*',[IO.SearchOption]::AllDirectories)){
        $bytes+=4096*[Math]::Ceiling(([IO.FileInfo]::new($file).Length)/4096)
    }
 }else{$bytes=[IO.FileInfo]::new($path).Length}
 $amount[$key]=$bytes
 $total+=$bytes
}
$amount['windowsTotal']=$total
$amount['windowsFree']=$disk.AvailableFreeSpace
$amount['windowsBudgetLeft']=18000000000-$total
$amount|ConvertTo-Json -Compress
if($Reserve -lt 0 -or $total+$Reserve -gt 18000000000 -or $disk.AvailableFreeSpace -lt 5000000000+$Reserve){throw "Windows quota or free disk insufficient"}
if(!$LocalOnly){
 $report=ssh -o StrictHostKeyChecking=yes -o BatchMode=yes mobman@100.124.27.124 'cd ~/apps/onlynaiwas && runtime/bin/python -m app.quota'
 if($LASTEXITCODE){throw 'Cannot verify server quota'}
 $report
 $server=($report[0]|ConvertFrom-Json)
 $sum=$total+$server.used
 "Total $sum, remaining $(100000000000-$sum), before warning $(90000000000-$sum)"
 if($sum+$Reserve -ge 90000000000 -or $server.available -lt 0){throw "Storage warning"}
}
