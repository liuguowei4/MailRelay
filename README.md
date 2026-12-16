<div align="center">
  <img src="static/logo.svg" alt="" width="64" height="64">
  <h1>MailRelay</h1>
  <p><strong>自托管的邮箱自动回复与转发工具</strong></p>
  <p>Self-hosted email auto-replies and forwarding over IMAP and SMTP.<br>Preview rules before sending. Run on Windows, from source, or with Docker.</p>
  <p><strong>简体中文</strong> · <a href="README.en.md">English</a> · <a href="https://github.com/liuguowei4/auto-reply-email/releases/latest">版本下载 / Releases</a> · <a href="LICENSE">MIT</a></p>
</div>

MailRelay 定时检查一个或多个邮箱的未读来信，按规则自动回复、转发，或同时执行两项操作。你可以用它给旧邮箱的来信发送地址变更通知，在非工作时间告知预计回复时间，或把特定主题的邮件转给同事。管理台、规则和处理记录都在你自己的电脑或服务器上。

**[下载 Windows x64 免安装版](https://github.com/liuguowei4/auto-reply-email/releases/latest/download/MailRelay-Windows-x64.exe)** · [先模拟一封来信](#先模拟一封来信) · [接入邮箱](#接入邮箱与开启实发) · [规则与模板](#规则与模板) · [源码与 Docker](#源码与-docker) · [常见问题](#常见问题) · [API 与开发](#api-与开发)

## Windows 免安装版

1. 在 [Releases](https://github.com/liuguowei4/auto-reply-email/releases/latest) 中下载 **`MailRelay-Windows-x64.exe`**，双击启动。无需安装 Python、Node.js 或 Docker，也不用新建 `.env`。`Source code` 压缩包供开发者使用。
2. 默认浏览器会打开管理台。地址通常是 [http://127.0.0.1:8080](http://127.0.0.1:8080/)。若端口已被占用，启动器会另选可用端口。请以窗口显示的地址为准，也可以点「打开管理台」。
3. **保持启动器运行，电脑保持唤醒并联网。** 可以最小化启动器或关闭浏览器标签页。退出启动器后，后台停止巡检。需要全天运行时，可以部署到常开的服务器。

Windows 版是未签名的单文件程序。请从本项目的发布页下载，并按所在组织的软件使用要求运行。桌面版数据保存在 `%LOCALAPPDATA%\MailRelay\`，独立于源码版和 Docker 版。请在可信的个人电脑上使用。

## 先模拟一封来信

不需要邮箱密码。首次启动默认开启全局演练，新规则也默认开启演练。

1. 打开「规则配置 → 新建规则」。名称填「咨询回执」，适用范围选「全部邮箱」，在「匹配条件 → 主题包含」中填 `咨询`。
2. 勾选「自动回复」，回复标题填 `【已收到】{{subject}}`，正文填 `您好，{{sender_name}}！我们已收到您的邮件。`。点「预览回复」检查排版。
3. 可选勾选「自动转发」，目标填 `team@example.org`。保留「启用规则」和「演练模式」，点击「保存规则」。
4. 打开「模拟测试」，选择「仅测试全局规则」，使用默认示例「合作咨询」并点击「运行模拟」。切换邮件头预设，看看哪些动作会被拦截。

| 邮件头预设 | 上述规则的预期结果 |
| --- | --- |
| 普通来信 | 标题为「【已收到】合作咨询」，称呼为 Alex。如果开启转发，还会显示目标地址 |
| 自动回复 / 群发 | 整封跳过，并显示拦截原因 |
| 转发链 | 仍显示回复预览。示例目标已在转发链中，转发被拦截 |

### 预览、演练和实发的区别

| 操作 | 数据来源 | 发送邮件 | 写入执行日志 |
| --- | --- | --- | --- |
| 预览回复 / 模拟测试 | 表单示例 | 否 | 否 |
| 后台巡检，开启全局或规则演练 | 真实未读邮件 | 否 | 是，记录预览或跳过原因 |
| 后台巡检，两级演练均关闭 | 真实未读邮件 | 通过检查后发送 | 是，按动作记录结果 |

**启用账号会检查 INBOX 中已有和新增的未读邮件。** MailRelay 以只读方式抓取，不改变已读状态，但会在本地记下处理过的邮件。演练、未命中或被跳过的邮件不会在切换实发或修改规则后补发。验证时请发送一封新邮件。

## 接入邮箱与开启实发

1. **准备邮箱。** 在服务商处开启 IMAP 和 SMTP，按要求获取客户端授权码或应用专用密码。支持用户名和密码式认证，无法直接接入仅允许 OAuth 的账号。
2. **测试连接。** 在「邮箱账号 → 添加邮箱」中选择 Gmail、QQ 邮箱、网易 163、腾讯企业邮、阿里企业邮箱，或自定义主机、端口和加密方式。只支持 SSL/TLS 或 STARTTLS，并校验证书。点击「测试连接」分别验证 IMAP 和 SMTP 登录，测试本身不会发信。修改邮箱地址或连接参数时须重填凭据。
3. **用真实来信演练。** 保存并启用测试账号，保持全局演练开启。从另一个邮箱发送主题含「咨询」的新邮件，保持未读，点「立即检查一次」。打开「执行日志」，按账号、结果或关键词筛选。若示例中的两项动作都通过检查，会出现两条演练记录。
4. **核对实发范围。** 将转发目标改为你有权接收这些邮件的地址，或关闭转发。核对未读邮件、账号范围、附件开关，以及其他已启用规则。编辑目标规则，取消勾选「演练模式（Dry-Run）」并保存。
5. **关闭全局演练。** Windows 版在启动器点「切换到实发」并确认，选择会保留到下次启动。源码版和 Docker 版设 `DRY_RUN=false` 并按下文重启服务。只有两级演练都关闭，规则才能真实发送。

想停止发送时，桌面版可点「切换到演练」。也可停用对应规则或账号。「暂停」只暂停定时巡检，仍可手动检查，服务重启后会恢复巡检。已开始处理的邮件可能仍会完成发送。

## 规则与模板

**先分配优先级。** 数字越小越先匹配，同值按规则 ID 升序。只执行第一条命中的启用规则。可以为某个账号单独建规则，或让规则适用于所有账号。所有条件留空会匹配全部通过防循环检查的来信。

| 条件 | 匹配方式 |
| --- | --- |
| 发件人邮箱、主题 | 包含文字或正则表达式，默认忽略大小写。单次正则搜索超时 50 毫秒 |
| 正文 | 每行一个关键词，命中任意一个即可。优先使用纯文本，只有 HTML 时提取文字 |
| 时间段 | 按处理时刻和配置时区判断，含开始、不含结束。例如 `18:00` 至 `09:00` 跨午夜 |

不同条件之间须同时满足。回复和转发可以同时开启。转发始终包含原邮件摘要，可分别选择保留正文和附件。每条规则仅支持一个转发目标，邮箱地址使用单一 ASCII 地址。

### 自定义回复

标题可以写固定文字或插入变量。留空时沿用原主题，缺少 `Re:` 前缀时自动补上。自定义标题不强制添加前缀。回复会尽量保留原邮件的会话引用。

| 变量 | 示例 |
| --- | --- |
| `{{sender_name}}` | Alex |
| `{{sender_email}}` | alex@example.org |
| `{{subject}}` | 合作咨询 |
| `{{received_at}}` | 原邮件 Date 头中的时间，缺失或无效时用当前 UTC |

正文支持加粗、斜体、下划线、列表、链接和分割线。可选择或粘贴本地 PNG、JPEG、GIF，点击图片调整宽度（1 至 640 像素）或移除。单张最多 2 MiB，每条规则最多 8 张，合计 4 MiB。图片以 MIME Content-ID 随信发送，无需外部图床。富文本邮件同时包含纯文本版本。变量按文字插入，粘贴文字时去除外部排版。

### 冷却期与防循环

- **按收件账号和发件人邮箱计时。** 默认 24 小时。假如今天 10 点已自动回复 Alex，明天 10 点前即使他换主题也不会再收到自动回复。其他发件人和转发动作不受此冷却限制。
- **可单独调整。** 在「运行设置」修改默认值，在单条规则里选择跟随默认或指定 1 分钟至 365 天。保存后立即生效。切换规则时按当前规则的间隔和共享的上次回复时间判断。演练不占用发信额度，也不延长冷却。
- **自动拦截。** 自动回信、退信、已配置账号自身的来信、常见系统地址和带退订特征的邮件会被过滤。检查 `Auto-Submitted`、`X-Auto-Response-Suppress`、`Precedence` 等邮件头。转发目标不能是当前账号、原发件人、已识别的原收件人或转发链中的地址。
- **共用发信上限。** 每账号默认每分钟 5 次、每小时 50 次，按滚动窗口计算。一次回复加一次转发计两次。超过上限的动作会跳过并记入日志。

## 源码与 Docker

下载 [源码](https://github.com/liuguowei4/auto-reply-email) 后进入项目根目录，选择一种方式运行。一个数据目录仅运行一个实例和一个 Uvicorn 工作进程。默认均可在 [本机管理台](http://127.0.0.1:8080/) 访问。

### 从源码启动

安装带 `venv` 和 `pip` 的 Python 3.11+。首次启动脚本会创建 `.venv` 并联网安装依赖。后续仅在依赖清单变化时重装。静态网页已随项目分发，无需构建前端。

| 系统 | 启动命令 |
| --- | --- |
| Windows PowerShell | `.\run.bat`，也可双击脚本 |
| Linux / macOS | `sh run.sh` |

按 Ctrl+C 停止。第一次创建虚拟环境前可设置 `PYTHON` 指定解释器，例如 `PYTHON=python3.12 sh run.sh`。已有环境时可直接执行 `.venv\Scripts\python.exe main.py` 或 `.venv/bin/python main.py`。

### Docker Compose

安装 Docker 和 Compose 插件后执行以下命令。

~~~sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f mailrelay
~~~

容器内以非 root 用户运行，监听 8080。Compose 通过 `HOST` 和 `PORT` 映射到宿主机，默认仅限本机访问。数据库和密钥保存在 `mailrelay-data` 卷挂载的 `/app/data`。修改环境变量后重新执行 `docker compose up -d`。使用 `docker compose down` 停止服务，删除卷会丢失数据。

### 环境变量

可选将 [.env.example](.env.example) 复制为 `.env`。源码版优先读取进程环境变量，更改后重启。Windows 免安装版独立管理设置，不读取项目的 `.env`。

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `HOST` / `PORT` | `127.0.0.1` / `8080` | 本地监听地址或 Compose 宿主机端口映射 |
| `DATA_DIR` | `./data` | 源码版数据目录。Compose 使用固定卷 |
| `MASTER_KEY` | 空 | Fernet 密钥，留空时在数据目录自动生成 `master.key` |
| `ADMIN_TOKEN` | 空 | 非本机监听时必须设置的管理令牌 |
| `DRY_RUN` | `true` | 开启后所有规则仅演练 |
| `TIMEZONE` | `Asia/Shanghai` | 规则时段和今日统计的时区 |
| `POLL_INTERVAL` / `MAIL_TIMEOUT` | 30 / 15 | 每轮结束后的等待秒数和邮件连接、读写超时秒数 |
| `BATCH_SIZE` / `MAX_MESSAGE_MB` | 30 / 20 | 每账号每轮最多抓取封数和单封上限（MiB） |
| `COOLDOWN_HOURS` | 24 | 初始回复间隔。依次优先使用单条规则、管理台默认值、环境配置 |
| `MAX_PER_MINUTE` / `MAX_PER_HOUR` | 5 / 50 | 单账号回复与转发共用的滚动上限 |
| `SENDER_WHITELIST` | 空 | 逗号分隔的精确邮箱地址，只豁免系统地址和营销过滤 |

### 数据与备份

- 邮箱密码和授权码以 Fernet 密文保存在 `mailrelay.sqlite3`。规则、图片、地址、主题和演练预览可读，日志不会自动清理。请保护数据目录，不要将 `.env`、数据库、密钥或含真实邮件的日志上传到公开仓库。
- 备份前停止服务，复制完整数据目录，并单独妥善备份密钥。使用 `MASTER_KEY` 时请保存原值。丢失密钥会导致原凭据无法解密。自管密钥可在首次启动前用安装了依赖的 Python 执行 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` 生成。
- 升级前请备份。服务启动时会补齐旧数据库字段。旧版纯文本模板保留原文，编辑正文并保存后可使用富文本。更新后刷新管理台。删除账号会同时清除专属规则、去重与冷却记录，历史日志保留邮箱快照。
- 远程使用请部署源码版或 Docker 版，设置高强度随机 `ADMIN_TOKEN` 并使用 HTTPS 反向代理。代理需保留原始 Host、正确传递协议，并限制可信来源。多人共用电脑也建议启用管理令牌。

## 常见问题

| 现象 | 检查方法 |
| --- | --- |
| 登录失败 | 核对服务商的 IMAP/SMTP 开关、授权码、主机、端口和加密方式。需要 OAuth 的账号暂不支持 |
| 测试成功但没有收到回复 | 查看「执行日志」和两级演练状态。用另一个地址发一封新的普通邮件，并保持未读。已读、已处理或命中冷却的邮件不会补发 |
| 显示已回复但会话标题没变 | 部分客户端以首封标题显示会话。打开单封回复查看实际标题 |
| 日志提示转发被拦截 | 检查目标是否已在发件人、收件人或转发链中。地址别名不会自动合并，邮件头也可能被上游改写 |
| 显示发送失败 | 核对服务商投递记录或收件方情况再决定是否人工补发。SMTP 可能已接收邮件，却未返回确认 |

后台按账号、IMAP `UIDVALIDITY` 和 `UID` 去重。连接中断会在后续轮询时重连。为减少重复发送，程序先记录邮件，再在发送前预占额度。若进程异常退出或 SMTP 结果不确定，已记录邮件不会自动重试，已预占的额度和冷却也会保留。`UIDVALIDITY` 改变时会视为新序列。更换邮箱请新建账号。

## API 与开发

完整字段可查看运行中服务的 [OpenAPI JSON](http://127.0.0.1:8080/api/openapi.json)。若使用其他端口，请替换 URL。启用管理令牌后，请求需携带 `Authorization: Bearer <令牌>`。

| 接口 | 用途 |
| --- | --- |
| `GET /api/overview` | 巡检、今日计数、按小时统计、预设和阈值 |
| `PUT /api/settings/cooldown` | `{"cooldown_minutes":30}` 设置默认冷却，值为 `null` 时恢复环境默认值 |
| `POST /api/worker/{pause,resume,scan}` | 暂停、恢复、排队巡检。重复请求巡检返回 409 |
| `GET/POST /api/accounts`、`GET/PUT/PATCH/DELETE /api/accounts/{id}` | 查询、新增、更新、启停和删除账号 |
| `POST /api/accounts/test` | 验证连接。编辑时可传 `?account_id=1`，未改连接参数可留空密码 |
| `GET/POST /api/rules`、`GET/PUT/PATCH/DELETE /api/rules/{id}` | 管理规则。列表可加 `?summary=true` 省略正文和图片。账号和规则的 PATCH 均接受 `{"enabled":false}` |
| `POST /api/rules/preview`、`POST /api/rules/simulate` | 分别预览草稿和模拟已保存规则，均不发信 |
| `GET /api/logs` | 按 `action`、`account_id`、`search` 筛选，使用 `limit` 和 `offset` 分页 |

在 Bash 中，第一条请求无需保存规则，第二条使用上文的「咨询回执」示例。

~~~sh
curl -sS http://127.0.0.1:8080/api/rules/preview \
  -H 'Content-Type: application/json' \
  -d '{"reply_subject":"【已收到】{{subject}}","reply_format":"html","reply_template":"<b>您好，{{sender_name}}！</b>"}'

curl -sS http://127.0.0.1:8080/api/rules/simulate \
  -H 'Content-Type: application/json' \
  -d '{"sender_email":"alex@example.org","sender_name":"Alex","subject":"合作咨询","headers":{}}'
~~~

模拟响应中 `rule` 为命中规则，`blocked` 为整封拦截原因，`outcomes` 为各项动作结果，`reply_subject`、`reply`、`reply_html` 和 `forward` 为预览。传 `account_id` 可检查该账号的规则和历史额度，省略时仅匹配全局规则。将 `headers` 设为 `{"Auto-Submitted":"auto-replied"}` 可验证拦截。

规则的 `cooldown_minutes` 为整数分钟或 `null`（跟随默认）。`reply_subject` 为单行，最多 300 字符。`reply_format` 允许 `text` 和 `html`。`reply_template` 中内嵌图片使用 `data:image/png;base64,...` 等地址，图片外的 HTML 和文本合计最多 64 KiB。

### 代码结构与测试

~~~text
desktop.py    Windows 桌面启动器
main.py       FastAPI 应用、访问控制和后台任务生命周期
config/       环境变量、服务商预设、Fernet 密钥
storage/      SQLite 表结构、迁移和事务
mailer/       标准库 IMAP / SMTP、MIME 解析和富文本处理
engine/       轮询、防循环、规则匹配和动作执行
api/          账号、规则、模拟、日志和设置
static/       原生 JavaScript、Tailwind CSS 和 Lucide 图标
tests/        离线单元和集成测试
~~~

在源码版虚拟环境下运行以下命令。Windows 请将 `.venv/bin/python` 替换为 `.venv\Scripts\python.exe`。测试使用临时 SQLite、模拟邮件服务和进程内 ASGI 请求，无需邮箱凭据。

~~~sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m unittest tests.test_worker tests.test_mailer -v
~~~

仅在修改 Tailwind 类名或新增图标时需要重新生成静态资源。按需调整 [图标清单](scripts/assets.cjs) 后执行以下命令。

~~~sh
npm install --prefix .tools --no-save --ignore-scripts tailwindcss@3.4.17 lucide@0.468.0
node scripts/assets.cjs
~~~

### 打包 Windows 免安装版

仅自行打包时需要这一步。在 Windows x64 上安装完整的 64 位 CPython 3.12，包含 Tcl/Tk 和 Python 启动器 `py`。打开项目根目录下的 PowerShell，创建独立的构建环境并运行打包脚本。

~~~powershell
py -3.12 -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv-build\Scripts\python.exe scripts\build_windows.py
~~~

[打包脚本](scripts/build_windows.py) 生成 `dist\MailRelay-Windows-x64.exe` 后，会自动以 `--smoke-test` 参数运行它。测试在临时目录中离线检查启动器、管理台资源和默认演练模式。通过后，脚本会将 SHA-256 校验值写入 `dist\SHA256SUMS.txt`。

## 许可证

[MIT](LICENSE) · [Tailwind CSS 许可](static/LICENSE-tailwindcss.txt) · [Lucide 许可](static/LICENSE-lucide.txt)
