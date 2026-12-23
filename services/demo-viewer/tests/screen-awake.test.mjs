import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createScreenAwake} from '../public/screen-awake.mjs';
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function environment() {
 const events={};const doc={visibilityState:'visible',addEventListener:(key,fn)=>events[key]=fn};
 let requested=0,released=0;const host={wakeLock:{request:async type=>{
  assert.equal(type,'screen');requested++;return {release:async()=>{released++;},addEventListener(){}};
 }}};
 return {doc,host,events,counts:()=>({requested,released})};
}
test('screen is held awake only during visible playback, with no request on each poll',async()=>{
 const x=environment(),awake=createScreenAwake(x);
 awake.update(true);awake.update(true);await tick();assert.deepEqual(x.counts(),{requested:1,released:0});
 awake.update(false);await tick();assert.equal(x.counts().released,1);
 awake.update(true);await tick();x.doc.visibilityState='hidden';x.events.visibilitychange();await tick();
 assert.equal(x.counts().released,2);
 x.doc.visibilityState='visible';x.events.visibilitychange();await tick();assert.equal(x.counts().requested,3);
 awake.release();await tick();assert.equal(x.counts().released,3);
});
test('a lock granted after pause is released, and unsupported or denied locks remain harmless',async()=>{
 let resolve,releases=0;
 const doc={visibilityState:'visible'};
 const awake=createScreenAwake({doc,host:{wakeLock:{request:()=>new Promise(done=>resolve=done)}}});
 awake.update(true);awake.update(false);resolve({release:async()=>releases++});await tick();assert.equal(releases,1);
 const denied=createScreenAwake({doc,host:{wakeLock:{request:async()=>{throw Error('denied');}}}});
 denied.update(true);await tick();denied.update(false);
 const unsupported=createScreenAwake({doc,host:{}});unsupported.update(true);unsupported.update(false);
});
