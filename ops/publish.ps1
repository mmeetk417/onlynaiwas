param([switch]$Lan)
$ErrorActionPreference='Stop'
$target=if($Lan){'mobman@192.168.20.64'}else{'mobman@100.124.27.124'}
$file='OnlyNaiwas-1.1.0-x64.exe'
$path=Join-Path (Join-Path $PSScriptRoot '..\release') $file
$hash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
$send="cd ~/apps/onlynaiwas && umask 077 && runtime/bin/python -m app.publish $hash"
$proc=[Diagnostics.ProcessStartInfo]::new('ssh.exe')
$proc.RedirectStandardInput=$true
$proc.UseShellExecute=$false
$proc.CreateNoWindow=$true
foreach($arg in @('-T','-o','StrictHostKeyChecking=yes','-o','BatchMode=yes',$target,$send)){$proc.ArgumentList.Add($arg)}
$p=[Diagnostics.Process]::Start($proc)
$f=[IO.File]::OpenRead($path)
try{$f.CopyTo($p.StandardInput.BaseStream)}finally{$f.Dispose();$p.StandardInput.Close()}
$p.WaitForExit()
if($p.ExitCode){throw "Publishing failed"}
