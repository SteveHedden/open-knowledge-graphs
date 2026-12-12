import test from 'node:test';
import assert from 'node:assert/strict';
import {visibilityBudget} from '../src/visibility-budget.js';
import {waitUntilAbsent} from '../scripts/prune-generations.js';

test('progress extends the idle window but never the hard deadline', () => {
  let time=0;
  const b=visibilityBudget({idleMs:100,maxMs:250,now:()=>time});
  b.progress(10); time=80; b.progress(9); assert.equal(b.deadline,180);
  time=150; b.progress(9); assert.equal(b.deadline,180);
  b.progress(8); assert.equal(b.deadline,250);
  time=240; b.progress(7); assert.equal(b.deadline,250);
});

test('cleanup waits for delayed deletions and only revisits remaining IDs', async () => {
  let time=0, calls=[];
  await waitUntilAbsent(['a','b'], {now:()=>time,idleMs:100,maxMs:300,
    sleep:async()=>{time+=60},log(){},
    getVectors:async(ids,{onBatch})=>{
      calls.push([...ids]);onBatch(ids,calls.length===1?[{id:'b'}]:[]);
    }});
  assert.deepEqual(calls,[['a','b'],['b']]);
});

test('stalled cleanup reports remaining count, not original request count', async () => {
  let time=0;
  await assert.rejects(waitUntilAbsent(['a','b'],{now:()=>time,idleMs:100,maxMs:300,
    sleep:async()=>{time+=60},log(){},
    getVectors:async(ids,{onBatch})=>onBatch(ids,[{id:'b'}])}), /remaining=1 requested=2/);
});
