(function (root, factory) {
  const model = factory();
  if (typeof module === 'object' && module.exports) module.exports = model;
  else root.RespawnModel = model;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const f = Math.fround;
  function computePlayers(spawns, players, ratio = 0.5, minimum = 64) {
    const live = players.filter(p => p.client !== false && (p.connected ?? 2) !== 0 && p.team !== 3 && (p.health ?? 100) > 0);
    for (const p of live) if (!Array.isArray(p.origin) || p.origin.length !== 3 || !p.origin.every(Number.isFinite)) throw new Error('Invalid player position');
    const r = Math.max(f(0.1), Math.min(1, f(ratio)));
    const scored = spawns.map((spawn,index) => ({...spawn,index,distance:live.length ? Math.min(...live.map(p => Math.max(...spawn.origin.map((v,i)=>Math.abs(f(f(v)-f(p.origin[i]))))))) : -1}));
    // Reproduce the game's streaming insertion and early stop at 26 accepted entries.
    // A global sort of all map spawns gives a different pool on some large maps.
    const buffer=[];let visited=0, nominal=3;
    for(const s of scored){
      if(buffer.length>=26)break;
      if((s.flags ?? 0)&2)continue;
      visited++;
      nominal=Math.min(26,Math.max(3,Math.ceil(f(visited*r))));
      const threshold=buffer.length>=nominal && buffer.length>4 ? buffer[buffer.length-1].distance : 0;
      if(s.distance<=threshold)continue;
      const index=buffer.findIndex(other=>s.distance>other.distance);
      buffer.splice(index<0?buffer.length:index,0,s);
    }
    nominal=Math.min(buffer.length,nominal);
    let pool=buffer.slice(0,nominal).filter(s=>s.distance>=Math.trunc(minimum));
    const fallback=!buffer.length;
    if(!pool.length)pool=buffer.length ? buffer.slice(0,1) : scored.filter(s=>!((s.flags??0)&2));
    const ids=new Set(pool.map(s=>s.id));
    const ranked=scored.filter(s=>!((s.flags??0)&2)).sort((a,b)=>b.distance-a.distance||a.index-b.index).map((s,i)=>({...s,rank:i+1,inPool:ids.has(s.id)}));
    return {nominal,pool,ranked,visited,fallback};
  }
  function compute(spawns, position, ratio = 0.5, minimum = 64) {
    return computePlayers(spawns,[{origin:position}],ratio,minimum);
  }
  function grade(pool, selected) {
    const expected = new Set(pool.map(s => typeof s === 'string' ? s : s.id));
    const chosen = new Set(selected);
    const hits = [...chosen].filter(id => expected.has(id));
    const extra = [...chosen].filter(id => !expected.has(id));
    const missed = [...expected].filter(id => !chosen.has(id));
    return { hits, extra, missed, total: expected.size, perfect: !extra.length && !missed.length };
  }
  function draw(pool, random = Math.random) {
    return pool.length ? pool[Math.min(pool.length - 1, Math.floor(random() * pool.length))].id : null;
  }
  return { compute, computePlayers, grade, draw };
});
