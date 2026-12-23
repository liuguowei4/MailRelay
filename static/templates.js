'use strict';

Object.assign(english, {
  "模板库": "Template library",
  "另存为模板": "Save as template",
  "重命名模板": "Rename template",
  "模板只保存回复标题和正文，包含图片。修改模板不会影响已保存的规则。": "Templates store the subject and body, including images. Changes leave saved rules untouched.",
  "模板名称": "Template name",
  "保存模板": "Save template",
  "请输入模板名称": "Enter a template name.",
  "模板已保存": "Template saved.",
  "使用模板": "Use template",
  "重命名": "Rename",
  "用草稿更新": "Update from draft",
  "删除": "Delete",
  "正在加载…": "Loading…",
  "选择模板": "Choose a template",
  "新邮箱地址": "New email address",
  "示例预览 · Alex &lt;alex@example.org&gt;": "Sample reply · Alex &lt;alex@example.org&gt;",
  "仅将回复标题与正文复制到当前草稿。保存规则后生效。": "Only the subject and body are copied. Save the rule to put the changes into effect.",
  "模板已套用，规则尚未保存。": "Template applied. Save the rule to keep your changes.",
  "替换当前回复？": "Replace this reply?",
  "确认替换": "Replace reply",
  "更新模板？": "Update template?",
  "确认更新": "Update template",
  "模板已更新": "Template updated.",
  "删除模板？": "Delete template?",
  "模板已删除": "Template deleted.",
  "内置模板": "Built-in",
  "我的模板": "My templates",
  "「{name}」将替换当前草稿的回复标题和正文，包含已插入的图片。": "“{name}” will replace the draft subject and body, including any images.",
  "用当前规则草稿的回复标题和正文覆盖「{name}」？已保存的规则保持不变。": "Replace “{name}” with the current draft subject and body? Saved rules will stay the same.",
  "将永久删除「{name}」。已保存的规则保持不变。": "Permanently delete “{name}”? Saved rules will stay the same.",
  "请填写有效的新邮箱地址": "Enter a valid new email address."
});

// Only the three draft fields travel between rules and the library. In
// particular, never copy a rule ID, enabled flag or destination into a save.
const TemplateCatalog = (() => {
  const address = 'new@example.org';
  const starters = {
    'zh-CN': [
      ["收件确认", "已收到您的邮件 · {{subject}}",
        "<p>{{sender_name}}，您好！</p><p>我们已收到您关于「<b>{{subject}}</b>」的来信，会尽快回复。如需补充信息，请直接回复这封邮件。</p>"],
      ["非工作时间", "下一个工作日回复 · {{subject}}",
        "<p>{{sender_name}}，您好！</p><p>感谢您的来信。现在是非工作时间，我们会在<b>下一个工作日</b>回复您。</p>"],
      ["休假通知", "休假中 · {{subject}}",
        "<p>{{sender_name}}，您好！</p><p>我正在休假，暂时无法及时查看邮件。返岗后，我会按收件顺序回复。感谢您的理解！</p>"],
      ["邮箱变更", "我的邮箱地址已变更",
        "您好，{{sender_name}}！\n\n我的新邮箱是 new@example.org。请将「{{subject}}」转发至新地址，并更新通讯录。谢谢！", true],
    ],
    en: [
      ['Receipt confirmation', 'We received your message · {{subject}}',
        '<p>Hello {{sender_name}},</p><p>Thanks for getting in touch about <b>{{subject}}</b>. We’ll get back to you soon. If you have more details, please reply to this email.</p>'],
      ['After hours', 'We’ll reply next business day · {{subject}}',
        '<p>Hello {{sender_name}},</p><p>Thanks for writing. Our office is closed for the day. We’ll reply on the <b>next business day</b>.</p>'],
      ['Out of office', 'Out of office · {{subject}}',
        '<p>Hello {{sender_name}},</p><p>I’m away from the office with limited access to email. I’ll reply to messages in the order I received them when I return. Thank you for your patience.</p>'],
      ['New email address', 'My email address has changed',
        'Hello {{sender_name}},\n\nMy new email address is new@example.org. Please forward “{{subject}}” to my new address and update your contacts. Thank you!', true],
    ],
  };

  function fields({reply_subject, reply_template, reply_format}) {
    return {reply_subject, reply_template, reply_format};
  }
  async function groups() {
    const saved = await api('templates?summary=true');
    const languages = getLanguage()==='en' ? ['en','zh-CN'] : ['zh-CN','en'];
    const groups = languages.map(lang => [
      lang==='en' ? 'English' : '简体中文',
      starters[lang].map(([name], index) => [lang + '/' + index, name]),
    ]);
    if (saved.length) groups.unshift(['', saved.map(item=>[String(item.id), item.name])]);
    return groups;
  }

  async function preview(key) {
    const [lang, index] = key.split('/');
    let item, needsAddress = false;
    if (index !== undefined) {
      const [name, reply_subject, reply_template, changeAddress] = starters[lang][index];
      needsAddress = !!changeAddress;
      item = {name, reply_subject, reply_template, reply_format:needsAddress ? 'text' : 'html'};
    } else {
      item = await api('templates/'+key);
    }
    const draft = fields(item);
    const sample = await api('rules/preview?lang='+(item.id ? getLanguage() : lang), 'POST', draft);
    // The address prompt is specific to plain-text starters. It must never
    // substitute into saved content, rendered HTML or someone else's template.
    const fill = (text,value) => text.replace(address, () => value);
    return {
      id:item.id, name:item.name, needsAddress,
      sample:value => needsAddress ? {...sample, reply:fill(sample.reply, value || address)} : sample,
      draft(value) {
        if (!needsAddress) return {...draft};
        const email = value?.trim();
        // The new address is literal text. Reject template expressions and
        // empty dot segments in addition to the native email input checks.
        if (!email || !/^[^\s@{}]{1,64}@[^\s@{}]+$/.test(email) || /^\.|\.\.|\.@/.test(email)) {
          throw Error(t('请填写有效的新邮箱地址'));
        }
        return {...draft, reply_template:fill(draft.reply_template, email)};
      },
    };
  }

  function save(name, draft, id) {
    return api(id ? 'templates/'+id : 'templates', id ? 'PUT' : 'POST', {name:name.trim(), ...fields(draft)});
  }

  return {groups, preview, save};
})();

const Templates = (() => {
  const title = () => t('模板库');
  const saveAs = () => t('另存为模板');
  const button = (action, text, glyph='') =>
    `<button type="button" class="btn compact" data-template="${action}">${glyph ? icon(glyph,'small') : ''}${text}</button>`;
  function markup() {
    return `<div class="templates">
      <div class="template-actions">${button('open',title(),'library')}${button('save',saveAs(),'bookmark-plus')}</div>
      <p role="status" class="hint" hidden></p></div>`;
  }

  function init(form, rule) {
    const root = $('.templates',form);
    if (!root) return;
    const feedback = $('[role=status]',root);
    const subject = form.elements.reply_subject;
    const body = $('#replyBody',form);
    // An untouched example on a new rule may be replaced in one click.
    const example = !rule.id && {subject:subject.value, body:body.innerHTML};
    const hasDraft = () => (!example || example.subject!==subject.value || example.body!==body.innerHTML)
      && (subject.value.trim() || body.textContent.trim() || body.querySelector('img,hr'));

    let selected = '', newAddress = '';
    form.addEventListener('input', () => {feedback.hidden = true});
    $('[data-template=open]',root).onclick = () => open();
    $('[data-template=save]',root).onclick = () => open(true);

    // Keep the rule dialog mounted, including the current rich-text selection.
    function open(create=false) {
      feedback.hidden = true;
      $('#formError',form).hidden = true;
      let draft;
      if (create) {
        try { draft = ReplyEditor.read(form) }
        catch (error) { return errorMessage(error) }
      }
      const box = document.createElement('dialog');
      box.setAttribute('aria-labelledby','templateTitle');
      box.onclose = () => box.remove();
      document.body.append(box);
      if (create) editName(draft);
      else browse();
      box.showModal();

      function finish(message) {
        box.close();
        feedback.textContent = message;
        feedback.hidden = false;
      }
      function panel(heading, content, submitText, submit, {back=false,danger=false,wide=false}={}) {
        box.className = 'template-dialog' + (wide ? '' : ' narrow');
        box.innerHTML = `<form>
          <div class="dialoghead row"><h2 id="templateTitle" class="paneltitle">${heading}</h2>
            <button type="button" class="square" aria-label="${t('关闭')}">${icon('x')}</button></div>
          <div class="section stack">${content}<p role="alert" class="notice red" hidden></p></div>
          <div class="dialogfoot"><button type="button" class="btn">${t('取消')}</button>
            <button type="submit" class="btn ${danger?'danger':'primary'}">${submitText}</button></div>
        </form>`;
        box.scrollTop = 0;
        const page = $('form',box);
        const alert = $('[role=alert]',page);
        const submitButton = $('[type=submit]',page);
        $('.dialoghead button',page).onclick = () => box.close();
        $('.dialogfoot button',page).onclick = () => back ? browse() : box.close();
        function fail(error) {
          if (!form.isConnected) return box.close();
          alert.hidden = !error;
          alert.textContent = error?.message || '';
        }
        page.onsubmit = async event => {
          event.preventDefault();
          event.stopPropagation();
          if (submitButton.disabled) return;
          fail();
          // A write to the local library cannot be cancelled after it starts.
          const buttons = page.querySelectorAll('button');
          for (const button of buttons) button.disabled = true;
          box.oncancel = event => event.preventDefault();
          try { await submit(page) }
          catch (error) { fail(error) }
          finally {
            box.oncancel = null;
            for (const button of buttons) button.disabled = false;
          }
        };
        if (box.open) ($('input:enabled',page) || $('.dialogfoot button',page)).focus();
        return {page, fail, submitButton};
      }

      function editName(content, item) {
        const rename = t('重命名模板');
        const name = item ? item.name : form.elements.name.value.trim();
        const hint = t('模板只保存回复标题和正文，包含图片。修改模板不会影响已保存的规则。');
        panel(item ? rename : saveAs(), `<label class="field">${t('模板名称')}
          <input type="text" required autofocus autocomplete="off" maxlength="100" value="${esc(name)}"></label>
          <p class="muted">${hint}</p>`,t('保存模板'),async page => {
          const value = $('input',page).value.trim();
          if (!value) throw Error(t('请输入模板名称'));
          const result = await TemplateCatalog.save(value,content,item?.id);
          selected = String(result.id);
          finish(t('模板已保存'));
        }, {back:!!item});
      }

      function confirm(heading, message, buttonText, action, danger=false) {
        panel(heading, `<p class="template-confirm">${esc(message)}</p>`,buttonText,action,{back:true,danger});
      }

      async function browse() {
        const use = t('使用模板');
        const rename = t('重命名');
        const update = t('用草稿更新');
        const remove = t('删除');
        const loading = t('正在加载…');
        let item, request = 0;
        const {page,fail,submitButton} = panel(title(), `
          <label class="field">${t('选择模板')}
            <select autofocus disabled><option>${loading}</option></select></label>
          <div class="template-actions" hidden>${button('rename',rename,'pencil')}${button('update',update,'refresh-cw')}${button('delete',remove,'trash-2')}</div>
          <label class="field" hidden>${t('新邮箱地址')}
            <input type="email" maxlength="254" autocomplete="off" disabled required placeholder="name@example.org"></label>
          <div class="stack template-sample">
            <p class="hint">${t('示例预览 · Alex &lt;alex@example.org&gt;')}</p>
            <div aria-live="polite"></div></div>
          <p class="hint">${t('仅将回复标题与正文复制到当前草稿。保存规则后生效。')}</p>`,
          use, () => {
            const reply = item.draft(address.value);
            function apply() {
              ReplyEditor.apply(form,reply);
              finish(t('模板已套用，规则尚未保存。'));
            }
            if (!hasDraft()) return apply();
            confirm(t('替换当前回复？'),
              t('「{name}」将替换当前草稿的回复标题和正文，包含已插入的图片。',{name:item.name}),
              t('确认替换'),apply);
          }, {wide:true});
        const select = $('select',page);
        const address = $('input',page);
        const preview = $('[aria-live]',page);
        const actions = $('.template-actions',page);
        submitButton.disabled = true;
        address.value = newAddress;
        address.oninput = () => {
          newAddress = address.value;
          replyPreview(preview,item.sample(newAddress));
        };

        $('[data-template=rename]',actions).onclick = () => editName(item.draft(),item);
        $('[data-template=update]',actions).onclick = () => {
          let content;
          try { content = ReplyEditor.read(form) }
          catch (error) { return fail(error) }
          confirm(t('更新模板？'),
            t('用当前规则草稿的回复标题和正文覆盖「{name}」？已保存的规则保持不变。',{name:item.name}),
            t('确认更新'),async () => {
              await TemplateCatalog.save(item.name,content,item.id);
              finish(t('模板已更新'));
            });
        };
        $('[data-template=delete]',actions).onclick = () => {
          confirm(t('删除模板？'),
            t('将永久删除「{name}」。已保存的规则保持不变。',{name:item.name}),
            t('确认删除'),async () => {
              await api('templates/'+item.id,'DELETE');
              selected = '';
              finish(t('模板已删除'));
            },true);
        };

        // A large template with inline images can arrive out of order. Never
        // present the previous result under the new selection, even briefly.
        select.onchange = async () => {
          const pending = ++request;
          selected = select.value;
          submitButton.disabled = actions.hidden = address.disabled = address.parentElement.hidden = true;
          preview.textContent = loading;
          fail();
          try {
            const next = await TemplateCatalog.preview(selected);
            if (!page.isConnected || pending!==request) return;
            item = next;
            actions.hidden = !item.id;
            address.disabled = address.parentElement.hidden = !item.needsAddress;
            replyPreview(preview,item.sample(address.value));
            submitButton.disabled = false;
          } catch (error) {
            if (pending!==request) return;
            preview.textContent = '';
            fail(error);
          }
        };
        try {
          const groups = await TemplateCatalog.groups();
          if (!page.isConnected) return;
          select.innerHTML = groups.map(([lang,items]) => {
            const title = lang ? t('内置模板') + ' · ' + lang : t('我的模板');
            return `<optgroup label="${title}">${options(items,selected)}</optgroup>`;
          }).join('');
          select.disabled = false;
          await select.onchange();
        } catch (error) { fail(error) }
      }
    }
  }

  return {markup, init};
})();
