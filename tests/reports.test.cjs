'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const empty = {total:0, replied:0, forwarded:0, dry_run:0, skipped:0, failed:0};
const period = {date_start:'2027-01-01',date_end:'2027-01-02'};
const report = {
  ...period, timezone:'Asia/Shanghai',
  totals:{total:9, replied:2, forwarded:2, dry_run:1, skipped:3, failed:1},
  rules:[{name:'<img src=invalid>',count:2}],
  accounts:[{name:'former@example.org',count:9}],
  senders:[{name:'a+test@example.org',count:3}],
  skipped:[{name:'自动回复冷却期',count:3}],
  failed:[{name:'SMTP 登录失败，请检查授权码及 SMTP 服务开关',count:1}],
};
report.daily = [{date:period.date_start,...empty},{date:period.date_end,...report.totals}];

async function dashboard(language='en',data=report) {
  const calls = [], jumps = [], document = {
    documentElement:{},querySelectorAll:()=>[],dispatchEvent(){},
  };
  function $(key, node=document) {
    if (key==='button:hover') return null;
    if (key==='.report-scroll' && !node.innerHTML.includes('report-scroll')) return null;
    node.children ||= {};
    return node.children[key] ||= {
      value:'',isConnected:true,contains:()=>false,
      replaceChildren(){this.innerHTML=''},
    };
  }
  const presets = [7,30,90,0].map(n=>({
    dataset:{days:String(n)},setAttribute(key,value){this[key]=value},
  }));
  const root = $('#reports'), dates = $('#reportDates');
  const results = $('.report-results',root), graph = $('.report-graph',results);
  const mailbox = $('.report-tools select',root);
  dates.elements = {date_start:{value:'',focus(){}},date_end:{value:''}};
  root.querySelectorAll = ()=>presets;
  const days = report.daily.map(({date},i)=>({
    getAttribute(){return date},dataset:{day:String(i)},focus(){this.onfocus()},
  }));
  graph.querySelectorAll = ()=>days;
  const context = vm.createContext({
    document,$,view:{},Event,URLSearchParams,accounts:[{id:11}],
    state:{today:period.date_end}, actions:{
      replied:['','已回复'],forwarded:['','已转发'],dry_run:['','演练'],skipped:['','已跳过'],failed:['','失败'],
    },
    esc:s=>String(s).replaceAll('<','&lt;').replaceAll('>','&gt;'),
    options:JSON.stringify,accountOptions:()=>[],icon:()=>'',field:label=>label,
    openLogFilters:group=>jumps.push(structuredClone(group)),
    api:async path=>{calls.push(path);return data;},
  });
  for (const file of ['i18n.js','server-messages.js','reports.js']) {
    vm.runInContext(readFileSync(join(__dirname,'..','static',file),'utf8'),context);
  }
  context.setLanguage(language);
  const reports = vm.runInContext('Reports',context);
  reports.show();
  await setImmediate();
  const click = dataset => {
    results.onclick({target:{closest:()=>({dataset})}});
    return jumps.at(-1);
  };
  return {context,root,reports,results,graph,mailbox,dates,presets,calls,$,days,click};
}

test('period totals, stacked bars and drill-down labels use the selected language',async () => {
  const {context,results,graph,calls} = await dashboard();
  assert.deepEqual(calls,['reports?days=7']);
  assert.doesNotMatch(context.view.innerHTML+results.innerHTML+graph.innerHTML,/\p{Script=Han}/u);
  assert.match(results.innerHTML,/Auto-reply cooldown/);
  assert.match(results.innerHTML,/&lt;img src=invalid&gt;/);
  assert.doesNotMatch(results.innerHTML,/<img/);
  assert.equal(graph.innerHTML.match(/<rect /g).length,5);
  assert.equal(graph.innerHTML.match(/data-day=/g).length,2);
  assert.match(graph.innerHTML,/2027-01-02 · Log entries 9 · Replied 2/);
  const zh = await dashboard('zh-CN');
  assert.match(zh.results.innerHTML,/自动回复冷却期/);
  assert.match(zh.graph.innerHTML,/2027-01-01 · 记录总数 0/);
});

test('rankings use raw names, exact mailbox snapshots and the applied date and account scope',async () => {
  const {mailbox,click,calls} = await dashboard();
  mailbox.value = '11';
  mailbox.onchange();
  await setImmediate();
  const base = {...period,account_id:11};
  assert.equal(calls.at(-1),'reports?days=7&account_id=11');
  assert.deepEqual(click({outcome:'total'}),base);
  assert.deepEqual(click({outcome:'dry_run'}),{...base,action:'dry_run'});
  const row = rank => click({rank,index:'0'});
  assert.deepEqual(row('rules'),{...base,rule_name:report.rules[0].name});
  assert.deepEqual(row('senders'),{...base,sender:report.senders[0].name});
  assert.deepEqual(row('accounts'),{...base,account_email:report.accounts[0].name});
  for (const action of ['skipped','failed']) {
    assert.deepEqual(row(action),{...base,action,reason_group:report[action][0].name});
  }
});

test('preset and custom ranges survive switching language and returning from logs',async () => {
  const {context,dates,presets,calls,reports} = await dashboard();
  presets[1].onclick();
  await setImmediate();
  assert.equal(calls.at(-1),'reports?days=30');
  presets[3].onclick();
  assert.equal(dates.elements.date_start.value,period.date_start);
  dates.elements.date_start.value = '2026-12-31';
  let stopped = false;
  dates.onsubmit({preventDefault(){},stopPropagation(){stopped=true}});
  assert.ok(stopped);
  const custom = 'reports?date_start=2026-12-31&date_end=2027-01-02';
  assert.equal(calls.at(-1),custom);
  context.setLanguage('zh-CN');
  reports.show(true);
  assert.equal(calls.at(-1),custom);
  reports.show();
  assert.equal(calls.at(-1),custom);
  presets[2].onclick();
  assert.equal(calls.at(-1),'reports?days=90');
  assert.equal(dates.hidden,true);
});

test('daily chart keyboard navigation and selected series narrow the log search',async () => {
  const {results,graph,$,click,days} = await dashboard();
  const series = $('select',results);
  series.value = 'failed';
  series.onchange();
  assert.equal(graph.innerHTML.match(/<rect /g).length,1);
  assert.deepEqual(click({day:'1'}),{date_start:period.date_end,date_end:period.date_end,action:'failed'});
  days[1].onkeydown({key:'ArrowLeft',preventDefault(){}});
  assert.equal(days[0].tabIndex,0);
  assert.equal($('.report-readout',graph).textContent,period.date_start);
  days[1].onpointerenter();
  assert.equal($('.report-readout',graph).textContent,period.date_end);
  assert.deepEqual(click({outcome:'total'}),period);
});

test('empty and failed responses do not leave stale counts and chart data',async () => {
  const noData = {...report,totals:empty};
  const {context,results,graph,presets,$,root} = await dashboard('en',noData);
  assert.match(graph.innerHTML,/No log entries/);
  assert.doesNotMatch(results.innerHTML,/Top rules/);
  context.api = async ()=>{throw Error('Unavailable')};
  presets[0].onclick();
  await setImmediate();
  assert.equal(results.innerHTML,'');
  assert.equal($('[role=alert]',root).textContent,'Unavailable');
});

test('background refresh is throttled and delayed responses cannot replace a newer selection',async () => {
  const {context,calls,presets,reports,results} = await dashboard();
  reports.refresh();
  assert.equal(calls.length,1);
  let release;
  context.api = path => path.includes('days=30') ? new Promise(resolve=>{release=resolve}) : report;
  presets[1].onclick();
  presets[2].onclick();
  await setImmediate();
  release({...report,date_start:'2000-01-01'});
  await setImmediate();
  assert.doesNotMatch(results.innerHTML,/2000-01-01/);
  assert.match(results.innerHTML,/2027-01-01/);
});
