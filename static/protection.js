'use strict';

Object.assign(english, {
  "名单对全部邮箱生效，按地址或 @域名 精确匹配，不含子域名。黑名单优先。": "Lists apply to all mailboxes. Enter an exact address or @domain. Subdomains are excluded. Blocks take priority.",
  "发件人黑名单": "Blocked senders",
  "发件人白名单": "Allowed senders",
  "跳过这些发件人的来信，不自动回复或转发。": "Skip all replies and forwards for these senders.",
  "仅豁免系统地址和营销过滤，仍执行防循环检查和频率限制。": "Skip only system address and marketing filters. Loop and rate limits still apply.",
  "添加": "Add",
  "加入黑名单": "Block sender",
  "加入白名单": "Allow sender",
  "邮箱或 @域名": "Email or @domain",
  "输入一个完整地址，或输入 @example.org 匹配该域下的所有发件人。": "Enter one address, or use @example.org for every sender on that domain.",
  "暂无条目": "No entries yet",
  "环境配置 · 只读": "Environment · Read only",
  "移除 {pattern}": "Remove {pattern}",
  "移出黑名单": "Remove from blocklist",
  "移出白名单": "Remove from allowlist",
  "移除后，新来信可能触发自动回复或转发。": "New messages may trigger automatic replies or forwarding after removal.",
  "移除后，系统地址和营销过滤将重新适用，其他白名单条目依然有效。": "System address and marketing filters will apply again unless another allowlist entry matches.",
  "确认移除": "Remove",
  "加载中…": "Loading…",
  "刷新": "Refresh",
  "生效中的冷却": "Active cooldowns",
  "仅按所选规则的冷却时长和邮箱范围计算。每个邮箱对同一发件人的回复时间由所有规则共享。": "This view uses the selected rule’s interval and mailbox scope. All rules share the last reply time for each mailbox and sender.",
  "按冷却期查看": "Cooldown to apply",
  "默认 · {duration}": "Default · {duration}",
  "搜索发件人": "Search by sender",
  "上次回复": "Last reply",
  "剩余时间": "Time left",
  "解除": "Clear",
  "解除冷却": "Clear cooldown",
  "将清除此邮箱对该发件人的上次回复时间，影响所有规则。不补发旧邮件，也不重置发信额度。": "This clears the last reply time for this mailbox and sender across all rules. Previous messages will not be replayed and sending limits stay in place.",
  "确认解除": "Clear cooldown",
  "已解除冷却": "Cooldown cleared",
  "当前筛选范围内没有正在冷却的发件人": "No active cooldowns for these filters",
  "上次回复包含投递结果未确认的发送尝试。": "Last reply includes sends with unconfirmed delivery.",
  "{n}天": "{n}d", "{n}小时": "{n}h", "{n}分钟": "{n}m", "{n}秒": "{n}s"
});

const Protection = (() => {
  const limit = 20;
  const kinds = ['block', 'allow'];
  const title = kind => kind === 'block' ? t('加入黑名单') : t('加入白名单');
  const policy = kind => kind === 'block'
    ? t('跳过这些发件人的来信，不自动回复或转发。')
    : t('仅豁免系统地址和营销过滤，仍执行防循环检查和频率限制。');

  // These forms handle their own requests, outside the dashboard's rule editor.
  function handleSubmit(form, run) {
    form.onsubmit = event => {
      event.preventDefault();
      event.stopPropagation();
      busy($('button[type=submit]',form), run);
    };
  }

  function confirmChange(heading, content, submit, run, reload, danger = true) {
    modal(heading, content, {id:'protectionForm', narrow:true, submit, danger});
    const form = $('#protectionForm');
    handleSubmit(form, async () => {
      const message = await run(form);
      if (form.isConnected) dialog.close();
      toast(message);
      reload();
    });
  }

  function listCard(kind) {
    const blocked = kind === 'block';
    return `<article class="card section sender-card" data-list="${kind}">
      <div class="row">
        <h2 class="paneltitle"><i class="dot"></i>${blocked?t('发件人黑名单'):t('发件人白名单')}<span class="chip gray">–</span></h2>
        <button class="btn compact" type="button" aria-label="${title(kind)}">${icon('plus','small')}${t('添加')}</button>
      </div>
      <p class="muted">${policy(kind)}</p>
      <div class="sender-items"><p class="muted">${t('加载中…')}</p></div>
    </article>`;
  }

  function addSender(kind, reload) {
    confirmChange(title(kind), `
      ${field(t('邮箱或 @域名'),'pattern','','text','required maxlength="254" autocomplete="off" spellcheck="false" placeholder="alex@example.org"')}
      <p class="muted">${t('输入一个完整地址，或输入 @example.org 匹配该域下的所有发件人。')}</p>
      <p class="notice gray">${policy(kind)}</p>`, t('添加'), async form => {
      await api('senders','POST',{kind, pattern:form.elements.pattern.value.trim()});
      return t('已保存');
    }, reload, false);
    $('#protectionForm').elements.pattern.focus();
  }

  function removeSender({id, kind, pattern}, reload) {
    const blocked = kind === 'block';
    const note = blocked ? t('移除后，新来信可能触发自动回复或转发。') : t('移除后，系统地址和营销过滤将重新适用，其他白名单条目依然有效。');
    confirmChange(blocked ? t('移出黑名单') : t('移出白名单'),
      `<strong class="break-all">${esc(pattern)}</strong><p class="muted">${note}</p>`,
      t('确认移除'), async () => {
        await api('senders/'+id,'DELETE');
        return t('已删除');
      }, reload);
  }

  function renderList(card, entries, reload) {
    $('.chip',card).textContent = entries.length;
    const items = $('.sender-items',card);
    items.innerHTML = entries.map(({pattern,id},i) => {
      const remove = esc(t('移除 {pattern}',{pattern}));
      return `<div class="row"><span>${esc(pattern)}</span>${id == null
        ? `<span class="chip gray">${t('环境配置 · 只读')}</span>`
        : `<button type="button" class="square delete" data-remove="${i}" aria-label="${remove}" title="${remove}">${icon('trash-2','small')}</button>`}
        </div>`;
    }).join('') || `<p class="muted">${t('暂无条目')}</p>`;
    items.onclick = event => {
      const button = event.target.closest('[data-remove]');
      if (button) removeSender(entries[button.dataset.remove], reload);
    };
  }

  function remaining(seconds) {
    // Round up to avoid suggesting that a sender is eligible too early.
    if (seconds < 60) return t('{n}秒',{n:seconds});
    const minutes = Math.ceil(seconds / 60);
    const days = Math.floor(minutes / 1440), hours = Math.floor(minutes / 60) % 24;
    return [days && t('{n}天',{n:days}), hours && t('{n}小时',{n:hours}),
      minutes%60 && t('{n}分钟',{n:minutes%60})].filter(Boolean).join(' ');
  }

  function clearCooldown({account_id, account_email, sender, last_reply_at}, reload) {
    confirmChange(t('解除冷却'), `
      <p class="break-all"><span class="muted">${t('收件邮箱')}</span><br>${esc(account_email)}</p>
      <p class="break-all"><span class="muted">${t('发件人邮箱')}</span><br>${esc(sender)}</p>
      <p class="notice amber">${t('将清除此邮箱对该发件人的上次回复时间，影响所有规则。不补发旧邮件，也不重置发信额度。')}</p>`,
      t('确认解除'), async () => {
        // Preserve the server's exact timestamp to protect against newer replies.
        await api('cooldowns/clear','POST',{account_id, sender, last_reply_at});
        return t('已解除冷却');
      }, reload);
  }

  function cooldownCard() {
    return `<article class="card cooldown-card">
      <div class="section">
        <h2 class="paneltitle">${icon('clock-3')}${t('生效中的冷却')}${Cooldown.help('protection')}<span class="chip gray">–</span></h2>
        <p class="muted">${t('仅按所选规则的冷却时长和邮箱范围计算。每个邮箱对同一发件人的回复时间由所有规则共享。')}</p>
        <form id="cooldownFilters">
          ${select(t('收件邮箱'),'account_id',[])}
          ${select(t('按冷却期查看'),'rule_id',[])}
          ${field(t('搜索发件人'),'search','','search','maxlength="254" placeholder="alex@example.org"')}
          <button type="submit" class="btn">${icon('search')}${t('查询')}</button>
        </form>
      </div>
      <div class="cooldown-results"><p class="muted">${t('加载中…')}</p></div>
    </article>`;
  }

  function setChoices(field, choices, value) {
    const signature = JSON.stringify(choices);
    if (field.renderedChoices !== signature) {
      field.renderedChoices = signature;
      field.innerHTML = options(choices, value);
    }
    if (field.value !== String(value)) field.value = String(value);
    if (field.selectedIndex < 0) field.selectedIndex = 0;
  }

  function filters(form) {
    const current = form.queryState;
    const {rule_id, account_id} = form.elements;
    const choices = [['', t('默认 · {duration}',{duration:Cooldown.duration(state.cooldown_minutes)})]];
    for (const rule of rules.filter(r=>r.reply_enabled)) {
      choices.push([rule.id, rule.name+' · '+Cooldown.duration(rule.cooldown_minutes ?? state.cooldown_minutes)]);
    }
    setChoices(rule_id, choices, current.rule);
    current.rule = rule_id.value;
    // A mailbox-specific rule pins the selection. Restore the user's filter when unpinned.
    const fixed = rules.find(r=>r.id===Number(current.rule))?.account_id;
    setChoices(account_id, accountOptions(), fixed ?? current.account);
    account_id.disabled = fixed != null;
    const query = new URLSearchParams({limit, offset:current.page*limit});
    if (current.rule) query.set('rule_id', current.rule);
    if (fixed == null && account_id.value) query.set('account_id', account_id.value);
    if (current.search) query.set('search', current.search);
    return query;
  }

  function renderCooldowns(result, {entries,total}, page, reload) {
    if (!entries.length) {
      result.innerHTML = `<p class="muted">${t('当前筛选范围内没有正在冷却的发件人')}</p>`;
      return;
    }
    const headers = [t('收件邮箱'),t('发件人邮箱'),t('上次回复'),t('剩余时间'),t('操作')];
    const rows = entries.map((entry,i)=> {
      const values = [esc(entry.account_email), esc(entry.sender), time(entry.last_reply_at,true),
        `<span class="chip violet">${remaining(entry.remaining_seconds)}</span>`,
        `<button type="button" class="btn compact" data-clear="${i}">${t('解除')}</button>`];
      return '<tr>'+values.map((value,j)=>`<td data-title="${headers[j]}">${value}</td>`).join('')+'</tr>';
    });
    result.innerHTML = `<table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>
      <div class="row section">
        <p class="hint">${esc(state.timezone)} · ${t('上次回复包含投递结果未确认的发送尝试。')}</p>
        ${total>limit?`<div class="row">
          ${page?`<button type="button" class="btn compact" data-page="${page-1}">${t('上一页')}</button>`:''}
          <span class="muted">${t('第 {page} 页',{page:page+1})}</span>
          ${total>(page+1)*limit?`<button type="button" class="btn compact" data-page="${page+1}">${t('下一页')}</button>`:''}
        </div>`:''}
      </div>`;
    result.onclick = event => {
      const button = event.target.closest('button');
      if (!button) return;
      if (button.hasAttribute('data-clear')) clearCooldown(entries[button.dataset.clear], reload);
      if (button.hasAttribute('data-page')) reload(Number(button.dataset.page));
    };
  }

  function show(preserve = false) {
    const previous = preserve ? $('#cooldownFilters') : null;
    view.innerHTML = `<section id="protection" class="stack">
      <div class="row">
        <p class="muted">${icon('shield-check')}${t('名单对全部邮箱生效，按地址或 @域名 精确匹配，不含子域名。黑名单优先。')}</p>
        <button type="button" class="btn compact" id="protectionRefresh">${icon('refresh-cw','small')}${t('刷新')}</button>
      </div>
      <div class="sender-lists">${kinds.map(listCard).join('')}</div>
      ${cooldownCard()}
    </section>`;
    const panel = $('#protection'), form = $('#cooldownFilters'), result = $('.cooldown-results',panel);
    form.queryState = previous?.queryState || {rule:'',account:'',search:'',page:0};
    form.elements.search.value = previous?.elements.search.value || '';
    let listRequest = 0, cooldownRequest = 0;
    const card = kind => $(`[data-list="${kind}"]`,panel);
    async function loadLists() {
      const request = ++listRequest;
      try {
        const {entries,environment} = await api('senders');
        if (!panel.isConnected || request !== listRequest) return;
        for (const kind of kinds) {
          const rows = entries.filter(row=>row.kind===kind);
          if (kind==='allow') rows.push(...environment.map(pattern=>({pattern})));
          renderList(card(kind), rows, loadLists);
        }
      } catch (error) {
        if (!panel.isConnected || request !== listRequest) return;
        for (const kind of kinds) {
          $('.chip',card(kind)).textContent = '–';
          $('.sender-items',card(kind)).textContent = error.message;
        }
      }
    }
    async function loadCooldowns(page = form.queryState.page) {
      form.queryState.page = page;
      const request = ++cooldownRequest;
      const count = $('.cooldown-card .chip',panel);
      try {
        const response = await api('cooldowns?'+filters(form));
        if (!panel.isConnected || request !== cooldownRequest) return;
        if (page && response.total<=page*limit) return loadCooldowns(Math.max(0,Math.ceil(response.total/limit)-1));
        count.textContent = response.total;
        renderCooldowns(result, response, page, loadCooldowns);
      } catch (error) {
        if (!panel.isConnected || request !== cooldownRequest) return;
        count.textContent = '–';
        result.innerHTML = `<p class="notice red" role="alert">${esc(error.message)}</p>`;
      }
    }
    for (const kind of kinds) $('.btn',card(kind)).onclick = () => addSender(kind, loadLists);
    handleSubmit(form, () => {
      const {account_id,rule_id,search} = form.elements;
      if (!account_id.disabled) form.queryState.account = account_id.value;
      form.queryState.rule = rule_id.value;
      form.queryState.search = search.value.trim();
      return loadCooldowns(0);
    });
    form.onchange = event => { if (event.target.tagName==='SELECT') form.requestSubmit(); };
    panel.refresh = () => {
      // Keep focus stable while the user navigates a row with the keyboard.
      if (!result.contains(document.activeElement)) loadCooldowns();
    };
    $('#protectionRefresh',panel).onclick = e => busy(e.currentTarget, () => Promise.all([loadLists(),loadCooldowns()]));
    loadLists();
    loadCooldowns();
  }

  function refresh() {
    $('#protection')?.refresh();
  }
  return {show,refresh};
})();
