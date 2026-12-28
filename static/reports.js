'use strict';

Object.assign(english, {
  '统计时段': 'Reporting period',
  '近 {n} 天': 'Last {n} days',
  '自定日期': 'Custom dates',
  '应用日期': 'Apply dates',
  '最多 90 天，含起止日期。': 'Up to 90 days, including both dates.',
  '刷新统计': 'Refresh analytics',
  '正在加载统计…': 'Loading analytics…',
  '记录总数': 'Log entries',
  '每日趋势': 'Daily activity',
  '按执行日志条数统计。同一封邮件的回复和转发分别计数。': 'Counts log entries. Replying to and forwarding one message counts twice.',
  '点击数字、日期或排行查看对应日志。': 'Select a count, day or ranking to view the matching logs.',
  '本时段暂无执行日志': 'No log entries in this period',
  '这个时段内没有此类记录。': 'No entries for this outcome in the selected period.',
  '暂无记录': 'No entries',
  '规则排行': 'Top rules',
  '发件人排行': 'Top senders',
  '邮箱排行': 'Top mailboxes',
  '跳过原因': 'Reasons for skips',
  '失败原因': 'Reasons for failures',
  '查看对应日志': 'View matching logs',
});

const Reports = (() => {
  const keys = ['replied','forwarded','dry_run','skipped','failed'];
  const name = key => t(key === 'total' ? '记录总数' : actions[key][1]);
  const number = n => n.toLocaleString(getLanguage());
  const rankings = {
    rules:['规则排行','rule_name'], senders:['发件人排行','sender'], accounts:['邮箱排行','account_email'],
    skipped:['跳过原因','reason_group'], failed:['失败原因','reason_group'],
  };
  // Keep the applied scope in memory when the user follows a link to the logs.
  let scope = {days:7}, series = 'total';

  function toolbar(draft) {
    const presets = [7,30,90,0].map(n => `<button type="button" data-days="${n}"
      aria-pressed="${n===(scope.days || 0)}">${n?t('近 {n} 天',{n}):t('自定日期')}</button>`);
    return `<div class="report-tools">
      <div role="group" aria-label="${t('统计时段')}">${presets.join('')}</div>
      <select aria-label="${t('邮箱账号')}">${options(accountOptions(), scope.account_id || '')}</select>
      <button type="button" class="btn compact" aria-label="${t('刷新统计')}" title="${t('刷新统计')}">${icon('refresh-cw')}</button>
    </div>
    <form id="reportDates" ${scope.days?'hidden':''}>
      ${field(t('开始日期'),'date_start',draft.date_start,'date','required max="9999-12-31"')}
      ${field(t('结束日期（含当天）'),'date_end',draft.date_end,'date','required max="9999-12-31"')}
      <button type="submit" class="btn primary">${t('应用日期')}</button>
      <p class="hint">${t('最多 90 天，含起止日期。')}</p>
    </form>`;
  }

  function totals(counts) {
    return ['total', ...keys].map(key => `<button type="button" data-outcome="${key}" title="${t('查看对应日志')}">
      <span class="report-${key}"><i></i>${name(key)}</span><strong>${number(counts[key])}</strong>
    </button>`).join('');
  }

  function ranking(key, rows) {
    const [heading, filter] = rankings[key];
    const list = rows.map(({name, count}, i) => {
      const label = esc(filter==='reason_group' ? translateMessage(name) : name);
      const width = count / rows[0].count * 100;
      return `<button type="button" data-rank="${key}" data-index="${i}" title="${t('查看对应日志')}">
        <span class="hint">${i+1}</span><span>${label}</span><b>${number(count)}</b>
        <svg width="100%" height="3" aria-hidden="true"><rect width="${width}%" height="3" rx="1.5"/></svg>
      </button>`;
    });
    return `<article class="card section report-rank report-${key}">
      <h3 class="row">${t(heading)}<span class="hint">TOP 5</span></h3>
      ${list.join('') || `<p class="muted">${t('暂无记录')}</p>`}
    </article>`;
  }

  // Four evenly spaced grid intervals, with integer labels even for a single entry.
  function axisStep(peak) {
    const unit = 10 ** Math.floor(Math.log10(Math.max(1,peak/4)));
    return unit * [1,2,5,10].find(size => unit * size * 4 >= peak);
  }

  function graph(daily, key) {
    const peak = Math.max(...daily.map(row => row[key]));
    if (!peak) return `<p class="muted report-empty">${t('这个时段内没有此类记录。')}</p>`;
    const step = axisStep(peak);
    const scale = [4,3,2,1,0].map(n=>`<span>${number(step*n)}</span>`).join('');
    // Sparse tick labels leave room for month and day in narrow charts.
    const interval = daily.length<=7 ? 1 : Math.max(3,Math.ceil(daily.length/7));
    const shown = key==='total' ? keys : [key];
    const columns = daily.map((row,index) => {
      const last = daily.length-1;
      const tick = (index % interval === 0 && index <= last - interval) || index===last;
      const parts = shown.map(k=>name(k)+' '+number(row[k]));
      if (key==='total') parts.unshift(name('total')+' '+number(row.total));
      const text = esc([row.date,...parts].join(' · '));
      let y = 100;
      const bars = shown.map(k=>{
        if (!row[k]) return '';
        const height = row[k] * 100 / (4 * step);
        y -= height;
        return `<rect class="report-${k}" x="0" y="${y}" width="100" height="${height}"/>`;
      });
      return `<button type="button" data-day="${index}" tabindex="${index===last?0:-1}" aria-label="${text}">
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">${bars.join('')}</svg>
        ${tick ? `<span aria-hidden="true">${esc(row.date.slice(5).replace('-','/'))}</span>` : ''}
      </button>`;
    });
    return `<div class="report-plot">
      <div class="report-scale" aria-hidden="true">${scale}</div>
      <div class="report-scroll"><div class="report-columns" data-density="${daily.length<=7?'week':daily.length<=30?'month':'long'}">${columns.join('')}</div></div>
    </div><p class="report-readout muted"></p>`;
  }

  function draw(container, daily, key) {
    container.innerHTML = graph(daily,key);
    const scroll = $('.report-scroll',container);
    if (!scroll) return;
    scroll.scrollLeft = scroll.scrollWidth;
    const buttons = container.querySelectorAll('[data-day]');
    const readout = $('.report-readout',container);
    const describe = button => {readout.textContent = button.getAttribute('aria-label')};
    describe(buttons[buttons.length-1]);
    for (const button of buttons) {
      button.onpointerenter = () => describe(button);
      button.onfocus = () => describe(button);
      button.onkeydown = e => {
        const i = Number(button.dataset.day);
        const next = {ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:buttons.length-1}[e.key];
        if (!buttons[next]) return;
        e.preventDefault();
        button.tabIndex = -1;
        buttons[next].tabIndex = 0;
        buttons[next].focus();
      };
    }
  }

  function render(container, report, account_id) {
    const {date_start,date_end,timezone,daily} = report;
    const filters = {date_start,date_end};
    if (account_id) filters.account_id = account_id;
    const range = date_start===date_end ? date_start : date_start+' – '+date_end;
    const choices = [['total',t('所有结果')],...keys.map(k=>[k,name(k)])];
    const ranks = list => list.map(key=>ranking(key,report[key])).join('');
    container.innerHTML = `<article class="card report-card">
      <div class="report-counts">${totals(report.totals)}</div>
      <div class="section">
        <div class="row"><h2 class="paneltitle">${icon('chart-column')}${t('每日趋势')}</h2>
          <select aria-label="${t('执行结果')}">${options(choices,series)}</select>
        </div>
        <p class="hint">${esc(range)} · ${esc(timezone)}</p>
        <div class="report-graph"></div>
        <p class="hint">${t('按执行日志条数统计。同一封邮件的回复和转发分别计数。')} ${t('点击数字、日期或排行查看对应日志。')}</p>
      </div>
    </article>${report.totals.total ? `<div class="report-ranks">${ranks(['rules','senders','accounts'])}</div>
      <div class="report-reasons">${ranks(['skipped','failed'])}</div>` : ''}`;
    const chart = $('.report-graph',container);
    if (report.totals.total) draw(chart,daily,series);
    else chart.innerHTML = `<p class="muted report-empty">${t('本时段暂无执行日志')}</p>`;
    const select = $('select',container);
    select.disabled = !report.totals.total;
    select.onchange = () => {
      series = select.value;
      draw(chart,daily,series);
    };
    container.onclick = event => {
      const target = event.target.closest('button');
      if (!target) return;
      const {day,outcome,rank,index} = target.dataset;
      const next = {...filters};
      if (rank) {
        const [,field] = rankings[rank];
        if (field==='reason_group') next.action = rank;
        next[field] = report[rank][index].name;
      } else {
        if (day!=null) next.date_start = next.date_end = daily[day].date;
        const key = outcome || series;
        if (key!=='total') next.action = key;
      }
      openLogFilters(next);
    };
  }

  function show(preserve=false) {
    const previous = preserve ? $('#reportDates') : null;
    const draft = previous ? {
      date_start:previous.elements.date_start.value, date_end:previous.elements.date_end.value,
    } : scope;
    if (scope.account_id && !accounts.some(a=>a.id===scope.account_id)) delete scope.account_id;
    view.innerHTML = `<section id="reports" class="stack">
      <div>${toolbar(draft)}</div><p role="alert" class="notice red" hidden></p>
      <div class="stack report-results"></div></section>`;
    const panel = $('#reports'), result = $('.report-results',panel), alert = $('[role=alert]',panel);
    const form = $('#reportDates'), {date_start,date_end} = form.elements;
    const mailbox = $('.report-tools select',panel);
    const presets = panel.querySelectorAll('[data-days]');
    let request = 0, lastLoad = 0, loading = false;
    let data = null;

    async function load(silent=false) {
      const current = ++request;
      lastLoad = Date.now();
      loading = true;
      alert.hidden = true;
      if (!silent) {
        data = null;
        result.innerHTML = `<p class="muted" role="status">${t('正在加载统计…')}</p>`;
      }
      try {
        const report = await api('reports?'+new URLSearchParams(scope));
        if (current!==request || !panel.isConnected) return;
        if (silent && (result.contains(document.activeElement) || $('button:hover',result))) return;
        if (data && JSON.stringify(data)===JSON.stringify(report)) return;
        data = report;
        render(result,report,scope.account_id);
      } catch (error) {
        if (current!==request || !panel.isConnected) return;
        if (!silent) result.replaceChildren();
        alert.textContent = error.message;
        alert.hidden = false;
      } finally {
        if (current===request) loading = false;
      }
    }
    function setRange(days) {
      for (const button of presets) button.setAttribute('aria-pressed',String(Number(button.dataset.days)===days));
      form.hidden = !!days;
    }
    if (previous && !previous.hidden) setRange(0);
    for (const button of presets) button.onclick = () => {
      const days = Number(button.dataset.days);
      setRange(days);
      if (days) {
        scope = {days};
        if (mailbox.value) scope.account_id = Number(mailbox.value);
        load();
      } else {
        date_start.value ||= data?.date_start || state.today;
        date_end.value ||= data?.date_end || state.today;
        date_start.focus();
      }
    };
    form.onsubmit = event => {
      event.preventDefault();
      event.stopPropagation();
      scope = {date_start:date_start.value,date_end:date_end.value};
      if (mailbox.value) scope.account_id = Number(mailbox.value);
      load();
    };
    mailbox.onchange = () => {
      if (mailbox.value) scope.account_id = Number(mailbox.value);
      else delete scope.account_id;
      load();
    };
    $('.report-tools .btn',panel).onclick = () => load();
    panel.refresh = () => {
      if (!loading && Date.now() - lastLoad >= 60000 && !result.contains(document.activeElement)) load(true);
    };
    load();
  }

  function refresh() {
    $('#reports')?.refresh();
  }
  return {show,refresh};
})();
