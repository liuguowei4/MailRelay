'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

function dashboard(language) {
  const ctx = vm.createContext({localStorage:{getItem:()=>language},state:{timezone:'Asia/Shanghai'},
    $:(key,form)=>form[key],field:label=>label,icon:()=>'',esc:value=>value});
  for (const file of ['i18n.js','schedule.js']) {
    vm.runInContext(readFileSync(join(__dirname,'..','static',file),'utf8'),ctx);
  }
  return vm.runInContext('Schedule', ctx);
}

test('rule summaries preserve local date bounds, start weekdays and overnight hours', () => {
  const en = dashboard('en'), zh = dashboard('zh-CN');
  const r = {date_start:'2026-12-31',date_end:'2026-12-31',weekdays:[4],time_start:'18:00',time_end:'08:30'};
  assert.equal(zh.summary(r),'2026-12-31 · 周四 · 18:00 – 次日 08:30');
  assert.equal(en.summary(r),'2026-12-31 · Thu · 18:00 – next day 08:30');
  assert.equal(en.summary({date_end:r.date_end}),'Through 2026-12-31');
  assert.equal(zh.summary({weekdays:[1,2,3,4,5]}),'周一至周五');
  assert.equal(en.summary({}),'');
  assert.doesNotMatch(en.markup(r),/\p{Script=Han}/u);
});

test('weekday presets, custom days and clearing all restrictions round-trip', () => {
  const schedule = dashboard('en');
  const buttons = ['','12345','67','1','2','3','4','5','6','7'].map(week=>({
    dataset:{week},setAttribute(key,value){this[key]=value},
  }));
  const group = {querySelectorAll:()=>buttons};
  const form = {
    elements:Object.fromEntries(['date_start','date_end','time_start','time_end'].map(k=>[k,{value:''}])),
    '.week':group,'.schedule':{addEventListener(){}},'#scheduleSummary':{},
    querySelectorAll:()=>buttons.slice(3).filter(b=>b['aria-pressed']==='true'),
  };
  const choose = key=>group.onclick({target:{closest:()=>buttons.find(b=>b.dataset.week===key)}});
  const read = ()=>Array.from(schedule.read(form));
  schedule.init(form,{weekdays:[3,5]});
  assert.deepEqual(read(),[3,5]);
  choose('3');
  assert.deepEqual(read(),[5]);
  choose('67');
  assert.deepEqual(read(),[6,7]);
  choose('12345');
  assert.deepEqual(read(),[1,2,3,4,5]);
  choose('');
  assert.deepEqual(read(),[]);
  assert.equal(form['#scheduleSummary'].textContent,'Every day · All day');
});
