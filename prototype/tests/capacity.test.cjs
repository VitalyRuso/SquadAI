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
