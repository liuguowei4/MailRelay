'use strict';

// Only use this for API details, log reasons and provider preset names.
// Rule names, original messages and rendered templates stay in their own language.
globalThis.translateMessage = (() => {
  const messages = {
    __proto__: null,
    'QQ 邮箱': 'QQ Mail',
    '网易 163': 'NetEase 163 Mail',
    '腾讯企业邮': 'Tencent Exmail',
    '阿里企业邮箱': 'Alibaba Mail',

    // Access, account management and validation
    '包含已读邮件时必须仅处理新邮件': 'Select new mail only to include read messages.',
    '无法查询新邮件': 'Could not list new messages.',
    'SMTP 服务器拒绝发件地址': 'The SMTP server rejected the sender address.',
    'SMTP 服务器拒绝邮件内容': 'The SMTP server rejected the message.',
    '该记录无法重试，请刷新失败处理中心': 'This retry is unavailable. Refresh the failure center.',
    '请确认仅重试本次失败的动作': 'Confirm that you want to retry only this failed action.',
    '当前处于演练模式，不能重试': 'Retries are disabled during dry run.',
    '邮箱已停用或配置已变更，不能重试': 'Cannot retry because the mailbox is disabled or its settings changed.',
    '原邮件不存在或已变更，不能重试': 'Cannot retry because the original message is missing or has changed.',
    '原规则已变更或当前未命中，不能重试': 'Cannot retry because the original rule changed or no longer matches.',
    '无法读取原邮件，请检查邮箱连接或邮件是否仍在收件箱': 'Could not read the original message. Check the connection and confirm the message is still in the inbox.',
    '监听非本地地址前，请在 .env 中配置 ADMIN_TOKEN': 'Set ADMIN_TOKEN in .env before listening on a non-local address.',
    '仅允许本机访问': 'Only local access is allowed.',
    '统计须同时填写起止日期，范围最多 90 天': 'Choose both dates for a range of up to 90 days.',
    '日志或保留设置已变更，请重新预览': 'Logs or retention settings changed. Preview again.',
    '请确认日志清理范围': 'Confirm which logs will be deleted.',
    '导出文件超过 32 MiB，请缩小筛选范围': 'The export exceeds 32 MiB. Narrow the filters and try again.',
    '导出超过 50000 条记录，请缩小筛选范围': 'More than 50,000 records match. Narrow the filters and try again.',
    '自动回复冷却期': 'Auto-reply cooldown',
    '账号发信频率限制': 'Mailbox sending limits',
    '其他原因': 'Other reasons',
    'IMAP 无法确定新邮件起点，已停止本次扫描': 'Could not find the starting point for new mail. The check was stopped.',
    '请使用有效的 JSON 请求': 'Send a valid JSON request.',
    '备份口令去除首尾空白后至少 12 个字符，总长不超过 256 个字符，不能包含换行或空字符': 'Use 12–256 characters without line breaks or null characters. Leading and trailing spaces do not count toward the minimum.',
    '备份文件不能超过 16 MiB': 'The backup cannot exceed 16 MiB.',
    '备份口令错误，或文件已损坏、格式不受支持': 'Incorrect passphrase, damaged file or unsupported backup format.',
    '仅可在没有邮箱账号和规则时恢复备份': 'Restore requires a profile with no accounts or rules.',
    '无法导出备份，请检查配置与主密钥': 'Export failed. Check the configuration and master key.',
    '无法恢复备份，请检查本地数据目录': 'Restore failed. Check the local data folder.',
    '备份最多包含 5000 个账号和 5000 条规则': 'A backup supports up to 5,000 mailboxes and 5,000 rules.',
    '备份中的邮箱、规则、模板和名单每类最多 5000 条': 'A backup can include up to 5,000 entries each for mailboxes, rules, templates and sender lists.',
    '仅可在没有邮箱、规则、自定义模板和名单条目时恢复备份': 'Restore into a profile with no mailboxes, rules, custom templates or sender list entries.',
    '模板不存在': 'Template not found.',
    '请输入有效的模板名称': 'Enter a valid template name.',
    '模板名称已存在': 'A template with this name already exists.',
    '名单条目不存在': 'Sender list entry not found.',
    '请填写完整邮箱地址或以 @ 开头的域名': 'Enter a full email address or a domain starting with @.',
    '该地址或域名已在名单中': 'This address or domain is already on a sender list.',
    '发件人命中黑名单': 'The sender is on the blocklist.',
    '自动回复规则不存在': 'Auto-reply rule not found.',
    '所选规则不适用于此邮箱': 'The selected rule does not apply to this mailbox.',
    '冷却记录已变更，请刷新后重试': 'This cooldown changed. Refresh and try again.',
    '请填写有效日期，格式为 YYYY-MM-DD': 'Enter a valid date using YYYY-MM-DD.',
    '开始日期不能晚于结束日期': 'The start date must be on or before the end date.',
    '星期应为 1 到 7 之间不重复的整数': 'Use distinct weekday numbers from 1 to 7.',
    '请填写有效的模拟时间，格式为 YYYY-MM-DDTHH:mm': 'Enter a valid simulation time using YYYY-MM-DDTHH:mm.',
    '该模拟时间在当前时区不存在': 'That time does not exist in the configured time zone.',
    '请提供管理令牌': 'Enter your admin token.',
    '拒绝跨站请求': 'Cross-site requests are blocked.',
    '来源与当前站点不一致': 'The request origin does not match this site.',
    '已有邮箱配置，密钥缺失。请恢复 master.key 或设置原 MASTER_KEY。': 'The key for your existing accounts is missing. Restore master.key or set the original MASTER_KEY.',
    '无法解密邮箱凭据，请检查 MASTER_KEY 或恢复原密钥。': 'Could not decrypt account credentials. Check MASTER_KEY or restore the original key.',
    '邮箱账号或规则不存在': 'Account or rule not found.',
    '该邮箱账号已存在': 'This account already exists.',
    '关联的邮箱账号不存在': 'The linked account no longer exists.',
    '数据不符合存储约束': 'The data does not meet the database constraints.',
    '包含不可写入的字段': 'Some fields cannot be changed.',
    '缺少必填字段': 'A required field is missing.',
    '仅支持回复或转发': 'Only replies and forwarding are supported.',
    '请填写一个完整的邮箱地址': 'Enter a complete email address.',
    '密码中不能包含换行符或空字符': 'Passwords cannot contain line breaks or null characters.',
    '请填写密码或授权码': 'Enter your password or app password.',
    '修改邮箱或服务器配置后，需重新输入密码或授权码': 'Re-enter your password or app password after changing the address or server settings.',
    '请输入规则名称': 'Enter a rule name.',
    '至少选择一个动作': 'Select at least one action.',
    '请输入回复模板': 'Enter a reply template.',
    '邮件头名称无效': 'Invalid message header name.',
    '请同时填写开始和结束时间，格式为 HH:MM': 'Enter both start and end times in HH:MM format.',
    '开始和结束时间不能相同，全天生效请留空': 'Start and end times must differ. Leave both blank to run all day.',
    '发件人正则表达式无效': 'Invalid sender regular expression.',
    '主题正则表达式无效': 'Invalid subject regular expression.',

    // Reply editor
    '请输入回复正文或插入图片': 'Enter a reply or insert an image.',
    '回复标题不能包含换行或控制字符': 'The reply subject cannot contain line breaks or control characters.',
    '纯文本回复不能超过 10000 个字符': 'Plain text replies are limited to 10,000 characters.',
    '链接须使用有效的 HTTPS、HTTP 或 mailto 地址': 'Use a valid HTTPS, HTTP or mailto link.',
    '回复模板最多插入 8 张图片': 'A reply template can contain up to 8 images.',
    '请插入本地 PNG、JPEG 或 GIF 图片，不支持外链或无效图片': 'Insert a local PNG, JPEG or GIF file. External links and invalid images are unsupported.',
    '图片的 Base64 编码无效，请重新插入': 'Invalid Base64 image data. Insert the image again.',
    '无法识别图片内容，请使用 PNG、JPEG 或 GIF 格式的图片': 'Unrecognized image data. Use a PNG, JPEG or GIF file.',
    '单张图片不能超过 2 MiB': 'Each image must be 2 MiB or smaller.',
    '回复模板中的图片总大小不能超过 4 MiB': 'Images in a reply template must total 4 MiB or less.',
    '图片宽度应在 1 到 640 像素之间': 'Image width must be between 1 and 640 pixels.',
    '回复模板中包含不支持的脚本或嵌入内容，请移除后重试': 'Remove unsupported scripts or embedded content from the reply template and try again.',
    '回复模板的嵌套层级过深': 'The reply template has too many levels of nested HTML.',
    '回复模板过大，请减少图片或正文': 'The reply template is too large. Remove images or shorten the text.',
    '图片以外的回复模板内容不能超过 64 KiB': 'The reply template is limited to 64 KiB excluding images.',
    '回复模板的 HTML 格式无效': 'Invalid HTML in the reply template.',
    '图片数据只能用于图片的 src 属性': 'Image data is only allowed in the src attribute of an image.',

    // Connection tests and mailbox checks
    '连接成功': 'Connected',
    '连接失败，请检查服务器与授权码': 'Connection failed. Check your server settings and app password.',
    'IMAP 和 SMTP 连接成功': 'Connected to both IMAP and SMTP.',
    '请检查邮箱地址与授权码': 'Check the email address and app password.',
    '正在检查邮箱，请稍候': 'A mailbox check is already running. Please wait.',
    'IMAP 巡检成功': 'IMAP check completed successfully.',
    '巡检异常，请检查配置与密钥': 'Mailbox check failed. Check your settings and encryption key.',
    '单封邮件处理失败': 'Could not process this message.',
    'IMAP TLS 握手或证书校验失败': 'IMAP TLS handshake or certificate verification failed.',
    'IMAP 连接或读取超时': 'IMAP connection or read timed out.',
    'IMAP 连接中断，请检查主机、端口与加密方式': 'IMAP connection lost. Check the host, port and encryption settings.',
    'IMAP 命令执行失败，请检查邮箱设置': 'IMAP command failed. Check the mailbox settings.',
    '无法查询未读邮件': 'Could not search for unread messages.',
    'IMAP 返回无效的邮件 UID': 'The IMAP server returned an invalid message UID.',
    '邮件超过大小限制，已跳过': 'Skipped because the message exceeds the size limit.',
    'IMAP 返回的邮件不完整': 'The IMAP server returned an incomplete message.',
    '无法拉取邮件，邮件可能已被移除': 'Could not fetch the message. It may have been removed.',
    'IMAP 必须启用 SSL 或 STARTTLS': 'IMAP requires SSL or STARTTLS.',
    'IMAP 登录失败，请检查授权码及 IMAP 服务开关': 'IMAP login failed. Check your app password and make sure IMAP is enabled.',
    'IMAP 无法以只读方式打开收件箱': 'IMAP could not open the inbox in read-only mode.',
    'IMAP 缺少有效的 UIDVALIDITY，已停止本次扫描': 'Mailbox check stopped because IMAP did not return a valid UIDVALIDITY.',
    'IMAP 退出会话时连接中断': 'IMAP connection lost during logout.',
    'IMAP 连接已关闭': 'IMAP connection closed.',
    '邮件头总长度超过限制': 'The combined message headers exceed the size limit.',
    '单个邮件头长度超过限制': 'A message header exceeds the size limit.',
    '邮件头格式不完整': 'The message headers are incomplete.',
    '无法解析邮件格式': 'Could not parse the message.',
    '发件或收件地址无效，或目标为当前账号': 'Invalid sender or recipient, or the recipient is the current account.',
    '转发链无效或已包含转发目标': 'The forwarding chain is invalid or already includes the destination.',
    'SMTP 必须启用 SSL 或 STARTTLS': 'SMTP requires SSL or STARTTLS.',
    'SMTP 登录失败，请检查授权码及 SMTP 服务开关': 'SMTP login failed. Check your app password and make sure SMTP is enabled.',
    'SMTP 服务器拒绝收件地址': 'The SMTP server rejected the recipient address.',
    'SMTP 服务器不支持所需的加密或认证方式': 'The SMTP server does not support the required encryption or authentication method.',
    'SMTP TLS 握手或证书校验失败': 'SMTP TLS handshake or certificate verification failed.',
    'SMTP 连接或发送超时': 'SMTP connection or send timed out.',
    'SMTP 连接或读取超时': 'SMTP connection or read timed out.',
    'SMTP 操作失败，请检查主机、端口与邮箱设置': 'SMTP operation failed. Check the host, port and mailbox settings.',
    'SMTP 发送失败，请检查账号配置': 'SMTP delivery failed. Check your account settings.',
    'SMTP 退出会话时连接中断': 'SMTP connection lost during logout.',

    // Rule matching, loop prevention and delivery
    '缺少收件账号': 'No receiving account specified.',
    '正则匹配超时，已停止处理此邮件': 'Processing stopped because regular expression matching timed out.',
    '规则匹配失败或正则超时，已停止处理此邮件': 'Processing stopped because rule matching failed or a regular expression timed out.',
    '没有匹配的启用规则': 'No enabled rule matched.',
    '处理期间规则有变更，已停止执行': 'Processing stopped because the rule changed.',
    '回复模板无法渲染，请检查正文和图片': 'Could not render the reply. Check the message body and images.',
    '已达到发送频率上限': 'Sending rate limit reached.',
    '发件人地址缺失、无效或不唯一': 'The sender address is missing, invalid or ambiguous.',
    '来自自身邮箱': 'The sender is one of your own accounts.',
    'Auto-Submitted 标记为自动发送': 'Auto-Submitted identifies an automated message.',
    '存在 X-Auto-Response-Suppress 邮件头': 'The X-Auto-Response-Suppress header is present.',
    '邮件头标记为自动回复': 'The headers identify an automatic reply.',
    'Precedence 标记为群发或自动回复': 'Precedence identifies bulk mail or an automatic reply.',
    'Return-Path 为空，可能为退信': 'The Return-Path is empty. This may be a bounce.',
    '转发链已包含本机账号': 'The forwarding chain already includes a local account.',
    '发件人为系统或无回复地址': 'The sender is a system or no-reply address.',
    '检测到邮件列表或退订特征': 'Detected a mailing list or unsubscribe option.',
    '转发目标地址无效': 'Invalid forwarding address.',
    '转发目标为当前账号': 'The forwarding address is the current account.',
    '转发目标为原发件人': 'The forwarding address is the original sender.',
    '转发目标已在原收件人中': 'The forwarding address is already an original recipient.',
    '转发链过长，无法安全检查': 'The forwarding chain is too long to check safely.',
    '转发目标已在转发链中': 'The forwarding address is already in the forwarding chain.',
  };

  const count = (n, unit) => `${n} ${unit}${n === '1' ? '' : 's'}`;

  function reason(text) {
    if (messages[text]) return messages[text];
    const cooldown = /^该发件人仍在自动回复冷却期内，约剩 (\d+) (分钟|小时)(?: (\d+) 分钟)?$/.exec(text);
    if (cooldown) {
      const [, amount, unit, minutes] = cooldown;
      const duration = count(amount, unit === '小时' ? 'hour' : 'minute')
        + (minutes ? ' ' + count(minutes, 'minute') : '');
      return `The auto-reply cooldown for this sender ends in about ${duration}.`;
    }
    const limit = /^已达到账号每(分钟|小时)发信上限（(\d+) 封），暂停发送$/.exec(text);
    if (limit) {
      const unit = limit[1] === '小时' ? 'hour' : 'minute';
      return `Sending paused. This account reached its limit of ${count(limit[2], 'message')} per ${unit}.`;
    }
    return null;
  }

  return function translateMessage(value) {
    if (typeof value !== 'string' || getLanguage() !== 'en') return value;

    // A subject or body can itself look like a system message. Never split or
    // translate the payload, even if it contains the log separator or newlines.
    if (value.startsWith('将回复 · ')) return value.replace(/^将回复 · /, 'Would reply · ');
    if (value.startsWith('已自动回复 · ')) return value.replace(/^已自动回复 · /, 'Replied · ');
    if (value.startsWith('将转发至 ')) return value.replace(/^将转发至 /, 'Would forward to ');
    if (value.startsWith('已转发至 ')) return value.replace(/^已转发至 /, 'Forwarded to ');

    const translated = reason(value);
    if (translated) return translated;
    const failures = /^(\d+) 封处理失败，见执行日志$/.exec(value);
    if (failures) return `Failed to process ${count(failures[1], 'message')}. Check the logs.`;
    if (value.startsWith('请检查输入字段 ')) return value.replace(/^请检查输入字段 /, 'Check the field ');
    const setting = /^([A-Z_]+) 应为 1 到 (\d+) 之间的整数$/.exec(value);
    if (setting) return `${setting[1]} must be an integer between 1 and ${setting[2]}.`;
    if (value === 'DRY_RUN 应为 true 或 false') return 'DRY_RUN must be true or false.';
    const key = /^已生成本地密钥 (.+)，请妥善保管并单独备份。$/.exec(value);
    if (key) return `Local key created at ${key[1]}. Keep it safe and back it up separately.`;

    // Action outcomes and combined IMAP/SMTP connection errors share a separator.
    const parts = value.split(' · ');
    if (parts.length === 2) {
      const [label, detail] = parts;
      const action = /^(自动回复|转发)(已拦截)?$/.exec(label);
      const detailText = reason(detail);
      if (action && detailText) {
        const kind = action[1] === '自动回复' ? 'Auto-reply' : 'Forwarding';
        return `${kind} ${action[2] ? 'blocked' : 'failed'} · ${detailText}`;
      }
      if (messages[label] && messages[detail] && (label.startsWith('IMAP ') || label.startsWith('连接失败') || label.startsWith('请检查邮箱地址'))) {
        return messages[label] + ' · ' + messages[detail];
      }
    }
    return value;
  };
})();
