'use strict';

Object.assign(english, {
  '检查规则顺序': 'Review rule order',
  '仅执行第一条命中的规则，包括演练规则。同一优先级下先创建的规则优先。': 'Only the first match runs, even in dry run. Ties go to the older rule.',
  '这条规则会完全覆盖当前规则。': 'This rule will always take precedence over your rule.',
  '当前规则会完全覆盖这条规则。': 'Your rule will always take precedence over this rule.',
  '条件可能重叠，这条规则优先。': 'Conditions may overlap. This rule runs first.',
  '条件可能重叠，当前规则优先。': 'Conditions may overlap. Your rule runs first.',
  '继续保存': 'Save anyway',
  '继续启用': 'Enable anyway',
  '规则已修改，请重新保存。': 'The draft changed. Save again to check the new conditions.',
});

const Conflicts = (() => {
  const pending = new WeakSet();

  function review(result, editing) {
    // A separate dialog leaves the editor, cursor and unsaved rich text intact.
    const box = document.createElement('dialog');
    box.setAttribute('aria-labelledby','conflictsTitle');
    const line = row => {
      const impact = row.full
        ? (row.before ? t('这条规则会完全覆盖当前规则。') : t('当前规则会完全覆盖这条规则。'))
        : (row.before ? t('条件可能重叠，这条规则优先。') : t('条件可能重叠，当前规则优先。'));
      return `<li class="border-t pt-3">
        <span class="chip ${row.full?'amber':'gray'}">${t('优先级')} ${row.priority}</span>
        <strong class="break-all">${esc(row.name)}</strong>
        <p class="muted">${impact}</p>
      </li>`;
    };
    box.innerHTML = `<h2 id="conflictsTitle" class="dialoghead paneltitle">${t('检查规则顺序')}</h2>
      <div class="section stack">
        <p class="break-all"><span class="chip violet">${t('优先级')} ${result.priority}</span>
          <strong>${esc(result.name)}</strong></p>
        <p class="notice amber">${t('仅执行第一条命中的规则，包括演练规则。同一优先级下先创建的规则优先。')}</p>
        <ul class="stack">${result.conflicts.map(line).join('')}</ul>
      </div>
      <div class="dialogfoot">
        <button type="button" class="btn" autofocus>${t('取消')}</button>
        <button type="button" class="btn primary">${editing?t('继续保存'):t('继续启用')}</button>
      </div>`;
    document.body.append(box);
    return new Promise(resolve => {
      $('button',box).onclick = () => box.close();
      $('.primary',box).onclick = () => box.close('yes');
      box.onclose = () => {
        box.remove();
        resolve(box.returnValue==='yes');
      };
      box.showModal();
    });
  }

  async function approve(id, data, owner) {
    if (pending.has(owner)) return false;
    pending.add(owner);
    let changed = false;
    const dirty = () => { changed = true };
    owner.addEventListener('input',dirty);
    try {
      const result = await api('rules/conflicts'+(id?'?rule_id='+id:''),'POST',data || undefined);
      if (!owner.isConnected || (data && !dialog.open)) return false;
      if (changed) {
        toast(t('规则已修改，请重新保存。'));
        return false;
      }
      if (!result.conflicts.length) return true;
      return await review(result,!!data) && owner.isConnected && !changed;
    } finally {
      pending.delete(owner);
      owner.removeEventListener('input',dirty);
    }
  }

  return {approve};
})();
