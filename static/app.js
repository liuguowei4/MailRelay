'use strict';

const $ = (s, root = document) => root.querySelector(s);
const dialog = $('#modal');
const view = $('#view');
const tabs = {
  accounts: ['mail', '邮箱账号'], rules: ['workflow', '规则配置'],
  protection: ['shield-check', '防护管理'],
  simulate: ['flask-conical', '模拟测试'], logs: ['scroll-text', '执行日志'],
  reports: ['chart-column', '数据统计'],
};
const actions = {
  replied: ['violet','已回复'], forwarded: ['blue','已转发'], dry_run: ['amber','演练'],
  failed: ['red','失败'], skipped: ['gray','已跳过'],
};
let state, accounts = [], rules = [], section, toastTimer, loading = false;
const supports = feature => !!state?.features?.includes(feature);
let token = sessionStorage.getItem('mailrelay-token') || '';
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
const icon = (name, size = '') => `<svg class="icon ${size}" aria-hidden="true"><use href="/icons.svg#${name}"></use></svg>`;
const badge = (color, label) => `<span class="badge ${color}"><i class="dot"></i>${esc(label)}</span>`;
const btn = (act, symbol, label, cls = '', id = '') =>
  `<button type="button" class="btn ${cls}" data-act="${act}" data-id="${id}">${symbol ? icon(symbol) : ''}${label}</button>`;
const tool = (act, symbol, label, id = '') =>
  `<button type="button" class="square ${act.startsWith('delete') ? 'delete' : ''}" data-act="${act}" data-id="${id}" aria-label="${label}" title="${label}">${icon(symbol)}</button>`;
const toggle = (a, type) =>
  `<button type="button" role="switch" aria-label="${a.enabled?t('停用'):t('启用')} ${esc(a.name || a.email)}" aria-checked="${a.enabled}" class="switch" data-act="toggle-${type}" data-id="${a.id}"></button>`;
const address = id => accounts.find(a => a.id === id)?.email || t('全部邮箱');
const time = (ts, full=false) => ts ? new Date(ts*1000).toLocaleString(getLanguage(), {
  timeZone:state.timezone, ...(full ? {month:'2-digit', day:'2-digit'} : {}),
  hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23',
}) : t('尚未检查');

function toast(message) {
  clearTimeout(toastTimer);
  $('#toast').textContent = message;
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 3200);
}

async function api(path, method='GET', body) {
  const headers = {'Content-Type':'application/json'};
  if (token) headers.Authorization = 'Bearer ' + token;
  const res = await fetch('/api/' + path, {method, headers, body:JSON.stringify(body)});
  if (res.status === 401) {
    if (!$('#login')) showLogin();
    throw Error(t('请输入有效的管理令牌'));
  }
  if (res.status === 204) return;
  if (res.ok && path.startsWith('logs/export?') && res.headers.get('content-type')?.includes('text/csv')) {
    return res.blob();
  }
  if (res.ok && path==='settings/backup/export' && res.headers.get('content-type')?.includes('application/octet-stream')) {
    return res.blob();
  }
  if (!res.headers.get('content-type')?.includes('application/json')) throw Error(t('服务暂不可用'));
  const data = await res.json();
  if (!res.ok) throw Error(translateMessage(data.detail) || t('请求未完成'));
  return data;
}

function chart(key, color) {
  const hours = state.hourly[key], max = Math.max(1, ...hours);
  return `<svg class="chart" viewBox="0 0 120 34" aria-label="${t('今日逐小时发送量')}">
    ${hours.map((v,i) => {
      const h = 3 + 28*v/max;
      return `<rect x="${5*i}" y="${33-h}" width="3" height="${h}" rx="1.5" fill="${color}" opacity="${v ? '.86' : '.26'}"><title>${t('{hour} 时 · {n} 封',{hour:i,n:v})}</title></rect>`;
    }).join('')}</svg>`;
}

function overview() {
  const s = state;
  $('#mode').className = 'badge ' + (s.dry_run ? 'amber' : 'green');
  $('#mode').innerHTML = s.dry_run ? `${icon('flask-conical','small')}${t('全局演练')}` : `${icon('radio','small')}${t('实发模式')}`;
  $('#mode').title = s.dry_run ? t('全局演练开启，不会真实发送') : t('仅演练规则不发送');
  $('#checked').textContent = s.last_scan ? t('上次检查 ') + time(s.last_scan) : t('等待首次检查');
  $('#scan').innerHTML = icon('refresh-cw',s.scanning?'animate-spin':'') + (s.scanning ? t('正在检查') : t('立即检查一次'));
  $('#scan').disabled = s.scanning;
  $('#poll').innerHTML = icon('clock-3','small') + t('轮询间隔 {n} 秒',{n:s.poll_interval});
  $('#metrics').innerHTML = `<article class="card metric">
    <h2><span class="${s.paused?'amber':'green'}">${icon('activity','big')}</span>${t('后台监听')}</h2>
    <div class="row"><strong><i class="dot ${s.paused?'off':''}"></i>${s.paused?t('已暂停'):t('运行中')}</strong>
      ${s.paused?btn('resume','play',t('恢复'),'compact'):btn('pause','pause',t('暂停'),'compact')}</div></article>` +
    [['replied','reply',t('今日自动回复'),'violet','#635bff'],['forwarded','forward',t('今日转发'),'blue','#3185ed']].map(
      ([k,symbol,label,color,stroke]) => `<article class="card metric">
      <h2><span class="${color}">${icon(symbol,'big')}</span>${label}</h2>
      <div class="row"><div class="flex items-end gap-2"><span class="number">${s[k]}</span><span class="muted">${t('封',{n:s[k]})}</span></div>${chart(k,stroke)}</div></article>`
    ).join('');
  if (supports('updates')) Updates.poll();
  if (supports('failures')) Failures.notice();
}

// Keep addresses and rule names out of browser history when opening a report row.
let pendingLogFilters = null;
function openLogFilters(filters) {
  pendingLogFilters = filters;
  if (location.hash === '#logs') showTab();
  else location.hash = 'logs';
}

function showTab(preserve = false) {
  const visible = Object.entries(tabs).filter(([key])=>!['protection','reports'].includes(key) || supports(key));
  section = visible.some(([key])=>key===location.hash.slice(1)) ? location.hash.slice(1) : 'accounts';
  const inCenter = location.hash==='#failures' && supports('failures');
  if (inCenter) section = 'logs';
  $('#tabs').innerHTML = visible.map(([key,[symbol,title]]) =>
    `<a href="#${key}" class="tab ${section === key ? 'active' : ''}" ${section===key?'aria-current="page"':''}>${icon(symbol)}${t(title)}</a>`).join('');
  if (section === 'accounts') showAccounts();
  if (section === 'rules') showRules();
  if (section === 'protection') Protection.show(preserve);
  if (section === 'simulate') showSimulation(preserve && $('#simulation'));
  if (section === 'reports') Reports.show(preserve);
  if (inCenter) {
    section = 'failures';
    Failures.show(preserve);
    if (!preserve) $('#tabs').scrollIntoView({block:'start'});
    return;
  }
  if (section === 'logs') {
    if (supports('log_tools')) Logs.show(preserve, pendingLogFilters);
    else showLogs(preserve && $('#filters'));
    if (pendingLogFilters) $('#tabs').scrollIntoView({block:'start'});
  }
  pendingLogFilters = null;
}

function empty(symbol, title, message, button='') {
  return `<div class="empty">${symbol === 'inbox' ? '<img src="/inbox.svg" width="232" height="119" alt="" class="mb-3">' : `<span class="tile violet">${icon(symbol,'big')}</span>`}
    <h2>${title}</h2><p>${message}</p>${button}</div>`;
}
function heading(title, count, extra) {
  return `<div class="section row"><h2 class="paneltitle flex gap-2 items-center">${title} <span class="chip gray">${count}</span></h2>${extra}</div>`;
}
function accountBadge(account) {
  if (!account.enabled) return badge('gray',t('已停用'));
  if (account.status==='ok') return badge('green',t('连接正常'));
  if (account.status!=='error') return badge('gray',t('待检查'));
  const processing = /^\d+ 封处理失败，见执行日志$/.test(account.detail);
  return badge('red',processing?t('上次处理异常'):t('连接异常'));
}
function showAccounts() {
  const add = btn('account','plus',t('添加邮箱'),'primary');
  if (!accounts.length) {
    view.innerHTML = `<article class="card">${empty('inbox',t('还没有添加邮箱'),t('添加邮箱后，即可自动回复和转发收到的邮件。'), add)}</article>`;
    return;
  }
  view.innerHTML = `<article class="card overflow-hidden">${heading(t('邮箱账号'),accounts.length,add)}
    <div class="overflow-x-auto"><table><thead><tr><th>${t('邮箱地址')}</th><th>${t('连接状态')}</th><th>${t('最近巡检')}</th><th>${t('已启用')}</th><th class="text-right">${t('操作')}</th></tr></thead>
    <tbody>${accounts.map(a=>`<tr><td><div class="flex items-center gap-3">
      <span class="tile violet">${icon('mail')}</span>
      <div><p class="text-sm font-medium">${esc(a.email)}</p><p class="hint">${esc(a.imap_host)} · ${a.imap_security==='ssl'?'SSL/TLS':'STARTTLS'}</p>
      ${a.new_only==null?'':`<p class="hint">${a.new_only?(a.baseline_ready?t('仅新邮件'):t('仅新邮件 · 等待首次同步')):t('包含历史未读')}${a.include_read?t(' · 含已读'):''}</p>`}</div></div></td>
      <td><span title="${esc(translateMessage(a.detail))}">${accountBadge(a)}</span>
      ${a.status==='error'?`<p class="hint whitespace-normal max-w-[200px]">${esc(translateMessage(a.detail))}</p>`:''}</td>
      <td class="muted">${time(a.last_checked_at,true)}</td><td>${toggle(a,'accounts')}</td><td>
      <div class="flex justify-end gap-1">${tool('account','pencil',t('编辑邮箱'),a.id)}${tool('delete-accounts','trash-2',t('删除邮箱'),a.id)}</div></td></tr>`).join('')}</tbody></table></div></article>`;
}

function showRules() {
  const add = btn('rule','plus',t('新建规则'),'primary');
  if (!rules.length) {
    view.innerHTML = `<article class="card">${empty('workflow',t('还没有配置规则'),t('设置匹配条件，选择自动回复、转发或同时执行。'), add)}</article>`;
    return;
  }
  view.innerHTML = `<div class="row mb-4"><p class="muted">${t('按优先级从小到大匹配，只执行第一条命中的规则。')}</p>${add}</div><div class="stack">${rules.map(r=>{
    const schedule = Schedule.summary(r);
    const conditions = [[t('发件人包含'),r.sender_contains],[t('发件人正则'),r.sender_regex],[t('主题包含'),r.subject_contains],[t('主题正则'),r.subject_regex],[t('正文包含'),r.body_contains]]
      .filter(x=>x[1]).map(([k,v])=>getLanguage()==='en'?`${k} “${esc(v)}”`:`${k}「${esc(v)}」`).join(t(' 且 '));
    return `<article class="card section stack"><div class="row"><div class="flex items-center gap-2 flex-wrap min-w-0">
      <span class="chip gray">${t('优先级')} ${r.priority}</span><h2 class="font-semibold text-base break-all">${esc(r.name)}</h2>
      ${!r.enabled ? badge('gray',t('已停用')) : r.dry_run || state.dry_run ? badge('amber',r.dry_run?t('规则演练'):t('全局演练')) : badge('green',t('实发'))}</div>
      <div class="flex gap-1 items-center">${toggle(r,'rules')}<span class="mr-1"></span>${tool('rule','pencil',t('编辑规则'),r.id)}${tool('delete-rules','trash-2',t('删除规则'),r.id)}</div></div>
      ${schedule?`<div class="schedule-label">${icon('calendar-days','small')}${esc(schedule)} · ${esc(state.timezone)}</div>`:''}
      <div class="flex flex-wrap gap-3 items-center break-all"><span>${conditions || t('所有通过防循环检查的邮件')}</span>${icon('arrow-right')}
      ${r.reply_enabled ? `<span class="chip violet">${icon('reply','small')}${t('自动回复')}</span>`:''}
      ${r.forward_enabled ? `<span class="inline-flex items-center gap-2 text-blue-700">${icon('forward')}${t('转发至')} ${esc(r.forward_to)}</span>`:''}</div>
      ${r.reply_enabled ? `<p class="break-all"><span class="muted">${t('回复标题')}　</span>${esc(r.reply_subject || t('Re: 原邮件主题'))} ${r.reply_format==='html'?`<span class="chip gray">${t('富文本')}</span>`:''}</p>`:''}
      <div class="muted">${esc(address(r.account_id))}${r.reply_enabled?`　·　<span class="cool-label">${t('回复冷却期')} ${Cooldown.duration(r.cooldown_minutes ?? state.cooldown_minutes)}${Cooldown.help('rule-'+r.id)}</span>`:''}${r.forward_enabled?'　·　'+(r.include_body?t('含正文'):t('仅摘要'))+(r.include_attachments?t('及附件'):''):''}</div></article>`;
  }).join('')}</div>`;
}

function field(label, name, value='', type='text', attrs='') {
  return `<label class="field">${label}<input name="${name}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
}
function options(items, value) {
  return items.map(([k,v])=>`<option value="${esc(k)}" ${String(value)===String(k)?'selected':''}>${esc(v)}</option>`).join('');
}
const select = (label, name, list, val='') => `<label class="field">${label}<select name="${name}">${options(list,val)}</select></label>`;
const check = (label, name, value) => `<label class="check"><input type="checkbox" name="${name}" ${value?'checked':''}>${label}</label>`;
const area = (label, name, value='', rows=4, hint='') => `<label class="field">${label}<textarea name="${name}" rows="${rows}" placeholder="${esc(hint)}">${esc(value)}</textarea></label>`;
const accountOptions = (title=t('全部邮箱')) => [['',title], ...accounts.map(a=>[a.id,a.email])];

function formData(form) {
  const data = Object.fromEntries(new FormData(form));
  for (const input of form.querySelectorAll('input[type=checkbox]')) data[input.name] = input.checked;
  for (const input of form.querySelectorAll('input[type=number][name]')) data[input.name] = Number(input.value);
  if ('account_id' in data) data.account_id = Number(data.account_id) || null;
  return data;
}
function modal(title, content, {id='info',submit='',extra='',narrow=false,locked=false,danger=false}={}) {
  dialog.className = narrow ? 'narrow' : '';
  dialog.innerHTML = `<form id="${id}">
    <div class="dialoghead row"><h2 class="paneltitle" id="dialogTitle">${esc(title)}</h2>
    ${locked?'':tool('close','x',t('关闭'))}</div>
    <div class="section stack">${content}<p id="formError" class="notice red" role="alert" hidden></p></div>
    ${submit?`<div class="dialogfoot">${extra}${locked?'':btn('close','',t('取消'))}<button type="submit" class="btn ${danger?'danger':'primary'}">${submit}</button></div>`:''}</form>`;
  dialog.oncancel = e => {if (locked) e.preventDefault()};
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
dialog.addEventListener('close',()=>{ if (!dialog.open) dialog.replaceChildren() });

function showLogin() {
  // The locked sign-in dialog covers the header, so it needs its own switch.
  const other = getLanguage()==='en' ? 'zh-CN' : 'en';
  const switcher = `<button type="button" id="loginLanguage" class="tool mr-auto" lang="${other}">${icon('languages')}${other==='en'?'English':'简体中文'}</button>`;
  modal(t('登录 MailRelay'),field(t('管理令牌'),'token','','password','required autocomplete="current-password"'),
    {id:'login',narrow:true,locked:true,submit:t('登录'),extra:switcher});
  $('#loginLanguage').onclick = () => setLanguage(other);
}

function accountForm(id) {
  const a = accounts.find(x=>x.id===id) || {enabled:true,new_only:true};
  const presets = state.presets;
  const idx = presets.findIndex(p=>p.imap_host===a.imap_host && p.smtp_host===a.smtp_host);
  const protocol = (key,defaults) => `<div class="protocol">
    ${field(key.toUpperCase()+t(' 服务器'),key+'_host',a[key+'_host'],'text',`required placeholder="${key}.example.com"`)}
    ${field(t('端口'),key+'_port',a[key+'_port']??defaults,'number','required min="1" max="65535"')}
    ${select(t('连接加密'),key+'_security',[['ssl','SSL/TLS'],['starttls','STARTTLS']],a[key+'_security'])}</div>`;
  modal(id?t('编辑邮箱'):t('添加邮箱'),`
    ${select(t('邮箱预设'),'preset',[['',t('自定义服务器')],...presets.map((p,i)=>[i,translateMessage(p.name)])],idx>=0?idx:'')}
    ${field(t('邮箱地址'),'email',a.email,'email','required placeholder="name@example.com" autocomplete="off"')}
    ${field(t('密码或授权码'),'password','','password',`${id?'':'required'} autocomplete="new-password" placeholder="${id?t('留空保留原凭据，修改连接信息时需重新填写'):t('如服务商要求，请使用客户端授权码')}"`)}
    ${protocol('imap',993)}${protocol('smtp',465)}
    ${check(t('启用此账号，定期检查收件箱'),'enabled',a.enabled)}
    ${state.version ? `<div class="mail-scope">
      ${check(t('仅处理新邮件（推荐）'),'new_only',a.new_only)}
      ${supports('include_read')?check(t('同时处理已读的新邮件'),'include_read',a.include_read):''}
      <p class="hint" id="scopeHint" aria-live="polite"></p>
    </div>` : ''}
    <div class="notice ${state.dry_run?'gray':'amber'}">${state.dry_run?t('当前处于全局演练模式，不会真实发信。'):t('实发模式已开启，请留意收件箱中已有的未读邮件。')}${t('测试连接仅登录两个服务器。')}</div>
    <div id="connection" class="grid gap-2" aria-live="polite"></div>`,
    {id:'accountForm',submit:t('保存邮箱'),extra:btn('test','plug',t('测试连接'),'mr-auto')});
  const form = $('#accountForm');
  form.dataset.id = id || '';
  if (form.elements.new_only) {
    const scope = form.elements.new_only;
    function explainScope() {
      const hint = $('#scopeHint',form);
      const include = form.elements.include_read;
      if (include) {
        include.disabled = !scope.checked;
        if (include.disabled) include.checked = false;
      }
      hint.textContent = include?.checked
        ? t('每次开启后，下次成功同步会跳过已有邮件。之后即使先在手机上读过，新来信也会执行规则。')
        : scope.checked
        ? t('首次成功同步时跳过已有邮件。请等待巡检成功后再发新邮件测试。')
        : t('将检查所有尚未处理的未读邮件，包括历史来信。实发时可能批量发送。');
      hint.classList.toggle('warn-text', !scope.checked);
    }
    scope.onchange = explainScope;
    if (form.elements.include_read) form.elements.include_read.onchange = explainScope;
    explainScope();
  }
  form.elements.preset.onchange = e=>{
    const p = presets[e.target.value];
    for (const key of ['imap_host','smtp_host','imap_security','smtp_security','imap_port','smtp_port']) {
      form.elements[key].value = p?.[key] ?? (key.endsWith('security')?'ssl':key.endsWith('port')?(key==='imap_port'?993:465):'');
    }
  };
  for (const proto of ['imap','smtp']) form.elements[proto+'_security'].onchange = e=>{
    form.elements[proto+'_port'].value = e.target.value==='ssl'?(proto==='imap'?993:465):(proto==='imap'?143:587);
  };
  form.oninput = ()=> $('#connection').replaceChildren();
}

async function testConnection(button) {
  const form = button.form;
  if (!form.reportValidity()) return;
  $('#formError').hidden = true;
  const output = $('#connection');
  const data = formData(form);
  delete data.preset;
  output.innerHTML = `<p class="muted">${t('正在验证 IMAP 和 SMTP…')}</p>`;
  const result = await api('accounts/test'+(form.dataset.id?'?account_id='+form.dataset.id:''),'POST',data);
  if (!output.hasChildNodes()) return;
  output.innerHTML = Object.entries(result).map(([name,v]) =>
    `<p class="notice ${v.ok?'green':'red'}">${name.toUpperCase()} · ${esc(translateMessage(v.detail))}</p>`).join('');
  output.scrollIntoView({block:'center'});
  await refresh();
}

async function ruleForm(id) {
  const r = id ? await api('rules/'+id) : {
    enabled:true, priority:100, dry_run:true, reply_enabled:true, include_body:true,
    reply_template:t('您好，{{sender_name}}！\n\n已收到您的邮件「{{subject}}」，我会尽快回复。')
  };
  const hasConditions = r.sender_contains || r.sender_regex || r.subject_contains || r.subject_regex || r.body_contains || (!supports('schedule') && r.time_start);
  modal(id?t('编辑规则'):t('新建规则'),`
    ${field(t('规则名称'),'name',r.name,'text',`required maxlength="100" placeholder="${t('例如，非工作时间自动回复')}"`)}
    <div class="split">${select(t('适用范围'),'account_id',accountOptions(),r.account_id??'')}${field(t('优先级（数字小的优先）'),'priority',r.priority,'number','min="0" max="99999" required')}</div>
    <details class="rule-conditions border-t pt-4" ${!id || hasConditions?'open':''}>
    <summary class="row"><b>${t('匹配条件')}</b><span class="tool"><span id="conditionSummary" class="hint"></span>${icon('chevron-down')}</span></summary>
    <div class="stack mt-2">
    <p class="muted">${t('所有已填条件须同时满足。全部留空时匹配所有通过检查的邮件。')}</p>
    <div class="split">${field(t('发件人邮箱包含'),'sender_contains',r.sender_contains)}${field(t('发件人正则'),'sender_regex',r.sender_regex)}</div>
    <div class="split">${field(t('主题包含'),'subject_contains',r.subject_contains)}${field(t('主题正则'),'subject_regex',r.subject_regex)}</div>
    ${area(t('正文关键词（每行一个，命中任意一个即可）'),'body_contains',r.body_contains,2)}
    ${supports('schedule')?'':`<div class="split">${field(t('开始时间'),'time_start',r.time_start,'time')}${field(t('结束时间'),'time_end',r.time_end,'time')}</div>
    <p class="hint">${esc(state.timezone)} · ${t('可跨午夜，起止时间均留空表示全天')}</p>`}
    </div></details>
    ${supports('schedule') ? Schedule.markup(r) : ''}
    <div class="border-t pt-4 flex justify-between">${check(t('自动回复'),'reply_enabled',r.reply_enabled)}</div>
    <div id="replyFields" class="stack">${Cooldown.markup(r.cooldown_minutes)}${supports('templates') ? Templates.markup() : ''}${ReplyEditor.markup()}
      <div id="draftPreview" aria-live="polite" hidden></div>
    </div>
    ${check(t('自动转发'),'forward_enabled',r.forward_enabled)}
    <div id="forwardFields" class="grid gap-3">${field(t('转发目标'),'forward_to',r.forward_to,'email')}
    <div class="flex gap-5">${check(t('保留正文'),'include_body',r.include_body)}${check(t('保留附件'),'include_attachments',r.include_attachments)}</div></div>
    <div class="border-t pt-4 flex gap-6">${check(t('启用规则'),'enabled',r.enabled)}${check(t('演练模式（Dry-Run）'),'dry_run',r.dry_run)}</div>
    <p class="notice amber" id="effective"></p>`,{id:'ruleForm',submit:t('保存规则'),extra:btn('preview','eye',t('预览回复'),'mr-auto')});
  const form = $('#ruleForm');
  form.dataset.id = id || '';
  ReplyEditor.init(form,r);
  Templates.init(form,r);
  Schedule.init(form,r);
  Cooldown.init(form);
  form.addEventListener('input', () => {
    form.previewRequest = null;
    $('#draftPreview',form).hidden = true;
  });
  form.onchange = () => {
    const inputs = form.elements;
    const filterCount = ['sender_contains','sender_regex','subject_contains','subject_regex','body_contains','time_start']
      .filter(name=>inputs[name].value && (name!=='time_start' || !supports('schedule'))).length;
    $('#conditionSummary',form).textContent = filterCount ? t('{n} 项条件',{n:filterCount}) : t('所有通过检查的邮件');
    for (const k of ['reply','forward']) $('#'+k+'Fields').hidden = !inputs[k+'_enabled'].checked;
    inputs.forward_to.disabled = !inputs.forward_enabled.checked;
    inputs.forward_to.required = inputs.forward_enabled.checked;
    $('[data-act="preview"]', form).hidden = !inputs.reply_enabled.checked;
    $('#effective').textContent = state.dry_run?t('全局演练已开启，所有规则只记录预览。'):inputs.dry_run.checked?t('本规则只记录预览，不会发送。'):t('本规则将真实发信，请确认条件和目标地址。');
  };
  form.onchange();
}

// Only the server's normalized, allow-listed markup is used here. Text and
// titles always go through textContent, including legacy plain-text rules.
function replyPreview(container, result) {
  const title = document.createElement('strong');
  title.textContent = result.reply_subject;
  const body = document.createElement('div');
  if (result.reply_html) {
    body.className = 'reply-rich';
    body.innerHTML = result.reply_html;
    for (const link of body.querySelectorAll('a')) {
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
    }
  } else {
    body.className = 'whitespace-pre-wrap';
    body.textContent = result.reply;
  }
  container.className = 'reply-preview';
  container.replaceChildren(title,body);
}

async function previewDraft(form) {
  $('#formError',form).hidden = true;
  const target = $('#draftPreview',form);
  const request = form.previewRequest = {};
  target.hidden = true;
  const result = await api('rules/preview?lang='+getLanguage(),'POST',ReplyEditor.read(form));
  if (!form.isConnected || request !== form.previewRequest) return;
  replyPreview(target,result);
  const caption = document.createElement('p');
  caption.className = 'hint';
  caption.textContent = t('示例来信 · Alex <alex@example.org> · 合作咨询　仅预览，未保存或发送');
  target.prepend(caption);
  target.hidden = false;
  target.scrollIntoView({block:'center'});
}
function showSettings() {
  modal(t('运行设置'),`<div class="notice ${state.dry_run?'amber':'green'}">${state.dry_run?t('全局演练中，所有规则只记录预览，不调用 SMTP。'):t('全局实发已开启，单条规则仍可独立演练。')}</div>
    ${Cooldown.markup(state.cooldown_override_minutes,true)}
    <p class="hint">${t('保存后立即应用于跟随默认值的规则。已单独设置冷却期的规则不受影响。')}</p>
    <div class="stack border-t pt-4">${[[t('轮询间隔'),state.poll_interval+t(' 秒')],[t('单账号每分钟上限'),state.per_minute+t(' 封',{n:state.per_minute})],[t('单账号每小时上限'),state.per_hour+t(' 封',{n:state.per_hour})],[t('时区'),state.timezone]].map(([k,v])=>`<p class="row"><span class="muted">${k}</span>${esc(v)}</p>`).join('')}</div>
    <p class="muted">${state.desktop?t('在桌面启动器切换实发或设置登录自启。右键托盘图标可暂停、恢复或退出。'):t('轮询间隔、发信上限、时区和全局演练请在 .env 中调整，重启后生效。')}</p>
    ${state.scan_workers ? `<p class="row"><span class="muted">${t('同时巡检邮箱上限')}</span>${esc(state.scan_workers)}</p>`:''}
    ${supports('updates') ? Updates.panel() : ''}
    ${state.version ? Backups.panel() : ''}
    ${token ? btn('logout','log-out',t('退出登录')):''}`,{id:'settingsForm',narrow:true,submit:t('保存设置')});
  Cooldown.init($('#settingsForm'));
  if (supports('updates')) Updates.init();
}
function showHelp() {
  modal(t('使用指南'),`<b>${t('1　接入邮箱')}</b><p class="muted">${t('在邮箱服务商处开启 IMAP 和 SMTP，按要求生成应用专用密码或授权码。选择预设，测试两个连接后保存。')}</p>
  <b>${t('2　配置规则')}</b><p class="muted">${t('按优先级从小到大检查，只执行首条命中规则。可自定义标题，在正文中插入图片和分割线，点击「预览回复」检查排版。每个账号按发件人记录回复时间。可在运行设置调整默认冷却期，或在单条规则里单独指定。')}</p>
  ${supports('schedule')?`<p class="muted">${t('在「自动回复」里套用模板，再展开「生效时间」选择日期、星期和时段。模板只复制标题和正文，不会替你设置时间。需要拦截某个发件人或解除冷却时，请打开「防护管理」。')}</p>`:''}
  <b>${t('3　模拟来信')}</b><p class="muted">${t('切到模拟测试，检查规则、回复模板和防循环结果。模拟不会发送或写入日志。没有账号时，也可以测试全局规则。')}</p>
  ${supports('reports')?`<p class="muted">${t('在「数据统计」点选日期、结果或排行可查看对应的执行日志。导出时默认隐藏地址、规则名称、主题和详情。日志默认长期保留，可在「执行日志」中调整。')}</p>`:''}
  <b>${t('4　查看日志并决定是否实发')}</b><p class="muted">${t('演练会记入日志，已处理的邮件不会因关闭演练而补发。要真实发送，请{step}，同时关闭目标规则的演练开关。',{step:state.desktop?t('在 MailRelay 桌面窗口关闭全局演练'):t('将 .env 的 DRY_RUN 设为 false 并重启')})}</p>`);
}

const samples = [
  ['普通来信',{}],
  ['自动回复 · Auto-Submitted',{'Auto-Submitted':'auto-replied'}],
  ['禁止自动回复 · X-Auto-Response-Suppress',{'X-Auto-Response-Suppress':'All'}],
  ['群发 · Precedence',{'Precedence':'bulk'}],
  ['退订 · List-Unsubscribe',{'List-Unsubscribe':'<mailto:unsubscribe@example.org>'}],
  ['转发链 · X-Forwarded-For',{'X-Forwarded-For':'team@example.org'}],
  ['自定义邮件头',null]
];
function showSimulation(previous) {
  view.innerHTML = `<div class="grid gap-5 md:grid-cols-2 items-start">
    <form class="card section stack" id="simulation">
      <div class="row"><h2 class="paneltitle">${t('模拟来信')}</h2>${badge('violet',t('仅预览'))}</div>
      ${select(t('收件邮箱'),'account_id',accountOptions(t('仅测试全局规则')),accounts[0]?.id)}
      ${supports('schedule') ? `<div>${field(t('模拟时间（可选）')+' · '+esc(state.timezone),'simulated_at','','datetime-local','max="9999-12-31T23:59"')}
        <p class="hint mt-2">${t('留空使用当前时间。指定时间仅用于匹配规则和预览，冷却和发信额度始终按实际时间检查。')}</p></div>`:''}
      <div class="split">${field(t('发件人邮箱'),'sender_email','alex@example.org','email','required')}${field(t('发件人名称'),'sender_name','Alex')}</div>
      ${field(t('邮件主题'),'subject',t('合作咨询'))}
      ${area(t('邮件正文'),'body',t('你好，请问何时方便沟通合作细节？'),4)}
      ${select(t('邮件头预设'),'sample',samples.map(([k],i)=>[i,t(k)]))}
      <div id="customHeaders" hidden>${area(t('自定义邮件头（每行一项）'),'rawHeaders','',3,'Auto-Submitted: auto-replied')}</div>
      <button type="submit" class="btn primary">${icon('play')}${t('运行模拟')}</button>
    </form>
    <div class="card section stack"><h2 class="paneltitle">${t('测试结果')}</h2><div id="result" aria-live="polite">${empty('flask-conical',t('等待测试'),t('模拟不会发送邮件、写入日志或占用额度。'))}</div></div></div>`;
  const f = $('#simulation');
  f.elements.sample.onchange = () => {
    const sample = samples[Number(f.elements.sample.value)][1];
    $('#customHeaders').hidden = !Object.keys(sample||{}).length && sample!==null;
    f.elements.rawHeaders.value = Object.entries(sample||{}).map(([k,v])=>k+': '+v).join('\n');
  };
  if (previous) {
    // Localize untouched examples, but preserve the inputs used by a preview.
    for (const input of previous.elements) {
      if (!input.name) continue;
      if (!previous.preview && ['subject','body'].includes(input.name) && input.value===input.defaultValue) continue;
      f.elements[input.name].value = input.value;
    }
    $('#customHeaders').hidden = $('#customHeaders',previous).hidden;
    f.preview = previous.preview;
    if (f.preview?.response) renderSimulation(f.preview.data, f.preview.response);
    else if (f.preview) f.querySelector('button[type=submit]').disabled = true;
  }
}
async function simulate(form) {
  const {sample, rawHeaders, ...data} = formData(form);
  data.headers = {};
  for (const line of rawHeaders.split('\n').filter(s=>s.trim())) {
    const pos = line.indexOf(':');
    if (pos<=0) throw Error(t('邮件头应为 名称: 值'));
    const k = line.slice(0,pos).trim().toLowerCase();
    if (!/^[a-z0-9-]+$/.test(k)) throw Error(t('邮件头名称无效'));
    const v = line.slice(pos+1).trim();
    data.headers[k] = Object.hasOwn(data.headers,k) ? data.headers[k]+', '+v : v;
  }
  const preview = {data};
  form.preview = preview;
  try {
    preview.response = await api('rules/simulate','POST',data);
    if ($('#simulation')?.preview !== preview) return;
    renderSimulation(data, preview.response);
    if (innerWidth<768) $('#result').scrollIntoView({block:'center'});
  } finally {
    const current = $('#simulation');
    if (current?.preview === preview) {
      if (!preview.response) delete current.preview;
      $('button[type=submit]',current).disabled = false;
    }
  }
}
function renderSimulation(data, r) {
  const result = $('#result');
  const blocked = r.blocked || r.outcomes.some(x=>x.kind && x.action==='skipped');
  const failed = r.outcomes.some(x=>x.action==='failed');
  const forward = r.forward ? `${t('转发至')} ${r.forward}\nFwd: ${data.subject}\n${t('发件人：')}${data.sender_name} <${data.sender_email}>\n${r.include_attachments?t('保留附件'):t('不含附件')}${r.include_body?'\n\n'+data.body:'\n'+t('仅保留摘要')}`:'';
  result.innerHTML = `<div class="stack">
    ${data.simulated_at?`<div class="row"><span class="muted">${t('模拟时间')}</span><span>${esc(data.simulated_at.replace('T',' '))} · ${esc(state.timezone)}</span></div>`:''}
    ${r.sender_policy?`<div class="row"><span class="muted">${t('发件人名单')}</span>${r.sender_policy==='allow'?badge('blue',t('命中白名单')):badge('red',t('命中黑名单'))}</div>`:''}
    <div class="row"><span class="muted">${t('命中规则')}</span><b class="break-all">${esc(r.rule || (r.blocked?t('守卫先行拦截'):t('未命中')))}</b></div>
    <div class="row"><span class="muted">${t('防循环与频控')}</span>${blocked?badge('amber',t('已拦截')):failed?badge('red',t('失败')):badge('green',t('通过'))}</div>
    ${r.outcomes.filter(x=>x.action!=='dry_run').map(x=>`<p class="notice ${x.action==='failed'?'red':'amber'}">${esc(translateMessage(x.reason))}</p>`).join('')}
    ${r.reply_subject?`<b>${t('回复预览')}</b><div id="replyPreview"></div>`:''}
    ${forward?`<b>${t('转发预览')}</b><div class="preview">${esc(forward)}</div>`:''}
    <p class="hint">${t('仅模拟，未发送邮件。')}${data.account_id?t('已按所选账号检查。'):t('未选择账号，未读取历史额度。')}</p></div>`;
  if (r.reply_subject) replyPreview($('#replyPreview',result),r);
}

// A source installation may still be serving the dashboard from a pre-1.3 worker.
let page = 0, logRequest = 0;
function showLogs(previous) {
  if (!previous) page = 0;
  view.innerHTML = `<div class="card overflow-hidden"><form id="filters" class="section flex items-end gap-3 flex-wrap">
    ${select(t('执行结果'),'action',[['',t('所有结果')], ...Object.entries(actions).map(([k,v])=>[k,t(v[1])])])}
    ${select(t('邮箱账号'),'account_id',accountOptions())}
    <div class="flex-1 min-w-[180px]">${field(t('搜索日志'),'search','','search',`maxlength="200" placeholder="${t('发件人、主题、规则或原因')}"`)}</div>
    <button type="submit" class="btn">${icon('search')}${t('查询')}</button></form>
    <div id="logs"></div></div>`;
  if (previous) {
    for (const [name,value] of new FormData(previous)) $('#filters').elements[name].value = value;
  }
  $('#filters').onchange = e => {if (e.target.tagName==='SELECT') $('#filters').requestSubmit()};
  loadLogs().catch(e=>toast(e.message));
}
async function loadLogs() {
  const node = $('#logs'), query = new URLSearchParams(new FormData($('#filters')));
  if (!query.get('account_id')) query.delete('account_id');
  const request = ++logRequest;
  const rows = await api(`logs?${query}&offset=${page*25}&limit=26`);
  if (request!==logRequest) return;
  node.innerHTML = (rows.length ? `<div class="overflow-x-auto"><table>
    <thead><tr><th>${t('时间 / 账号')}</th><th>${t('发件人 / 主题')}</th><th>${t('命中规则')}</th><th>${t('结果')}</th><th>${t('详情')}</th></tr></thead>
    <tbody>${rows.slice(0,25).map(r=>`<tr><td>${time(r.created_at,true)}<p class="hint">${esc(r.account_email)}</p></td>
    <td class="wrapcell">${esc(r.sender||'—')}<p class="muted">${esc(r.subject||'—')}</p></td>
    <td class="wrapcell">${esc(r.rule_name||'—')}</td><td>${badge(actions[r.action][0],t(actions[r.action][1]))}</td>
    <td class="wrapcell">${r.reason.length>70||r.reason.includes('\n')?`<details><summary>${t('查看详情')}</summary><p class="whitespace-pre-wrap">${esc(translateMessage(r.reason))}</p></details>`:esc(translateMessage(r.reason))}</td></tr>`).join('')}</tbody></table></div>` :
    empty('scroll-text',t('没有符合条件的记录'),t('后台处理的邮件和执行结果会显示在这里。'))) +
    ((page||rows.length>25)?`<div class="section row"><span class="muted">${t('第 {page} 页',{page:page+1})}</span><div class="flex gap-2">${page?btn('prev','',t('上一页'),'compact'):''}${rows.length>25?btn('next','',t('下一页'),'compact'):''}</div></div>`:'');
}

async function refresh(full = false) {
  const prev = JSON.stringify(accounts);
  const priorMinutes = state?.cooldown_minutes, priorRules = rules, priorMode = state?.dry_run;
  [state, accounts, rules] = await Promise.all([api('overview'),api('accounts'),api('rules?summary=true')]);
  overview();
  if (full || !section) showTab();
  else if (section==='accounts' && prev!==JSON.stringify(accounts)) showAccounts();
  else if (section==='protection') Protection.refresh();
  else if (section==='reports') Reports.refresh();
  else if (section==='failures') Failures.refresh();
  else if (section==='rules' && (priorMode!==state.dry_run || priorMinutes!==state.cooldown_minutes || JSON.stringify(priorRules)!==JSON.stringify(rules))) showRules();
}
function errorMessage(err) {
  if (dialog.open) {
    const node = $('#formError');
    node.textContent = err.message;
    node.hidden = false;
    node.scrollIntoView({block:'center'});
  } else toast(err.message);
}
async function perform(button) {
  const act = button.dataset.act, id = Number(button.dataset.id);
  if (act==='close') return dialog.close();
  if (!state) return;
  if (act==='help') return showHelp();
  if (act==='logout') {sessionStorage.removeItem('mailrelay-token'); return location.reload()}
  if (act==='settings') return showSettings();
  if (act==='export' || act==='import') return Backups.show(act);
  if (act==='rule') return ruleForm(id);
  if (act==='account') return accountForm(id);
  if (act==='test') return testConnection(button);
  if (act==='preview') return previewDraft(button.form);
  if (act==='prev' || act==='next') {page += act==='next'?1:-1; return loadLogs()}
  if (['pause','resume','scan'].includes(act)) {
    await api('worker/'+act,'POST');
    toast({pause:t('已暂停定时检查'),resume:t('已恢复定时检查'),scan:accounts.some(a=>a.enabled)?t('已开始检查邮箱'):t('检查完成，暂无启用的邮箱')}[act]);
    await refresh();
    if (act==='scan') {
      if (section==='logs') await refreshLogs();
      if (state.scanning) setTimeout(monitor,900);
    }
    return;
  }
  const [op, type] = act.split('-');
  const isAccount = type==='accounts';
  const item = (isAccount?accounts:rules).find(x=>x.id===id);
  if (op==='toggle') {
    if (!isAccount && !item.enabled && supports('conflicts') && !await Conflicts.approve(id, null, button)) return;
    await api(`${type}/${id}`,'PATCH',{enabled:!item.enabled});
    await refresh(true);
  }
  if (op==='delete') {
    modal(isAccount?t('删除邮箱'):t('删除规则'),`<p class="break-all">${t('确认删除「{name}」？',{name:esc(item.email||item.name)})}${isAccount?t('该邮箱的专属规则也将删除，历史日志保留。'):''}</p>`,
      {id:'deleteForm', narrow:true, danger:true, submit:t('确认删除')});
    $('#deleteForm').dataset.url = `${type}/${id}`;
  }
}
async function submitForm(form) {
  if (form.id==='backupForm') return Backups.submit(form);
  const id = form.dataset.id, data = formData(form);
  if (form.id==='login') {
    token = data.token.trim();
    await refresh(true);
    sessionStorage.setItem('mailrelay-token',token);
    return dialog.close();
  }
  if (form.id==='simulation') return simulate(form);
  if (form.id==='filters') {page=0; return loadLogs()}
  if (form.id==='deleteForm') await api(form.dataset.url,'DELETE');
  else if (form.id==='settingsForm') await api('settings/cooldown','PUT',{cooldown_minutes:Cooldown.read(form)});
  else if (form.id==='accountForm' || form.id==='ruleForm') {
    const base = form.id==='accountForm'?'accounts':'rules';
    if (form.id==='ruleForm') Object.assign(data,ReplyEditor.read(form),{cooldown_minutes:Cooldown.read(form)});
    if (form.id==='ruleForm' && $('.schedule',form)) data.weekdays = Schedule.read(form);
    delete data.preset;
    if (form.id==='ruleForm' && data.enabled && supports('conflicts') && !await Conflicts.approve(id, data, form)) return;
    await api(base+(id?'/'+id:''),id?'PUT':'POST',data);
  } else return;
  dialog.close();
  toast(form.id==='deleteForm'?t('已删除'):t('已保存'));
  await refresh(form.id!=='settingsForm');
}
async function busy(button, callback) {
  button.disabled = true;
  try {await callback()} catch(e) {errorMessage(e)} finally {
    button.disabled = button.id==='scan' && !!state?.scanning;
  }
}
document.addEventListener('click', e=>{
  const el = e.target.closest('[data-act]');
  if (el) busy(el,()=>perform(el));
});
document.addEventListener('submit', e=>{
  e.preventDefault();
  busy(e.submitter || e.target.querySelector('button[type=submit]'),()=>submitForm(e.target));
});
window.addEventListener('hashchange',()=>{if (state) showTab()});
document.addEventListener('mailrelay-language', () => {
  $('#toast').hidden = true;
  if (state) {
    overview();
    showTab(true);
  }
  const login = $('#login');
  if (login) {
    const value = login.elements.token.value;
    showLogin();
    $('#login').elements.token.value = value;
    $('#login').elements.token.focus();
  }
});
initLanguagePicker();
function refreshLogs() {
  if (supports('log_tools')) return Logs.refresh();
  if (!$('#logs details[open]')) return loadLogs();
}
async function monitor() {
  if (loading || (document.hidden && state) || dialog.open) return;
  loading = true;
  try {
    const scanning = state?.scanning;
    await refresh();
    if (section==='logs') await refreshLogs();
    if (scanning && state.scanning) setTimeout(monitor,1500);
  } catch(e) {
    if (!dialog.open) {
      $('#checked').textContent=t('连接中断，正在重试');
      errorMessage(e);
    }
  } finally {loading=false}
}
monitor();
document.addEventListener('visibilitychange', () => { if (!document.hidden) monitor() });
setInterval(monitor,10000);
