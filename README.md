<div align="center">
  <img src="static/logo.svg" alt="" width="64" height="64">
  <h1>MailRelay</h1>
  <p><strong>自托管的邮箱自动回复与转发工具</strong></p>
  <p>Self-hosted email auto-replies and forwarding over IMAP and SMTP.<br>Preview rules before sending. Run on Windows, from source, or with Docker.</p>
  <p><strong>简体中文</strong> · <a href="README.en.md">English</a> · <a href="https://github.com/liuguowei4/MailRelay/releases/latest">版本下载 / Releases</a> · <a href="RELEASE_NOTES.md">v1.3.0 更新说明</a> · <a href="LICENSE">MIT</a></p>
</div>

MailRelay 定时检查一个或多个邮箱的未读来信，按规则自动回复、转发，或同时执行两项操作。你可以用它给旧邮箱的来信发送地址变更通知，在非工作时间告知预计回复时间，或把特定主题的邮件转给同事。管理台、规则和处理记录都在你自己的电脑或服务器上。

**[下载 Windows x64 免安装版](https://github.com/liuguowei4/MailRelay/releases/latest/download/MailRelay-Windows-x64.exe)** · [先模拟一封来信](#先模拟一封来信) · [接入邮箱](#接入邮箱与开启实发) · [规则与模板](#规则与模板) · [防护管理](#防护管理) · [统计与日志](#数据统计与执行日志) · [备份与升级](#备份与升级) · [源码与 Docker](#源码与-docker) · [常见问题](#常见问题) · [API 与开发](#api-与开发)

## Windows 免安装版

1. 在 [Releases](https://github.com/liuguowei4/MailRelay/releases/latest) 中下载 **`MailRelay-Windows-x64.exe`**，双击启动。无需安装 Python、Node.js 或 Docker，也不用新建 `.env`。`Source code` 压缩包供开发者使用。
2. 默认浏览器会打开管理台。地址通常是 [http://127.0.0.1:8080](http://127.0.0.1:8080/)。若端口已被占用，启动器会另选可用端口。请以窗口显示的地址为准，也可以点「打开管理台」。
3. **关窗后默认在系统托盘继续巡检。** 电脑需要保持唤醒并联网。双击托盘图标打开管理台，右键可选「显示启动器」「暂停检查」「恢复检查」或「退出」。要完全停止，请选「退出」或点启动器的「退出程序」。若托盘不可用，启动器会提示关窗将停止巡检。

**登录自启**默认关闭。先将 EXE 放到固定位置，再在启动器勾选「登录 Windows 时启动」。当前 Windows 用户下次登录时，程序会以 `--tray` 静默启动，沿用上次的演练或实发模式。移动或删除 EXE 前请取消勾选。

**托盘提醒**按邮箱触发。巡检时认证失败会立即提醒，其他巡检异常连续三次后提醒一次。同类故障不会反复提醒，巡检恢复成功后重新计数。请在「邮箱账号」和「执行日志」中查看详情。

Windows 版是未签名的单文件程序。请从本项目的发布页下载，可在运行前用 PowerShell 的 `Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256` 与同一版本的 `SHA256SUMS.txt` 核对。桌面版数据保存在 `%LOCALAPPDATA%\MailRelay\`，独立于源码版和 Docker 版。请在可信的个人电脑上使用。

## 先模拟一封来信

管理台默认使用简体中文。点击右上角设置齿轮旁的**语言图标**，选择「简体中文」或「English」。浏览器会为当前站点记住选择。切换仅影响界面和内置示例，已保存的模板、邮件和其他数据保持原样。

不需要邮箱密码。首次启动默认开启全局演练，新规则也默认开启演练。

1. 打开「规则配置 → 新建规则」。名称填「咨询回执」，适用范围选「全部邮箱」，在「匹配条件 → 主题包含」中填 `咨询`。
2. 勾选「自动回复」，打开「模板库」，选择「内置模板 · 简体中文」下的「收件确认」，点击「使用模板」。如已有草稿，请先核对替换提示。点「预览回复」检查标题与排版。
3. 可选勾选「自动转发」，目标填 `team@example.org`。保留「启用规则」和「演练模式」，点击「保存规则」。
4. 打开「模拟测试」，选择「仅测试全局规则」，使用默认示例「合作咨询」并点击「运行模拟」。切换邮件头预设，看看哪些动作会被拦截。

| 邮件头预设 | 上述规则的预期结果 |
| --- | --- |
| 普通来信 | 标题为「已收到您的邮件 · 合作咨询」，称呼为 Alex。如果开启转发，还会显示目标地址 |
| 自动回复 / 群发 | 整封跳过，并显示拦截原因 |
| 转发链 | 仍显示回复预览。示例目标已在转发链中，转发被拦截 |

### 预览、演练和实发的区别

| 操作 | 数据来源 | 发送邮件 | 写入执行日志 |
| --- | --- | --- | --- |
| 预览回复 / 模拟测试 | 表单示例 | 否 | 否 |
| 后台巡检，开启全局或规则演练 | 真实未读邮件 | 否 | 是，记录预览或跳过原因 |
| 后台巡检，两级演练均关闭 | 真实未读邮件 | 通过检查后发送 | 是，按动作记录结果 |

**新邮箱默认仅处理首次成功同步后到达的未读邮件。** 首次同步会跳过 INBOX 中已有的邮件。取消勾选「仅处理新邮件（推荐）」后，历史未读中尚未处理的邮件也会进入巡检，实发时可能批量发信。升级时已有账号保留原收信范围。

MailRelay 只读抓取邮件，保留已读状态。已记录为演练、未命中或跳过的邮件，不会因切换实发、扩大范围或修改规则而补发。

## 接入邮箱与开启实发

1. **准备邮箱。** 在服务商处开启 IMAP 和 SMTP，按要求获取客户端授权码或应用专用密码。支持用户名和密码式认证，无法直接接入仅允许 OAuth 的账号。
2. **测试连接。** 在「邮箱账号 → 添加邮箱」中选择 Gmail、QQ 邮箱、网易 163、腾讯企业邮、阿里企业邮箱，或自定义主机、端口和加密方式。只支持 SSL/TLS 或 STARTTLS，并校验证书。点击「测试连接」分别验证 IMAP 和 SMTP 登录，测试本身不会发信。修改邮箱地址或连接参数时须重填凭据。
3. **先完成同步。** 保持全局演练和「仅处理新邮件（推荐）」开启，启用账号并点「保存邮箱」。点「立即检查一次」，等账号从「仅新邮件 · 等待首次同步」变为「仅新邮件」。测试连接成功并不代表已同步。
4. **用真实来信演练。** 从另一个邮箱发送主题含「咨询」的新邮件，保持未读，再点「立即检查一次」。打开「数据统计」，点击「演练」卡片查看执行日志。若两项动作都通过检查，应能找到这封邮件的两条演练记录。点击记录核对回复预览和转发目标。
5. **核对实发范围。** 将转发目标改为有权接收这些邮件的地址，或关闭转发。检查回复内容、账号范围、生效时间、发件人名单、附件和其他启用的规则，取消目标规则的「演练模式（Dry-Run）」并保存。

### 关闭全局演练

只有全局和规则两级演练都关闭后，才会真实发送。

**源码与 Docker 用户**在 `.env` 中设 `DRY_RUN=false` 并按下文重启服务。各账号原有的收信范围和同步起点保持不变。

**Windows 免安装版用户**在启动器点「切换到实发」。「实发前检查」列出已启用的邮箱和规则数、可实发的回复与转发规则数，以及上次巡检时尚未处理的未读邮件估计数。此数包含历史未读，有邮箱缺少统计时只显示下限。实际发送量取决于规则和防循环检查。

所选范围会覆盖**所有现有邮箱，包括停用的邮箱**的收信设置，重启后保留。两种选项都保留已有的去重记录。

| 实发前检查中的选项 | 确认后的行为 |
| --- | --- |
| 仅处理下次成功同步后到达的新邮件（推荐，默认） | 每个邮箱重新确定起点。确认后先巡检，等该邮箱同步成功，再发一封新的未读邮件测试 |
| 也处理尚未处理的历史未读邮件 | 下次巡检即可处理积压邮件，可能批量发送。选择前请核对收件箱 |

选好后勾选「我已核对回复内容和转发目标」，点击「确认实发」。

想停止发送时，桌面版可点「切换到演练」。也可停用对应规则或账号。「暂停」只暂停定时巡检，仍可手动检查，服务重启后会恢复巡检。已开始处理的邮件可能仍会完成发送。

## 规则与模板

**先分配优先级。** 数字越小越先匹配，同值按规则 ID 升序。只执行第一条命中的启用规则。可以为某个账号单独建规则，或让规则适用于所有账号。所有条件留空会匹配全部通过防循环检查的来信。

| 条件 | 匹配方式 |
| --- | --- |
| 发件人邮箱、主题 | 包含文字或正则表达式，默认忽略大小写。单次正则搜索超时 50 毫秒 |
| 正文 | 每行一个关键词，命中任意一个即可。优先使用纯文本，只有 HTML 时提取文字 |
| 生效时间 | 日期、星期和时段均按处理邮件时的配置时区判断，默认 `Asia/Shanghai` |

不同条件之间须同时满足。回复和转发可以同时开启。转发始终包含原邮件摘要，可分别选择保留正文和附件。每条规则仅支持一个转发目标，邮箱地址使用单一 ASCII 地址。

### 生效时间

编辑规则时，展开「匹配条件」下方的「生效时间」。留空时每天全天有效。巡检会按当时的时间判断是否匹配，已检查的来信不会留到下个时段再处理。

- **日期**包含首尾两天，可只填开始或结束日期。**星期**可逐日勾选，也可选择「每天」「周一至周五」或「周末」。周一至周五不排除法定节假日。
- **时段**需要同时填写开始和结束时间，含开始、不含结束。跨午夜按开始当天计算。比如只选周五，时段设为 `18:00` 到 `09:00`，周六早上 `08:59` 仍在范围内，`09:00` 就已结束。即使周五是结束日期，这段时间也完整保留。

保存规则后，在「模拟测试 → 模拟时间（可选）」按界面所示时区分别测试上述两个时刻。留空使用当前时间。指定时间仅影响规则匹配和预览中的 `{{received_at}}`，冷却和发信额度仍按实际时间检查。

### 模板库

1. 新建或编辑规则，打开「自动回复 → 模板库」。简体中文和英文各有四个内置模板，适用于收件确认、非工作时间、休假通知和邮箱变更。两种语言都能直接选用。使用「邮箱变更」时须填写新地址。
2. 预览后点「使用模板」，按需调整标题、正文和图片，再点「保存规则」。模板只复制回复内容。账号、条件、转发目标、冷却期和演练开关保持原样。使用休假或非工作时间模板时，记得另行设置生效时间。
3. 点「另存为模板」，输入唯一名称，便可在其他规则复用。打开「模板库 → 我的模板」可重命名、删除，或选「用草稿更新」覆盖模板内容。已经保存的规则各自保留独立副本。

### 自定义回复

标题可以写固定文字或插入变量。留空时沿用原主题，缺少 `Re:` 前缀时自动补上。自定义标题不强制添加前缀。回复会尽量保留原邮件的会话引用。

| 变量 | 示例 |
| --- | --- |
| `{{sender_name}}` | Alex |
| `{{sender_email}}` | alex@example.org |
| `{{subject}}` | 合作咨询 |
| `{{received_at}}` | 原邮件 Date 头中的时间，缺失或无效时用当前 UTC |

正文支持加粗、斜体、下划线、列表、链接和分割线。可选择或粘贴本地 PNG、JPEG、GIF，点击图片调整宽度（1 至 640 像素）或移除。单张最多 2 MiB，每条回复或模板最多 8 张，合计 4 MiB。图片以 MIME Content-ID 随信发送，无需外部图床。富文本邮件同时包含纯文本版本。变量按文字插入，粘贴文字时去除外部排版。

## 防护管理

### 发件人黑白名单

打开「防护管理」，在对应名单点「添加」，输入完整邮箱（如 `alex@example.org`）或 `@example.org`。名单对所有收件账号生效，忽略大小写。域名只匹配该域，`@example.org` 不包含 `@sales.example.org`。移除条目前请核对影响范围。

- **黑名单**同时拦截自动回复和转发。若地址与域名分别命中不同名单，黑名单优先。相同条目只能添加一次。
- **白名单**仅豁免系统地址和营销过滤。自身邮箱、自动回复邮件头、退信、转发环路、冷却和频率限制仍会拦截。环境变量 `SENDER_WHITELIST` 中的地址只读，需修改配置并重启。

可在「模拟测试」中用名单内的地址试一封普通来信，再换成自动回复邮件头预设，核对拦截原因。模拟也使用当前名单。

### 冷却期与防循环

- **按收件账号和发件人邮箱计时。** 默认 24 小时。假如今天 10 点已自动回复 Alex，明天 10 点前即使他换主题也不会再收到自动回复。其他发件人和转发动作不受此冷却限制。
- **可单独调整。** 在「运行设置」修改默认值，在单条规则里选择跟随默认或指定 1 分钟至 365 天。保存后立即生效。切换规则时按当前规则的间隔和共享的上次回复时间判断。演练不占用发信额度，也不延长冷却。
- **查看和解除。** 在「防护管理 → 生效中的冷却」按收件邮箱或发件人筛选。选择回复规则后，列表会按这条规则的邮箱范围和冷却期重新计算剩余时间。上次回复时间由所有规则共享，也包含投递结果未确认的尝试。点「解除」并确认后，会清除此邮箱对该发件人的共享记录。旧邮件不会补发，发信额度也不会重置。
- **自动拦截。** 自动回信、退信、已配置账号自身的来信、常见系统地址和带退订特征的邮件会被过滤。检查 `Auto-Submitted`、`X-Auto-Response-Suppress`、`Precedence` 等邮件头。转发目标不能是当前账号、原发件人、已识别的原收件人或转发链中的地址。
- **共用发信上限。** 每账号默认每分钟 5 次、每小时 50 次，按滚动窗口计算。一次回复加一次转发计两次。超过上限的动作会跳过并记入日志。

## 数据统计与执行日志

### 从统计查到单条记录

1. 打开「数据统计」，选择近 7、30、90 天或自定日期（含首尾，最多 90 天），可限定收件邮箱。「每日趋势」可切换全部结果或单独查看回复、转发、演练、跳过和失败。下方列出规则、发件人、收件邮箱、跳过原因和失败原因各自的前五名。
2. 点击数字、日期或排行，进入已带相应筛选条件的「执行日志」。也可按日期、结果、收件邮箱、完整规则名和完整发件人地址组合筛选，或用关键词搜索地址、主题、规则和详情。修改文本或日期后点「查询」。每页显示 25 条，点击记录查看或复制详情。
3. 例如，点击「跳过原因」中的「自动回复冷却期」，再输入发件人地址并查询，即可核对该发件人每次被拦截时的剩余冷却时间。

**如何计数。** 日期按服务的 `TIMEZONE` 划分自然日，使用日志写入时间。统计按日志条数计数，一封邮件同时回复和转发计两条，巡检连接失败等故障也会计入。顶部今日回复和转发数只计成功实发。真实来信的演练会写日志，模拟测试和模板预览不会。排行沿用处理时的规则名和邮箱地址，同名规则合并统计，改名后历史条目保留原名。

### 导出 CSV

在「执行日志」中先查询，再点「导出 CSV」。导出包含下载时符合条件的**所有页**。

- **隐私版（推荐）**只保留时间、结果和本次导出的收件邮箱、发件人、规则替代编号（如 `M1`、`S1`、`R1`），省略主题和详情。
- **完整版**包含真实邮箱地址、规则名、邮件主题和原始详情，可能包含演练回复正文。管理台须勾选确认后才能下载。请妥善保管文件。
- CSV 使用带 BOM 的 UTF-8 编码。对首个有效字符为 `=`、`+`、`-`、`@` 或其全角形式的值，程序会在开头添加单引号，降低表格软件将其作为公式执行的风险。每次最多 **50,000 条、32 MiB**，超过任一限制会拒绝导出，请缩小日期范围后分批下载。

### 日志保留

**自动清理默认关闭。清理适用于所有邮箱，忽略当前筛选条件，删除后无法撤销。** 先导出需要保存的日志，再打开「执行日志 → 日志保留」。

1. 选择「仅清理这一次」或「设置自动清理」，填写保留天数（7 至 3650 天，含今天）。例如保留 7 天会留下今天和之前 6 个自然日的记录。
2. 点「预览清理」，核对时区、截止日期和将删除的条数。预览不会删除数据。确认后立即清理，统计随之更新。邮件、去重记录、冷却期和发信额度不受影响。
3. 一次性清理保留原有自动清理设置。启用自动清理后，后续每天首次巡检时执行清理，可在同一窗口点「关闭自动清理」。

## 备份与升级

### 加密导出与恢复

**备份包含邮箱密码或授权码。任何能管理此实例的人都可以自选口令导出凭据。** 免安装版只适合可信的个人电脑。共享或远程环境请使用源码版或 Docker，配置高强度随机 `ADMIN_TOKEN` 和 HTTPS 反向代理，限制访问来源。

1. 打开右上角「运行设置 → 配置备份 → 加密导出」。输入并确认独立的 12–256 字符口令，点击「下载备份」。请分开保管 `.mrb` 文件与口令，遗忘口令后无法解密。
2. 目标实例须**没有邮箱、规则、个人模板和管理台名单条目**。内置模板和环境变量白名单不影响恢复。在「运行设置 → 配置备份 → 恢复备份」选择可信的 `.mrb` 文件，输入原备份口令，点「确认恢复」。支持 v1.1.0 和 v1.2.0 备份。每个文件最多 16 MiB，上述四类各最多 5,000 条。
3. 恢复会更新默认冷却期，凭据用目标实例的密钥重新加密。所有邮箱均停用并设为「仅新邮件」，所有规则强制开启演练。核对规则、时区、模板、名单、转发地址和全局模式后，再逐个启用邮箱，等待首次同步并测试。

`.mrb` 使用独立口令和 AES-256-GCM 加密，包含邮箱配置与凭据、规则及生效时间、个人模板、内嵌图片、管理台黑白名单和默认冷却期。邮件、执行日志、日志保留设置、去重和冷却记录、同步进度、主密钥和环境变量（包括 `SENDER_WHITELIST`）不随文件迁移。换机前请停止旧实例，避免两边同时处理邮件。

### 升级至 v1.3.0

先阅读 [更新说明](RELEASE_NOTES.md)。**原有实发设置会保留。** 如需先检查配置，升级前请切换到演练。退出旧版或停止服务，备份完整数据目录或卷，并单独保存密钥。

**不要同时运行新旧版本，也不要用旧版打开升级后的数据库。** v1.1.0 及更早版本会忽略日期、星期等限制，可能误发。若需回退，先退出新版，再恢复升级前的完整数据和密钥。恢复旧副本会丢失备份后的处理记录，请先用演练模式核对未读邮件。

| 部署方式 | 更新步骤 |
| --- | --- |
| Windows 免安装版 | 保留 `%LOCALAPPDATA%\MailRelay\`，在原路径替换 EXE 并用同一 Windows 用户启动 |
| 源码 | 保留 `.env` 和数据目录，更新代码后重新运行启动脚本 |
| Docker | 保留原 Compose 项目名和数据卷，更新代码后执行 `docker compose up -d --build`。若更换了目录，可用 `docker compose -p 原项目名 up -d --build` 指向原项目 |

启动时程序会自动更新数据库，无需导入 `.mrb`。从 v1.2.0 升级会保留规则生效时间、名单和历史日志，自动清理默认关闭。刷新管理台，在「运行设置 → 配置备份」核对版本，检查每个账号的收信范围和规则演练状态。

## 源码与 Docker

下载 [源码](https://github.com/liuguowei4/MailRelay) 后进入项目根目录，选择一种方式运行。一个数据目录仅运行一个实例和一个 Uvicorn 工作进程。默认均可在 [本机管理台](http://127.0.0.1:8080/) 访问。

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
| `TIMEZONE` | `Asia/Shanghai` | 规则生效时间、模拟测试、统计、日志筛选、导出和清理的时区 |
| `POLL_INTERVAL` / `MAIL_TIMEOUT` | 30 / 15 | 每轮结束后的等待秒数和邮件连接、读写超时秒数 |
| `BATCH_SIZE` / `MAX_MESSAGE_MB` | 30 / 20 | 每账号每轮最多抓取封数和单封上限（MiB） |
| `COOLDOWN_HOURS` | 24 | 初始回复间隔。依次优先使用单条规则、管理台默认值、环境配置 |
| `MAX_PER_MINUTE` / `MAX_PER_HOUR` | 5 / 50 | 单账号回复与转发共用的滚动上限 |
| `SENDER_WHITELIST` | 空 | 逗号分隔的精确邮箱地址，只豁免系统地址和营销过滤 |

### 本地数据与密钥

- 邮箱密码和授权码以 Fernet 密文保存在 `mailrelay.sqlite3`。规则、模板、名单、图片、地址、主题和演练预览可读，日志默认长期保留。请保护数据目录，不要将 `.env`、数据库、密钥或含真实邮件的日志和 CSV上传到公开仓库。
- 备份前停止服务，复制完整数据目录，并单独妥善备份密钥。使用 `MASTER_KEY` 时请保存原值。丢失密钥会导致原凭据无法解密。自管密钥可在首次启动前用安装了依赖的 Python 执行 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` 生成。
- 旧版纯文本模板保留原文，编辑正文并保存后可使用富文本。删除账号会同时清除专属规则、去重与冷却记录，历史日志保留邮箱快照。
- 使用 HTTPS 反向代理时，代理需保留原始 Host、正确传递协议，并限制可信来源。

## 常见问题

| 现象 | 检查方法 |
| --- | --- |
| 登录失败 | 核对服务商的 IMAP/SMTP 开关、授权码、主机、端口和加密方式。需要 OAuth 的账号暂不支持 |
| 测试成功但没有收到回复 | 查看「执行日志」和两级演练状态。在「模拟测试」核对生效时间和时区，在「防护管理」检查名单和冷却。等「等待首次同步」消失后，用另一个地址发一封新的普通邮件并保持未读。已处理或命中冷却的邮件不会补发 |
| 显示已回复但会话标题没变 | 部分客户端以首封标题显示会话。打开单封回复查看实际标题 |
| 日志提示转发被拦截 | 检查目标是否已在发件人、收件人或转发链中。地址别名不会自动合并，邮件头也可能被上游改写 |
| 显示发送失败 | 核对服务商投递记录或收件方情况再决定是否人工补发。SMTP 可能已接收邮件，却未返回确认 |

后台按账号、IMAP `UIDVALIDITY` 和 `UID` 去重。连接中断会在后续轮询时重连。为减少重复发送，程序先记录邮件，再在发送前预占额度。若进程异常退出或 SMTP 结果不确定，已记录邮件不会自动重试，已预占的额度和冷却也会保留。`UIDVALIDITY` 改变时会视为新序列。更换邮箱请新建账号。

## API 与开发

完整字段可查看运行中服务的 [OpenAPI JSON](http://127.0.0.1:8080/api/openapi.json)。若使用其他端口，请替换 URL。启用管理令牌后，请求需携带 `Authorization: Bearer <令牌>`。

| 接口 | 用途 |
| --- | --- |
| `GET /api/overview` | 版本 `version`、可用功能 `features`、桌面模式 `desktop`、全局演练 `dry_run`、服务日期 `today` 和时区 `timezone`、巡检、统计、预设和阈值 |
| `PUT /api/settings/cooldown` | `{"cooldown_minutes":30}` 设置默认冷却，值为 `null` 时恢复环境默认值 |
| `POST /api/settings/backup/export` | JSON 仅传 `passphrase`，响应是加密的 `.mrb` 文件 |
| `POST /api/settings/backup/import` | 传 `passphrase` 和 `backup`（文件完整文本）。返回 `accounts`、`rules` 数量。只要个人模板或名单有一项非空，还会返回 `templates`、`senders` 两项数量。目标已有上述配置时返回 409 |
| `POST /api/worker/{pause,resume,scan}` | 暂停、恢复、排队巡检。重复请求巡检返回 409 |
| `GET/POST /api/accounts`、`GET/PUT/PATCH/DELETE /api/accounts/{id}` | 查询、新增、更新、启停和删除账号 |
| `POST /api/accounts/test` | 验证连接。编辑时可传 `?account_id=1`，未改连接参数可留空密码 |
| `GET/POST /api/rules`、`GET/PUT/PATCH/DELETE /api/rules/{id}` | 管理规则。列表可加 `?summary=true` 省略正文和图片。账号和规则的 PATCH 均接受 `{"enabled":false}` |
| `POST /api/rules/preview`、`POST /api/rules/simulate` | 分别预览草稿和模拟已保存规则，均不发信。预览可传 `?lang=en` 使用英文示例，默认 `zh-CN` |
| `GET/POST /api/templates`、`GET/PUT/DELETE /api/templates/{id}` | 管理个人模板。写入 `name`、`reply_subject`、`reply_format`、`reply_template`。列表加 `?summary=true` 可省略正文和图片 |
| `GET/POST /api/senders`、`DELETE /api/senders/{id}` | 查询管理台名单 `entries` 和只读环境名单 `environment`。添加时传 `{"kind":"block","pattern":"@example.org"}`，白名单用 `allow` |
| `GET /api/cooldowns` | 按 `account_id`、`rule_id`、`search` 筛选，支持 `limit`、`offset`。返回 `entries`、`total`、`cooldown_minutes`，每行含 `remaining_seconds` |
| `POST /api/cooldowns/clear` | 原样传入查询行的 `account_id`、`sender` 和 `last_reply_at` 三个字段。成功返回 204，记录变动时返回 409，请重新核对 |
| `GET /api/reports` | 可传 `account_id` 和 `days`（1–90，默认 7），或用 `date_start`、`date_end` 指定时段。返回 `totals`、逐日补零的 `daily` 及 `rules`、`senders`、`accounts`、`skipped`、`failed` 排行 |
| `GET /api/logs`、`GET /api/logs/page` | 前者返回数组，后者返回 `entries` 和 `total`。均支持 `limit`（1–200，分别默认 50、25）与 `offset`（默认 0） |
| `GET /api/logs/export` | 导出全部匹配记录。默认 `mode=private&lang=zh-CN`，可选 `mode=full`、`lang=en`。超限返回 413 |
| `GET /api/logs/retention` | 返回保留天数 `days`（`null` 表示关闭自动清理）和版本号 `revision` |
| `POST /api/logs/retention/preview` | 传 `{"mode":"once","days":30}`，自动清理用 `automatic`。核对返回的 `cutoff_date`、`timezone`、`count` 并保留 `token` |
| `POST /api/logs/retention/apply` | 传原 `mode`、`days`、预览的 `token` 和 `"confirm": true`。返回 `deleted`、`days`、`revision`。预览失效返回 409，需重新预览 |
| `POST /api/logs/retention/disable` | 传最新的 `revision` 关闭自动清理，版本不符返回 409 |

日志查询与导出共用筛选字段 `action`、`account_id`、`rule_name`、`sender`、`search`、`date_start`、`date_end`、`account_email`（历史邮箱）、`reason_group`（原因排行中的原始 `name`）。`action` 可选 `replied`、`forwarded`、`dry_run`、`skipped`、`failed`。日期使用 `YYYY-MM-DD`，含首尾。

新建邮箱时 `new_only` 默认 `true`，PUT 省略时保留原值。账号响应中的 `baseline_ready` 表示仅新邮件模式已确定同步起点。`pending_unread` 是上次巡检后尚未处理的未读数（含历史未读），未知时为 `null`。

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

规则的 `date_start` 和 `date_end` 使用 `YYYY-MM-DD`，空字符串表示该端不限。`weekdays` 是不重复的整数数组（周一为 1，周日为 7），`[]` 表示每天。PUT 省略这三个字段中的任意一个会保留该字段原值。`time_start` 和 `time_end` 均使用 `HH:mm`，全天时两项均留空。

模拟请求可加 `"simulated_at":"2027-01-02T08:59"`，使用配置时区的本地时间，精确到分钟，不附带时区偏移。夏令时切换时，不存在的时间返回 422，重复的时间取第一次。响应中的 `sender_policy` 为管理台名单匹配结果（`block`、`allow` 或空字符串），实际处理以 `blocked` 和 `outcomes` 为准。

规则的 `cooldown_minutes` 为整数分钟或 `null`（跟随默认）。`reply_subject` 为单行，最多 300 字符。`reply_format` 允许 `text` 和 `html`。`reply_template` 中内嵌图片使用 `data:image/png;base64,...` 等地址，图片外的 HTML 和文本合计最多 64 KiB。

### 代码结构与测试

~~~text
desktop.py    Windows 桌面进程与本地服务
desktop_ui.py 启动器、实发前检查和故障提醒
windows_tray.py  系统托盘和登录自启
main.py       FastAPI 应用、访问控制和后台任务生命周期
config/       环境变量、服务商预设、Fernet 密钥
storage/      SQLite 表结构、迁移和事务
mailer/       标准库 IMAP / SMTP、MIME 解析和富文本处理
engine/       轮询、防循环、规则匹配和动作执行
api/          账号、规则、模板、名单、冷却、模拟、统计、日志查询与导出、日志保留和设置
static/       原生 JavaScript、Tailwind CSS 和 Lucide 图标
tests/        离线单元和集成测试
~~~

在源码版虚拟环境下运行以下命令。Windows 请将 `.venv/bin/python` 替换为 `.venv\Scripts\python.exe`。测试使用临时 SQLite、模拟邮件服务和进程内 ASGI 请求，无需邮箱凭据。

~~~sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m unittest tests.test_worker tests.test_mailer -v
.venv/bin/python -m unittest tests.test_schedule tests.test_backups -v
.venv/bin/python -m unittest tests.test_activity tests.test_retention -v
~~~

可选用 Node.js 24 运行管理台的离线测试，无需安装 npm 依赖。

~~~sh
node --test tests/*.test.cjs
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
