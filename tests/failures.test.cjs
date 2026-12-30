'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const failed = {
  id:2,state:'unsent',kind:'forward',account_email:'help@example.org',subject:'<i>Quote</i>',rule_name:'Sales',
  reason:'转发 · SMTP 服务器拒绝收件地址',advice:'recipient',target:'team@example.org',retry_token:'local',
};
function setup(entries=[failed]) {
  const elements = {}, calls = [], messages = [];
  const $ = key=>elements[key] ||= {dataset:{},isConnected:true,contains:()=>false};
  const form = $('#retryAction');
  form.elements = {consent:{}};
  form.querySelectorAll = ()=>[];
  const state = {dry_run:false,health:{active:[],recovered:[]}};
  const view = {};
  const dialog = {open:false,close(){this.open=false}};
  const page=vm.createContext({
    $,state,view,dialog,URLSearchParams,Event,section:'failures',accounts:[{id:1,email:'<demo>'}],
    document:{documentElement:{},querySelectorAll:()=>[],dispatchEvent(){}},
    api:async(path,method,data)=>{
      calls.push([path,method,data]);
      return method==='POST' ? {action:'forwarded'} : {entries,total:entries.length};
    },
    modal(title,body){dialog.open=true;form.html=title+body},
    toast(text){messages.push(text)},monitor(){},
    time:()=>'12:00',check:label=>label,icon:()=>'',esc:s=>String(s).replaceAll('<','&lt;'),
    empty:(_,title)=>title,badge:(_,title)=>title,accountOptions:()=>[],options:()=>'',
  });
  for (const name of ['i18n','server-messages','failures']) {
    vm.runInContext(readFileSync(join(__dirname,'../static/'+name+'.js'),'utf8'),page);
  }
  page.setLanguage('en');
  const center = vm.runInContext('Failures',page);
  const rows = $('#failureRows');
  const open = i=>rows.onclick({target:{closest:()=>({dataset:{retry:i}})}});
  const submit = ()=>form.onsubmit({preventDefault(){},stopPropagation(){}});
  return {page,$,form,open,submit,center,view,state,rows,calls,dialog,messages};
}

test('uncertain, legacy, consumed or dry-run entries never offer a retry',async()=>{
  const ui=setup(['unsent','unknown','other','retried'].map(state=>({...failed,state})));
  await ui.center.show();
  assert.match(ui.rows.innerHTML,/Delivery uncertain/);
  assert.doesNotMatch(ui.view.innerHTML+ui.rows.innerHTML,/\p{Script=Han}|<i>|retry="(1|2|3)"/u);
  assert.match(ui.rows.innerHTML,/&lt;i>/);
  ui.open(1);
  assert.equal(ui.dialog.open,false);
  ui.state.dry_run=true;
  await ui.center.refresh();
  assert.doesNotMatch(ui.rows.innerHTML,/data-retry/);
  ui.open(0);
  assert.equal(ui.dialog.open,false);
});

test('one explicit confirmation is bound to one log entry and the selected destination',async()=>{
  const ui=setup();
  await ui.center.show();
  ui.open(0);
  assert.match(ui.form.html,/team@example.org/);
  assert.doesNotMatch(ui.form.html,/\p{Script=Han}/u);
  await ui.submit();
  assert.equal(ui.calls.length,1);
  ui.form.elements.consent.checked=true;
  ui.form.elements.consent.onchange();
  await Promise.all([ui.submit(),ui.submit()]);
  const submitted=ui.calls.filter(([,method])=>method==='POST');
  assert.equal(submitted.length,1);
  assert.equal(submitted[0][0],'failures/2/retry');
  assert.equal(submitted[0][2].token,'local');
  assert.equal(submitted[0][2].confirm,true);
  assert.equal(ui.dialog.open,false);
});

test('account and failure filters survive a language switch and old responses cannot replace new ones',async()=>{
  const ui=setup();
  await ui.center.show();
  await ui.$('#failureAccount').onchange({target:{value:'1'}});
  await ui.$('#failureStatus').onchange({target:{value:'unsent'}});
  ui.page.setLanguage('zh-CN');
  await ui.center.show(true);
  assert.match(ui.view.innerHTML,/失败处理中心/);
  assert.match(ui.calls.at(-1)[0],/account_id=1&state=unsent/);
  let finish;
  ui.page.api=()=>new Promise(resolve=>{finish=resolve});
  const pending=ui.center.refresh();
  ui.page.api=async()=>({entries:[],total:0});
  await ui.center.show();
  finish({entries:[failed],total:1});
  await pending;
  assert.match(ui.rows.innerHTML,/没有符合条件/);
});

test('active issues and recovery render safe, localized text',()=>{
  const ui=setup();
  const item={account_id:1,event:'smtp_auth'};
  ui.state.health.active=[item];
  ui.center.notice();
  const box=ui.$('#healthNotice');
  assert.match(box.innerHTML,/SMTP sign-in failed/);
  assert.doesNotMatch(box.innerHTML,/<demo>/);
  ui.state.health={active:[],recovered:[{...item,recovered_at:Date.now()/1000}]};
  ui.center.notice();
  assert.match(box.innerHTML,/Recovered/);
  ui.state.health.recovered[0].recovered_at=0;
  ui.center.notice();
  assert.ok(box.hidden);
});
