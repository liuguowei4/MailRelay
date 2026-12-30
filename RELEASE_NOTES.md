# MailRelay v1.4.0

**[下载 Windows x64 免安装版 · Download for Windows x64](https://github.com/liuguowei4/MailRelay/releases/download/v1.4.0/MailRelay-Windows-x64.exe)**

[简体中文指南](https://github.com/liuguowei4/MailRelay/blob/v1.4.0/README.md) · [English guide](https://github.com/liuguowei4/MailRelay/blob/v1.4.0/README.en.md) · [SHA-256](https://github.com/liuguowei4/MailRelay/releases/download/v1.4.0/SHA256SUMS.txt)

## 简体中文

在手机上先读了邮件，也希望 MailRelay 照常处理？现在可以在「邮箱账号 → 编辑邮箱」保留「仅处理新邮件」，再勾选「同时处理已读的新邮件」。等下一次成功同步后再发送测试邮件。Windows 版仍可双击启动，无需安装 Python，新安装默认开启演练。

### 本次更新

- **新邮件收取**可按邮箱选择是否包含已读邮件。每次开启时会跳过下次成功同步时已存在的邮件，避免重放历史来信。新来信需留在收件箱内。
- **失败处理中心**区分明确未发送、投递结果未知、已重试和其他失败。可单独重试失败的回复或转发，已成功的动作不会再次执行。
- **异常与恢复提醒**分别跟踪收信和发信。登录或发信失败时立即提醒，其他收信巡检异常连续三次后提醒。管理台和 Windows 托盘均支持恢复通知。
- **规则冲突提示**在保存或启用规则前标出完全覆盖和可能重叠，考虑邮箱、优先级、日期与跨夜时段。可取消修改或确认继续，仍只执行第一条匹配的规则。
- **多邮箱并行巡检**默认每轮最多同时检查 3 个邮箱。源码和 Docker 可用 `SCAN_WORKERS` 设置为 1 至 8。单个邮箱内仍按顺序处理。
- **检查更新**位于「运行设置 → 版本更新」。可手动查看最新正式版、摘要和下载入口。每日自动检查默认关闭，由当前浏览器在管理台打开时触发。仅查询 GitHub 公开版本信息，不上传邮件或配置，不自动安装。

### 安全重试

从「执行日志 → 失败处理中心」进入。**确认重试会真实发信，即使定时巡检处于暂停状态。** 仅新版中明确未发送的动作可申请重试。程序会从原收件箱重新读取邮件，核对内容、规则和目标地址，并重新检查实发模式、防循环、冷却和发信额度。投递结果未知时请向邮件服务商核对，系统不提供重试。清理日志会移除对应重试入口。

### 从 v1.3.0 升级

1. 原有实发模式、收信范围和日志设置会保留，包含已读邮件的选项默认关闭。如需先检查，请在升级前切换到演练。
2. 从托盘退出旧版或停止服务。备份完整数据目录及密钥，`.mrb` 配置备份不包含日志、重试记录或同步进度。
3. 替换 EXE、更新源码或重建 Docker 镜像。Windows 版沿用同一用户的 `%LOCALAPPDATA%\MailRelay`。不要同时运行两个实例。

Windows 程序未签名，系统可能提示未知发布者。可用文末命令核对本页的 SHA-256 校验文件。

## English

Want MailRelay to process a message even after you open it on your phone? Edit the mailbox in **Accounts**, keep **New mail only** selected and enable **Include new messages already marked as read**. Wait for the next successful sync before sending a test message. The Windows app runs without a Python installation. New installations start in dry run.

### What's new

- **Inbox coverage** now includes an optional per-mailbox setting for read messages. Each time you enable it, the next successful sync skips existing mail. New arrivals must remain in the inbox until checked.
- **Failure center** separates unsent, uncertain, retried and other failures. Retry the failed reply or forward without repeating a successful action.
- **Alerts and recovery** track incoming and outgoing mail separately. Get notified of sign-in or sending errors immediately and other inbox errors after three consecutive failed checks. The dashboard and Windows tray also report recovery.
- **Rule conflict warnings** flag full coverage and possible overlaps before you save or enable a rule. Checks account for mailbox scope, priority, dates and overnight schedules. Review the warning and cancel or continue. Only the first match runs.
- **Parallel mailbox checks** handle up to three accounts at once by default. Set `SCAN_WORKERS` from 1 to 8 for source or Docker deployments. Each mailbox still processes messages in sequence.
- **Software updates** in Settings shows the latest stable version, release highlights and download links. Optional daily checks are off by default and run while the dashboard is open in the browser where you opted in. Only public GitHub release information is requested. Mail and settings stay local. Installation is manual.

### Retrying safely

Open **Logs → Failure center**. **Confirming a retry sends real mail even when scheduled checks are paused.** Only actions confirmed unsent by this version are eligible. MailRelay fetches the original message from the inbox again, verifies its contents, rule and recipient, and rechecks live mode, loop protection, cooldowns and sending limits. If delivery is uncertain, check with your provider. Retries are disabled for those entries. Deleting logs removes the associated retry options.

### Upgrading from v1.3.0

1. Existing live sending, inbox scope and retention settings carry over. Processing read messages is off by default. Switch to dry run before upgrading if you want to review settings first.
2. Quit from the tray or stop the service. Back up the full data directory and key. A `.mrb` backup excludes logs, retry records and sync progress.
3. Replace the EXE, update the source or rebuild the Docker image. Windows reuses `%LOCALAPPDATA%\MailRelay` for the same user. Run only one instance at a time.

The Windows executable is unsigned. Compare the output of this command with the linked SHA-256 file.

~~~powershell
Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256
~~~
