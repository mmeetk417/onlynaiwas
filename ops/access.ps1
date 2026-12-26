# Run only on the server owner's Windows account. No key is read by this tool.
[CmdletBinding(SupportsShouldProcess)]
param([string]$Login,[ValidateSet('allow','revoke')][string]$Action,[switch]$Check)
$ErrorActionPreference = 'Stop'
if ([Console]::IsInputRedirected) {
    [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
}
$sshArgs = @('-T','-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','-o','ConnectTimeout=8','mobman@100.124.27.124')
# The private web endpoint and SSH tunnel both use the same trusted Tailscale address.
$project = 'cd ~/apps/onlynaiwas && test "$(id -un)" = mobman && test "$(hostname -s)" = mobman && test -x runtime/bin/python'
if ($Check) {
    & ssh.exe @sshArgs ($project + ' && runtime/bin/python -c ''from app.db import engine, Session, Row; print(Session(engine).get(Row, "schema").data["globalLimit"])''')
    if ($LASTEXITCODE) { throw '无法连接私网服务或读取全局限额' }
    return
}
Write-Host 'Only奶娃s · 机主管理 AI 授权'
Write-Host '授权账号共享全站用量，不设个人限额。每次生成仍需在工坊确认。'
if (!$Login) { $Login = Read-Host '请输入 Only奶娃s 登录账号（不是昵称，无需密码）' }
$Login=$Login.Trim()
if ($Login -cnotmatch '\A[\p{L}\p{Nd}_.@+-]{3,40}\z') { throw '请检查登录账号，支持中英文、数字和 . @ _ + -' }
if (!$Action) {
    $choice = Read-Host '输入 1 开通 AI，输入 0 撤销授权'
    if ($choice -notin @('0', '1')) { throw '请输入 1 或 0' }
    $Action = if ($choice -eq '1') { 'allow' } else { 'revoke' }
}
$Action = $Action.ToLowerInvariant()
$label = if ($Action -eq 'revoke') { '撤销 AI 授权' } else { '开通 AI' }
if (!$PSCmdlet.ShouldProcess($Login, $label)) { return }
if ((Read-Host "账号「$Login」将$label。确认请输入 YES，其他输入取消") -cne 'YES') {
    Write-Host '已取消，授权没有变动'
    return
}
$result = & ssh.exe @sshArgs "$project && runtime/bin/python -m app.db $Action '$Login'" 2>$null
if ($LASTEXITCODE -ne 0 -or $result -notcontains "access $Action") {
    throw '未能核实操作结果，请检查私网连接、机主 SSH 权限和登录账号。'
}
Write-Host "已为账号「$Login」执行$label。请在工坊刷新页面。"
