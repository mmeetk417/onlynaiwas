# Only奶娃s 1.0

私网服务。Windows 目录是源码主副本。网页和安装版共用 mobman 的 MySQL、素材目录、任务和用户存储。无需 Vite 常驻。

## 使用

- Windows 双击 `打开网页.cmd`。浏览器用 [本机入口](http://127.0.0.1:18080/)，[下载客户端](http://127.0.0.1:18080/download/OnlyNaiwas-1.0.0-x64.exe)。只在本机回环地址转发到 [3080 私网地址](http://100.124.27.124:8080/)。退出转发用 `关闭网页转发.cmd`。Windows 重启后重新打开脚本。
- 依赖 Tailscale 已连接、Windows OpenSSH 已信任并能通过密钥登录 mobman。客户端读取打包页面，默认走 Tailscale 直连，齿轮中可改为本机转发入口。安装包未签名。只用于可信私网，不配置公网转发。手机需同一受信 Tailscale 网络，部分浏览器的动画解码仅在安全上下文可用。
- [编辑图片](http://127.0.0.1:18080/#edit) 可以拖拽底图和图层，Ctrl+Z / Ctrl+Y 撤销重做，Delete 删除图层，Ctrl+S 存草稿。
- [制作 GIF](http://127.0.0.1:18080/#gif) 选一张图片，写动作，例如“慢慢握拳，抬头看向镜头”。从编辑图片切过来会带入静态画布。点生成可核对首帧、描述、时长、比例和费用。只有已授权用户明确同意上传和费用后才会向 Viggle 发送。图库素材需要自行核实授权。生成后可下载原 MP4 或循环 GIF，也能回工坊配字。刷新后到最近的 AI 动图任务或创作历史中找回。取回或转码失败只恢复对应步骤，不重复提交。
- 飘雪、星星闪烁、爱心上浮和镜头推进为免费整图特效，浏览器合成，图片与结果保存在私网服务。多张图拼接和已有动图的配字从逐帧编辑进入。
- [替换视频人物](http://127.0.0.1:18080/#replace) 上传视频和有权使用的角色图，先选片段，再预估费用。也可以免费截取 GIF 或 MP4。
- 原件来自 [NaiwaHub 归档](https://github.com/fisher-byte/NaiwaHub) 和[角色透明 PNG](https://naiwahub.com/zh/assets/transparent-png)。遵守[使用条款](https://naiwahub.com/zh/terms)和各项署名。服务器保留 meta/RIGHTS.md、sources.json、LICENSES 和 data/receipts。仅私网查阅，编辑者自行确认授权。头像和贴纸从私网动态读取，安装包没有图库。图标为项目原创。

## 更新和运行

Windows 在项目根目录用 PowerShell 7.4 以上执行。构建用 Node 24、npm 11 和 package-lock.json。用打开脚本可独立于仓库构建环境访问已部署页面。

```powershell
.\ops\usage.ps1
.\ops\deploy.ps1 -Package
.\ops\tunnel.ps1
.\ops\tunnel.ps1 -Stop
```

只更新网页和 Python 可省略 -Package。首次安装依赖或变更系统服务用 `-Setup -Package`。脚本使用严格验证的 SSH，只发送列出的源码、测试、前端构建和安装包。不推送 Git、图库或数据库。服务代码在 ~/apps/onlynaiwas，当前机器没有 Docker，实际用 systemd 用户单元、解包的 Ubuntu MySQL 和 Nginx、Python 3.10 独立环境、imageio-ffmpeg。服务跟随 mobman 用户管理器启动，未打开系统 linger。服务器重启后需有 mobman 用户会话。Nginx 只监听 Tailscale，数据库和 API 仅 Unix 套接字。系统 Nginx 编译时默认错误日志路径不可写，启动阶段可能有一次提示，配置启用后写到 stderr。

在 mobman 的 SSH 终端执行以下命令。

```bash
cd ~/apps/onlynaiwas
bash ops/start.sh
systemctl --user status onlynaiwas-{db,api,web} --no-pager
journalctl --user -u onlynaiwas-api -n 30 --no-pager
runtime/bin/python -m app.quota
runtime/bin/python -m app.sync stats
runtime/bin/python -m app.sync estimate
runtime/bin/python -m app.sync pause
systemd-run --user --unit=onlynaiwas-sync --collect -p CPUQuota=70% -p Nice=16 -p MemoryMax=1250M -p WorkingDirectory="$PWD" "$PWD/runtime/bin/python" -u -m app.sync resume
```

最后一条中用 `update` 更新至归档主分支新提交，用 `retry` 只重试已记录的坏文件。服务中断时用 `resume` 按文件继续，未完成的 Git 对象包会重取。同步前阅读当期权利与站点限制，首次用 notices、trial 验证。仓库只取浅层树和指定原件对象，不取视频。可运行 `runtime/bin/python -m app.audit` 逐个复算文件、解码并汇总。主站拒绝远端 TLS 时，在 Windows 用 `.venv\Scripts\python -m app.site mobman@100.124.27.124` 从允许的公开 HTML 通过 SSH 补透明图和主题。站点禁用的 /api/ 保存接口不会请求。主题只列出可核实的关联。

```bash
runtime/bin/python -m app.sync import /path/to/approved/images 自定义标签
runtime/bin/python -m app.sync off stableID
runtime/bin/python -m app.sync replace stableID /path/to/new.png 标签
runtime/bin/python -m app.sync on stableID
```

替换保留旧文件和待核验状态。下架后刷新图库，已有引用可能无法加载。MySQL 由 app.db.migrate 幂等初始化，schema 版本 1，素材每份指纹一个原件，stableID 对应一份来源记录。作品及任务引用的文件保留，失去引用的临时文件在宽限期后回收。

同步会排除 qiubiaoqing.com 及其子域，并在 meta/excluded-qiubiaoqing.json 中记录被排除的 stableID 和 SHA-256。迁移旧库存时先运行 `runtime/bin/python -m app.retire` 查看影响。核对无误后用 `runtime/bin/python -m app.retire --apply` 移除公共原件和缩略图，已存作品引用的图层会转到所属账户的私有文件中。迁移后执行 `bash ops/start.sh` 并刷新客户端。请在备份恢复时保留排除清单。

## 共享服务

单图动作使用 [Viggle H3 首帧模式](https://docs.viggle.ai/v1/video/first-frame-to-video)，与换人共用服务器 Viggle 配置及账户限额。app/video.py 中的 MOTION 采用 high、768p、enhance=false，每秒 1 积分，可选 5、8、10、15 秒。收费以[官方定价](https://docs.viggle.ai/v1/pricing)为准。原视频取回后以 FFmpeg 本地转换为长边至多 480 像素、12 fps 的循环 GIF。

服务器私密目录 `~/.config/onlynaiwas` 权限 700，各文件 600。Viggle 使用 viggle 文件或 VIGGLE_API_KEY_FILE，DPAPI 转移脚本仅需在首次设置或换钥时由原 Windows 账号运行 `.\ops\rotate.ps1`。DeepSeek 和生图分别从 deepseek_api_key 和 image_api_key 读取。可在服务器私密 settings 中按 .env.example 设置文件路径和模型。更改后 `systemctl --user restart onlynaiwas-api`。不要把真实密钥写进仓库或浏览器。

只有机主可以授权。先在网页注册，机主可在已有 SSH 权限的 Windows 电脑上双击「管理AI授权.cmd」，输入登录账号和每日积分上限，核对后输入 YES。输入 0 可撤销。脚本不读取 Viggle 密钥。也可在服务器终端使用下列命令，将示例账号替换为登录名。限额按北京时间日期累计，Viggle 以预留积分计，其他外部请求每次占一单位，共享同一上限。这是防止超用的内部预算，非账单。失败和状态不明时不自动退回内部额度。

```bash
cd ~/apps/onlynaiwas
runtime/bin/python -m app.db allow '你的登录名' 50
runtime/bin/python -m app.db revoke '你的登录名'
runtime/bin/python -m app.db global 300
```

[Remix](https://docs.viggle.ai/v1/video/video-remix) 和 [Remake](https://docs.viggle.ai/v1/video/remake) 的价格与边界在 app/video.py 的 MODES 和 cost 中。费率变更时先停授权并按[定价](https://docs.viggle.ai/v1/pricing)核对。提交状态未知时保留请求号，找服务商核实，严禁盲目重发。待恢复任务只查原 ID。下载仅允许 Viggle 的 HTTPS 子域及已核验的专用 R2 主机下带签名的 /outputs/ MP4 地址。禁止重定向，不向 CDN 传鉴权头。更换存储主机时先核对原任务返回的地址，再更新 Viggle.outputs_host。配置[DeepSeek](https://api-docs.deepseek.com/guides/json_mode/)及[生图](https://developers.openai.com/api/reference/resources/images/methods/generate/)前核对模型可用性与计费。

## 存储和备份

Windows 预算 18 GB，服务端写入预算 70 GB，素材 30 GB，十进制计算。合计 90 GB 告警，100 GB 硬目标。预留之外还留有系统开销空间。服务端磁盘锁、预留记录、流式限长、FFmpeg 文件与解码上限控制应用写入。本机按 4 KiB 向上估算项目文件及安装缓存，另查可用磁盘。系统日志、第三方安装器、数据库内部开销及自行另存的外部副本没有内核级合并配额，不能把本项目的计数当作物理磁盘强制隔离。不要同时手动开启多个构建。每次更新前用 usage.ps1 检查。

在服务器用 `bash ops/backup.sh` 暂停本项目 API 并建立一份带库表、素材和缩略图的私有 tar，完成后自动重启。不含密钥。先暂停同步，备份计入额度且不滚动覆盖。恢复时在另一个已核算容量的空目录检查并解包，确认原数据已经妥善保留，再停本项目 API、同步器和网页。用空的同版本项目库运行 `bin/usr/bin/mysql --defaults-file="$HOME/.config/onlynaiwas/admin.cnf" -S "$PWD/run/mysql.sock" naiwa < /path/to/naiwa.sql`，还原 data 下的 private、receipts、originals、thumb 以及 meta，执行 bash ops/start.sh。不要直接覆盖线上目录。

compose.yaml 是替代方案，当前没有执行。只在独立空部署中使用，先准备 dbpass、mysql 和 viggle 私密文件、dist、release、meta、reservations、data/tmp，确认没有同端口实例；执行 `docker compose -p onlynaiwas up -d --build`。MySQL 用独立命名卷，媒体用持久化挂载。不能把当前 systemd 版的 MySQL 数据目录直接当成新库；迁移用逻辑备份。Compose 版要另计镜像和卷并确保总预算。

## 测试

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m unittest discover -s tests -v
.venv\Scripts\python tests/pattern.py
node tests/edge.cjs
node tests/video.cjs
node tests/workshop.cjs
node tests/download.cjs
node tests/desktop.cjs "$env:LOCALAPPDATA\Programs\OnlyNaiwas-V1\Only奶娃s.exe"
node tests/persistence.cjs
node tests/images.cjs
node tests/images.cjs "$env:LOCALAPPDATA\Programs\OnlyNaiwas-V1\Only奶娃s.exe"
node tests/motion.cjs
node tests/motion.cjs "$env:LOCALAPPDATA\Programs\OnlyNaiwas-V1\Only奶娃s.exe"
.venv\Scripts\python tests/motion_flow.py
```

单元测试使用临时数据库和模拟服务。浏览器回归会注册隔离账号，测试凭据仅以当前用户 DPAPI 短期保存。安装版回归使用独立测试配置目录。tests/live.py 用于未配置文本与生图服务的环境。验收不提交付费请求。

先执行 npm run build 和 tests/pattern.py 再运行 tests/motion_flow.py。该测试只在回环地址使用临时 SQLite 和合成视频，覆盖授权、报价、取消、确认、刷新恢复与转码保存。tests/motion.cjs 在实际私网服务上测试免费 GIF 与页面互通，拦截确认付费请求。
