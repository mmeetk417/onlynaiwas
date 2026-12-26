@echo off
chcp 65001 >nul
echo 请在 Cloudflare 显示 onlynaiwas.top 已激活后使用。
echo 如果出现授权链接，请在浏览器打开，选择 onlynaiwas.top 并授权。不要分享链接。
ssh.exe -tt -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 mobman@100.124.27.124 "cd ~/apps/onlynaiwas-public && bash ops/public/tunnel.sh enable"
if errorlevel 1 goto failed
echo 正在检查公网 HTTPS 和 www 跳转，DNS 和证书可能需要时间生效。
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; foreach ($name in 'onlynaiwas.top','www.onlynaiwas.top') { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 ('https://'+$name+'/api/health'); if ($r.BaseResponse.ResponseUri.AbsoluteUri -ne 'https://onlynaiwas.top/api/health' -or ($r.Content | ConvertFrom-Json).ok -ne $true) {exit 1} }"
if errorlevel 1 goto pending
echo 官网健康检查通过 https://onlynaiwas.top
pause
exit /b 0
:pending
echo 隧道已配置，公网检查还未通过。请稍后重试，暂时不要分享。
pause
exit /b 2
:failed
echo 配置未完成。请检查本机到 3080 的 Tailscale 和 SSH 连接，以及 Cloudflare 授权。
pause
exit /b 1
