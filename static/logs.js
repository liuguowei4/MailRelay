'use strict';

Object.assign(english, {
  "日志保留": "Log retention",
  "导出 CSV": "Export CSV",
  "导出日志": "Export logs",
  "共 {n} 条": ["1 entry", "{n} entries"],
  "不限日期": "All dates",
  "今天": "Today",
  "近 7 天": "Last 7 days",
  "近 30 天": "Last 30 days",
  "日期范围": "Date range",
  "全部规则": "All rules",
  "完整的发件人地址": "Exact address",
  "重置": "Reset",
  "历史邮箱": "Mailbox at the time",
  "原因分类": "Reason",
  "移除筛选条件 {name}": "Remove filter {name}",
  "筛选条件已修改，点击查询以更新列表和导出范围。": "Filters changed. Search to update the list and export range.",
  "正在读取日志…": "Loading logs…",
  "第 {page} 页，共 {pages} 页": "Page {page} of {pages}",
  "日志详情": "Log details",
  "复制详情": "Copy details",
  "详情已复制": "Details copied",
  "无法访问剪贴板，请手动复制下方内容。": "Clipboard unavailable. Copy the selected text below.",
  "演练仅记录预览，本次操作没有发送邮件。": "Dry run only. This action did not send mail.",
  "请先核对邮箱服务商的投递记录，再决定是否手动补发。": "Check delivery with your email provider before resending manually.",
  "此次操作已跳过。修改规则或解除冷却后，旧邮件不会自动补发。": "This action was skipped. Changing rules or clearing cooldowns will not replay old messages.",
  "当前匹配 {n} 条记录。导出包含所有页，实际数量以导出时为准。": [
    "1 matching entry. The export includes all pages as of download time.",
    "{n} matching entries. The export includes all pages as of download time."
  ],
  "导出内容": "Export format",
  "隐私版（推荐）": "Private (recommended)",
  "完整版": "Full",
  "仅保留时间、结果和账号、发件人、规则的替代编号。": "Includes time, outcome and substitute IDs for mailboxes, senders and rules.",
  "包含真实邮箱地址、规则名、邮件主题和原始详情，可能包含演练回复正文。": "Includes email addresses, rule names, subjects and original details, which may include dry-run replies.",
  "我确认导出上述敏感内容": "I confirm exporting this sensitive information",
  "每次最多导出 50,000 条、32 MiB。超出限制请缩小日期范围。": "Limit of 50,000 entries and 32 MiB per export. Narrow the date range for larger sets.",
  "下载 CSV": "Download CSV",
  "CSV 已生成，请检查浏览器下载记录": "CSV ready. Check your downloads."
});

const Logs = (() => {
  const limit = 25;
  const inputs = ['date_start','date_end','action','account_id','rule_name','sender','search'];
  const extras = {account_email:'历史邮箱', reason_group:'原因分类'};
  const ranges = [[0,'不限日期'],[1,'今天'],[7,'近 7 天'],[30,'近 30 天']];

  function range(days) {
    if (!days) return ['', ''];
    // The service supplies its calendar date. UTC arithmetic avoids browser time
    // zone offsets and daylight saving transitions when stepping between dates.
    const start = new Date(state.today+'T00:00:00Z');
    start.setUTCDate(start.getUTCDate()+1-days);
    return [start.toISOString().slice(0,10),state.today];
  }

  function filters(source) {
    const result = {};
    for (const key of [...inputs,...Object.keys(extras)]) {
      const value = String(source[key] ?? '').trim();
      if (value) result[key] = value;
    }
    return result;
  }

  function stamp(seconds) {
    return new Date(seconds*1000).toLocaleString(getLanguage(),{
      timeZone:state.timezone, year:'numeric', month:'2-digit', day:'2-digit',
      hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23',
    });
  }

  const status = row => badge(actions[row.action][0],t(actions[row.action][1]));

  function details(row) {
    const hint = {
      failed:'请先核对邮箱服务商的投递记录，再决定是否手动补发。',
      dry_run:'演练仅记录预览，本次操作没有发送邮件。',
      skipped:'此次操作已跳过。修改规则或解除冷却后，旧邮件不会自动补发。',
    }[row.action];
    const pairs = [['时间',stamp(row.created_at)+' · '+state.timezone],['收件邮箱',row.account_email],
      ['发件人邮箱',row.sender],['邮件主题',row.subject],['命中规则',row.rule_name]];
    const reason = translateMessage(row.reason);
    modal(t('日志详情'),`<div>${status(row)}</div>
      <dl>${pairs.map(([label,value])=>`<dt>${t(label)}</dt><dd>${esc(value||'—')}</dd>`).join('')}</dl>
      <div class="row"><b>${t('详情')}</b>
        <button class="btn compact" type="button">${icon('copy','small')}${t('复制详情')}</button></div>
      <p class="preview">${esc(reason||'—')}</p>
      <p class="muted" role="status" hidden></p>
      ${hint?`<p class="notice ${row.action==='failed'?'amber':'gray'}">${t(hint)}</p>`:''}`,
      {id:'logDetail'});
    const form = $('#logDetail'), feedback = $('[role=status]',form);
    // Only copy plain text. Original addresses, subjects and mail content are untrusted.
    const text = [[t('结果'),t(actions[row.action][1])],...pairs.map(([k,v])=>[t(k),v]),[t('详情'),reason]]
      .map(([k,v])=>k+' · '+(v||'—')).join('\n');
    $('.btn',form).onclick = async () => {
      feedback.hidden = false;
      try {
        await navigator.clipboard.writeText(text);
        feedback.textContent = t('详情已复制');
      } catch {
        feedback.textContent = t('无法访问剪贴板，请手动复制下方内容。');
        const manual = document.createElement('textarea');
        manual.setAttribute('aria-label',t('日志详情'));
        manual.readOnly = true;
        manual.rows = 6;
        manual.value = text;
        feedback.append(manual);
        manual.select();
      }
    };
  }

  function exportDialog(applied, total) {
    modal(t('导出日志'),`<p class="muted">${t('当前匹配 {n} 条记录。导出包含所有页，实际数量以导出时为准。',{n:total})}</p>
      ${select(t('导出内容'),'mode',[['private',t('隐私版（推荐）')],['full',t('完整版')]],'private')}
      <p class="notice gray" id="logPrivate">${t('仅保留时间、结果和账号、发件人、规则的替代编号。')}</p>
      <div class="stack" id="logFull" hidden>
        <p class="notice amber">${t('包含真实邮箱地址、规则名、邮件主题和原始详情，可能包含演练回复正文。')}</p>
        ${check(t('我确认导出上述敏感内容'),'consent',false)}
      </div>
      <p class="hint">${t('每次最多导出 50,000 条、32 MiB。超出限制请缩小日期范围。')}</p>`,
      {id:'logExport',narrow:true,submit:t('下载 CSV')});
    const form = $('#logExport'), {mode, consent} = form.elements;
    const submit = $('button[type=submit]',form);
    mode.onchange = () => {
      const full = mode.value === 'full';
      $('#logPrivate',form).hidden = full;
      $('#logFull',form).hidden = !full;
      consent.checked = false;
      consent.required = full;
      $('#formError',form).hidden = true;
    };
    mode.onchange();
    form.onsubmit = async event => {
      event.preventDefault();
      event.stopPropagation();
      if (submit.disabled || (mode.value==='full' && !consent.checked)) return;
      const query = new URLSearchParams({...applied,mode:mode.value,lang:getLanguage()});
      submit.disabled = mode.disabled = consent.disabled = true;
      $('#formError',form).hidden = true;
      try {
        const file = await api('logs/export?'+query);
        if (!form.isConnected || !dialog.open) return;
        const link = document.createElement('a');
        link.download = 'MailRelay-logs-'+mode.value+'-'+state.today+'.csv';
        link.href = URL.createObjectURL(file);
        link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),30000);
        dialog.close();
        toast(t('CSV 已生成，请检查浏览器下载记录'));
      } catch (error) {
        if (form.isConnected && dialog.open) errorMessage(error);
      } finally {
        submit.disabled = mode.disabled = consent.disabled = false;
      }
    };
  }

  function table(entries) {
    if (!entries.length) return empty('scroll-text',t('没有符合条件的记录'),t('后台处理的邮件和执行结果会显示在这里。'));
    const labels = ['时间 / 账号','发件人 / 主题','命中规则','结果','详情'];
    const cell = value => esc(value || '—');
    return `<table>
      <thead><tr>${labels.map(k=>`<th scope="col">${t(k)}</th>`).join('')}</tr></thead>
      <tbody>${entries.map((row,i)=>`<tr data-entry="${i}">
        <td>${stamp(row.created_at)}<p class="muted">${cell(row.account_email)}</p></td>
        <td>${cell(row.sender)}<p class="muted">${cell(row.subject)}</p></td>
        <td data-title="${t('命中规则')}">${cell(row.rule_name)}</td>
        <td>${status(row)}</td>
        <td><div class="row">
          <p>${cell(translateMessage(row.reason).slice(0,160))}</p>
          <button type="button" class="square" aria-label="${t('查看详情')}" title="${t('查看详情')}">${icon('chevron-right')}</button>
        </div></td>
      </tr>`).join('')}</tbody></table>`;
  }

  function markup(draft) {
    const names = [...new Set(rules.map(rule=>rule.name))];
    const mailboxes = accountOptions();
    if (draft.account_id && !mailboxes.some(([id])=>String(id)===draft.account_id)) {
      mailboxes.push([draft.account_id,'#'+draft.account_id]);
    }
    return `<section id="logPanel" class="card">
      <div class="section">
        <div class="row log-head">
          <h2 class="paneltitle">${t('执行日志')} <span class="chip gray" id="logCount" role="status">–</span></h2>
          <div class="log-tools">
            ${state.features?.includes('failures')?`<a class="btn compact" href="#failures">${icon('triangle-alert','small')}${t('失败处理中心')}</a>`:''}
            <button class="btn compact" type="button" id="logRetention">${icon('clock-3','small')}${t('日志保留')}</button>
            <button class="btn compact" type="button" id="logDownload" disabled>${icon('download','small')}${t('导出 CSV')}</button>
          </div>
        </div>
        <form id="logFilters">
          <div class="log-dates">
            <div role="group" aria-label="${t('日期范围')}">
              ${ranges.map(([n,label])=>`<button type="button" data-days="${n}">${t(label)}</button>`).join('')}
            </div>
            <div class="log-range">
              <input type="date" name="date_start" value="${esc(draft.date_start)}" aria-label="${t('开始日期')}">
              <span>–</span>
              <input type="date" name="date_end" value="${esc(draft.date_end)}" aria-label="${t('结束日期（含当天）')}">
            </div>
            <span class="hint">${esc(state.timezone)}</span>
          </div>
          <div class="log-fields">
            ${select(t('执行结果'),'action',[['',t('所有结果')],...Object.entries(actions).map(([k,v])=>[k,t(v[1])])],draft.action)}
            ${select(t('收件邮箱'),'account_id',mailboxes,draft.account_id)}
            ${field(t('规则名称'),'rule_name',draft.rule_name,'text',`list="logRules" maxlength="100" placeholder="${t('全部规则')}"`)}
            <datalist id="logRules">${names.map(n=>`<option value="${esc(n)}"></option>`).join('')}</datalist>
            ${field(t('发件人邮箱'),'sender',draft.sender,'search',`maxlength="254" placeholder="${t('完整的发件人地址')}"`)}
            ${field(t('搜索日志'),'search',draft.search,'search',`maxlength="200" placeholder="${t('发件人、主题、规则或原因')}"`)}
            <div class="log-tools">
              <button class="btn primary" type="submit">${icon('search')}${t('查询')}</button>
              <button class="btn" type="button" id="logReset">${t('重置')}</button>
            </div>
          </div>
          <div id="logExtras" hidden></div>
          <p id="logPending" class="hint" hidden>${t('筛选条件已修改，点击查询以更新列表和导出范围。')}</p>
        </form>
      </div>
      <div id="logResults"><p class="section muted">${t('正在读取日志…')}</p></div>
      <div id="logPages" class="row section" hidden>
        <span class="muted"></span>
        <div class="log-tools">
          <button class="btn compact" type="button" id="logPrev">${t('上一页')}</button>
          <button class="btn compact" type="button" id="logNext">${t('下一页')}</button>
        </div>
      </div>
    </section>`;
  }

  function show(preserve=false, initial=null) {
    // Leave unsubmitted text untouched on refresh, paging and language changes.
    const previous = preserve && !initial && $('#logPanel')?.snapshot();
    let applied = previous ? previous.applied : filters(initial || {});
    const draft = previous ? previous.draft : applied;
    let page = previous ? previous.page : 0;
    let request = 0, pending = false, total = 0;
    view.innerHTML = markup(draft);
    const panel = $('#logPanel'), results = $('#logResults'), pages = $('#logPages');
    const form = $('#logFilters'), download = $('#logDownload'), count = $('#logCount');
    const chips = $('#logExtras'), prev = $('#logPrev'), next = $('#logNext');
    const {date_start:start,date_end:end} = form.elements;
    const read = () => filters({...applied,...Object.fromEntries(new FormData(form))});
    panel.snapshot = () => ({applied,draft:read(),page});

    function sync() {
      const dirty = JSON.stringify(read())!==JSON.stringify(applied);
      $('#logPending').hidden = !dirty;
      download.disabled = dirty || total===0 || pending;
      prev.disabled = !page || pending;
      next.disabled = (page+1)*limit >= total || pending;
      end.min = start.value;
      for (const [n] of ranges) {
        const [first,last] = range(n);
        $(`[data-days="${n}"]`,form).setAttribute('aria-pressed',String(start.value===first && end.value===last));
      }
    }

    function renderExtras() {
      const active = Object.keys(extras).filter(k=>applied[k]);
      chips.hidden = !active.length;
      chips.innerHTML = active.map(key=>{
        const value = key==='reason_group' ? translateMessage(applied[key]) : applied[key];
        const title = t(extras[key])+' · '+value;
        return `<button type="button" data-filter="${key}" class="chip violet"
          aria-label="${esc(t('移除筛选条件 {name}',{name:title}))}">${esc(title)}${icon('x','small')}</button>`;
      }).join('');
    }

    async function load(index, background=false) {
      const id = ++request;
      page = index;
      pending = true;
      if (!background) {
        total = 0;
        count.textContent = '–';
        results.innerHTML = `<p class="section muted">${t('正在读取日志…')}</p>`;
        sync();
      }
      const query = new URLSearchParams({...applied,limit,offset:index*limit});
      try {
        const data = await api('logs/page?'+query);
        if (id!==request || !panel.isConnected) return;
        if (background && (dialog.open || results.contains(document.activeElement))) return;
        total = data.total;
        const last = Math.max(0, Math.ceil(total/limit)-1);
        if (index>last) return load(last);
        count.textContent = t('共 {n} 条',{n:total});
        results.innerHTML = table(data.entries);
        results.onclick = event => {
          const row = event.target.closest('tr[data-entry]');
          if (row && (event.target.closest('button') || document.getSelection()?.isCollapsed!==false)) {
            details(data.entries[row.dataset.entry]);
          }
        };
        pages.hidden = !last;
        $('span',pages).textContent = t('第 {page} 页，共 {pages} 页',{page:index+1,pages:last+1});
      } catch (error) {
        if (id!==request || !panel.isConnected) return;
        total = 0;
        count.textContent = '–';
        pages.hidden = true;
        results.innerHTML = `<p class="notice red" role="alert">${esc(error.message)}</p>`;
      } finally {
        if (id===request && panel.isConnected) {
          pending = false;
          sync();
        }
      }
    }

    renderExtras();
    form.oninput = sync;
    form.onchange = event => {
      sync();
      if (event.target.tagName==='SELECT') form.requestSubmit();
    };
    form.onsubmit = event => {
      event.preventDefault();
      event.stopPropagation();
      applied = read();
      return load(0);
    };
    for (const [days] of ranges) {
      $(`[data-days="${days}"]`,form).onclick = () => {
        [start.value,end.value] = range(days);
        sync();
        form.requestSubmit();
      };
    }
    chips.onclick = event => {
      const button = event.target.closest('[data-filter]');
      if (!button) return;
      delete applied[button.dataset.filter];
      renderExtras();
      load(0);
    };
    $('#logReset').onclick = () => show();
    $('#logRetention').onclick = event => busy(event.currentTarget,()=>Retention.show());
    download.onclick = () => exportDialog(applied,total);
    function navigate(index) {
      if (panel.getBoundingClientRect().top<0) panel.scrollIntoView({block:'start'});
      return load(index);
    }
    prev.onclick = () => navigate(page-1);
    next.onclick = () => navigate(page+1);
    panel.refresh = () => {
      if (!pending && !dialog.open && !results.contains(document.activeElement)) return load(page,true);
    };
    return load(page);
  }

  function refresh() {
    return $('#logPanel')?.refresh();
  }
  return {show,refresh};
})();
