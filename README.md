# Only奶娃s 1.1.0

网页和 Windows 客户端共用 3080 上的账号、MySQL、素材、作品与任务。Windows 工作区保留源码，无需常驻 Vite。公网入口在域名、证书和 Cloudflare Tunnel 全部生效后可用，见[官网接入与验证](docs/官网接入.md)。

## 使用

- 官网启用后访问 [onlynaiwas.top](https://onlynaiwas.top/)，www 地址会跳转到主域名。访客无需安装 Tailscale。AI 功能沿用站内授权。
- Windows x64 可使用[免安装版](https://onlynaiwas.top/download/OnlyNaiwas-1.1.0-portable-x64.exe)或[安装版](https://onlynaiwas.top/download/OnlyNaiwas-1.1.0-x64.exe)。两者未签名。1.0 用户需换用新版并重新登录。新版默认连接官网，齿轮菜单可切换到私网，也可点「恢复官网地址」并「保存并重连」。
- 原私网可独立使用。管理员在 Windows 上连接 Tailscale 后双击 `打开网页.cmd` 启用[本机入口](http://127.0.0.1:18080/)，用 `关闭网页转发.cmd` 结束。脚本需要 OpenSSH 已信任 3080 并可通过密钥登录。也可直接访问 [3080 私网入口](http://100.124.27.124:8080/)。
- 图库静态图片可选三种创作方式。已有动图可预览、收藏和下载。作品库保留成品预览、下载及历史草稿的首帧预览。
- [图片动起来](http://127.0.0.1:18080/#gif) 选一张主图，写动作描述，选择时长并核对指令。生成后下载原 MP4 或循环 GIF，也能将动图保存到作品库。刷新后到最近的 AI 动图任务或创作历史中找回。取回或转码失败只恢复对应步骤。图库素材须自行核实授权。
- [视频换人](http://127.0.0.1:18080/#replace) 上传原片和角色图，选取 4–15 秒片段，可指定替换谁和保留什么。默认替换主要人物，尽量保留原镜头、背景和动作。
- 生成后点「播放结果」可单独看完整成片。对照播放按当前所选片段计时。展开「裁剪画面 · 实时预览」，左侧黄框标出保留区域，右侧同步显示裁剪后的画面与缩放前尺寸。默认裁剪原片，要裁成片请先点「截取结果」。
- [动作跟拍](http://127.0.0.1:18080/#transfer) 上传动作视频和角色图，选取片段，可补充动作要求。优先保留图片外形与场景，参考视频动作和节奏。两种方式都可切换到免费截取 GIF 或 MP4。
- 原件来自 [NaiwaHub 归档](https://github.com/fisher-byte/NaiwaHub) 和[角色透明 PNG](https://naiwahub.com/zh/assets/transparent-png)。遵守[使用条款](https://naiwahub.com/zh/terms)和各项署名。服务器保留 meta/RIGHTS.md、sources.json、LICENSES 和 data/receipts。公开分享前核对素材授权和署名要求。头像和角色模板从服务端动态读取，安装包没有图库。图标为项目原创。

## 右下角的奶娃助手

点奶娃打开对话框，点示例可先填入问题，按 Enter 发送，Shift + Enter 换行。等待时奶娃循环托腮思考，收到回答后睁眼定格。收起对话不影响请求。点「新对话」、切换账号或刷新页面会清空对话。

未登录、尚未授权或未配置 agdr 时可用本地帮助。已授权账号使用与润色相同的服务端密钥和 gpt-6.3-astra 轻度推理。每次发送可能消耗 agdr 额度，只发送问题、当前页面名称和最多 4 轮最近的 AI 问答，另附内置功能说明。不会自动附加图片、视频、表单或账号信息。本站不存储对话正文。全站对话次数按过去 24 小时独立计数，使用现有共享上限，不占用生成和润色次数。失败不会自动重发。

可问「视频换人和动作跟拍有什么区别」「帮我搜开心的表情」「帮我给奶娃写一段挥手的动作描述」。点回答下方的快捷操作可跳转、搜索、切换裁剪输出方式或填入动作描述。不会自动提交生成、删除作品或修改账号。构建后在项目目录运行 `node tests/guide.cjs` 可离线验证交互和动画。

## 角色参考图

在三个视频生成入口选择主图后，点「从模板选」，先选角色，再勾选正面、侧面、背面，或直接点「全选三视图」。模板使用服务器已收录的透明 PNG 原图，只展示三张齐全的角色，排除奶龙。更换模板并确认后会替换旧模板，保留本地上传的参考图。两类参考图共计最多 8 张，每张不超过 20 MiB。更换角色主图会清空补充图，更换动作视频会保留它们。先核对确认窗口里的图片与指令，再提交生成。

所有选中的图片按主图在前、补充图在后的顺序传入[视频生成接口](https://help.jeekmind.com/openapi-ref/v1/videos)的 `image_urls`。即使关闭润色也会传入。图片用途由指令说明，不能保证首帧像素或全程外观完全一致。视频裁剪不使用参考图。

## AI 提示词润色

「图片动起来」「视频换人」「动作跟拍」支持 agdr 的 `gpt-6.3-astra` 轻度推理。机主在服务器的 `~/.config/onlynaiwas/agdr_api_key` 写入密钥并设置权限 600，也可用 `AGDR_API_KEY_FILE` 指定其他私密文件。未配置时保留原流程。

「图片动起来」默认选择「结合素材」。点击润色后，本站将描述、模式、时长、主图和所选参考图的缩略图（最长边 640 像素）发到 `https://sztu-agdr.site/v1/responses`。选择「仅用文字」可跳过图片，选择「关闭」则不请求 agdr。请确保素材有权发给相应服务商。

「视频换人」「动作跟拍」默认选择「原片优先」。服务器从已截取和裁剪的视频中按顺序选取最多 18 张截图，在画面变化处补取相邻画面。润色服务根据角色图和这些截图辨认目标与表情，不接收音频、完整视频或采样时间。「快速润色」使用三张截图。两种模式均只请求一次。

「原片优先」保留用户原话，只补充目标身份和一处清晰的表情细节。不把采样时刻转成动作时间表。没有可靠细节时直接使用基础指令和原话。确认时可查看完整指令或改用原文。生成服务使用所选连续视频片段、角色图和已确认的指令，动作节奏以原片为准，用户明确要求的改动除外。生成时长按整秒向上取整，不能保证逐帧同步。

润色和技灵生成分别计费。润色可能消耗机主的 agdr 额度，即使取消生成也可能产生费用。只允许已授权账号使用，每个报价最多请求一次。润色和生成均无个人配额。全站过去 24 小时的润色次数受共享上限限制，和视频生成分开累计。润色失败或超时保留原文，不自动重发。可在确认窗口核对最终指令并切换原文，只有单独确认后才提交给技灵。视频裁剪和恢复任务不会触发润色。

## 私网和共用后端的更新与运行

Windows 在项目根目录用 PowerShell 7.4 以上执行。构建用 Node 24、npm 11 和 package-lock.json。用打开脚本可独立于仓库构建环境访问已部署页面。

```powershell
.\ops\usage.ps1
.\ops\deploy.ps1 -Package
.\ops\tunnel.ps1
.\ops\tunnel.ps1 -Stop
```

只更新网页和 Python 可省略 -Package。首次安装依赖或变更系统服务用 `-Setup -Package`。脚本使用严格验证的 SSH，只发送列出的源码、测试、前端构建和安装包。不推送 Git、图库或数据库。服务代码在 ~/apps/onlynaiwas，当前机器没有 Docker，实际用 systemd 用户单元、解包的 Ubuntu MySQL 和 Nginx、Python 3.10 独立环境、imageio-ffmpeg。服务跟随 mobman 用户管理器启动，未打开系统 linger。服务器重启后需有 mobman 用户会话。私网 Nginx 只监听 Tailscale，数据库和 API 仅 Unix 套接字。系统 Nginx 编译时默认错误日志路径不可写，启动阶段可能有一次提示，配置启用后写到 stderr。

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

## 小奶娃图库

「小奶娃」和「小奶蛙」都可查询同一分类，接口保留原角色名「小奶蛙」。按 [小奶蛙图鉴](https://naiwahub.com/zh/series/little-naiwa) 核对的旧图在 `app/agent.py` 中按编号归类，沿用原文件和收藏。新增的 29 份素材来自公开页面中的 WebP 展示文件，含 27 份动画，使用「其他动图」筛选。来源页、媒体地址和抽查记录保存在服务器 `data/receipts` 中，批次名为 `little-naiwa-reviewed`。保留数据目录备份才能恢复本批素材，旧版 Git 归档不含这批文件。

已下架的角色由 `app/sync.py` 在同步和读取时排除。人工核查发现含水印的旧图和包含该角色的群像在 `app/agent.py` 中隐藏。

## 共享服务

三个入口统一使用[技灵视频接口](https://help.jeekmind.com/openapi-ref/v1/videos)的 me-MiniMax-H3，768p。图生视频可选 5、8、10、15 秒，取回 MP4 后通过 FFmpeg 转成长边至多 480 像素、12 fps 的循环 GIF。换人与跟拍使用图、视频联合参考，分别注入不同指令。模型可能改变背景或动作，建议选清晰单人镜头。提交前可查看完整指令。

服务器私密目录 `~/.config/onlynaiwas` 权限 700，技灵密钥文件 `jeekmind_api_key` 权限 600，仅放令牌本身。可用 JEEKMIND_API_KEY_FILE 指定其他受限文件，更改后 `systemctl --user restart onlynaiwas-api`。请勿把密钥放入仓库、浏览器、命令行或安装包。旧版 rotate.ps1 仅适用于旧服务，切勿用它配置技灵。配字保留本地规则。

只有机主可以授权。网页注册后，在有 SSH 权限的 Windows 电脑双击「管理AI授权.cmd」，输入登录账号，选择 1 开通或 0 撤销，核对后输入 YES。也可在服务器终端使用下列命令。原先每日限额大于零的账号自动保留授权，零限额账号保持未授权。全站生成用量按北京时间每日累计，片段时长向上取整。个人历史用量不再参与判断。内部用量独立于服务商账单，失败和状态不明时不自动退回。

```bash
cd ~/apps/onlynaiwas
runtime/bin/python -m app.db allow '你的登录名'
runtime/bin/python -m app.db revoke '你的登录名'
runtime/bin/python -m app.db global 300
```

按[官方定价](https://www.jeekmind.com/price/)暂估 768P 每秒 0.16 元。费率及模型参数集中在 app/jeekmind.py。费率有变时先暂停授权并更新 rateFen。只有确认费用和素材使用权后才上传。任务状态未知时保留请求号，请联系服务商核实。待恢复任务只查原 ID。结果仅从 JeekMind.result_hosts 中已核实的 HTTPS 主机下载，禁止重定向，鉴权头只发往技灵 API。若服务商更换下载域名，先核实来源再调整白名单并继续查询原任务。

## 存储和备份

Windows 预算 18 GB，服务端写入预算 70 GB，素材 30 GB，十进制计算。合计 90 GB 告警，100 GB 硬目标。预留之外还留有系统开销空间。服务端磁盘锁、预留记录、流式限长、FFmpeg 文件与解码上限控制应用写入。本机按 4 KiB 向上估算项目文件及安装缓存，另查可用磁盘。系统日志、第三方安装器、数据库内部开销及自行另存的外部副本没有内核级合并配额，不能把本项目的计数当作物理磁盘强制隔离。不要同时手动开启多个构建。每次更新前用 usage.ps1 检查。

在服务器用 `bash ops/backup.sh` 暂停本项目 API 并建立一份带库表、素材和缩略图的私有 tar，完成后自动重启。不含密钥。先暂停同步，备份计入额度且不滚动覆盖。恢复时在另一个已核算容量的空目录检查并解包，确认原数据已经妥善保留，再停本项目 API、同步器和网页。用空的同版本项目库运行 `bin/usr/bin/mysql --defaults-file="$HOME/.config/onlynaiwas/admin.cnf" -S "$PWD/run/mysql.sock" naiwa < /path/to/naiwa.sql`，还原 data 下的 private、receipts、originals、thumb 以及 meta，执行 bash ops/start.sh。不要直接覆盖线上目录。

compose.yaml 是替代方案，当前没有执行。只在独立空部署中使用，先准备 dbpass、mysql 和 jeekmind_api_key 私密文件、dist、release、meta、reservations、data/tmp，确认没有同端口实例；执行 `docker compose -p onlynaiwas up -d --build`。MySQL 用独立命名卷，媒体用持久化挂载。不能把当前 systemd 版的 MySQL 数据目录直接当成新库；迁移用逻辑备份。Compose 版要另计镜像和卷并确保总预算。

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
