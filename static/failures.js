'use strict';

Object.assign(english, {
  '收信登录失败': 'IMAP sign-in failed',
  '发信登录失败': 'SMTP sign-in failed',
  '连续三次巡检异常': 'Three consecutive check failures',
  '发信异常': 'Sending problem',
  '已恢复': 'Recovered',
  '另有 {n} 项': '{n} more',
  '近期恢复': 'Recent recoveries',
  '恢复后不会自动重发之前的邮件。': 'Recovery does not resend previous messages.',
  '全部状态': 'All statuses',
  '明确未发送': 'Not sent',
  '投递结果未知': 'Delivery uncertain',
  '已重试': 'Retried',
  '其他失败': 'Other failures',
  '核对邮箱授权码和协议开关，保存后测试连接。': 'Check the app password and protocol settings. Save and test the connection.',
  '请核对收件地址和对方邮箱状态。': 'Check the recipient address and mailbox status.',
  '请检查网络、服务器地址、端口和加密方式。': 'Check connectivity, server names, ports and encryption settings.',
  '请检查规则条件、时间和回复模板。': 'Check the rule conditions, schedule and reply template.',
  '请核对日志和邮箱状态。': 'Check the logs and mailbox status.',
  '服务器可能已接收邮件。请先核对服务商投递记录，避免重复发送。': 'The server may have accepted this message. Verify delivery with your provider to avoid duplicates.',
  '已提交过重试，请在执行日志中核对后续结果。': 'A retry was already requested. Check the subsequent log entries for its outcome.',
  '返回执行日志': 'Back to logs',
  '刷新记录': 'Refresh entries',
  '失败类型': 'Failure status',
  '正在读取失败记录…': 'Loading failures…',
  '没有符合条件的失败记录': 'No matching failures',
  '巡检或发信出现异常时，可在此查看原因和处理建议。': 'Check here for mailbox and delivery errors and recommended actions.',
  '失败时间': 'Failure time',
  '巡检或处理异常': 'Mailbox or processing issue',
  '查看并重试': 'Review and retry',
  '重试转发': 'Retry forwarding',
  '重试自动回复': 'Retry auto-reply',
  '收件地址': 'Recipient',
  '仅重试选中的动作。程序会重新读取原邮件，核对规则、冷却和发信限制。': 'Only this action will be retried. MailRelay will fetch the original message again and check the rule, cooldown and sending limits.',
  '我已核对收件地址，确认真实发送': 'I checked the recipient and want to send this message now',
  '确认重试': 'Confirm retry',
  '正在重试…': 'Retrying…',
  '重试已提交至邮件服务器': 'The mail server accepted the retry.',
  '重试仍未成功，请查看最新记录。': 'Retry unsuccessful. Check the latest entry.',
  '无法确认本次操作结果，请刷新并核对日志。': 'Could not confirm the outcome. Refresh and check the logs.',
  '仅当明确未发送且原邮件与规则可核验时，才支持手动重试。': 'Only confirmed unsent actions with a verifiable message and rule can be retried.',
  '当前为全局演练，无法重试。': 'Retry is unavailable during global dry run.',
});

const Failures = (() => {
  const status = {
    unsent:['red','明确未发送'], unknown:['amber','投递结果未知'],
    retried:['blue','已重试'], other:['gray','其他失败'],
  };
  const advice = {
    auth:'核对邮箱授权码和协议开关，保存后测试连接。',
    recipient:'请核对收件地址和对方邮箱状态。',
    connection:'请检查网络、服务器地址、端口和加密方式。',
    rule:'请检查规则条件、时间和回复模板。',
    inspect:'请核对日志和邮箱状态。',
    verify:'服务器可能已接收邮件。请先核对服务商投递记录，避免重复发送。',
    history:'已提交过重试，请在执行日志中核对后续结果。',
  };
  const events = {auth:'收信登录失败',smtp_auth:'发信登录失败',error:'连续三次巡检异常',send:'发信异常'};
  const label = item => esc(accounts.find(a=>a.id===item.account_id)?.email || '#'+item.account_id);
  const incident = item => `<b>${t(events[item.event])}</b> · <bdi>${label(item)}</bdi>`;
  let sequence = 0, page = 0, account = '', filter = '', busySending = false;
  const size = 15;

  function notice() {
    const box = $('#healthNotice'), {active,recovered} = state.health;
    const item = active[0] || recovered[0];
    const resolved = !active.length;
    box.hidden = !item || (resolved && Date.now()/1000 - item.recovered_at > 90);
    if (box.hidden) return;
    const text = resolved ? t('已恢复')+' · ' : '';
    const more = active.length>1 ? ' · '+t('另有 {n} 项',{n:active.length-1}) : '';
    const body = `<div class="notice row ${resolved?'green':'red'}">
      <span>${icon(resolved?'circle-check':'bell')}${text}${incident(item)}${more}</span>
      <a href="#failures">${t('失败处理中心')}${icon('chevron-right','small')}</a>
    </div>`;
    if (box.dataset.content !== body) {
      box.innerHTML = body;
      box.dataset.content = body;
    }
  }

  function health() {
    const {active,recovered} = state.health;
    const entry = item => `<div class="row"><span>${incident(item)}</span>
      <span class="hint">${esc(time(item.recovered_at || item.started_at,true))}</span></div>`;
    return active.map(entry).join('') + (recovered.length ? `<details>
      <summary>${t('近期恢复')} · ${recovered.length}</summary>
      <p class="hint">${t('恢复后不会自动重发之前的邮件。')}</p>${recovered.map(entry).join('')}</details>` : '');
  }

  function canRetry(row) {
    return !state.dry_run && row.state==='unsent' && !!row.retry_token && !!row.target &&
      ['reply','forward'].includes(row.kind);
  }

  function card(row,index) {
    const [color,title] = status[row.state] || status.other;
    const kind = row.kind==='reply' ? t('自动回复') : row.kind==='forward' ? t('自动转发') : '';
    return `<article class="failure-row">
      <div class="failure-source">
        <p><bdi>${esc(row.subject || t('巡检或处理异常'))}</bdi></p>
        <p class="muted"><bdi>${esc(row.account_email)}</bdi></p>
        <p class="hint">${esc(time(row.created_at,true))} ${row.rule_name ? ' · '+esc(row.rule_name):''}</p>
        ${row.target ? `<p class="hint">${t('收件地址')} · <bdi>${esc(row.target)}</bdi></p>` : ''}
      </div>
      <div class="failure-detail">
        <div>${badge(color,t(title))} ${kind ? '<span class="muted">'+kind+'</span>':''}</div>
        <p>${esc(translateMessage(row.reason))}</p>
        <p class="muted">${t(advice[row.advice] || advice.inspect)}</p>
      </div>
      ${canRetry(row) ? `<button type="button" data-retry="${index}" class="btn compact">${icon('rotate-ccw','small')}${t('查看并重试')}</button>`:''}
    </article>`;
  }

  function review(row) {
    if (!canRetry(row) || busySending) return;
    const fields = [['失败时间',time(row.created_at,true)],['收件邮箱',row.account_email],
      ['邮件主题',row.subject],['命中规则',row.rule_name],['收件地址',row.target]];
    modal(t(row.kind==='reply'?'重试自动回复':'重试转发'),`
      <dl>${fields.map(([key,value])=>`<dt>${t(key)}</dt><dd><bdi>${esc(value)}</bdi></dd>`).join('')}</dl>
      <p class="notice amber">${t('仅重试选中的动作。程序会重新读取原邮件，核对规则、冷却和发信限制。')}</p>
      ${check(t('我已核对收件地址，确认真实发送'),'consent',false)}`,
      {id:'retryAction',submit:t('确认重试'),narrow:true});
    const form = $('#retryAction'), confirm = $('button[type=submit]',form);
    const consent = form.elements.consent;
    confirm.disabled = true;
    consent.required = true;
    consent.onchange = ()=>{confirm.disabled = !consent.checked};
    form.onsubmit = async e => {
      e.preventDefault();
      e.stopPropagation();
      if (busySending || confirm.disabled || !consent.checked || !canRetry(row)) return;
      busySending = true;
      confirm.textContent = t('正在重试…');
      consent.disabled = confirm.disabled = true;
      for (const el of form.querySelectorAll('[data-act=close]')) el.disabled = true;
      dialog.oncancel = event=>event.preventDefault();
      try {
        const result = await api('failures/'+row.id+'/retry','POST',{confirm:true,token:row.retry_token});
        dialog.close();
        toast(t(result.action==='failed'?'重试仍未成功，请查看最新记录。':'重试已提交至邮件服务器'));
      } catch (err) {
        if (form.isConnected) {
          dialog.oncancel = null;
          for (const el of form.querySelectorAll('[data-act=close]')) el.disabled = false;
          confirm.textContent = t('确认重试');
          const error = $('#formError',form);
          error.hidden = false;
          error.textContent = err instanceof TypeError ? t('无法确认本次操作结果，请刷新并核对日志。') : err.message;
        }
      } finally {
        busySending = false;
        if (section==='failures') {
          await load();
          if (!dialog.open) monitor();
        }
      }
    };
  }

  async function load() {
    const mine = ++sequence, rows = $('#failureRows');
    if (!rows) return;
    const params = new URLSearchParams({limit:size,offset:page*size});
    if (account) params.set('account_id',account);
    if (filter) params.set('state',filter);
    try {
      const result = await api('failures?'+params);
      if (mine!==sequence || !rows.isConnected) return;
      if (page && page*size>=result.total) {
        page = Math.max(0,Math.ceil(result.total/size)-1);
        return load();
      }
      const open = $('#incidents details')?.open;
      $('#incidents').innerHTML = health();
      if (open && $('#incidents details')) $('#incidents details').open = true;
      $('#failureCount').textContent = result.total;
      $('#retryHint').textContent = state.dry_run ? t('当前为全局演练，无法重试。') :
        t('仅当明确未发送且原邮件与规则可核验时，才支持手动重试。');
      rows.innerHTML = result.total ? result.entries.map(card).join('') :
        empty('circle-check',t('没有符合条件的失败记录'),t('巡检或发信出现异常时，可在此查看原因和处理建议。'));
      rows.onclick = e=>{
        const button = e.target.closest('[data-retry]');
        if (button) review(result.entries[Number(button.dataset.retry)]);
      };
      $('#failurePages').hidden = result.total<=size;
      $('#failurePage').textContent = t('第 {page} 页',{page:page+1});
      $('#failurePrev').disabled = !page;
      $('#failureNext').disabled = (page+1)*size>=result.total;
    } catch (err) {
      if (mine!==sequence || !rows.isConnected) return;
      rows.innerHTML = `<p class="notice red">${esc(err.message)}</p>`;
      $('#failureCount').textContent = '–';
      $('#failurePages').hidden = true;
    }
  }

  function show(preserve=false) {
    if (!preserve) {account = filter = ''; page = 0}
    view.innerHTML = `<section class="card" id="failurePanel"><div class="section">
      <a href="#logs" class="tool">${icon('arrow-left','small')}${t('返回执行日志')}</a>
      <div class="row failure-tools">
        <h2 class="paneltitle">${t('失败处理中心')} <span class="chip gray" id="failureCount">–</span></h2>
        <div>
          <select id="failureAccount" aria-label="${t('邮箱账号')}">${options(accountOptions(),account)}</select>
          <select id="failureStatus" aria-label="${t('失败类型')}">${options([['',t('全部状态')],
            ...Object.entries(status).map(([key,[,name]])=>[key,t(name)])],filter)}</select>
          <button class="btn compact" title="${t('刷新记录')}" aria-label="${t('刷新记录')}" id="failureRefresh">${icon('refresh-cw')}</button>
        </div>
      </div>
      <p class="muted" id="retryHint"></p>
      <div id="incidents"></div>
    </div>
    <div id="failureRows"><p class="section muted">${t('正在读取失败记录…')}</p></div>
    <div class="section row" id="failurePages" hidden><span class="muted" id="failurePage"></span>
      <div class="row"><button class="btn compact" id="failurePrev">${t('上一页')}</button>
      <button class="btn compact" id="failureNext">${t('下一页')}</button></div>
    </div></section>`;
    $('#failureAccount').onchange = e=>{account=e.target.value; page=0; return load()};
    $('#failureStatus').onchange = e=>{filter=e.target.value; page=0; return load()};
    $('#failureRefresh').onclick = load;
    const move = delta=>{page+=delta; $('#failurePanel').scrollIntoView({block:'start'}); return load()};
    $('#failurePrev').onclick = ()=>move(-1);
    $('#failureNext').onclick = ()=>move(1);
    return load();
  }

  function refreshCenter() {
    if (!dialog.open && !busySending && !$('#failureRows')?.contains(document.activeElement)) return load();
  }
  return {show,notice,refresh:refreshCenter};
})();
