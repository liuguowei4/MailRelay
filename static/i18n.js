'use strict';

// Chinese is the original UI copy and the fallback. Only application labels and
// built-in examples go through t(). Arrays contain English singular and plural.
const english = {
  "MailRelay · 邮件自动化控制台": "MailRelay · Email automation dashboard",
  "MailRelay 首页": "MailRelay home",
  "切换语言": "Language",
  "使用指南": "Guide",
  "运行设置": "Settings",
  "控制台": "Dashboard",
  "运行概览": "Overview",
  "工作区": "Workspace",
  "邮箱凭据在本地加密保存": "Mailbox credentials are encrypted locally",
  "邮箱账号": "Accounts",
  "规则配置": "Rules",
  "防护管理": "Protection",
  "生效时间": "Schedule",
  "模拟时间（可选）": "Simulation time (optional)",
  "模拟时间": "Simulation time",
  "留空使用当前时间。指定时间仅用于匹配规则和预览，冷却和发信额度始终按实际时间检查。": "Leave blank to use the current time. This sets the time for matching and previews. Cooldowns and rate limits use the real clock.",
  "发件人名单": "Sender lists",
  "命中白名单": "On allowlist",
  "命中黑名单": "On blocklist",
  "周一": "Mon", "周二": "Tue", "周三": "Wed", "周四": "Thu", "周五": "Fri", "周六": "Sat", "周日": "Sun",
  "星期": "Days of the week",
  "每天": "Every day",
  "周一至周五": "Mon–Fri",
  "周末": "Weekends",
  "开始日期": "Start date",
  "结束日期（含当天）": "End date (inclusive)",
  "自 {date} 起": "From {date}",
  "至 {date} 止": "Through {date}",
  "次日 ": "next day ",
  "请补全时间": "Set both times",
  "每天 · 全天": "Every day · All day",
  "日期留空不限，时间留空表示全天。跨午夜时，星期和日期按开始日计算。": "Leave dates blank for no date limits, and times blank for all day. Overnight hours count toward the day they start.",
  "模拟测试": "Simulate",
  "执行日志": "Logs",
  "失败处理中心": "Failure center",
  "启用此账号，定期检查收件箱": "Enable this account and check the inbox regularly",
  " · 含已读": " · Includes read mail",
  "同时处理已读的新邮件": "Include new messages already marked as read",
  "每次开启后，下次成功同步会跳过已有邮件。之后即使先在手机上读过，新来信也会执行规则。": "Each time you enable this, the next successful sync skips existing mail. Rules then apply to new mail even if you read it on your phone first.",
  "同时巡检邮箱上限": "Parallel mailbox checks",
  "数据统计": "Analytics",
  "在「数据统计」点选日期、结果或排行可查看对应的执行日志。导出时默认隐藏地址、规则名称、主题和详情。日志默认长期保留，可在「执行日志」中调整。": "Select a day, result or ranking in Analytics to open matching logs. The default export hides addresses, rule names, subjects and details. Logs are kept indefinitely unless you set a retention period in Logs.",
  "已回复": "Replied",
  "已转发": "Forwarded",
  "演练": "Dry run",
  "失败": "Failed",
  "已跳过": "Skipped",
  "停用": "Disable",
  "启用": "Enable",
  "全部邮箱": "All mailboxes",
  "尚未检查": "Not checked yet",
  "请输入有效的管理令牌": "Enter a valid admin token.",
  "服务暂不可用": "Service unavailable. Please try again.",
  "请求未完成": "Request failed.",
  "今日逐小时发送量": "Messages sent by hour today",
  "全局演练": "Dry run",
  "实发模式": "Live",
  "全局演练开启，不会真实发送": "Global dry run is on. No messages will be sent.",
  "仅演练规则不发送": "Live sending is on for rules with dry run off.",
  "上次检查 ": "Last check ",
  "等待首次检查": "Waiting for the first check",
  "正在检查": "Checking…",
  "立即检查一次": "Check once",
  "轮询间隔 {n} 秒": "Check interval · {n}s",
  "后台监听": "Inbox monitoring",
  "已暂停": "Paused",
  "运行中": "Running",
  "恢复": "Resume",
  "暂停": "Pause",
  "今日自动回复": "Replies today",
  "今日转发": "Forwards today",
  "封": ["message", "messages"],
  "添加邮箱": "Add mailbox",
  "还没有添加邮箱": "No mailboxes yet",
  "添加邮箱后，即可自动回复和转发收到的邮件。": "Connect a mailbox to start replying and forwarding automatically.",
  "邮箱地址": "Email address",
  "连接状态": "Connection",
  "最近巡检": "Last check",
  "操作": "Actions",
  "已停用": "Disabled",
  "连接正常": "Connected",
  "连接异常": "Connection failed",
  "上次处理异常": "Last check had errors",
  "待检查": "Pending",
  "编辑邮箱": "Edit mailbox",
  "删除邮箱": "Delete mailbox",
  "新建规则": "New rule",
  "还没有配置规则": "No rules yet",
  "设置匹配条件，选择自动回复、转发或同时执行。": "Set conditions and choose whether to reply, forward, or do both.",
  "按优先级从小到大匹配，只执行第一条命中的规则。": "Lower numbers run first. Only the first matching rule applies.",
  "发件人包含": "Sender contains",
  "发件人正则": "Sender regex",
  "主题包含": "Subject contains",
  "主题正则": "Subject regex",
  "正文包含": "Body contains",
  "时间": "Time",
  " 且 ": " and ",
  "优先级": "Priority",
  "规则演练": "Rule dry run",
  "实发": "Live",
  "编辑规则": "Edit rule",
  "删除规则": "Delete rule",
  "所有通过防循环检查的邮件": "All messages that pass loop checks",
  "自动回复": "Auto-reply",
  "转发至": "Forward to",
  "回复标题": "Reply subject",
  "Re: 原邮件主题": "Re: Original subject",
  "富文本": "Rich text",
  "回复冷却期": "Reply cooldown",
  "含正文": "Include body",
  "仅摘要": "Summary only",
  "及附件": " and attachments",
  "关闭": "Close",
  "取消": "Cancel",
  "登录 MailRelay": "Sign in to MailRelay",
  "管理令牌": "Admin token",
  "登录": "Sign in",
  " 服务器": " server",
  "端口": "Port",
  "连接加密": "Encryption",
  "邮箱预设": "Provider",
  "自定义服务器": "Custom server",
  "密码或授权码": "Password or app password",
  "留空保留原凭据，修改连接信息时需重新填写": "Leave blank to keep. Re-enter if connection settings change.",
  "如服务商要求，请使用客户端授权码": "Use an app password if required by your provider.",
  "启用此账号，轮询收件箱内的未读邮件": "Enable this mailbox and check for unread mail",
  "当前处于全局演练模式，不会真实发信。": "Global dry run is on. No mail will be sent. ",
  "实发模式已开启，请留意收件箱中已有的未读邮件。": "Live sending is on. Check existing unread mail before enabling this account. ",
  "测试连接仅登录两个服务器。": "Testing only checks sign-in on both servers.",
  "保存邮箱": "Save mailbox",
  "测试连接": "Test connection",
  "正在验证 IMAP 和 SMTP…": "Checking IMAP and SMTP…",
  "您好，{{sender_name}}！\n\n已收到您的邮件「{{subject}}」，我会尽快回复。": "Hello {{sender_name}},\n\nThanks for your message about “{{subject}}”. I’ll get back to you soon.",
  "规则名称": "Rule name",
  "例如，非工作时间自动回复": "e.g. After-hours reply",
  "适用范围": "Scope",
  "优先级（数字小的优先）": "Priority (lowest first)",
  "匹配条件": "Conditions",
  "所有已填条件须同时满足。全部留空时匹配所有通过检查的邮件。": "All conditions must match. Leave them blank to match all messages that pass safety checks.",
  "发件人邮箱包含": "Sender address contains",
  "正文关键词（每行一个，命中任意一个即可）": "Body keywords (one per line, match any)",
  "开始时间": "Start time",
  "结束时间": "End time",
  "可跨午夜，起止时间均留空表示全天": "Can span midnight. Leave both times blank for all day.",
  "自动转发": "Forward",
  "转发目标": "Forward to",
  "保留正文": "Include body",
  "保留附件": "Include attachments",
  "启用规则": "Enabled",
  "演练模式（Dry-Run）": "Dry run",
  "保存规则": "Save rule",
  "预览回复": "Preview reply",
  "所有通过检查的邮件": "All eligible messages",
  "{n} 项条件": ["1 condition", "{n} conditions"],
  "全局演练已开启，所有规则只记录预览。": "Global dry run is on. All rules log previews only.",
  "本规则只记录预览，不会发送。": "This rule logs previews without sending mail.",
  "本规则将真实发信，请确认条件和目标地址。": "This rule will send mail. Check the conditions and destination.",
  "示例来信 · Alex <alex@example.org> · 合作咨询　仅预览，未保存或发送": "Sample · Alex <alex@example.org> · Product inquiry · Preview only. Nothing was saved or sent.",
  "全局演练中，所有规则只记录预览，不调用 SMTP。": "Global dry run is on. All rules log previews without sending mail via SMTP.",
  "全局实发已开启，单条规则仍可独立演练。": "Live sending is on. Individual rules can still use dry run.",
  "保存后立即应用于跟随默认值的规则。已单独设置冷却期的规则不受影响。": "Saving immediately updates rules that use the default. Custom cooldowns stay the same.",
  "轮询间隔": "Check interval",
  " 秒": "s",
  "单账号每分钟上限": "Per mailbox per minute",
  " 封": [" message", " messages"],
  "单账号每小时上限": "Per mailbox per hour",
  "时区": "Time zone",
  "在桌面启动器切换实发或设置登录自启。右键托盘图标可暂停、恢复或退出。": "Use the launcher to enable live sending or start at sign-in. Right-click the tray icon to pause, resume or quit.",
  "仅新邮件": "New mail only",
  "仅新邮件 · 等待首次同步": "New mail only · Awaiting first sync",
  "包含历史未读": "Includes existing unread mail",
  "仅处理新邮件（推荐）": "New mail only (recommended)",
  "首次成功同步时跳过已有邮件。请等待巡检成功后再发新邮件测试。": "The first successful sync skips existing mail. Wait for it to finish before sending a test message.",
  "将检查所有尚未处理的未读邮件，包括历史来信。实发时可能批量发送。": "All unprocessed unread messages will be checked. Live mode may send many replies or forwards.",
  "配置备份": "Configuration backup",
  "加密导出": "Export",
  "恢复备份": "Restore",
  "导出加密备份": "Export encrypted backup",
  "备份口令": "Backup passphrase",
  "再次输入口令": "Repeat passphrase",
  "请选择备份文件（.mrb）": "Select a backup file (.mrb)",
  "备份包含邮箱凭据、规则、模板和默认冷却期，不含邮件、执行日志或主密钥。": "Includes mailbox credentials, rules, templates and the default cooldown. Excludes messages, logs and the master key.",
  "使用 12 至 256 个字符的独立口令。请单独保管，遗忘后无法恢复。": "Choose a separate passphrase of 12–256 characters. Keep it safe. Lost passphrases cannot be recovered.",
  "两次输入的口令不一致": "The passphrases do not match.",
  "恢复需要空白配置。请使用新的数据目录，原配置不会被覆盖。": "Restore requires an empty profile. Use a new data folder to keep your current configuration intact.",
  "目标实例须无邮箱、规则、自定义模板和名单条目。": "The profile must have no mailboxes, rules, custom templates or sender list entries. ",
  "包含自定义模板和管理台添加的黑白名单。环境配置和冷却记录不会迁移。": "Includes custom templates and sender lists added here. Environment settings and cooldown records stay on this device.",
  "已恢复 {accounts} 个邮箱、{rules} 条规则、{templates} 个模板和 {senders} 条名单记录。请核对后再启用。": "Restored {accounts} mailboxes, {rules} rules, {templates} templates and {senders} sender entries. Review before enabling.",
  "恢复会更新默认冷却期。邮箱将停用并仅处理新邮件，规则将设为演练。": "Restoring replaces the default cooldown. Mailboxes start disabled with new mail only. All rules start in dry run.",
  "仅恢复可信来源的备份，文件最大 16 MiB。": "Restore only trusted backups up to 16 MiB.",
  "下载备份": "Download backup",
  "确认恢复": "Restore backup",
  "备份已生成，请检查浏览器下载记录": "Backup created. Check your downloads.",
  "已恢复 {accounts} 个邮箱、{rules} 条规则。请先检查配置，再启用邮箱。": "Restored mailboxes: {accounts} · Rules: {rules}. Review the settings before enabling mailboxes.",
  "无法读取备份文件": "Cannot read the backup file.",
  "备份文件不能超过 16 MiB": "The backup cannot exceed 16 MiB.",
  "轮询间隔、发信上限、时区和全局演练请在 .env 中调整，重启后生效。": "Change the interval, limits, time zone and global dry run in .env, then restart MailRelay.",
  "退出登录": "Sign out",
  "保存设置": "Save settings",
  "1　接入邮箱": "1　Connect a mailbox",
  "在邮箱服务商处开启 IMAP 和 SMTP，按要求生成应用专用密码或授权码。选择预设，测试两个连接后保存。": "Enable IMAP and SMTP with your provider and generate an app password if required. Choose a preset, test both connections and save.",
  "2　配置规则": "2　Set up rules",
  "在「自动回复」里套用模板，再展开「生效时间」选择日期、星期和时段。模板只复制标题和正文，不会替你设置时间。需要拦截某个发件人或解除冷却时，请打开「防护管理」。": "Choose a template under Auto-reply, then open Schedule to set dates, weekdays and hours. Templates only copy the subject and body. Use Protection to block a sender or clear a cooldown.",
  "按优先级从小到大检查，只执行首条命中规则。可自定义标题，在正文中插入图片和分割线，点击「预览回复」检查排版。每个账号按发件人记录回复时间。可在运行设置调整默认冷却期，或在单条规则里单独指定。": "Lower numbers run first. Only the first match applies. Customize the subject, insert images and dividers, then select “Preview reply” to check the layout. Each mailbox tracks replies by sender. Change the default cooldown in Settings or set one for a rule.",
  "3　模拟来信": "3　Simulate a message",
  "切到模拟测试，检查规则、回复模板和防循环结果。模拟不会发送或写入日志。没有账号时，也可以测试全局规则。": "Use Simulate to check matches, replies and loop protection. Simulations never send mail or write logs. You can test global rules without a mailbox.",
  "4　查看日志并决定是否实发": "4　Review logs before going live",
  "演练会记入日志，已处理的邮件不会因关闭演练而补发。要真实发送，请{step}，同时关闭目标规则的演练开关。": "Dry runs appear in Logs. Previously processed messages will not be sent when you go live. To send mail, {step} and turn off dry run for the selected rule.",
  "在 MailRelay 桌面窗口关闭全局演练": "disable global dry run in the MailRelay launcher",
  "将 .env 的 DRY_RUN 设为 false 并重启": "set DRY_RUN=false in .env, restart MailRelay",
  "普通来信": "Ordinary mail",
  "自动回复 · Auto-Submitted": "Auto-reply · Auto-Submitted",
  "禁止自动回复 · X-Auto-Response-Suppress": "Suppress replies · X-Auto-Response-Suppress",
  "群发 · Precedence": "Bulk · Precedence",
  "退订 · List-Unsubscribe": "Unsubscribe · List-Unsubscribe",
  "转发链 · X-Forwarded-For": "Forwarding chain · X-Forwarded-For",
  "自定义邮件头": "Custom headers",
  "模拟来信": "Simulate a message",
  "仅预览": "Preview only",
  "收件邮箱": "Mailbox",
  "仅测试全局规则": "Global rules only",
  "发件人邮箱": "Sender email",
  "发件人名称": "Sender name",
  "邮件主题": "Subject",
  "合作咨询": "Product inquiry",
  "邮件正文": "Body",
  "你好，请问何时方便沟通合作细节？": "Hello, when would be a good time to discuss your product?",
  "邮件头预设": "Header presets",
  "自定义邮件头（每行一项）": "Custom headers (one per line)",
  "运行模拟": "Run simulation",
  "测试结果": "Results",
  "等待测试": "Ready to simulate",
  "模拟不会发送邮件、写入日志或占用额度。": "Simulations never send mail, write logs or count toward limits.",
  "邮件头应为 名称: 值": "Enter each header as Name: Value.",
  "邮件头名称无效": "Invalid header name.",
  "发件人：": "From: ",
  "不含附件": "No attachments",
  "仅保留摘要": "Summary only",
  "命中规则": "Matched rule",
  "守卫先行拦截": "Blocked before matching",
  "未命中": "No match",
  "防循环与频控": "Loop and rate checks",
  "已拦截": "Blocked",
  "通过": "Passed",
  "回复预览": "Reply preview",
  "转发预览": "Forward preview",
  "仅模拟，未发送邮件。": "Simulation only. No mail was sent. ",
  "已按所选账号检查。": "Checked against the selected mailbox.",
  "未选择账号，未读取历史额度。": "No mailbox selected. Past usage was not checked.",
  "执行结果": "Outcome",
  "所有结果": "All outcomes",
  "搜索日志": "Search logs",
  "发件人、主题、规则或原因": "Sender, subject, rule or reason",
  "查询": "Search",
  "时间 / 账号": "Time / mailbox",
  "发件人 / 主题": "Sender / subject",
  "结果": "Outcome",
  "详情": "Details",
  "查看详情": "View details",
  "没有符合条件的记录": "No matching logs",
  "后台处理的邮件和执行结果会显示在这里。": "Processed messages and their outcomes will appear here.",
  "第 {page} 页": "Page {page}",
  "上一页": "Previous",
  "下一页": "Next",
  "已暂停定时检查": "Scheduled checks paused",
  "已恢复定时检查": "Scheduled checks resumed",
  "已开始检查邮箱": "Checking mailboxes",
  "检查完成，暂无启用的邮箱": "Check complete. No mailboxes are enabled.",
  "确认删除「{name}」？": "Delete “{name}”? ",
  "该邮箱的专属规则也将删除，历史日志保留。": "Its mailbox-specific rules will also be deleted. Existing logs will be kept.",
  "确认删除": "Delete",
  "已删除": "Deleted",
  "已保存": "Saved",
  "连接中断，正在重试": "Disconnected. Retrying…",
  "已启用": "Enabled",
  "{hour} 时 · {n} 封": ["{hour}:00 · 1 message", "{hour}:00 · {n} messages"],
  "加粗": "Bold",
  "斜体": "Italic",
  "下划线": "Underline",
  "项目符号": "Bulleted list",
  "编号列表": "Numbered list",
  "添加或修改链接": "Add or edit link",
  "插入图片": "Insert image",
  "插入分割线": "Insert divider",
  "清除格式": "Clear formatting",
  "发件人姓名": "Sender name",
  "原邮件主题": "Original subject",
  "收件时间": "Received at",
  "留空时使用 Re: 原邮件主题": "Leave blank for Re: original subject",
  "回复正文": "Reply body",
  "正文格式": "Text formatting",
  "选择图片": "Choose images",
  "链接地址": "Link URL",
  "网址或邮箱地址": "URL or email address",
  "应用": "Apply",
  "移除": "Remove",
  "取消链接编辑": "Cancel link editing",
  "输入回复正文，或插入图片": "Write a reply or insert an image",
  "图片宽度": "Image width",
  "移除图片": "Remove image",
  "插入到正文": "Insert into body",
  "插入到标题": "Insert into subject",
  "可粘贴或插入 PNG、JPG、GIF，点击图片调整宽度。单张最多 2 MB，最多 8 张，合计 4 MB。": "Paste or insert PNG, JPG or GIF images. Click an image to resize it. Up to 8 images, 2 MB each and 4 MB total.",
  "正文最多可插入 8 张图片": "You can insert up to 8 images in a reply.",
  "单张图片最大为 2 MB": "Each image must be 2 MB or smaller.",
  "所有图片合计最多 4 MB": "Images must total 4 MB or less.",
  "无法识别图片内容，请使用 PNG、JPEG 或 GIF 格式的图片": "Unsupported image. Choose a PNG, JPEG or GIF file.",
  "读取图片失败，请重试": "Couldn’t read the image. Please try again.",
  "无法识别所选图片，请更换文件": "Couldn’t open this image. Choose a different file.",
  "图片": "Image",
  "正在读取图片…": "Loading images…",
  "请填写以 https:// 或 http:// 开头的网址，或完整邮箱地址": "Enter a URL starting with https:// or http://, or a full email address.",
  "回复标题最多 300 个字符": "Reply subjects can contain up to 300 characters.",
  "图片仍在读取中，请稍后保存": "Wait for the images to load before saving.",
  "请填写回复正文或插入图片": "Enter a reply or insert an image.",
  "同一收件账号对同一发件人，在冷却期内最多自动回复一次。换主题或命中其他规则时，仍按上次回复时间和本次规则的间隔判断。其他发件人和自动转发不受此限制。": "Each account can auto-reply to a sender once per cooldown. Even if the subject or rule changes, the current rule’s cooldown runs from the last reply to that sender. Other senders and forwarding are unaffected.",
  "什么是回复冷却期": "What is the reply cooldown?",
  "默认回复冷却期": "Default reply cooldown",
  "跟随环境配置 · {duration}": "From .env · {duration}",
  "跟随默认 · {duration}": "Default · {duration}",
  "自定义…": "Custom…",
  "自定义冷却时长": "Custom cooldown duration",
  "冷却时间单位": "Cooldown unit",
  "1 分钟至 365 天": "1 minute to 365 days",
  "冷却期应为 1 分钟至 365 天": "Set a cooldown between 1 minute and 365 days.",
  "分钟": "Minutes",
  "小时": "Hours",
  "天": "Days",
  "1 分钟": "1 minute",
  "1 小时": "1 hour",
  "{n} 分钟": "{n} minutes",
  "{n} 小时": "{n} hours",
  "{n} 天": "{n} days"
};

const languageKey = 'mailrelay-language';
function savedLanguage() {
  try {
    if (localStorage.getItem(languageKey) === 'en') return 'en';
  } catch {
    // Private browsing policies may disable persistent storage.
  }
  return 'zh-CN';
}
let language = savedLanguage();
function getLanguage() {
  return language;
}

function t(key, values) {
  const copy = language === 'en' && Object.hasOwn(english, key) ? english[key] : key;
  const text = Array.isArray(copy) ? copy[values?.n === 1 ? 0 : 1] : copy;
  if (!values) return text;
  return text.replace(/\{(\w+)\}/g, (match, name) => Object.hasOwn(values,name) ? values[name] : match);
}

function renderLanguage() {
  document.documentElement.lang = language;
  document.querySelectorAll('[data-i18n]').forEach(node => {
    node.textContent = t(node.dataset.i18n);
  });
  document.querySelectorAll('[data-label]').forEach(node => {
    const label = t(node.dataset.label);
    node.setAttribute('aria-label',label);
    if (node.tagName === 'BUTTON') {
      node.title = node.id === 'languageButton' ? '切换语言 / Language' : label;
    }
  });
  document.querySelectorAll('#languageOptions button').forEach(node => {
    node.setAttribute('aria-pressed',String(node.dataset.language === language));
  });
}

function setLanguage(next) {
  if (!['en','zh-CN'].includes(next) || next === language) return;
  language = next;
  try {
    localStorage.setItem(languageKey, language);
  } catch {
    // The choice still applies to the current tab.
  }
  renderLanguage();
  document.dispatchEvent(new Event('mailrelay-language'));
}

function initLanguagePicker() {
  const picker = document.getElementById('language');
  const trigger = document.getElementById('languageButton');
  const options = document.getElementById('languageOptions');
  function toggle(open) {
    options.hidden = !open;
    trigger.setAttribute('aria-expanded',String(open));
    if (open) options.querySelector('[aria-pressed=true]').focus();
  }
  trigger.addEventListener('click', () => toggle(options.hidden));
  options.addEventListener('click', event => {
    const choice = event.target.closest('button[data-language]');
    if (!choice) return;
    toggle(false);
    trigger.focus();
    setLanguage(choice.dataset.language);
  });
  picker.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !options.hidden) {
      toggle(false);
      trigger.focus();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (options.hidden) return toggle(true);
      const items = [...options.children];
      const step = event.key === 'ArrowDown' ? 1 : -1;
      items[(items.indexOf(document.activeElement)+step+items.length)%items.length].focus();
    }
  });
  function dismiss(event) {
    if (!options.hidden && !picker.contains(event.target)) toggle(false);
  }
  document.addEventListener('pointerdown', dismiss);
  document.addEventListener('focusin', dismiss);
  renderLanguage();
}
