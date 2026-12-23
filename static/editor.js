'use strict';

// Each rule dialog owns its selection, original message and pending file reads.
const ReplyEditor = (() => {
  const sessions = new WeakMap();
  const tools = [
    ['bold','bold','加粗'], ['italic','italic','斜体'], ['underline','underline','下划线'],
    ['insertUnorderedList','list','项目符号'], ['insertOrderedList','list-ordered','编号列表'],
    ['link','link','添加或修改链接'], ['image','image','插入图片'],
    ['insertHorizontalRule','separator-horizontal','插入分割线'], ['removeFormat','remove-formatting','清除格式'],
  ];
  const variables = [
    ['sender_name','发件人姓名'], ['sender_email','发件人邮箱'], ['subject','原邮件主题'], ['received_at','收件时间'],
  ];
  const MiB = 1024 * 1024;
  const linkPattern = /^(?:https?:\/\/[^\s<>]+|mailto:[^\s<>@]+@[^\s<>@]+)$/i;

  function markup() {
    return `<label class="field">${t('回复标题')}
      <input type="text" name="reply_subject" maxlength="300" placeholder="${t('留空时使用 Re: 原邮件主题')}">
    </label>
    <div class="reply-label" id="replyLabel">${t('回复正文')}</div>
    <div class="reply-box">
      <div class="reply-toolbar" role="group" aria-label="${t('正文格式')}">
        ${tools.map(([cmd, glyph, title]) =>
          `<button type="button" class="square" data-command="${cmd}" aria-label="${t(title)}" title="${t(title)}">${icon(glyph)}</button>`).join('')}
        <input type="file" hidden multiple accept="image/png,image/jpeg,image/gif" aria-label="${t('选择图片')}">
      </div>
      <div class="reply-link" hidden>
        <input type="text" aria-label="${t('链接地址')}" autocomplete="off" placeholder="${t('网址或邮箱地址')}" maxlength="2048">
        <button type="button" class="btn compact primary" data-link="apply">${t('应用')}</button>
        <button type="button" class="btn compact" data-link="unlink">${t('移除')}</button>
        <button type="button" class="square" data-link="close" aria-label="${t('取消链接编辑')}">${icon('x')}</button>
      </div>
      <div id="replyBody" class="reply-rich" contenteditable="true" role="textbox" aria-placeholder="${t('输入回复正文，或插入图片')}" aria-multiline="true" aria-labelledby="replyLabel"></div>
      <div class="reply-size" hidden>
        <label>${t('图片宽度')}<input type="range" min="1" max="640" aria-label="${t('图片宽度')}"></label>
        <output></output>
        <button type="button" class="square delete" data-remove-image aria-label="${t('移除图片')}" title="${t('移除图片')}">${icon('trash-2')}</button>
      </div>
      <div class="reply-variables">
        <span class="hint reply-target">${t('插入到正文')}</span>
        ${variables.map(([key, text]) =>
          `<button type="button" class="chip violet" data-variable="{{${key}}}" title="{{${key}}}">${t(text)}</button>`).join('')}
      </div>
    </div>
    <p class="hint">${t('可粘贴或插入 PNG、JPG、GIF，点击图片调整宽度。单张最多 2 MB，最多 8 张，合计 4 MB。')}</p>
    <p class="reply-feedback" role="status" hidden></p>`;
  }

  // Use an inert template before inserting server-validated HTML into the document.
  function clean(html) {
    const template = document.createElement('template');
    template.innerHTML = html;
    for (const el of template.content.querySelectorAll('*')) {
      const tag = el.localName;
      if (el.namespaceURI !== 'http://www.w3.org/1999/xhtml' || /^(script|style|iframe|object|template)$/.test(tag)) {
        el.remove();
        continue;
      }
      if (!/^(div|p|br|hr|b|strong|i|em|u|s|strike|ul|ol|li|blockquote|a|font|img)$/.test(tag)
          || (tag==='a' && !linkPattern.test(el.getAttribute('href') || ''))
          || (tag==='font' && !/^#[0-9a-f]{6}$/i.test(el.getAttribute('color') || ''))) {
        el.replaceWith(...el.childNodes);
        continue;
      }
      const allowed = {a:['href'],font:['color'],img:['src','alt','width']}[tag] || [];
      for (const attr of el.getAttributeNames()) if (!allowed.includes(attr)) el.removeAttribute(attr);
      if (tag==='img') {
        if (!/^data:image\/(?:png|jpeg|gif);base64,/i.test(el.getAttribute('src') || '')) el.remove();
        const width = Number(el.getAttribute('width'));
        if (!Number.isInteger(width) || width < 1 || width > 640) el.removeAttribute('width');
      }
    }
    return template;
  }

  function imageBudget(body, files = []) {
    const images = body.querySelectorAll('img');
    if (images.length + files.length > 8) throw Error(t('正文最多可插入 8 张图片'));
    let bytes = 0;
    for (const img of images) {
      const url = img.getAttribute('src');
      const padding = url.endsWith('==') ? 2 : url.endsWith('=') ? 1 : 0;
      bytes += (url.length - url.indexOf(',') - 1) * 0.75 - padding;
    }
    for (const file of files) {
      if (file.size > 2 * MiB) throw Error(t('单张图片最大为 2 MB'));
      bytes += file.size;
    }
    if (bytes > 4 * MiB) throw Error(t('所有图片合计最多 4 MB'));
  }

  async function inlineImage(file) {
    // File.type may only reflect the extension. Identify the image before
    // decoding it so the editor also handles pasted or mislabeled files.
    const header = new Uint8Array(await file.slice(0, 8).arrayBuffer());
    const starts = (...bytes) => bytes.every((b, i) => header[i] === b);
    let mime;
    if (starts(0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10)) mime = 'image/png';
    else if (starts(0xff, 0xd8, 0xff)) mime = 'image/jpeg';
    else if (/^GIF8[79]a/.test(String.fromCharCode(...header))) mime = 'image/gif';
    else throw Error(t('无法识别图片内容，请使用 PNG、JPEG 或 GIF 格式的图片'));
    const src = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reader.onabort = () => reject(Error(t('读取图片失败，请重试')));
      reader.readAsDataURL(file.slice(0, file.size, mime));
    });
    const img = new Image();
    img.src = src;
    try {
      await img.decode();
    } catch {
      throw Error(t('无法识别所选图片，请更换文件'));
    }
    img.width = Math.min(img.naturalWidth, 640);
    img.alt = t('图片');
    return img.outerHTML;
  }

  function init(form, rule) {
    const body = form.querySelector('#replyBody');
    const subject = form.elements.reply_subject;
    const box = form.querySelector('.reply-box');
    const picker = box.querySelector('input[type=file]');
    const feedback = form.querySelector('.reply-feedback');
    const linkBar = box.querySelector('.reply-link');
    const linkInput = linkBar.querySelector('input');
    const sizeBar = box.querySelector('.reply-size');
    const width = sizeBar.querySelector('input');
    const widthLabel = sizeBar.querySelector('output');
    const target = box.querySelector('.reply-target');
    let range = null, inSubject = false, image = null;
    const session = {pending:false, load};
    sessions.set(form, session);
    load(rule);

    // Reuse the editor and its listeners when copying a template. Keep legacy
    // plain text intact until the user actually edits its rendered body.
    function load(source) {
      if (session.pending) throw Error(t('图片仍在读取中，请稍后保存'));
      subject.value = source.reply_subject || '';
      session.original = source.reply_template || '';
      session.plain = source.reply_format !== 'html';
      if (session.plain) body.innerHTML = esc(session.original).replace(/\r\n?|\n/g, '<br>');
      else body.replaceChildren(clean(session.original).content);
      session.initial = body.innerHTML;
      range = image = null;
      inSubject = false;
      target.textContent = t('插入到正文');
      linkBar.hidden = sizeBar.hidden = true;
      for (const button of box.querySelectorAll('[aria-pressed]')) button.setAttribute('aria-pressed','false');
      message();
    }

    function message(text = '') {
      feedback.textContent = text;
      feedback.hidden = !text;
    }
    function remember() {
      const selection = window.getSelection();
      if (!selection.rangeCount || !body.contains(selection.getRangeAt(0).commonAncestorContainer)) return;
      range = selection.getRangeAt(0).cloneRange();
      for (const btn of box.querySelectorAll('[data-command]')) {
        const cmd = btn.dataset.command;
        if (!['image','link','insertHorizontalRule','removeFormat'].includes(cmd)) btn.setAttribute('aria-pressed', String(document.queryCommandState(cmd)));
      }
    }
    function restore() {
      const saved = range;
      body.focus();
      const selection = window.getSelection();
      selection.removeAllRanges();
      if (saved && body.contains(saved.commonAncestorContainer)) selection.addRange(saved);
      else selection.collapse(body, body.childNodes.length);
    }
    // Native editing commands preserve the browser's selection and undo history.
    function edit(command, value = null) {
      restore();
      document.execCommand('styleWithCSS', false, false);
      const changed = document.execCommand(command, false, value);
      if (!changed && command==='insertHorizontalRule') {
        document.execCommand('insertHTML', false, '<hr>');
      }
      remember();
    }
    async function insertImages(files) {
      if (!files.length || session.pending) return;
      session.pending = true;
      message(t('正在读取图片…'));
      try {
        imageBudget(body, files);
        const images = await Promise.all(files.map(inlineImage));
        if (body.isConnected) edit('insertHTML', images.join('<br>'));
        message();
      } catch (e) {
        message(e.message);
      } finally {
        session.pending = false;
      }
    }

    function openLink() {
      restore();
      remember();
      const node = range.startContainer;
      const anchor = (node.nodeType === Node.TEXT_NODE ? node.parentElement : node).closest('a');
      linkInput.value = anchor?.getAttribute('href') || '';
      linkBar.querySelector('[data-link=unlink]').hidden = !anchor;
      linkBar.hidden = false;
      linkInput.focus();
      linkInput.select();
      if (anchor) range.selectNodeContents(anchor);
    }
    function finishLink(action) {
      let href = linkInput.value.trim();
      if (/^[^\s:@]+@[^\s:@]+$/.test(href)) href = 'mailto:' + href;
      if (action==='apply' && !linkPattern.test(href)) {
        message(t('请填写以 https:// 或 http:// 开头的网址，或完整邮箱地址'));
        linkInput.focus();
        return;
      }
      message();
      linkBar.hidden = true;
      if (action==='close') return restore();
      if (action==='unlink') return edit('unlink');
      if (range.collapsed) edit('insertHTML', `<a href="${esc(href)}">${esc(href.replace(/^mailto:/i,''))}</a>`);
      else edit('createLink', href);
    }

    subject.addEventListener('focus', () => {
      inSubject = true;
      target.textContent = t('插入到标题');
      linkBar.hidden = true;
      sizeBar.hidden = true;
    });
    body.addEventListener('focus', () => {
      inSubject = false;
      target.textContent = t('插入到正文');
      linkBar.hidden = true;
    });
    for (const event of ['keyup','pointerup','input','blur']) body.addEventListener(event, remember);
    body.addEventListener('click', e => {
      if (e.target.closest('a')) e.preventDefault();
      image = e.target.closest('img');
      sizeBar.hidden = !image;
      if (!image) return;
      width.value = image.getAttribute('width') || Math.min(image.naturalWidth || 640, 640);
      widthLabel.value = width.value + ' px';
    });
    body.addEventListener('input', () => { sizeBar.hidden = true });
    width.addEventListener('input', () => {
      if (!image?.isConnected) return;
      image.width = Number(width.value);
      widthLabel.value = width.value + ' px';
    });
    sizeBar.querySelector('button').addEventListener('click', () => {
      if (!image?.isConnected) return;
      image.remove();
      body.dispatchEvent(new Event('input', {bubbles:true}));
      body.focus();
    });
    body.addEventListener('dragover', e => e.preventDefault());
    body.addEventListener('drop', e => e.preventDefault());
    body.addEventListener('paste', e => {
      e.preventDefault();
      remember();
      const files = Array.from(e.clipboardData.files);
      if (files.length) insertImages(files);
      else edit('insertText', e.clipboardData.getData('text/plain'));
    });
    picker.addEventListener('change', () => {
      insertImages(Array.from(picker.files));
      picker.value = '';
    });
    linkInput.addEventListener('keydown', e => {
      if (e.isComposing || !['Enter','Escape'].includes(e.key)) return;
      e.preventDefault();
      finishLink(e.key==='Enter'?'apply':'close');
    });
    box.addEventListener('mousedown', e => {
      if (e.target.closest('button')) e.preventDefault();
    });
    box.addEventListener('click', e => {
      const btn = e.target.closest('button');
      if (!btn) return;
      const {command, variable, link} = btn.dataset;
      message();
      if (link) return finishLink(link);
      if (document.activeElement===body) remember();
      if (variable) {
        if (!inSubject) return edit('insertText', variable);
        const {selectionStart:start, selectionEnd:end} = subject;
        if (subject.value.length - (end - start) + variable.length > 300) return message(t('回复标题最多 300 个字符'));
        subject.setRangeText(variable, start, end, 'end');
        subject.dispatchEvent(new Event('input', {bubbles:true}));
        return subject.focus();
      }
      if (command==='image') return picker.click();
      if (command==='link') return openLink();
      if (command) edit(command);
    });
  }

  function read(form) {
    const session = sessions.get(form);
    const body = form.querySelector('#replyBody');
    if (session.pending) throw Error(t('图片仍在读取中，请稍后保存'));
    if (form.elements.reply_enabled.checked && !body.textContent.trim() && !body.querySelector('img')) {
      body.focus();
      throw Error(t('请填写回复正文或插入图片'));
    }
    const reply_subject = form.elements.reply_subject.value.trim();
    const html = body.innerHTML;
    if (session.plain && html===session.initial) {
      return {reply_subject, reply_format:'text', reply_template:session.original};
    }
    imageBudget(body);
    return {reply_subject, reply_format:'html', reply_template:clean(html).innerHTML};
  }
  function apply(form, draft) {
    sessions.get(form).load(draft);
    form.elements.reply_subject.dispatchEvent(new Event('input', {bubbles:true}));
  }
  return {markup, init, read, apply};
})();
