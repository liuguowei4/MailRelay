'use strict';

const Cooldown = (() => {
  const presets = [1, 5, 15, 30, 60, 180, 360, 720, 1440, 2880, 10080];
  const maxMinutes = 365 * 1440;
  const text = '同一收件账号对同一发件人，在冷却期内最多自动回复一次。换主题或命中其他规则时，仍按上次回复时间和本次规则的间隔判断。其他发件人和自动转发不受此限制。';
  function duration(minutes) {
    if (minutes >= 2880 && minutes % 1440 === 0) return t('{n} 天', {n: minutes / 1440});
    if (minutes === 60) return t('1 小时');
    if (minutes % 60 === 0) return t('{n} 小时', {n: minutes / 60});
    return minutes === 1 ? t('1 分钟') : t('{n} 分钟', {n: minutes});
  }

  function help(key) {
    return `<span class="cool-help"><button type="button" class="cool-info" aria-label="${t('什么是回复冷却期')}" aria-describedby="tip-${key}">${icon('circle-help','small')}</button>
      <span id="tip-${key}" role="tooltip" hidden>${t(text)}</span></span>`;
  }

  // The same definition is available on rule cards, in the editor and in settings.
  // Keep the bubble inside the active dialog and away from narrow screen edges.
  function showTip(button) {
    const tip = button.nextElementSibling;
    tip.hidden = false;
    const anchor = button.getBoundingClientRect();
    const box = tip.getBoundingClientRect();
    const bounds = button.closest('dialog')?.getBoundingClientRect() || {top:0,left:0,right:innerWidth};
    tip.style.left = Math.max(bounds.left+12, Math.min(anchor.left-42, bounds.right-box.width-18))+'px';
    tip.style.top = (anchor.top - box.height > bounds.top+72 ? anchor.top-box.height-6 : anchor.bottom+6)+'px';
  }
  function closeTips() {
    document.querySelectorAll('.cool-help [role=tooltip]:not([hidden])').forEach(tip => {
      tip.hidden = true;
      delete tip.previousElementSibling.dataset.pinned;
    });
  }
  document.addEventListener('pointerover', e => {
    const button = e.target.closest('.cool-info');
    if (button && e.pointerType!=='touch') showTip(button);
  });
  document.addEventListener('pointerout', e => {
    const button = e.target.closest('.cool-info');
    if (button && !button.contains(e.relatedTarget) && !button.dataset.pinned) button.nextElementSibling.hidden = true;
  });
  document.addEventListener('focusin', e => {
    if (e.target.matches('.cool-info')) showTip(e.target);
  });
  document.addEventListener('focusout', e => {
    if (e.target.matches('.cool-info')) closeTips();
  });
  document.addEventListener('click', e => {
    const button = e.target.closest('.cool-info');
    const wasPinned = button?.dataset.pinned;
    closeTips();
    if (button && !wasPinned) {
      button.dataset.pinned = 'true';
      showTip(button);
    }
  });
  document.addEventListener('keydown', e => {
    if (e.key==='Escape' && document.querySelector('.cool-help [role=tooltip]:not([hidden])')) {
      e.preventDefault();
      closeTips();
    }
  });
  document.addEventListener('scroll', closeTips, true);
  window.addEventListener('resize', closeTips);

  function markup(value, global=false) {
    const label = global ? t('默认回复冷却期') : t('回复冷却期');
    const inherited = global ? t('跟随环境配置 · {duration}', {duration: duration(state.env_cooldown_minutes)}) :
      t('跟随默认 · {duration}', {duration: duration(state.cooldown_minutes)});
    const custom = value != null && !presets.includes(value);
    const selected = custom ? 'custom' : value ?? '';
    const choices = [['',inherited], ...presets.map(m => [m,duration(m)]), ['custom',t('自定义…')]];
    const amount = value ?? (global ? state.env_cooldown_minutes : state.cooldown_minutes);
    const unit = amount % 1440 === 0 && amount >= 2880 ? 1440 : amount % 60 === 0 ? 60 : 1;
    return `<div class="cooldown">
      <div class="row"><div class="cool-label"><label for="coolPreset">${label}</label>${help('field')}</div>
        <select id="coolPreset">${options(choices,selected)}</select></div>
      <div id="coolCustom" hidden>
        <input id="coolValue" type="number" min="1" step="1" aria-label="${t('自定义冷却时长')}" required value="${amount/unit}">
        <select id="coolUnit" aria-label="${t('冷却时间单位')}">${options([[1,t('分钟')],[60,t('小时')],[1440,t('天')]],unit)}</select>
        <span class="hint">${t('1 分钟至 365 天')}</span>
      </div>
    </div>`;
  }
  function init(form) {
    const preset = $('#coolPreset',form), amount = $('#coolValue',form), unit = $('#coolUnit',form);
    function sync() {
      const active = !form.elements.reply_enabled || form.elements.reply_enabled.checked;
      const custom = active && preset.value==='custom';
      $('#coolCustom',form).hidden = !custom;
      amount.disabled = !custom;
      amount.max = String(maxMinutes/Number(unit.value));
    }
    form.addEventListener('change', sync);
    sync();
  }
  function read(form) {
    const choice = $('#coolPreset',form).value;
    if (!choice) return null;
    const value = choice==='custom'
      ? Number($('#coolValue',form).value) * Number($('#coolUnit',form).value)
      : Number(choice);
    if (!Number.isInteger(value) || value<1 || value>maxMinutes) throw Error(t('冷却期应为 1 分钟至 365 天'));
    return value;
  }
  return {duration, help, markup, init, read};
})();
