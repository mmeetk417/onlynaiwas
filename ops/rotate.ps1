$ErrorActionPreference="Stop"
$secret=Get-Content -Raw -LiteralPath "$env:LOCALAPPDATA\OnlyNaiwas\viggle.dpapi" | ConvertTo-SecureString
if ($secret.Length -lt 12){throw "Invalid secure input"}
$ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
 $psi=[System.Diagnostics.ProcessStartInfo]::new('ssh.exe')
 $psi.UseShellExecute=$false
 $psi.RedirectStandardInput=$true
 $psi.CreateNoWindow=$true
 $cmd='set -eu; umask 077; mkdir -p "$HOME/.config/onlynaiwas"; cd "$HOME/.config/onlynaiwas"; test "$(stat -c %a .)" = 700; f=$(mktemp .new.XXXX); trap "rm -f -- $f" EXIT; cat >"$f"; test -s "$f"; if test -e viggle && ! cmp -s viggle "$f"; then test ! -e viggle.default; mv "$f" viggle.default; printf "\nVIGGLE_API_KEY_FILE=%s/viggle.default\n" "$PWD" >> settings; else mv "$f" viggle; fi'
 foreach($arg in @('-T','-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','mobman@100.124.27.124',$cmd)){$psi.ArgumentList.Add($arg)}
 $proc=[System.Diagnostics.Process]::Start($psi)
 $proc.StandardInput.Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim())
 $proc.StandardInput.Close()
 $proc.WaitForExit()
 if($proc.ExitCode -ne 0){throw "SSH transfer failed, inspect private file permissions and existing default"}
} finally {[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr);$secret.Dispose()}
