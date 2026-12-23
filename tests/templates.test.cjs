'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const read = file => readFileSync(join(__dirname, '..', 'static', file), 'utf8');

function dashboard(language='zh-CN', saved=[]) {
  const calls = [];
  const context = vm.createContext({
    Event, localStorage:{getItem:()=>language}, icon:()=>'',
    esc:text=>text.replaceAll('<','&lt;').replaceAll('>','&gt;'),
    async api(path, method='GET', data) {
      calls.push([path, method, structuredClone(data)]);
      if (path==='templates?summary=true') return saved.map(({id,name})=>({id,name}));
      if (path.startsWith('templates/') && method==='GET') return saved.find(item=>path==='templates/'+item.id);
      if (path.startsWith('rules/preview?lang=') && method==='POST') {
        assert.deepEqual(Object.keys(data).sort(),['reply_format','reply_subject','reply_template']);
        return {reply:data.reply_template.replace('{{sender_name}}','Alex')};
      }
      if (path.startsWith('templates') && method!=='GET') return data;
      assert.fail('Unexpected request '+method+' '+path);
    },
  });
  for (const file of ['i18n.js','editor.js','templates.js']) vm.runInContext(read(file),context);
  return {calls, context, ...vm.runInContext('({TemplateCatalog, Templates, ReplyEditor})',context)};
}

test('library controls and starter order follow the UI language, with both languages available', async () => {
  for (const language of ['zh-CN','en']) {
    const {Templates,TemplateCatalog,calls} = dashboard(language);
    const html = Templates.markup();
    if (language==='en') {
      assert.match(html,/Save as template/);
      assert.doesNotMatch(html,/\p{Script=Han}/u);
    } else assert.match(html,/另存为模板/);
    const groups = await TemplateCatalog.groups();
    assert.equal(groups.length,2);
    assert.equal(groups[0][0],language==='en'?'English':'简体中文');
    const keys = new Set();
    for (const [,items] of groups) {
      assert.equal(items.length,4);
      for (const [key,name] of items) {
        keys.add(key);
        const item = await TemplateCatalog.preview(key);
        assert.equal(item.name,name);
        assert.equal(item.id,undefined);
        assert.match(item.sample().reply,/Alex/);
        assert.match(item.draft('new@example.net').reply_template,/\{\{sender_name\}\}/);
        assert.equal(calls.at(-1)[0],'rules/preview?lang='+key.split('/')[0]);
      }
    }
    assert.equal(keys.size,8);
    assert.deepEqual(calls[0],['templates?summary=true','GET',undefined]);
    assert.equal(calls.length,9);
  }
});

test('address changes require an address and treat replacement characters literally', async () => {
  const {TemplateCatalog} = dashboard();
  const email = 'ops+$&@example.net';
  for (const lang of ['zh-CN','en']) {
    const item = await TemplateCatalog.preview(lang+'/3');
    assert.ok(item.needsAddress);
    for (const invalid of [' ', 'invalid','..x@example.org','{{subject}}@example.org']) {
      assert.throws(()=>item.draft(invalid));
    }
    const reply = item.draft(email);
    assert.equal(reply.reply_format,'text');
    assert.ok(reply.reply_template.includes(email));
    assert.ok(item.sample(email).reply.includes(email));
    assert.doesNotMatch(reply.reply_template,/new@example\.org/);
    assert.ok(!item.draft('other@example.net').reply_template.includes(email));
  }
});

test('opening a saved template loads one full snapshot and keeps its content language and embedded images', async () => {
  const rich = {reply_subject:'已收到 {{subject}}',reply_format:'html',
    reply_template:'<p>new@example.org</p><hr><img src="data:image/png;base64,AAA=">'};
  const {TemplateCatalog,calls} = dashboard('en',[{name:'签名',id:17,...rich}]);
  const groups = await TemplateCatalog.groups();
  assert.deepEqual(structuredClone(groups[0]),['',[['17','签名']]]);
  const item = await TemplateCatalog.preview('17');
  assert.deepEqual(calls.map(([path])=>path),['templates?summary=true','templates/17','rules/preview?lang=en']);
  assert.equal(item.name,'签名');
  assert.ok(!item.needsAddress);
  assert.deepEqual(structuredClone(item.draft('other@example.net')),rich);
  item.draft().reply_subject = 'another subject';
  assert.deepEqual(structuredClone(item.draft()),rich);
});

test('saving or updating a template never sends rule metadata or targets', async () => {
  const {TemplateCatalog,calls} = dashboard();
  const fields = {reply_subject:'{{subject}}',reply_format:'text',reply_template:'<b>plain</b>\r\n{{sender_name}}'};
  const rule = {...fields,id:12,name:'rule',account_id:23,dry_run:false,forward_to:'team@example.org'};
  await TemplateCatalog.save('  One ',rule);
  await TemplateCatalog.save('Two',rule,55);
  assert.deepEqual(calls,[
    ['templates','POST',{name:'One',...fields}],
    ['templates/55','PUT',{name:'Two',...fields}],
  ]);
});

class Element extends EventTarget {
  children = new Map();
  isConnected = true;
  value = '';
  querySelector(selector) {
    if (!this.children.has(selector)) {
      const node = new Element();
      node.parentElement = this;
      this.children.set(selector,node);
    }
    return this.children.get(selector);
  }
  querySelectorAll() { return [] }
  focus() {}
}

test('applying another plain-text draft refreshes the editor once and preserves literal markup', () => {
  const {ReplyEditor} = dashboard();
  const form = new Element();
  form.elements = {reply_subject:new Element(), reply_enabled:{checked:true}};
  const body = form.querySelector('#replyBody');
  body.textContent = 'Plain text';
  let changes = 0;
  form.elements.reply_subject.addEventListener('input',()=>{changes++});
  ReplyEditor.init(form,{reply_template:'Old'});
  const draft = {reply_template:'<img>\r\n{{subject}}',reply_subject:'Hello',reply_format:'text'};
  ReplyEditor.apply(form,draft);
  assert.equal(changes,1);
  assert.equal(body.innerHTML,'&lt;img&gt;<br>{{subject}}');
  assert.deepEqual(structuredClone(ReplyEditor.read(form)),draft);
});

async function openLibrary() {
  const saved = {id:17,name:'<b>Template</b>',reply_subject:'Subject',reply_format:'text',reply_template:'Hi {{sender_name}}'};
  const {Templates,ReplyEditor,context,calls} = dashboard('en',[saved]);
  const $ = (selector,parent) => parent.querySelector(selector);
  const box = Object.assign(new Element(),{
    setAttribute(){}, showModal(){ this.open = true }, close(){ this.open = false },
  });
  const rule = {id:42,reply_subject:'Draft title',reply_template:'Draft body'};
  const form = new Element();
  form.elements = {reply_subject:new Element(),reply_enabled:{checked:true}};
  $('#replyBody',form).textContent = rule.reply_template;
  Object.assign(context,{
    $, document:{body:{append(){}}, createElement:()=>box},
    options:()=>'', replyPreview:(preview,sample)=>{preview.sample = sample},
  });
  const page = $('form',box);
  const select = $('select',page);
  select.value = '17';
  ReplyEditor.init(form,rule);
  Templates.init(form,rule);
  $('[data-template=open]',$('.templates',form)).onclick();
  await setImmediate();
  const submit = async () => {
    const event = new Event('submit',{cancelable:true});
    await page.onsubmit(event);
    assert.ok(event.defaultPrevented && event.cancelBubble);
  };
  return {calls,box,page,submit,select,$,context,draft:()=>ReplyEditor.read(form)};
}

test('draft replacement and deletion require a second action and escape the template name', async () => {
  const use = await openLibrary();
  assert.equal(use.draft().reply_subject,'Draft title');
  await use.submit();
  assert.match(use.box.innerHTML,/Replace this reply/);
  assert.match(use.box.innerHTML,/&lt;b&gt;Template&lt;\/b&gt;/);
  assert.equal(use.draft().reply_subject,'Draft title');
  await use.submit();
  assert.equal(use.draft().reply_subject,'Subject');
  assert.equal(use.draft().reply_template,'Hi {{sender_name}}');
  assert.equal(use.calls.length,3);

  const {$,page,box,submit,calls,draft} = await openLibrary();
  $('[data-template=delete]',$('.template-actions',page)).onclick();
  assert.match(box.innerHTML,/Delete template/);
  assert.equal(calls.length,3);
  await submit();
  assert.deepEqual(calls.at(-1),['templates/17','DELETE',undefined]);
  assert.equal(draft().reply_subject,'Draft title');
});

test('a delayed preview cannot replace the latest selection', async () => {
  const {$,page,select,context} = await openLibrary();
  const original = context.api;
  let finish;
  context.api = (...args) => args[0]==='templates/17'
    ? new Promise(resolve=>{finish=()=>resolve(original(...args))}) : original(...args);
  const delayed = select.onchange();
  assert.equal($('[type=submit]',page).disabled,true);
  select.value = 'en/2';
  await select.onchange();
  finish();
  await delayed;
  assert.match($('[aria-live]',page).sample.reply,/away from the office/);
  assert.ok($('.template-actions',page).hidden);
});
