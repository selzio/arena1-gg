"use strict";
// Identical draw algorithm to ops/ffa-seeding/ARENA1-Draw.html; parity is tested.
function randomFromSeed(seed){
  let v=2166136261;
  for(const c of String(seed)){v^=c.codePointAt(0);v=Math.imul(v,16777619);}
  return ()=>{v=(v+0x6D2B79F5)|0;let t=Math.imul(v^(v>>>15),v|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};
}
function shuffle(a,rng){
  const x=a.slice();
  for(let i=x.length-1;i>0;i--){const j=Math.floor(rng()*(i+1));[x[i],x[j]]=[x[j],x[i]];}
  return x;
}
function seeding(rows, requested, seed){
  const n=rows.length, g=requested||Math.ceil(n/8);
  if(n<2||n>32||!Number.isInteger(g)||g<1||g>Math.min(4,n)||Math.ceil(n/g)>8)throw Error("Выбери столько групп, чтобы в каждой было от 1 до 8 игроков.");
  if(!String(seed).trim())throw Error("Укажи код жеребьёвки.");
  const rng=randomFromSeed(seed);
  const group=Array.from({length:g},(_,i)=>({name:String.fromCharCode(65+i),players:[],capacity:Math.floor(n/g)}));
  for(const item of shuffle(group,rng).slice(0,n%g))item.capacity++;
  const trusted=shuffle(rows.filter(r=>r.rating!==null),rng).sort((a,b)=>b.rating-a.rating);
  const unknown=shuffle(rows.filter(r=>r.rating===null),rng);
  const free=x=>x.capacity-x.players.length;
  for(let i=0;i<trusted.length;i+=g){
    const pot=trusted.slice(i,i+g);
    const targets=shuffle(group.filter(x=>free(x)>0),rng).sort((a,b)=>free(b)-free(a)).slice(0,pot.length);
    shuffle(pot,rng).forEach((p,j)=>targets[j].players.push({...p,pot:1+Math.floor(i/g)}));
  }
  for(const player of unknown){
    const target=shuffle(group.filter(x=>free(x)>0),rng).sort((a,b)=>free(b)-free(a))[0];
    target.players.push({...player,pot:null});
  }
  return group;
}

const {rows,seed}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
process.stdout.write(JSON.stringify(seeding(rows,0,seed)));
