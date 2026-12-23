'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const read = file => readFileSync(join(__dirname, '..', 'static', file), 'utf8');

function dashboard(localStorage) {
  const document = {documentElement:{}, querySelectorAll:()=>[], dispatchEvent(){}, addEventListener(){}};
  const context = vm.createContext({localStorage, document, Event, window:{addEventListener(){}}, icon:()=>''});
  for (const file of ['i18n.js','editor.js','cooldown.js']) vm.runInContext(read(file),context);
  return context;
}

test('Chinese is the default and a supported choice persists across reloads', () => {
  const saved = new Map();
  const storage = {getItem:key=>saved.get(key),setItem:(key,value)=>saved.set(key,value)};
  const view = dashboard(storage);
  assert.equal(view.getLanguage(),'zh-CN');
  view.setLanguage('en');
  assert.equal(view.document.documentElement.lang,'en');
  assert.equal(view.t('运行设置'),'Settings');
  const reload = dashboard(storage);
  assert.equal(reload.getLanguage(),'en');
  reload.setLanguage('fr');
  assert.equal(reload.getLanguage(),'en');
  reload.setLanguage('zh-CN');
  assert.equal(dashboard(storage).t('运行设置'),'运行设置');
});

test('switching works with storage disabled and preserves arbitrary content', () => {
  const view = dashboard();
  view.setLanguage('en');
  assert.equal(view.t('确认删除「{name}」？',{name:'已保存 {name} $&'}).trim(),'Delete “已保存 {name} $&”?');
  assert.equal(view.t('未知内容'),'未知内容');
  assert.equal(view.t('{n} 项条件',{n:1}),'1 condition');
  assert.equal(view.t('{n} 项条件',{n:2}),'2 conditions');
  assert.equal(vm.runInContext('Cooldown.duration(1)',view),'1 minute');
  assert.equal(vm.runInContext('Cooldown.duration(1440)',view),'24 hours');
  const markup = () => vm.runInContext('ReplyEditor.markup()',view);
  assert.match(markup(),/Insert divider/);
  assert.match(markup(),/\{\{sender_name\}\}/);
  assert.doesNotMatch(markup(),/\p{Script=Han}/u);
  view.setLanguage('zh-CN');
  assert.match(markup(),/插入分割线/);
});

test('static and dynamically rendered Chinese labels have English entries', () => {
  const view = dashboard();
  view.setLanguage('en');
  const check = key => assert.doesNotMatch(view.t(key), /\p{Script=Han}/u, key);
  for (const [,key] of read('index.html').matchAll(/data-(?:i18n|label)="([^"]+)"/g)) check(key);
  for (const file of ['app.js','editor.js','cooldown.js','backups.js','schedule.js']) {
    for (const [,key] of read(file).matchAll(/'([^'\n]*\p{Script=Han}[^'\n]*)'/gu)) {
      // Language choices always use their native names.
      if (key !== '简体中文' && !key.includes('${')) check(key.replaceAll('\\n','\n'));
    }
  }
});
