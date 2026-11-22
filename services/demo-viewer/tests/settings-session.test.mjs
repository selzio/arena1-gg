import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createSettingsSession} from '../public/settings-session.mjs';

test('closing settings commits once, as does the Apply action',()=>{
 let draft,applied=1,commits=0;const visibility=[];
 const menu=createSettingsSession({begin:()=>draft=applied,commit:()=>{applied=draft;commits++;},show:value=>visibility.push(value)});
 menu.open();draft=6;assert.equal(applied,1);
 assert.equal(menu.close(),true);assert.equal(applied,6);assert.equal(commits,1);
 menu.close();assert.equal(commits,1);
 menu.open();draft=0;menu.close();assert.equal(applied,0);
 assert.deepEqual(visibility,[true,false,true,false]);
});
test('loading cannot silently discard a settings draft; forced end can dismiss it',()=>{
 let ready=false,commits=0;const visibility=[];
 const menu=createSettingsSession({begin(){},commit:()=>{if(!ready)return false;commits++;},show:value=>visibility.push(value)});
 menu.open();assert.equal(menu.close(),false);assert.deepEqual(visibility,[true]);
 ready=true;assert.equal(menu.close(),true);assert.equal(commits,1);
 menu.open();menu.dismiss();menu.close();assert.equal(commits,1);
});
