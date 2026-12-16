'use strict';

function estimatePC(item, pc) {
  const available = pc.status === 'online' && pc.sharing;
  const distributed = item.source && pc.models.includes('dist-' + item.source);
  const installed = pc.models.includes(item.model) || Boolean(distributed);
  const ready = !pc.virtual && installed && available && !pc.busy;
  const metrics = pc.metrics;
  const size = item.bytes / (1024 ** 3);
  const detail = [];
  if (pc.status === 'offline') return { label: 'Sin conexión', detail: 'Sin mediciones recientes' };
  if (distributed) {
    return { label: !available ? 'En pausa' : ready ? 'Distribuido' : 'Ocupado',
      detail: 'Pesos compartidos entre dispositivos', installed, ready, potential: available, gpuFits: false };
  }
  const need = size + 2;
  const gib = n => (Math.ceil(n * 10) / 10).toLocaleString('es-ES') + ' GiB';
  const gpu = metrics?.vram_total / 1024;
  const ram = metrics?.ram_total / 1024;
  const gpuFits = gpu >= need;
  const ramFits = ram >= need + 3;
  const disk = pc.disk_free_gib;
  const enoughDisk = disk != null && disk >= size + 1;
  if (installed) detail.push('Modelo compartido');
  else if (disk == null) detail.push('Disco por confirmar');
  else detail.push(enoughDisk ? 'Disco suficiente' : 'Faltan ' + gib(size + 1 - disk) + ' de disco');
  if (Number.isFinite(gpu)) {
    detail.push(gpuFits ? 'Cabe en VRAM según estimación' : 'Faltan ' + gib(need - gpu) + ' para usar solo VRAM');
  }
  if (!gpuFits && Number.isFinite(ram)) {
    detail.push(ramFits ? 'Posible con RAM' : 'Faltan ' + gib(need + 3 - ram) + ' para usar solo RAM');
  }
  const fits = gpuFits || ramFits;
  const potential = available && (installed || (fits && enoughDisk));
  const label = !available ? 'En pausa' : ready ? 'Listo' : installed ? 'Ocupado' :
    !metrics ? 'Sin mediciones' : disk != null && !enoughDisk ? 'Falta disco' :
    !fits ? 'Revisar memoria' : gpuFits ? 'GPU probable' : 'RAM probable';
  return { label, detail: detail.join(' · '), installed, ready, potential, gpuFits };
}

function suggestModel(items, pcs) {
  const options = items.filter(item => item.recent && !pcs.some(pc => pc.models.includes(item.model) || pc.models.includes('dist-' + item.source)));
  const matches = (item, gpu) => pcs.some(pc => {
    const fit = estimatePC(item, pc);
    return fit.potential && (!gpu || fit.gpuFits);
  });
  return options.find(item => matches(item, true)) || options.find(item => matches(item, false));
}

function splitEstimate(item, pcs) {
  const available = pcs.filter(pc => pc.status === 'online' && pc.sharing && !pc.busy);
  const free = available.map(pc => (pc.metrics?.vram_total - (pc.virtual ? 0 : pc.metrics?.vram_used)) / 1024)
    .filter(n => n > 0);
  const total = free.reduce((a, b) => a + b, 0);
  return {count: free.length, total, missing: Math.max(0, item.bytes / 1024 ** 3 + 2 - total)};
}

if (typeof module !== 'undefined') module.exports = { estimatePC, suggestModel, splitEstimate };
