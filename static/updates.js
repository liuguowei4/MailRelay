'use strict';

Object.assign(english, {
  '版本更新': 'Software updates',
  '检查更新': 'Check for updates',
  '正在检查更新…': 'Checking for updates…',
  '已是最新版本': 'Up to date',
  '发现新版本 v{version}': 'Version {version} is available',
  '当前版本 v{version}': 'Current version {version}',
  '最新正式版 v{version}': 'Latest release {version}',
  '在 GitHub 查看': 'View on GitHub',
  '下载 Windows 版': 'Download for Windows',
  '每天自动检查更新': 'Check daily for updates',
  '开关立即生效，仅适用于此浏览器。打开管理台时由服务向 GitHub 查询公开版本，不上传邮件或配置。': 'This switch takes effect immediately in this browser. With the dashboard open, the service asks GitHub for public release information. Mail and settings stay local.',
  '检查结果缓存 1 小时，不会自动下载或安装。': 'Results are cached for one hour. Downloads and installation are manual.',
  '暂时无法检查更新，请稍后再试': 'Unable to check for updates. Try again later.',
  '浏览器无法保存自动检查设置。': 'The browser could not save this preference.',
  '检查时间 · {time}': 'Checked · {time}',
});

const Updates = (() => {
  const root = 'https://github.com/liuguowei4/MailRelay/releases/';
  const pref = 'mailrelay-auto-updates', history = 'mailrelay-update-result';
  const day = 86400000, cooldown = 600000;
  let result = null, pending = null, blockedUntil = 0, lastNotice = '';

  function enabled() {
    try {return localStorage.getItem(pref)==='yes'}
    catch {return false}
  }

  function valid(data) {
    const now = Date.now();
    return data?.current===state.version && /^\d+\.\d+\.\d+$/.test(data.latest)
      && typeof data.available==='boolean' && Number.isFinite(data.checked_at)
      && data.checked_at*1000 <= now + day && data.checked_at*1000 > now - day
      && typeof data.notes?.en==='string' && typeof data.notes?.['zh-CN']==='string';
  }

  function link(url,text) {
    return `<a class="btn compact" href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  }

  function panel() {
    return `<div class="backup-panel" id="updatePanel">
      <div class="row"><strong>${t('版本更新')}</strong><span class="muted">${t('当前版本 v{version}',{version:esc(state.version)})}</span></div>
      <div class="row">
        <label class="check"><input type="checkbox" id="autoUpdates" ${enabled()?'checked':''}>${t('每天自动检查更新')}</label>
        <button type="button" class="btn compact" id="checkUpdates">${t('检查更新')}</button>
      </div>
      <p class="hint mt-2">${t('开关立即生效，仅适用于此浏览器。打开管理台时由服务向 GitHub 查询公开版本，不上传邮件或配置。')}</p>
      <p class="hint">${t('检查结果缓存 1 小时，不会自动下载或安装。')}</p>
      <div id="updateResult" aria-live="polite"></div>
    </div>`;
  }

  function notice() {
    const node = $('#updateNotice');
    const key = result?.available && enabled() ? result.latest + getLanguage() : '';
    if (key===lastNotice) return;
    lastNotice = key;
    node.hidden = !key;
    node.innerHTML = key ? `<div class="row flex-wrap notice violet">
      <strong>${t('发现新版本 v{version}',{version:esc(result.latest)})}</strong>
      ${btn('settings','',t('版本更新'),'compact')}
    </div>` : '';
  }

  function render() {
    const output = $('#updateResult');
    if (!output) return;
    $('#checkUpdates').disabled = !!pending;
    let html = '';
    if (pending) html = `<p class="muted">${t('正在检查更新…')}</p>`;
    else if (blockedUntil>Date.now()) html = `<p class="notice amber">${t('暂时无法检查更新，请稍后再试')}</p>
      <div class="row">${link(root+'latest',t('在 GitHub 查看'))}</div>`;
    else if (result) {
      const tag = 'v'+result.latest;
      const title = result.available ? t('发现新版本 v{version}',{version:result.latest}) : t('已是最新版本');
      const notes = result.notes[getLanguage()];
      const checked = new Date(result.checked_at*1000).toLocaleString(getLanguage());
      html = `<div class="notice ${result.available?'violet':'green'}"><b>${esc(title)}</b>
        ${result.available && notes?`<p class="whitespace-pre-wrap mt-2">${esc(notes)}</p>`:''}</div>
        <p class="hint mt-2">${t('最新正式版 v{version}',{version:esc(result.latest)})} · ${t('检查时间 · {time}',{time:esc(checked)})}</p>
        <div class="row">${link(root+'tag/'+tag,t('在 GitHub 查看'))}
        ${result.available && result.windows?link(root+'download/'+tag+'/MailRelay-Windows-x64.exe',t('下载 Windows 版')):''}</div>`;
    }
    output.innerHTML = html ? `<div class="mt-3">${html}</div>` : '';
  }

  function check() {
    if (pending) return pending;
    pending = api('updates/check','POST').then(data => {
      if (!valid(data)) throw Error();
      result = data;
      blockedUntil = 0;
      if (enabled()) {
        try {localStorage.setItem(history,JSON.stringify(data))}
        catch { /* A quota error only disables the reload cache. */ }
      }
    }).catch(() => {
      blockedUntil = Date.now()+cooldown;
    }).finally(() => {
      pending = null;
      notice();
      render();
    });
    render();
    return pending;
  }

  function poll() {
    if (enabled() && !pending && !document.hidden && blockedUntil<=Date.now()) {
      if (!valid(result)) {
        try {
          const saved = JSON.parse(localStorage.getItem(history));
          if (valid(saved)) result = saved;
        } catch { /* Ignore an unavailable browser cache. */ }
      }
      if (!valid(result)) return check();
    }
    notice();
  }

  function init() {
    $('#checkUpdates').onclick = check;
    $('#autoUpdates').onchange = event => {
      const input = event.target;
      try {
        localStorage.setItem(pref,input.checked?'yes':'no');
        if (!input.checked) localStorage.removeItem(history);
      } catch {
        input.checked = enabled();
        $('#updateResult').textContent = t('浏览器无法保存自动检查设置。');
        return;
      }
      poll();
    };
    render();
  }

  return {poll, panel, init};
})();
