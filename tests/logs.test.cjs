'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const read = file => readFileSync(join(__dirname,'..','static',file),'utf8');
const row = {id:7,created_at:1782864000,account_email:'ops@example.org',sender:'s+qa@example.org',
  subject:'Subject <img src=x>',rule_name:'<b>On duty</b>',action:'failed',reason:'SMTP <error>&'};
const submit = form => {
  let stopped = false;
  const request = form.onsubmit({preventDefault(){},stopPropagation(){stopped=true;}});
  assert.ok(stopped);
  return request;
};

// Exercise the public handlers with local DOM stubs and deterministic requests.
function dashboard(language='en') {
  const calls = [], downloads = [], copies = [];
  const document = {
    documentElement:{}, querySelectorAll:()=>[], dispatchEvent(){},
    createElement:()=>({click(){downloads.push(this.download);}}),
  };
  const $ = (key, root=document) => {
    root.children ||= {};
    return root.children[key] ||= {
      isConnected:true,contains:()=>false,setAttribute(k,v){this[k]=v;},getBoundingClientRect:()=>({top:10}),
    };
  };
  const form = $('#logFilters'), dialog = {open:false,close(){this.open=false;}};
  form.elements = {date_start:{},date_end:{}};
  form.requestSubmit = () => submit(form);
  const view = {
    set innerHTML(value) {
      this.content = value;
      for (const [,key,date] of value.matchAll(/name="(date_start|date_end)" value="([^"]*)"/g)) {
        form.elements[key].value = date;
      }
    }
  };
  const context = vm.createContext({
    $,document,view,dialog,URLSearchParams,Event,
    state:{today:'2028-03-03',timezone:'Asia/Shanghai'},rules:[{name:row.rule_name}],
    actions:{failed:['red','失败'],skipped:['gray','已跳过'],dry_run:['amber','演练']},
    api:async path=>{
      calls.push(path);
      return path.startsWith('logs/export?') ? {} : {entries:[row],total:27};
    },
    FormData:class {
      constructor(f){return Object.entries(f.elements).map(([k,v])=>[k,v.value]);}
    },
    navigator:{clipboard:{writeText:data=>copies.push(data)}},
    URL:{createObjectURL:()=>'blob:local'},setTimeout(){},toast(){},
    modal(title,body,{id}) {
      dialog.open=true;
      $('#'+id).content=title+body;
    },
    accountOptions:()=>[['','All'],[4,'ops@example.org']],
    empty:(_,title)=>title,icon:()=>'',badge:(_,label)=>label,
    esc:v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'),
    field(label,k,value){form.elements[k]={value:value??''};return label;},
    select(label,k,list,value) {
      const parent = k==='mode' ? $('#logExport') : form;
      parent.elements ||= {};
      parent.elements[k]={value:value??''};
      return label+list.map(([,text])=>text).join();
    },
    check(label,k){$('#logExport').elements[k]={};return label;},
  });
  for(const file of ['i18n.js','server-messages.js','logs.js']) vm.runInContext(read(file),context);
  context.setLanguage(language);
  return {$,form,dialog,view,context,calls,downloads,copies,logs:vm.runInContext('Logs',context),
    params:()=>Object.fromEntries(new URLSearchParams(calls.at(-1).split('?')[1]))};
}

test('quick dates include today in the service time zone and support leap years',async () => {
  const {logs,$,form,params,view} = dashboard();
  await logs.show();
  assert.deepEqual(params(),{limit:'25',offset:'0'});
  assert.doesNotMatch(view.content+$('#logResults').innerHTML,/\p{Script=Han}/u);
  for (const [days,first] of [[1,'2028-03-03'],[7,'2028-02-26'],[30,'2028-02-03']]) {
    const preset = $(`[data-days="${days}"]`,form);
    preset.onclick();
    await setImmediate();
    assert.equal(preset['aria-pressed'],'true');
    assert.equal(params().date_start,first);
    assert.equal(params().date_end,'2028-03-03');
  }
  await $('#logReset').onclick();
  assert.deepEqual(params(),{limit:'25',offset:'0'});
});

test('drill-down filters preserve snapshots, exclude extra parameters and can be removed',async () => {
  const {logs,$,form,params} = dashboard();
  const scope = {account_id:4,account_email:'old@example.org',sender:row.sender,
    rule_name:row.rule_name,reason_group:'来自自身邮箱',action:'skipped',mode:'full',offset:99};
  await logs.show(false,scope);
  const expected = {account_id:'4',account_email:'old@example.org',sender:row.sender,
    rule_name:row.rule_name,reason_group:'来自自身邮箱',action:'skipped',limit:'25',offset:'0'};
  assert.deepEqual(params(),expected);
  const chips = $('#logExtras');
  assert.match(chips.innerHTML,/old@example.org/);
  assert.match(chips.innerHTML,/your own accounts/);
  chips.onclick({target:{closest:()=>({dataset:{filter:'reason_group'}})}});
  await setImmediate();
  delete expected.reason_group;
  assert.deepEqual(params(),expected);
  form.elements.sender.value='';
  form.elements.search.value='  雪 & 100%  ';
  await submit(form);
  assert.equal(params().search,'雪 & 100%');
  assert.ok(!params().sender);
});

test('unsubmitted edits survive refresh, paging and language changes without expanding export scope',async () => {
  const {logs,$,form,params,context,view} = dashboard();
  await logs.show(false,{search:'original'});
  form.elements.search.value='new';
  form.oninput();
  assert.equal($('#logDownload').disabled,true);
  await logs.refresh();
  await $('#logNext').onclick();
  assert.equal(params().offset,'25');
  assert.equal(params().search,'original');
  context.setLanguage('zh-CN');
  await logs.show(true);
  assert.match(view.content,/执行日志/);
  assert.equal($('#logCount').textContent,'共 27 条');
  assert.equal(form.elements.search.value,'new');
  assert.equal($('#logDownload').disabled,true);
  assert.equal(params().offset,'25');
  assert.equal(params().search,'original');
  await submit(form);
  assert.equal($('#logDownload').disabled,false);
  assert.equal(params().search,'new');
  assert.equal(params().offset,'0');
});

test('export uses every matching page, defaults to private and requires consent for full data',async () => {
  const {logs,$,params,calls,downloads} = dashboard();
  await logs.show(false,{sender:row.sender,action:'failed'});
  await $('#logNext').onclick();
  const button = $('#logDownload'), exporter = $('#logExport');
  button.onclick();
  assert.equal(exporter.elements.mode.value,'private');
  assert.match(exporter.content,/27 matching entries/);
  await submit(exporter);
  assert.ok(calls.at(-1).startsWith('logs/export?'));
  assert.deepEqual(params(),{sender:row.sender,action:'failed',mode:'private',lang:'en'});
  assert.equal(downloads.length,1);
  button.onclick();
  const {mode,consent} = exporter.elements;
  mode.value='full';
  mode.onchange();
  assert.equal(consent.required,true);
  await submit(exporter);
  assert.equal(downloads.length,1);
  consent.checked=true;
  await submit(exporter);
  assert.equal(params().mode,'full');
  assert.equal(downloads.length,2);
  assert.ok(!downloads[1].includes(row.sender));
});

test('list and detail treat mail fields as text, copy only on click and pause refresh in the dialog',async () => {
  const {logs,$,calls,copies} = dashboard();
  await logs.show();
  const result = $('#logResults');
  assert.match(result.innerHTML,/&lt;img/);
  assert.doesNotMatch(result.innerHTML,/<img|<error>|<b>/);
  result.onclick({target:{closest:()=>({dataset:{entry:'0'}})}});
  const detail = $('#logDetail');
  assert.match(detail.content,/SMTP &lt;error&gt;&amp;/);
  assert.match(detail.content,/Asia\/Shanghai/);
  assert.equal(copies.length,0);
  await logs.refresh();
  assert.equal(calls.length,1);
  await $('.btn',detail).onclick();
  assert.ok(copies[0].includes(row.reason));
});

test('a delayed refresh cannot overwrite newer filters and a cleared last page returns to the previous page',async () => {
  const {logs,$,context,form} = dashboard();
  await logs.show();
  await $('#logNext').onclick();
  let resolve, requested;
  context.api = async path => {
    requested=path;
    return {entries:[],total:0};
  };
  await logs.refresh();
  assert.match(requested,/offset=0/);
  context.api = () => new Promise(done=>{resolve=done;});
  const slow = logs.refresh();
  context.api = async () => ({entries:[{...row,subject:'NEW'}],total:1});
  form.elements.search.value='NEW';
  await submit(form);
  resolve({entries:[row],total:27});
  await slow;
  assert.match($('#logResults').innerHTML,/NEW/);
  assert.equal($('#logCount').textContent,'1 entry');
});
