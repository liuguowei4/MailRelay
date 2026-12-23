'use strict';

// Keep credentials out of URLs, browser storage, and download names.
const Backups = (() => {
  function panel() {
    return `<section class="backup-panel">
      <div class="flex items-center justify-between">
        <b>${t('配置备份')}</b><span class="hint">MailRelay v${esc(state.version)}</span>
      </div>
      <div class="row">${btn('export','download',t('加密导出'))}${btn('import','upload',t('恢复备份'))}</div>
    </section>`;
  }

  function show(action) {
    const restore = action === 'import';
    const title = restore ? t('恢复备份') : t('导出加密备份');
    if (restore && (accounts.length || rules.length)) {
      return modal(title, `<p class="notice amber">${t('恢复需要空白配置。请使用新的数据目录，原配置不会被覆盖。')}</p>
        ${btn('settings','',t('运行设置'))}`, {narrow:true});
    }
    const password = (label, name) => field(label, name, '', 'password', 'required minlength="12" autocomplete="new-password"');
    const content = restore
      ? `<p class="notice amber">${t('恢复会更新默认冷却期。邮箱将停用并仅处理新邮件，规则将设为演练。')}</p>
        <label class="field">${t('请选择备份文件（.mrb）')}<input type="file" name="archive" accept=".mrb" required></label>
        ${password(t('备份口令'),'passphrase')}
        <p class="hint">${supports('templates')?t('目标实例须无邮箱、规则、自定义模板和名单条目。'):''}${t('仅恢复可信来源的备份，文件最大 16 MiB。')}</p>`
      : `<p class="muted">${t('备份包含邮箱凭据、规则、模板和默认冷却期，不含邮件、执行日志或主密钥。')}</p>
        ${supports('templates')?`<p class="hint">${t('包含自定义模板和管理台添加的黑白名单。环境配置和冷却记录不会迁移。')}</p>`:''}
        ${password(t('备份口令'),'passphrase')}${password(t('再次输入口令'),'repeat')}
        <p class="notice amber">${t('使用 12 至 256 个字符的独立口令。请单独保管，遗忘后无法恢复。')}</p>`;
    modal(title, content, {id:'backupForm',narrow:true,submit:restore?t('确认恢复'):t('下载备份')});
    $('#backupForm').dataset.action = action;
  }

  async function submit(form) {
    const restore = form.dataset.action === 'import';
    const fields = form.elements;
    const passphrase = fields.passphrase.value;
    const payload = {passphrase};
    if (restore) {
      const file = fields.archive.files[0];
      if (file.size > 16 * 1024 * 1024) throw Error(t('备份文件不能超过 16 MiB'));
      try {
        payload.backup = await file.text();
      } catch {
        throw Error(t('无法读取备份文件'));
      }
    } else if (passphrase !== fields.repeat.value) {
      throw Error(t('两次输入的口令不一致'));
    }
    if (!form.isConnected || !dialog.open) return;
    const result = await api('settings/backup/'+form.dataset.action,'POST',payload);
    form.reset();
    if (form.isConnected) dialog.close();
    if (restore) {
      await refresh(true);
      toast(result.templates || result.senders
        ? t('已恢复 {accounts} 个邮箱、{rules} 条规则、{templates} 个模板和 {senders} 条名单记录。请核对后再启用。',result)
        : t('已恢复 {accounts} 个邮箱、{rules} 条规则。请先检查配置，再启用邮箱。',result));
    } else {
      const link = document.createElement('a');
      link.href = URL.createObjectURL(result);
      link.download = 'MailRelay-' + new Date().toISOString().slice(0,10) + '.mrb';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),30000);
      toast(t('备份已生成，请检查浏览器下载记录'));
    }
  }

  return {panel,show,submit};
})();
