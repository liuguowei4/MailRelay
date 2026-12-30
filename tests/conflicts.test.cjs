'use strict';

const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const test = require('node:test');
const {setImmediate} = require('node:timers/promises');
const vm = require('node:vm');

const result = {
  name:'<b>new</b>',priority:100,conflicts:[
    {name:'Any',priority:1,before:true,full:true},
    {name:'<img src=x>',priority:110,before:false,full:false},
  ],
};

function setup(language='en', response=result) {
  const calls = [], boxes = [], messages = [];
  const owner = {
    isConnected:true,
    addEventListener(key,fn) {this[key] = fn},
    removeEventListener(key) {delete this[key]},
  };
  const document = {
    documentElement:{},querySelectorAll:()=>[],dispatchEvent(){},
    body:{append(box){boxes.push(box)}},
    createElement() {
      return {
        setAttribute(){},showModal(){this.open=true},remove(){this.open=false},
        close(answer){this.returnValue=answer;this.onclose()},
      };
    },
  };
  const context = vm.createContext({
    document,Event,dialog:{open:true},toast:value=>messages.push(value),
    $:(key,box)=>box[key] ||= {},
    esc:s=>s.replaceAll('<','&lt;').replaceAll('>','&gt;'),
    api:async (...args)=>{calls.push(args); return response},
  });
  for (const file of ['i18n.js','conflicts.js']) {
    vm.runInContext(readFileSync(join(__dirname,'..','static',file),'utf8'),context);
  }
  context.setLanguage(language);
  return {calls, boxes, messages, owner, approve:vm.runInContext('Conflicts.approve',context)};
}

test('an edit can be cancelled without submitting, and rule names stay literal', async()=>{
  const {calls, boxes, owner, approve} = setup();
  const draft = {priority:100};
  const answer = approve('5',draft,owner);
  await setImmediate();
  assert.equal(boxes[0].open,true);
  assert.match(boxes[0].innerHTML,/always take precedence/);
  assert.match(boxes[0].innerHTML,/Your rule runs first/);
  assert.match(boxes[0].innerHTML,/&lt;img src=x&gt;/);
  assert.doesNotMatch(boxes[0].innerHTML,/<img|<b>new|\p{Script=Han}/u);
  assert.equal(await approve('5',draft,owner),false);
  boxes[0].button.onclick();
  assert.equal(await answer,false);
  assert.equal(boxes[0].open,false);
  assert.deepEqual(calls,[['rules/conflicts?rule_id=5','POST',draft]]);
});

test('enabling an existing rule requires explicit approval, no draft transfer',async()=>{
  const {calls, boxes, owner, approve} = setup('zh-CN');
  const answer = approve(3,null,owner);
  await setImmediate();
  assert.match(boxes[0].innerHTML,/继续启用/);
  boxes[0]['.primary'].onclick();
  assert.equal(await answer,true);
  assert.deepEqual(calls,[['rules/conflicts?rule_id=3','POST',undefined]]);
});

test('a stale check never authorizes sending the previous draft',async()=>{
  const {boxes, owner, approve, messages} = setup('en',{conflicts:[]});
  const pending = approve('',{},owner);
  owner.input();
  assert.equal(await pending,false);
  assert.match(messages[0],/draft changed/);
  assert.equal(await approve('',{},owner),true);
  owner.isConnected=false;
  assert.equal(await approve('',{},owner),false);
  assert.deepEqual(boxes,[]);
});
