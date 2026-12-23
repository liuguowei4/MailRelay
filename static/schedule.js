'use strict';

// Weekdays and date bounds refer to the day on which a window starts.
// Use local input strings throughout. Browser and server time zones may differ.
const Schedule = (() => {
  const days = ['周一','周二','周三','周四','周五','周六','周日'];
  const presets = {'': '每天', '12345': '周一至周五', '67': '周末'};
  function summary({date_start:first, date_end:last, weekdays=[], time_start:start, time_end:end}) {
    const range = first && last ? (first === last ? first : first+' – '+last)
      : first ? t('自 {date} 起',{date:first}) : last ? t('至 {date} 止',{date:last}) : '';
    const key = weekdays.join('');
    const week = weekdays.length && weekdays.length < 7 ? (presets[key] ? t(presets[key])
      : weekdays.map(n=>t(days[n-1])).join(' ')) : '';
    const hours = start && end ? start+' – '+(start>end ? t('次日 ') : '')+end : '';
    return [range,week,hours].filter(Boolean).join(' · ');
  }
  function markup(rule) {
    const info = summary(rule);
    const option = (key,label) => `<button type="button" aria-pressed="false" data-week="${key}">${t(label)}</button>`;
    return `<details class="rule-conditions schedule border-t pt-4" ${info?'open':''}>
      <summary class="row"><b>${t('生效时间')}</b>
        <span class="tool"><span id="scheduleSummary" class="hint"></span>${icon('chevron-down')}</span>
      </summary>
      <div class="stack mt-2">
        <div role="group" class="week" aria-label="${t('星期')}">
          <div class="week-presets">${['','12345','67'].map(k=>option(k,presets[k])).join('')}</div>
          <div class="week-days">${days.map((d,i)=>option(i+1,d)).join('')}</div>
        </div>
        <div class="split">
          ${field(t('开始日期'),'date_start',rule.date_start,'date','max="9999-12-31"')}
          ${field(t('结束日期（含当天）'),'date_end',rule.date_end,'date','max="9999-12-31"')}
        </div>
        <div class="split">${field(t('开始时间'),'time_start',rule.time_start,'time')}${field(t('结束时间'),'time_end',rule.time_end,'time')}</div>
        <p class="hint">${esc(state.timezone)} · ${t('日期留空不限，时间留空表示全天。跨午夜时，星期和日期按开始日计算。')}</p>
      </div>
    </details>`;
  }
  function read(form) {
    const selected = [...form.querySelectorAll('.week-days [aria-pressed=true]')];
    return selected.map(b=>Number(b.dataset.week));
  }
  function init(form, rule) {
    const group = $('.week',form);
    if (!group) return;
    const {date_start,date_end,time_start,time_end} = form.elements;
    function describe() {
      const schedule = {date_start:date_start.value,date_end:date_end.value,weekdays:read(form),
        time_start:time_start.value,time_end:time_end.value};
      const partial = Boolean(schedule.time_start) !== Boolean(schedule.time_end);
      $('#scheduleSummary',form).textContent = partial ? t('请补全时间') : summary(schedule) || t('每天 · 全天');
      time_start.required = Boolean(time_end.value);
      time_end.required = Boolean(time_start.value);
      date_end.min = date_start.value;
      date_start.max = date_end.value || '9999-12-31';
    }
    function paint(selected) {
      const key = selected.length === 7 ? '' : selected.join('');
      for (const button of group.querySelectorAll('button')) {
        const n = button.dataset.week;
        const pressed = n.length === 1 ? key.includes(n) : key === n;
        button.setAttribute('aria-pressed',String(pressed));
      }
      describe();
    }
    group.onclick = event => {
      const button = event.target.closest('[data-week]');
      if (!button) return;
      const key = button.dataset.week;
      if (key.length !== 1) return paint([...key].map(Number));
      const n = Number(key), current = read(form);
      paint(current.includes(n) ? current.filter(i=>i!==n) : [...current,n].sort());
    };
    $('.schedule',form).addEventListener('input',describe);
    paint(rule.weekdays || []);
  }
  return {summary,markup,init,read};
})();
