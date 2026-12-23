'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const read = file => readFileSync(join(__dirname, '..', 'static', file), 'utf8');
const entry = {
  account_id:2, account_email:'team@example.org', sender:'qa+ops@example.net',
  last_reply_at:1746028800.375, remaining_seconds:3601
};

// Run the public panel and its event handlers with in-memory selectors and API calls.
async function dashboard(lang='en') {
  const document = {addEventListener(){},querySelectorAll:()=>[],dispatchEvent(){},documentElement:{}};
  function $(selector, parent=document) {
    parent.children ||= {};
    return parent.children[selector] ||= {dataset:{},isConnected:true,contains:()=>false};
  }
  const form = $('#cooldownFilters'), panel = $('#protection');
  form.elements = {rule_id:{dataset:{}},account_id:{dataset:{}},search:{value:''}};
  $('#protectionForm').elements = {pattern:{focus(){}}};
  const calls = [];
  let pending;
  const context = vm.createContext({
    document, $, view:{}, Event, URLSearchParams, window:{addEventListener(){}},
    state:{cooldown_minutes:1440, timezone:'Asia/Shanghai'},
    rules:[{id:8,name:'On call',reply_enabled:true,account_id:2,cooldown_minutes:90}],
    icon:()=>'', select:label=>label, field:label=>label, accountOptions:()=>[['','All'],[1,'A'],[2,'B']],
    esc:v=>String(v).replaceAll('<','&lt;').replaceAll('>','&gt;'),
    time:v=>String(v), options:JSON.stringify, toast(){}, dialog:{close(){}},
    modal(heading,content) { $('#protectionForm').innerHTML = heading+content; },
    busy(button,run) { pending = run(); },
    async api(path, method='GET', body) {
      calls.push([path,method,structuredClone(body)]);
      if (method!=='GET') return;
      if (path==='senders') return {
        entries:[{id:6,kind:'block',pattern:'@example.net'}], environment:['<hidden@example.org>']
      };
      return {entries:[entry],total:1,cooldown_minutes:1440};
    }
  });
  for (const file of ['i18n.js','cooldown.js','protection.js']) vm.runInContext(read(file),context);
  context.setLanguage(lang);
  const protection = vm.runInContext('Protection',context);
  protection.show();
  await setImmediate();
  function submit(node) {
    let stopped = false;
    node.onsubmit({preventDefault(){},stopPropagation(){stopped=true;}});
    assert.equal(stopped,true);
    return pending;
  }
  return {$,form,panel,context,calls,submit,protection,results:$('.cooldown-results',panel)};
}

test('list labels follow the selected language and environment entries stay read only',async () => {
  const {$,panel,context,results} = await dashboard();
  assert.match(context.view.innerHTML,/Allowed senders/);
  assert.doesNotMatch(context.view.innerHTML+results.innerHTML,/\p{Script=Han}/u);
  const allowed = $('.sender-items',$('[data-list="allow"]',panel)).innerHTML;
  assert.match(allowed,/&lt;hidden@example.org&gt;/);
  assert.match(allowed,/Read only/);
  assert.doesNotMatch(allowed,/data-remove/);
  const zh = await dashboard('zh-CN');
  assert.match(zh.context.view.innerHTML,/发件人黑名单/);
  assert.match(zh.results.innerHTML,/1小时 1分钟/);
});

test('sender changes use the selected list and require a separate submission',async () => {
  const {$,panel,submit,calls} = await dashboard();
  const card = $('[data-list="block"]',panel);
  $('.btn',card).onclick();
  const dialog = $('#protectionForm');
  dialog.elements.pattern.value = '  @example.org  ';
  await submit(dialog);
  assert.deepEqual(calls[2],['senders','POST',{kind:'block',pattern:'@example.org'}]);
  $('.sender-items',card).onclick({target:{closest:()=>({dataset:{remove:'0'}})}});
  assert.equal(calls.at(-1)[1],'GET');
  assert.match(dialog.innerHTML,/@example.net/);
  await submit(dialog);
  assert.deepEqual(calls.at(-2),['senders/6','DELETE',undefined]);
});

test('scoped rules pin the mailbox without submitting a conflicting filter',async () => {
  const {form,submit,calls,context,protection} = await dashboard();
  const {rule_id,account_id,search} = form.elements;
  assert.equal(calls[1][0],'cooldowns?limit=20&offset=0');
  account_id.value='1';
  search.value='qa+ops';
  rule_id.value='8';
  await submit(form);
  assert.equal(account_id.disabled,true);
  assert.equal(account_id.value,'2');
  assert.equal(calls.at(-1)[0],'cooldowns?limit=20&offset=0&rule_id=8&search=qa%2Bops');
  context.setLanguage('zh-CN');
  protection.show(true);
  assert.equal(search.value,'qa+ops');
  rule_id.value='';
  await submit(form);
  assert.equal(account_id.disabled,false);
  assert.equal(account_id.value,'1');
  assert.equal(calls.at(-1)[0],'cooldowns?limit=20&offset=0&account_id=1&search=qa%2Bops');
});

test('clearing one sender confirms the mailbox and submits the exact server timestamp',async () => {
  const {results,submit,calls,$} = await dashboard();
  assert.match(results.innerHTML,/1h 1m/);
  results.onclick({target:{closest:()=>({dataset:{clear:'0'},hasAttribute:name=>name==='data-clear'})}});
  const dialog = $('#protectionForm');
  assert.ok(dialog.innerHTML.includes(entry.sender));
  assert.ok(dialog.innerHTML.includes(entry.account_email));
  assert.equal(calls.length,2);
  await submit(dialog);
  assert.deepEqual(calls[2],['cooldowns/clear','POST',{
    account_id:entry.account_id, sender:entry.sender, last_reply_at:entry.last_reply_at
  }]);
});

test('a delayed refresh cannot overwrite the latest search result',async () => {
  const {form,submit,context,results} = await dashboard();
  let release;
  context.api = path => {
    if (path.includes('search=second')) return {entries:[],total:0};
    return new Promise(resolve => { release = () => resolve({entries:[entry],total:1}); });
  };
  form.elements.search.value = 'first';
  const previous = submit(form);
  form.elements.search.value = 'second';
  await submit(form);
  release();
  await previous;
  assert.match(results.innerHTML,/No active cooldowns/);
  assert.ok(!results.innerHTML.includes(entry.sender));
});
