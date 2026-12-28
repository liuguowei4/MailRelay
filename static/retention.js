'use strict';

Object.assign(english, {
  "日志保留": "Log retention",
  "自动清理已关闭": "Automatic cleanup is off",
  "自动保留最近 {days} 天": "Keeping the last {days} days automatically",
  "关闭自动清理": "Turn off",
  "清理方式": "Cleanup mode",
  "仅清理这一次": "One-time cleanup",
  "设置自动清理": "Set automatic cleanup",
  "保留天数（7 至 3650）": "Days to keep (7–3,650)",
  "按自然日计算，包含今天。": "Includes today and uses calendar days.",
  "清理所有邮箱的执行日志，不受当前筛选条件限制。": "Cleanup applies to all mailboxes regardless of the current filters.",
  "只清理一次，保留原有自动清理设置。": "Clean up once and keep your current automatic cleanup settings.",
  "确认后立即清理，以后每天首次巡检时自动清理。": "Clean up on confirmation, then automatically on the first mailbox check each day.",
  "预览清理": "Preview cleanup",
  "清理预览": "Cleanup preview",
  "保留最近 {days} 天": "Keep the last {days} days",
  "删除 {date} 之前的日志": "Delete entries before {date}",
  "所有邮箱共 {n} 条": ["{n} entry across all mailboxes", "{n} entries across all mailboxes"],
  "没有需要清理的日志。": "There are no entries to delete.",
  "删除后无法撤销，统计数据会随之更新。建议先导出需要保存的日志。": "Deletion is permanent and updates analytics. Export any entries you need first.",
  "邮件、去重记录、冷却期和发信额度不受影响。": "Messages, duplicate tracking, cooldowns and sending limits stay unchanged.",
  "我已核对范围，同意永久删除": "I have reviewed the scope and approve permanent deletion.",
  "我已核对范围，同意立即清理并启用自动清理": "I approve cleanup now and automatic deletion going forward.",
  "确认清理": "Delete entries",
  "确认自动清理": "Enable cleanup",
  "返回修改": "Edit settings",
  "自动清理已启用，已删除 {n} 条日志": ["Automatic cleanup is on. Deleted {n} entry.", "Automatic cleanup is on. Deleted {n} entries."],
  "已删除 {n} 条日志": ["Deleted {n} log entry.", "Deleted {n} log entries."],
});

const Retention = (() => {
  const base = 'logs/retention';
  const current = days => days ? t('自动保留最近 {days} 天',{days}) : t('自动清理已关闭');
  const hint = mode => mode==='automatic' ? t('确认后立即清理，以后每天首次巡检时自动清理。')
    : t('只清理一次，保留原有自动清理设置。');

  function bind(form, run) {
    const submit = $('button[type=submit]',form);
    form.onsubmit = event => {
      event.preventDefault();
      event.stopPropagation();
      if (submit.disabled) return;
      busy(submit, async () => {
        $('#formError',form).hidden = true;
        await run();
      });
    };
  }

  async function show() {
    const policy = await api(base);
    if (section==='logs' && !dialog.open) settings(policy);
  }

  function settings(policy, plan={mode:'once', days:policy.days || 90}) {
    modal(t('日志保留'), `
      <div class="row">
        <b>${current(policy.days)}</b>
        ${policy.days?`<button class="btn compact" type="button" id="disableRetention">${t('关闭自动清理')}</button>`:''}
      </div>
      ${select(t('清理方式'),'mode',[['once',t('仅清理这一次')],['automatic',t('设置自动清理')]],plan.mode)}
      <p class="muted" id="modeHint" aria-live="polite">${hint(plan.mode)}</p>
      ${field(t('保留天数（7 至 3650）'),'days',plan.days,'number','required min="7" max="3650" step="1"')}
      <p class="hint">${esc(state.timezone)} · ${t('按自然日计算，包含今天。')}</p>
      <p class="notice gray">${t('清理所有邮箱的执行日志，不受当前筛选条件限制。')}</p>`,
      {id:'retentionForm',narrow:true,submit:t('预览清理')});
    const form = $('#retentionForm'), {days, mode} = form.elements;
    const disable = $('#disableRetention',form);
    mode.onchange = () => { $('#modeHint',form).textContent = hint(mode.value); };
    if (disable) disable.onclick = () => busy(disable,async () => {
      const result = await api(base+'/disable','POST',{revision:policy.revision});
      if (form.isConnected && dialog.open) settings(result, {mode:'once', days:Number(days.value) || 90});
    });
    bind(form, async () => {
      const plan = {days:Number(days.value), mode:mode.value};
      const result = await api(base+'/preview','POST',plan);
      // Keep late responses from replacing an edited, closed or reopened dialog.
      if (!dialog.open || !form.isConnected || Number(days.value)!==plan.days || mode.value!==plan.mode) return;
      preview(result);
    });
  }

  function preview({mode,days,count,cutoff_date,timezone,token,active_days,revision}) {
    const automatic = mode==='automatic', canApply = automatic || count>0;
    const approval = automatic ? t('我已核对范围，同意立即清理并启用自动清理') : t('我已核对范围，同意永久删除');
    const submit = automatic ? t('确认自动清理') : t('确认清理');
    modal(t('清理预览'), `
      <p class="muted">${current(active_days)}</p>
      <div class="stack notice ${count?'amber':'gray'}">
        <b>${t('删除 {date} 之前的日志',{date:esc(cutoff_date)})} · ${esc(timezone)}</b>
        <div class="row flex-wrap"><span>${t('保留最近 {days} 天',{days})}</span>
          <b>${t('所有邮箱共 {n} 条',{n:count})}</b></div>
      </div>
      ${count?'':`<p>${t('没有需要清理的日志。')}</p>`}
      <p>${hint(mode)}</p>
      ${canApply?`<p class="muted">${t('删除后无法撤销，统计数据会随之更新。建议先导出需要保存的日志。')}</p>
        <p class="hint">${t('邮件、去重记录、冷却期和发信额度不受影响。')}</p>
        <label class="check"><input type="checkbox" name="confirm" required autocomplete="off">${approval}</label>`:''}
      <button type="button" class="tool" id="editRetention">${t('返回修改')}</button>`,
      {id:'retentionForm',narrow:true,submit:canApply?submit:'',danger:true});
    const form = $('#retentionForm');
    $('#editRetention',form).onclick = () => settings({days:active_days,revision},{days,mode});
    if (!canApply) {
      form.onsubmit = event => {event.preventDefault(); event.stopPropagation();};
      return;
    }
    bind(form, async () => {
      if (!form.elements.confirm.checked) return;
      const {deleted} = await api(base+'/apply','POST',{mode,days,token,confirm:true});
      if (form.isConnected) dialog.close();
      toast(t(automatic ? '自动清理已启用，已删除 {n} 条日志' : '已删除 {n} 条日志',{n:deleted}));
      await refresh();
      if (section==='logs' && !dialog.open) await Logs.refresh();
    });
  }
  return {show};
})();
