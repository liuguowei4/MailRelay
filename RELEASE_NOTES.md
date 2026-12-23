# MailRelay v1.2.0

**[下载 Windows x64 免安装版 · Download for Windows x64](https://github.com/liuguowei4/MailRelay/releases/download/v1.2.0/MailRelay-Windows-x64.exe)**

[简体中文指南](https://github.com/liuguowei4/MailRelay/blob/v1.2.0/README.md) · [English guide](https://github.com/liuguowei4/MailRelay/blob/v1.2.0/README.en.md) · [SHA-256](https://github.com/liuguowei4/MailRelay/releases/download/v1.2.0/SHA256SUMS.txt)

## 简体中文

现在可以提前安排休假回复，在模拟台指定日期和时间验证效果。Windows 版双击即用，无需安装 Python 或配置环境变量。新安装默认开启演练，不需要邮箱凭据就能试用全局规则。

### 新功能

- **中英文模板库**。在「规则配置 → 新建规则 → 自动回复 → 模板库」选择收件确认、非工作时间、休假通知或邮箱变更，中英文各四份。可以预览模板、另存富文本和图片、重命名或更新。套用只复制标题与正文，已保存规则不会随模板变更。
- **生效时间**。按日期范围、星期和时段组合匹配。可一键选择周一至周五或周末。跨午夜的时段按开始日计算，日期含首尾，时段不含结束时刻。
- **指定时间模拟**。例如将规则设为周五 18:00 至次日 09:00，在模拟台输入周六 08:59 和 09:00，检查规则何时停止命中。使用管理台显示的时区。冷却和发信限额仍按真实时间检查。
- **发件人黑白名单**。打开「防护管理」，输入单个邮箱或 `@example.org`。域名精确匹配，不含子域名。黑名单同时拦截回复和转发，优先于白名单。白名单仅豁免系统地址与营销过滤，仍检查自动回复邮件头、退信、环路和频率。
- **冷却管理**。按邮箱、发件人或回复规则查看剩余时间。确认后可解除单个邮箱对某位发件人的冷却，影响该邮箱所有规则。不会补发旧邮件或重置发信额度。
- **备份兼容**。可恢复 v1.1.0 的加密备份。新版备份还包含自定义模板、规则时间和管理台名单。恢复目标须无邮箱、规则、自定义模板和名单条目。恢复后邮箱停用、仅处理新邮件，规则统一演练。

### 升级提醒

请先从系统托盘退出旧程序，或停止原服务。备份完整数据目录及密钥，再替换 EXE 或更新源码、Docker 镜像。Windows 版使用同一用户的 `%LOCALAPPDATA%\MailRelay`。原有账号范围和实发设置会保留，已有规则默认不限日期和星期。需要先检查时，升级前请切换到演练。

**请勿同时运行新旧实例，也不要用旧程序打开升级后的数据库。** 旧版本会忽略新增的时间和名单限制。回退时请恢复升级前的完整副本，先演练再确认是否实发。Windows 程序未签名，系统可能提示未知发布者。建议使用本页校验文件核对下载。

## English

Plan an out-of-office reply and test when it will start and stop. Double-click the Windows executable to get started without Python or an environment file. Fresh installations start in dry run. You can simulate a global rule before adding a mailbox.

### What changed

- **Bilingual template library.** Open Rules → New rule → Auto-reply → Template library. Choose from four English and four Chinese replies covering receipt confirmation, after hours, out of office and a new email address. Preview, save, rename or update your own replies with rich text and images. Applying a template copies the subject and body. Library edits leave saved rules unchanged.
- **Schedules.** Combine inclusive date bounds, weekdays and hours. Pick Mon–Fri or weekends in one click. An overnight window belongs to its starting day and excludes the end time.
- **Simulation time.** Try a Friday rule from 18:00 to 09:00. Simulate Saturday at 08:59 and 09:00 in the displayed time zone to check the cutoff. Cooldowns and sending limits keep using the real clock.
- **Sender lists.** In Protection, add one address or an exact domain such as `@example.org`. Subdomains are excluded. Blocks stop replies and forwarding and take precedence over exceptions. Allowed senders skip only system-address and marketing filters. Loop, bounce, auto-reply header and rate checks remain in place.
- **Active cooldowns.** Filter by mailbox, sender or reply rule. Confirm before clearing a single mailbox and sender pair across all rules. Sending limits stay in place and old messages will not be replayed.
- **Backup compatibility.** Import encrypted v1.1.0 archives. New backups include custom templates, schedules and dashboard sender lists. Restore into a profile with no mailboxes, rules, custom templates or sender entries. Restored mailboxes start disabled with new mail protection, and all rules start in dry run.

### Upgrading

Quit from the tray or stop the old service. Back up the entire data directory and key before replacing the EXE, updating the source or rebuilding your Docker image. The Windows app reuses `%LOCALAPPDATA%\MailRelay` under the same Windows user. Existing mail scopes and live sending preferences are preserved. Existing rules have no new date or weekday restrictions. Switch to dry run before upgrading if you want to review settings first.

**Run only one instance and keep older versions away from the upgraded database.** Older versions ignore the new schedule and sender restrictions. To roll back, restore the full pre-upgrade copy and review in dry run first. The Windows executable is unsigned. Compare the following output with the linked checksum.

~~~powershell
Get-FileHash .\MailRelay-Windows-x64.exe -Algorithm SHA256
~~~
