# Only奶娃s 杭州 ECS 部署与切换

## 2026-12-23 17:53 验收状态

杭州 Ubuntu 24.04 实例 47.98.170.34，站点目录 `/opt/onlynaiwas`。新站已部署，公网处于维护状态。外部直连主域名及 www 时，阿里云返回 HTTP 403 和 Non-compliance ICP Filing，HTTPS 握手中断。当前正式站和写入仍由 3080 上的原服务承担。不要在两边同时接受写入。

西部数码已预设 @ 和 www 的 A 记录，均为 47.98.170.34，TTL 300 秒。域名当前仍使用原 Cloudflare 权威 DNS 和 3080 隧道。杭州站未运行 Cloudflare。项目旧版部署脚本、官网启停脚本和 AI 授权工具的目标仍是 3080，不能直接用于杭州站。

## 杭州站运行方式

- Nginx 以 naiwaweb 运行，公网 80/443，服务配置为 `site.conf`、`acme.conf`。127.0.0.1:18088 用于本机验收。维护开关为 `/opt/onlynaiwas/maintenance`。
- Python 3.12 和 FastAPI 以 naiwa 运行，API 套接字为 `api/api.sock`。业务数据在 `site/data` 和 `site/meta`。AI 配置文件在 `secrets`，权限 600。不要将密钥或数据库快照加入 Git。
- MySQL 8.0.46 以 naiwadb 运行，仅使用 `site/run/mysql.sock`，数据在 `db`。迁移时的数据库快照放在 `admin`。新站数据为预迁移副本，不会自动跟随原站更新。
- 证书覆盖 onlynaiwas.top 和 www.onlynaiwas.top。首张证书于 2027-03-23 到期。已启用 certbot.timer 和续期部署钩子。首次签发时验证文件同时放在原站，切换前自动续期不能保证成功。若迁移推迟到证书到期前，须重新安排域名验证。

在杭州实例内执行以下只读检查。

```bash
cd /opt/onlynaiwas
systemctl is-active onlynaiwas-{db,api,web} certbot.timer
systemctl is-enabled onlynaiwas-{db,api,web} certbot.timer
runtime/bin/python verify.py
curl -fsS -H 'Host: onlynaiwas.top' http://127.0.0.1:18088/api/health
mysql --defaults-file=/opt/onlynaiwas/admin/db.cnf naiwa -e 'SELECT kind,COUNT(*) FROM records GROUP BY kind'
free -m
df -h /
```

## 备案完成后的切换顺序

1. 在[阿里云我的备案](https://beian.aliyun.com/pcContainer/myorder)核对网站域名及接入信息。若已在别处备案，核对接入备案。先确认运营商拦截消失，再安排短暂停写。维护状态下直连 HTTPS 应能成功完成证书验证并收到 Nginx 的 503。阿里云 Beaver 的 403 或 TLS 握手中断表示尚不可切换。
2. 比对图库及私有文件增量，确认没有进行中的 AI 任务。暂停原站 API，保留原站备份，在杭州维护状态下导入最新数据库并逐项验证。此时如有失败，恢复原站 API，保持域名不变。勿在杭州站已接收新写入后用旧快照覆盖它。
3. 核对最新数据库与媒体文件一致，完成本机验收。解除杭州站维护状态后，用指定地址直连 HTTPS 检查健康数据、登录、图片、客户端下载与 www 跳转。确认所有验证通过再切换 DNS。
4. 核实西部数码预设记录和 DNSSEC。原权威 DNS 的两条旧隧道记录也应在缓存过渡期改为相同的仅 DNS A 记录。随后在西部数码选择使用我司 DNS，核对注册局委派及多地解析。停止旧隧道并禁用自启动，保留原站备份。最终网站和 DNS 均不依赖 Cloudflare。
5. 核对备案号展示要求，完成域名切换后在杭州站执行 `certbot renew --dry-run`，确认后续证书可通过新站自动续期。重新检查网站和 EXE 访问并监测负载。

Windows PowerShell 的直连检查命令如下，不会修改本机 DNS。

```powershell
curl.exe --noproxy "*" --resolve onlynaiwas.top:80:47.98.170.34 -i http://onlynaiwas.top/
curl.exe --noproxy "*" --resolve onlynaiwas.top:443:47.98.170.34 -i https://onlynaiwas.top/api/health
curl.exe --noproxy "*" --resolve www.onlynaiwas.top:443:47.98.170.34 -I https://www.onlynaiwas.top/
```

参考[阿里云备案阻断排查](https://help.aliyun.com/zh/icp-filing/basic-icp-service/web-site-for-the-record-to-block-1)。
