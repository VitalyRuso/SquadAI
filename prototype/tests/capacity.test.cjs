const test = require('node:test');
const assert = require('node:assert/strict');
const {estimatePC, suggestModel} = require('../web/capacity.js');
const item = {model:'big', recent:true, bytes:20*1024**3};
const pc = {status:'online', sharing:true, models:[], metrics:{vram_total:12*1024,ram_total:16*1024}, disk_free_gib:30};
test('two 12 GiB devices cannot pool their VRAM', () => {
  assert.equal(suggestModel([item],[pc,pc]), undefined);
  assert.match(estimatePC(item,pc).detail,/Faltan 10 GiB/);
});
test('hypothetical equipment can change recommendations but cannot answer', () => {
  const virtual = {...pc, virtual:true, metrics:{vram_total:24*1024,ram_total:32*1024}};
  assert.equal(suggestModel([item],[pc,virtual]),item);
  assert.equal(estimatePC(item,virtual).ready,false);
  assert.equal(estimatePC(item,{...virtual,disk_free_gib:15}).potential,false);
  assert.equal(estimatePC(item,{...virtual,disk_free_gib:null}).potential,false);
});
test('only actual shared and idle models are ready', () => {
  const host={...pc,models:['big']};
  assert.equal(estimatePC(item,host).ready,true);
  for (const change of [{busy:true},{sharing:false},{status:'offline'}]) {
    assert.ok(!estimatePC(item,{...host,...change}).ready);
  }
});
test('layer estimate excludes busy and offline GPUs, deducts current usage and never enables a model', () => {
  const {splitEstimate} = require('../web/capacity.js');
  const local = {...pc, metrics:{...pc.metrics,vram_used:3*1024}};
  const virtual = {...pc,virtual:true};
  const pool = [local,virtual,{...local,busy:true},{...local,sharing:false},{...local,status:'offline'}];
  assert.deepEqual(splitEstimate(item,pool),{count:2,total:21,missing:1});
  assert.equal(splitEstimate(item,[...pool, virtual]).missing,0);
  assert.equal(estimatePC(item,local).ready,false);
});
test('a verified group is ready once even when the leader cannot fit the model alone', () => {
  const group = {...pc, models:['dist-demo:9b']};
  const source = {...item,source:'demo:9b'};
  assert.equal(estimatePC(source,group).label,'Distribuido');
  assert.equal(estimatePC(source,group).ready,true);
  assert.equal(suggestModel([source],[group]),undefined);
  assert.equal(estimatePC(source,{...group,busy:true}).ready,false);
});
