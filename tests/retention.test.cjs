'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

async function dashboard(language='en', days=null, count=2) {
  let form, pending;
  const calls = [], refreshed = [];
  const context = vm.createContext({
    localStorage:{getItem:()=>language}, state:{timezone:'America/New_York'}, section:'logs',
    dialog:{open:false, close(){ this.open=false; }},
    esc:String, toast(){},
    refresh(...args) { refreshed.push(['dashboard',...args]); },
    Logs:{refresh(){ refreshed.push(['logs']); }},
    select:(label,key,items,value)=>[label, ...items.flat(), value].join(' '),
    field:(label,key,value)=>label+' '+value,
    busy(button,run) { pending=run(); return pending; },
    $(selector, parent) {
      if (selector==='#retentionForm') return form;
      if (selector==='#disableRetention' && !parent.content.includes('disableRetention')) return null;
      return parent[selector] ||= {};
    },
    modal(title,content,{submit}) {
      if (form) form.isConnected = false;
      context.dialog.open = true;
      form = {title,content,submit,isConnected:true,
        elements:{days:{value:String(days ?? 90)},mode:{value:'once'},confirm:{checked:false}}};
    },
    async api(path,method='GET',body) {
      calls.push([path,method,structuredClone(body)]);
      if (method==='GET') return {days, revision:4};
      if (path==='logs/retention/preview') return {
        ...body, active_days:days, revision:4, count, token:'server-token',
        cutoff_date:'2026-03-07', timezone:'America/New_York'
      };
      if (path==='logs/retention/apply') return {deleted:count};
      if (path==='logs/retention/disable') return {days:null, revision:5};
      assert.fail(path);
    }
  });
  for (const filename of ['i18n.js','retention.js']) {
    vm.runInContext(readFileSync(join(__dirname,'..','static',filename),'utf8'),context);
  }
  await vm.runInContext('Retention.show()',context);
  function submit() {
    let stopped = false;
    form.onsubmit({preventDefault(){},stopPropagation(){stopped=true;}});
    assert.ok(stopped);
    return pending;
  }
  return {context,calls,refreshed,submit,form:()=>form};
}

test('manual cleanup previews all mailboxes and needs a separate explicit approval', async () => {
  const {form,calls,submit,context,refreshed} = await dashboard();
  assert.match(form().content,/regardless of the current filters/);
  assert.doesNotMatch(form().content,/\p{Script=Han}/u);
  form().elements.days.value = '7';
  await submit();
  assert.deepEqual(calls[1],['logs/retention/preview','POST',{days:7,mode:'once'}]);
  assert.match(form().content,/2026-03-07/);
  assert.match(form().content,/2 entries across all mailboxes/);
  assert.match(form().content,/name="confirm" required/);
  await submit();
  assert.equal(calls.length,2);
  form().elements.confirm.checked = true;
  await submit();
  assert.deepEqual(calls[2],['logs/retention/apply','POST',{days:7,mode:'once',token:'server-token',confirm:true}]);
  assert.equal(context.dialog.open,false);
  assert.deepEqual(refreshed,[['dashboard'],['logs']]);
});

test('automatic cleanup requires consent even at zero entries and can be turned off directly',async () => {
  const {form,submit,calls} = await dashboard('zh-CN',30,0);
  assert.match(form().content,/自动保留最近 30 天/);
  await submit();
  assert.equal(form().submit,'');
  form()['#editRetention'].onclick();
  form().elements.mode.value = 'automatic';
  await submit();
  assert.match(form().content,/同意立即清理并启用自动清理/);
  assert.equal(form().submit,'确认自动清理');
  form()['#editRetention'].onclick();
  await form()['#disableRetention'].onclick();
  assert.deepEqual(calls.at(-1),['logs/retention/disable','POST',{revision:4}]);
  assert.match(form().content,/自动清理已关闭/);
});

test('an earlier preview cannot replace an edited form',async () => {
  const {form,submit,context} = await dashboard();
  const previous = form();
  let release;
  context.api = () => new Promise(resolve=>{release=resolve;});
  const pending = submit();
  form().elements.mode.value = 'automatic';
  release({mode:'once',days:90});
  await pending;
  assert.equal(form(),previous);
});
