@echo off
chcp 65001 >nul
ssh.exe -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 mobman@100.124.27.124 "cd ~/apps/onlynaiwas-public && bash ops/public/tunnel.sh stop"
if errorlevel 1 goto failed
echo 已停用官网隧道。保留 DNS、私网服务和数据。
pause
exit /b 0
:failed
echo 停用失败，请检查连接和服务状态。
pause
exit /b 1
