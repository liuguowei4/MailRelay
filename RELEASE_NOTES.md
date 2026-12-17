# MailRelay v1.1.0

**[下载 Windows x64 免安装版 · Download for Windows x64](https://github.com/liuguowei4/MailRelay/releases/download/v1.1.0/MailRelay-Windows-x64.exe)**

[简体中文](https://github.com/liuguowei4/MailRelay/blob/v1.1.0/README.md) · [English guide](https://github.com/liuguowei4/MailRelay/blob/v1.1.0/README.en.md) · [SHA-256](https://github.com/liuguowei4/MailRelay/releases/download/v1.1.0/SHA256SUMS.txt)

## 简体中文

下载 EXE 后双击即可启动。无需安装 Python 或配置环境变量。首次使用默认演练，可直接用示例邮件测试规则。

### 本次更新

- **中英文管理台**。点击右上角齿轮旁的语言图标切换简体中文和 English。浏览器记住选择，已保存的模板和来信保持原文。
- **新邮件保护**。新账号默认跳过首次成功同步时已有的邮件。等同步完成后再发送测试邮件。可在邮箱设置中选择包含历史未读。
- **实发前确认**。Windows 启动器展示启用的账号、规则和上次巡检时未处理的未读数量。选择收信范围并核对回复内容与转发目标后才能开启。默认从下一次成功同步后到达的新邮件开始，该选择应用于所有邮箱。
- **托盘和登录启动**。关闭启动器窗口后默认继续检查。双击托盘图标打开管理台，右键可暂停、恢复、显示启动器或退出。登录 Windows 时静默启动是可选设置，默认关闭。
- **异常提醒**。Windows 版在巡检发现登录失败时提醒，其他巡检异常连续三次后提醒。恢复前抑制同类重复通知。提醒不显示邮箱地址或邮件内容。
- **配置迁移**。在「运行设置 → 配置备份」用独立口令导出加密的 `.mrb` 文件。文件包含邮箱凭据、规则、富文本模板和默认冷却期。仅可恢复到没有账号和规则的实例。恢复后账号停用、启用新邮件保护，规则统一演练。

### 升级提醒

退出旧程序并备份完整数据目录及原密钥。Windows 版使用同一用户的 `%LOCALAPPDATA%\MailRelay`，替换 EXE 后启动即可。原有账号沿用原收信范围，已有实发设置也会保留。需要调整时先切到演练。源码和 Docker 版按指南更新并重启，继续由 `DRY_RUN` 控制全局模式。

配置备份不含日志、已处理邮件记录或主密钥。请保护好备份及口令，限制管理台访问权限。Windows 文件未签名，系统可能提示未知发布者。请从本页下载并核对校验值。

## English

Double-click the Windows executable to open your dashboard. No Python installation or environment file is required. New installations start in dry run, so you can test rules with a sample message.

### What changed

- **Bilingual dashboard.** Choose English or 简体中文 using the language icon beside the settings gear. Your browser remembers the choice. Existing templates and messages stay in their original language.
- **New mail protection.** New mailboxes skip messages already present at the first successful sync. Wait for that sync before sending a test message. You can opt in to processing existing unread mail.
- **Live sending review.** The Windows launcher shows enabled mailboxes, rules and unprocessed unread counts from the last check. Confirm your replies and destinations, then select a scope for all mailboxes. The default starts with mail arriving after the next successful sync.
- **Windows tray and startup.** Closing the launcher window normally keeps MailRelay running. Double-click the tray icon for the dashboard. Right-click to pause, resume, show the launcher or quit. Starting silently at Windows sign-in is optional and off by default.
- **Failure alerts.** Windows notifies you of authentication failures immediately and other errors after three consecutive failed checks. Repeated alerts are suppressed until recovery. Notifications omit addresses and message content.
- **Encrypted migration.** In Settings, use Configuration backup to export a passphrase-protected `.mrb` file with mailbox credentials, rules, rich templates and the default cooldown. Restore into a profile with no accounts or rules. Restored mailboxes start disabled with new mail protection, and restored rules start in dry run.

### Upgrading

Quit the previous version and back up your full data folder and key first. Replace the EXE and launch it under the same Windows user to reuse `%LOCALAPPDATA%\MailRelay`. Existing accounts retain their previous mail scope and live sending settings. Switch to dry run first if you want to review them. Source and Docker deployments still use `DRY_RUN` after restart.

Configuration backups exclude logs, message history and the master key. Protect the file and passphrase and restrict access to the dashboard. This Windows executable is unsigned. Download it from this release and compare the following output with the linked checksum.

~~~powershell
Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256
~~~
