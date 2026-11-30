import test from 'node:test';
import assert from 'node:assert/strict';
import {createUltiTunerHandler,ultiTunerTools} from '../src/ultituner-api.mjs';
test('catalog and all seven tools are declared without SSH',async()=>{
 const h=createUltiTunerHandler({invoke:()=>{throw Error('unexpected SSH')}});
 const c=await h('ultituner_catalog');assert.match(c.upstream,/SmithyAT\/UltiTuner/);assert.match(c.license,/MIT/);assert.equal(ultiTunerTools.length,7);
});
test('confirmation binds exact host, action and values, is one-use and expires',async()=>{
 let time=0;const calls=[];const h=createUltiTunerHandler({origin:()=> 'http://printer.invalid',now:()=>time,invoke:async a=>{calls.push(a);return a.operation==='plan'?{allowed:true,fingerprint:'same'}:{ok:true};}});
 const plan=await h('confirm_ultituner_operation',{action:'set_leveling',values:{enabled:true}});
 await assert.rejects(()=>h('ultituner_operation',{action:'set_leveling',values:{enabled:false},confirmation_token:plan.confirmation_token}),/does not match/);
 assert.equal(calls.length,1);
 const plan2=await h('confirm_ultituner_operation',{action:'set_leveling',values:{enabled:true}});
 await h('ultituner_operation',{action:'set_leveling',values:{enabled:true},confirmation_token:plan2.confirmation_token});assert.equal(calls.at(-1).operation,'apply');assert.equal(calls.at(-1).fingerprint,'same');
 await assert.rejects(()=>h('ultituner_operation',{action:'set_leveling',values:{enabled:true},confirmation_token:plan2.confirmation_token}),/expired/);
 const plan3=await h('confirm_ultituner_operation',{action:'reboot_printer',values:{}});time=300001;
 await assert.rejects(()=>h('ultituner_operation',{action:'reboot_printer',values:{},confirmation_token:plan3.confirmation_token}),/expired/);
});
test('invalid inputs cannot reach SSH',async()=>{
 const h=createUltiTunerHandler({origin:()=> 'http://printer.invalid',invoke:()=>{throw Error('Unexpected helper call')}});
 for(const args of [{action:'shell',values:{}},{action:'set_leveling',values:{enabled:'true'}},{action:'set_safe_to_touch',values:{temperature_c:201}},{action:'clear_bed',values:{bed_is_clear:false}},{action:'restore_backup',values:{backup_id:'../../etc'}},{action:'reboot_printer',values:{force:true}}])await assert.rejects(()=>h('confirm_ultituner_operation',args));
});
test('helper rejects printing without a confirmation token being issued',async()=>{
 const h=createUltiTunerHandler({origin:()=> 'http://printer.invalid',invoke:async()=>{throw Error('Printer must be idle')}});
 await assert.rejects(()=>h('confirm_ultituner_operation',{action:'reboot_printer',values:{}}),/must be idle/);
});
test('AV recording uses separate bounded capture action',async()=>{
 let call;const h=createUltiTunerHandler({origin:()=> 'http://printer.invalid',invoke:async a=>{call=a;return {output_directory:'local-artifact'};}});
 await h('printer_av_capture',{duration_seconds:4});assert.equal(call.operation,'capture_av');assert.equal(call.duration_seconds,4);
 await assert.rejects(()=>h('printer_av_capture',{duration_seconds:61}),/1\u201360/);
});
