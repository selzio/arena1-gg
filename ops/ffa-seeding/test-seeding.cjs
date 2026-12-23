const fs=require('node:fs'),assert=require('node:assert/strict');
const html=fs.readFileSync('ARENA1-Draw.html','utf8');
const code=html.match(/<script id="seeding-core">([\s\S]*?)<\/script>/)[1];
const {parseRoster,seeding,csvFor}=new Function(code+';return {parseRoster,seeding,csvFor};')();
let cases=0;
for(let n=2;n<=32;n++)for(let g=Math.ceil(n/8);g<=Math.min(4,n);g++)for(let known=0;known<=n;known++){
 const rows=Array.from({length:n},(_,k)=>({name:'Player '+k,rating:k<known?1500-k*10:null,id:''}));
 for(const seed of ['stage-a','stage-b','166']){
  const groups=seeding(rows,g,seed);
  const all=groups.flatMap(x=>x.players);
  assert.equal(all.length,n);assert.equal(new Set(all.map(x=>x.name)).size,n);
  assert.ok(groups.every(x=>x.players.length<=8&&x.players.length===x.capacity));
  const size=groups.map(x=>x.players.length);
  assert.ok(Math.max(...size)-Math.min(...size)<=1);
  const unranked=groups.map(x=>x.players.filter(p=>p.pot===null).length);
  assert.ok(Math.max(...unranked)-Math.min(...unranked)<=1);
  for(let pot=1;pot<=Math.ceil(known/g);pot++)assert.ok(groups.every(x=>x.players.filter(p=>p.pot===pot).length<=1));
  assert.deepEqual(groups,seeding(rows,g,seed)); cases++;
 }
}
const rows=parseRoster('Ник;SteamID;FFA\n"Один; ""сильный""";https://steamcommunity.com/profiles/76561198000000001;1700\nДругой;\nНоль;0');
assert.equal(rows[0].name,'Один; "сильный"');assert.equal(rows[0].id,'76561198000000001');assert.equal(rows[1].rating,null);assert.equal(rows[2].rating,0);
assert.throws(()=>parseRoster('One;76561198000000001;1000\nTwo;76561198000000001;1200'),/SteamID уже/);
assert.throws(()=>seeding(Array.from({length:16},(_,i)=>({name:String(i),rating:null})),1,'a'),/групп/);
assert.match(csvFor([{name:'A',players:[{name:'=HYPERLINK("https://example.com")',id:'76561198000000001',rating:1000,pot:1}]}],'sample'),/"'=HYPERLINK/);
assert.match(csvFor([{name:'A',players:[{name:'Test',id:'76561198000000001',rating:1000,pot:1}]}],'sample'),/steamcommunity.com\/profiles\/76561198000000001/);
console.log('PASS',cases,'distribution scenarios, reproducibility, parsing and CSV safety');
