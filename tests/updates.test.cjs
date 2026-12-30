'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const test = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const current = {
  current:'1.4.0',latest:'1.5.0',windows:true,available:true,checked_at:Date.now()/1000,
  notes:{en:'<script>bad()</script> here', 'zh-CN':'日志与回复'},
  url:'https://other.invalid/',
};

function setup(result=current, saved = new Map()) {
  const nodes = {}, calls = [];
  const $ = key => nodes[key] ||= {};
  const document = {documentElement:{},querySelectorAll:()=>[],dispatchEvent(){}};
  const context = vm.createContext({
    document,$,Event,state:{version:'1.4.0'},
    esc:s=>s.replaceAll('<','&lt;').replaceAll('>','&gt;'),
    btn:(act,icon,text)=>text,
    localStorage:{
      getItem:key=>saved.get(key),setItem:(key,value)=>saved.set(key,value),
      removeItem:key=>saved.delete(key),
    },
    api:async (...args)=>{calls.push(args);return result},
  });
  for (const file of ['i18n.js','updates.js']) {
    vm.runInContext(readFileSync(join(__dirname,'..','static',file),'utf8'),context);
  }
  context.setLanguage('en');
  const updates = vm.runInContext('Updates',context);
  updates.init();
  const toggle = checked=>$('#autoUpdates').onchange({target:{checked}});
  return {updates,calls,toggle,saved,document,context,button:$('#checkUpdates'),
    output:$('#updateResult'),notice:$('#updateNotice')};
}

test('manual checks are opt-in, escaped and always link to this project',async()=>{
  const {updates,calls,button,output,context} = setup();
  assert.doesNotMatch(updates.panel(),/\p{Script=Han}/u);
  await updates.poll();
  assert.deepEqual(calls,[]);
  const pending = button.onclick();
  assert.equal(button.disabled,true);
  await Promise.all([pending,button.onclick()]);
  assert.equal(button.disabled,false);
  assert.deepEqual(calls,[['updates/check','POST']]);
  assert.match(output.innerHTML,/&lt;script&gt;/);
  assert.doesNotMatch(output.innerHTML,/<script>|other\.invalid|\p{Script=Han}/u);
  assert.ok(output.innerHTML.includes('https://github.com/liuguowei4/MailRelay/releases/download/v1.5.0/MailRelay-Windows-x64.exe'));
  context.setLanguage('zh-CN');
  updates.init();
  assert.match(output.innerHTML,/日志与回复/);
});

test('daily check observes the browser opt-in, visibility, cache and disable switch',async()=>{
  const {updates,calls,toggle,saved,notice,document} = setup();
  document.hidden = true;
  toggle(true);
  assert.equal(calls.length,0);
  document.hidden = false;
  await updates.poll();
  assert.equal(calls.length,1);
  assert.match(notice.innerHTML,/1\.5\.0/);
  const reload = setup(current,saved);
  await reload.updates.poll();
  assert.equal(reload.calls.length,0);
  assert.equal(reload.notice.hidden,false);
  reload.toggle(false);
  assert.equal(reload.notice.hidden,true);
  await reload.updates.poll();
  assert.equal(reload.calls.length,0);
});

test('malformed versions cannot become links, and automatic checks back off on failure',async()=>{
  const {updates,calls,toggle,output} = setup({...current,latest:'"><script>'});
  toggle(true);
  await setImmediate();
  assert.match(output.innerHTML,/Unable to check/);
  assert.doesNotMatch(output.innerHTML,/<script>|\.exe/);
  await updates.poll();
  assert.equal(calls.length,1);
});

test('the rate-limited fallback offers only the release page',async()=>{
  const {button,output} = setup({...current,windows:false,notes:{en:'','zh-CN':''}});
  await button.onclick();
  assert.match(output.innerHTML,/tag\/v1\.5\.0/);
  assert.doesNotMatch(output.innerHTML,/\.exe/);
});
