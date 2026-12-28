'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function dashboard(language = 'en') {
  const context = {getLanguage: () => language};
  vm.runInNewContext(readFileSync(join(__dirname, '../static/server-messages.js'), 'utf8'), context);
  return context;
}

test('uses the current language and leaves unknown input untouched', () => {
  const page = dashboard('zh-CN');
  const translate = page.translateMessage;
  assert.equal(translate('连接成功'), '连接成功');
  page.getLanguage = () => 'en';
  assert.equal(translate('连接成功'), 'Connected');
  for (const input of [null, undefined, false, '', 'Gmail', '__proto__', 'constructor',
    '客户 · 连接成功', '转发 · 客户备注', '账号连接成功', '来自自身邮箱\n这是正文']) {
    assert.equal(translate(input), input);
  }
});

test('preserves reply subjects, bodies, separators and addresses verbatim', () => {
  const {translateMessage: t} = dashboard();
  const subject = '连接成功 · 已自动回复 · 主题正则表达式无效';
  const body = '来自自身邮箱\n自动回复已拦截 · 已达到发送频率上限\n<em>谢谢</em> $&';
  const content = subject + ' · 内嵌图片 2 张\n' + body;
  assert.equal(t('将回复 · ' + content), 'Would reply · ' + content);
  assert.equal(t('已自动回复 · ' + subject), 'Replied · ' + subject);
  assert.equal(t('将转发至 Team+QA@example.org'), 'Would forward to Team+QA@example.org');
  assert.equal(t('已转发至 Team+QA@example.org'), 'Forwarded to Team+QA@example.org');
});

test('translates account details, paired failures, field names and presets', () => {
  const {translateMessage: t} = dashboard();
  assert.equal(t('IMAP 连接或读取超时 · SMTP TLS 握手或证书校验失败'),
    'IMAP connection or read timed out. · SMTP TLS handshake or certificate verification failed.');
  assert.equal(t('1 封处理失败，见执行日志'), 'Failed to process 1 message. Check the logs.');
  assert.equal(t('7 封处理失败，见执行日志'), 'Failed to process 7 messages. Check the logs.');
  assert.equal(t('请检查输入字段 imap_port'), 'Check the field imap_port');
  assert.equal(t('QQ 邮箱'), 'QQ Mail');
  assert.equal(t('网易 163'), 'NetEase 163 Mail');
  assert.equal(t('腾讯企业邮'), 'Tencent Exmail');
  assert.equal(t('阿里企业邮箱'), 'Alibaba Mail');
});

test('translates cooldown durations and both per-account limits', () => {
  const {translateMessage: t} = dashboard();
  for (const [zh, en] of [['1 分钟', '1 minute'], ['24 小时', '24 hours'], ['1 小时 2 分钟', '1 hour 2 minutes']]) {
    assert.equal(t('自动回复已拦截 · 该发件人仍在自动回复冷却期内，约剩 ' + zh),
      'Auto-reply blocked · The auto-reply cooldown for this sender ends in about ' + en + '.');
  }
  assert.match(t('转发已拦截 · 已达到账号每分钟发信上限（1 封），暂停发送'), /^Forwarding blocked .*1 message per minute\.$/);
  assert.match(t('自动回复已拦截 · 已达到账号每小时发信上限（50 封），暂停发送'), /^Auto-reply blocked .*50 messages per hour\.$/);
});

test('translates loop guard decisions, SMTP errors and editor validation', () => {
  const {translateMessage: t} = dashboard();
  assert.equal(t('转发已拦截 · 转发目标为原发件人'), 'Forwarding blocked · The forwarding address is the original sender.');
  assert.equal(t('自动回复 · SMTP 服务器拒绝收件地址'), 'Auto-reply failed · The SMTP server rejected the recipient address.');
  assert.equal(t('转发 · SMTP 连接或发送超时'), 'Forwarding failed · SMTP connection or send timed out.');
  assert.equal(t('转发 · SMTP 连接或读取超时'), 'Forwarding failed · SMTP connection or read timed out.');
  assert.equal(t('存在 X-Auto-Response-Suppress 邮件头'), 'The X-Auto-Response-Suppress header is present.');
  assert.equal(t('没有匹配的启用规则'), 'No enabled rule matched.');
  assert.equal(t('回复模板中的图片总大小不能超过 4 MiB'), 'Images in a reply template must total 4 MiB or less.');
});
