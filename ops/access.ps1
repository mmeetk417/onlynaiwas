# Run only on the server owner's Windows account. No key is read by this tool.
[CmdletBinding(SupportsShouldProcess)]
param([string]$Login,[Nullable[int]]$Daily,[switch]$Check)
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
Write-Host '授权后该账号可在每日上限内使用共享积分。每次生成仍需在工坊确认费用。'
if (!$Login) { $Login = Read-Host '请输入 Only奶娃s 登录账号（不是昵称，无需密码）' }
$Login=$Login.Trim()
if ($Login -cnotmatch '\A[\p{L}\p{Nd}_.@+-]{3,40}\z') { throw '请检查登录账号，支持中英文、数字和 . @ _ + -' }
if ($null -eq $Daily) {
    $amount = Read-Host '设置每天的积分上限，输入 0 撤销授权'
    if ($amount -notmatch '\A[0-9]{1,8}\z') { throw '请输入非负整数' }
    $Daily = [int]$amount
}
if ($Daily -lt 0) { throw '请输入非负整数' }
$action = if ($Daily -eq 0) { '撤销 AI 授权' } else { "将 AI 使用限额设为每天 $Daily 积分" }
if (!$PSCmdlet.ShouldProcess($Login, $action)) { return }
if ((Read-Host "账号「$Login」将$action。确认请输入 YES，其他输入取消") -cne 'YES') {
    Write-Host '已取消，授权没有变动'
    return
}
$op = if ($Daily -eq 0) { "revoke '$Login'" } else { "allow '$Login' $Daily" }
$result = & ssh.exe @sshArgs "$project && runtime/bin/python -m app.db $op" 2>$null
if ($LASTEXITCODE -ne 0 -or $result -notcontains "daily $Daily") {
    throw '未能核实操作结果，请检查私网连接、机主 SSH 权限和登录账号。'
}
Write-Host "设置完成。账号「$Login」每日限额为 $Daily 积分。请在工坊刷新页面。"
