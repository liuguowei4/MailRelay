# MailRelay v1.3.0

**[下载 Windows x64 免安装版 · Download for Windows x64](https://github.com/liuguowei4/MailRelay/releases/download/v1.3.0/MailRelay-Windows-x64.exe)**

[简体中文指南](https://github.com/liuguowei4/MailRelay/blob/v1.3.0/README.md) · [English guide](https://github.com/liuguowei4/MailRelay/blob/v1.3.0/README.en.md) · [SHA-256](https://github.com/liuguowei4/MailRelay/releases/download/v1.3.0/SHA256SUMS.txt)

## 简体中文

想查某封邮件为什么没收到自动回复？打开「数据统计」，选择邮箱和日期，点击「跳过原因」里的「自动回复冷却期」，再按发件人筛选，就能看到当时还剩多久。Windows 版双击即可启动，无需安装 Python。新安装默认开启演练。

### 本次更新

- **数据统计**支持近 7、30、90 天和自定日期。每日趋势分别展示回复、转发、演练、跳过和失败。点击数字、日期或排行，可直接查看对应日志。
- **执行日志**可按日期、收件邮箱、发件人、规则、结果和关键词组合查询。每页展示 25 条，可打开详情并复制。排行保留处理时的邮箱和规则名称。
- **CSV 导出**包含所有匹配页。默认隐私版用编号替代邮箱、发件人和规则，省略主题和详情。管理台导出完整版需要单独确认，文件可能包含演练回复正文。单次上限为 50,000 条和 32 MiB，超限请缩小范围。
- **日志保留**支持一次性清理或自动保留最近 7 至 3650 个自然日。预览会列出截止日期和条数。确认后立即清理，启用自动清理后每天首次巡检继续执行。

**自动清理默认关闭。** 清理覆盖所有邮箱，忽略当前筛选条件，删除后无法撤销。请先导出要保留的记录。清理只影响执行日志和相关统计，原始邮件、去重记录、冷却期和发信额度保持不变。

统计按服务时区和留存的执行日志计数。同一封邮件同时回复和转发计两条，巡检失败也会计入。模拟测试不会写入执行日志。

### 从 v1.2.0 升级

1. 已有实发设置会保留。如需先检查，请在升级前切换到演练。
2. 从托盘退出旧版或停止原服务，备份完整数据目录和密钥。`.mrb` 配置备份不包含日志和日志保留设置。
3. 替换 EXE、更新源码或重建 Docker 镜像。Windows 版在同一用户下沿用 `%LOCALAPPDATA%\MailRelay`。启动时自动升级数据库，无需重新导入账号。不要同时运行新旧实例。

Windows 程序未签名，系统可能提示未知发布者。可用文末命令核对本页的 SHA-256 校验文件。

## English

To find out why someone did not receive a reply, open **Analytics**, choose a mailbox and period, and select **Auto-reply cooldown** under **Reasons for skips**. Filter by sender to see how much time remained when each reply was blocked. Double-click the Windows executable to start without installing Python. New installations start in dry run.

### What's new

- **Analytics** shows daily replies, forwards, dry runs, skips and failures for the last 7, 30 or 90 days or a custom range. Select a count, day or ranking to see the matching log entries.
- **Logs** lets you combine dates, mailbox, sender, rule, outcome and text search. Browse 25 entries per page and open a record to copy its details. Rankings use mailbox addresses and rule names as recorded at the time.
- **CSV export** covers every matching page. The default private export replaces mailboxes, senders and rules with file-specific identifiers and omits subjects and details. Full exports require confirmation in the dashboard and may include dry-run reply text. Narrow your filters if you exceed 50,000 entries or 32 MiB.
- **Log retention** lets you clean up once or keep the last 7 to 3,650 calendar days automatically. Preview the cutoff and count before confirming. Cleanup runs immediately on confirmation and, when enabled, on the first scan each day.

**Automatic cleanup is off by default.** Cleanup permanently deletes old log entries across all mailboxes regardless of current filters. Export any records you need first. Cleanup updates analytics and leaves email, deduplication records, cooldowns and sending limits intact.

Analytics counts retained log entries in the service time zone. Replying to and forwarding the same message counts twice. Polling failures also count. Simulator runs leave no log entries.

### Upgrading from v1.2.0

1. Existing live sending settings carry over. Switch to dry run before upgrading if you want to review them first.
2. Quit from the tray or stop the service. Back up the full data directory and key. A `.mrb` configuration backup excludes logs and retention settings.
3. Replace the EXE, update the source or rebuild your Docker image. On Windows, use the same user to reuse `%LOCALAPPDATA%\MailRelay`. Startup upgrades the database automatically. Run only one instance at a time.

The Windows executable is unsigned. Compare the output of this command with the linked SHA-256 file.

~~~powershell
Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256
~~~
