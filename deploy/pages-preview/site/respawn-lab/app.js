(() => {
  'use strict';
  const data = window.TRAINER_DATA;
  const model = window.RespawnModel;
  const $ = id => document.getElementById(id);
  const storageKey = 'respawn-lab-v1';
  const blankStats = () => ({ rounds: 0, perfect: 0, hits: 0, possible: 0, aided: 0 });
  let stored = {};
  try { stored = JSON.parse(localStorage.getItem(storageKey) || '{}'); } catch (_) { /* session-only fallback */ }
  const state = { map: data.maps[stored.map] ? stored.map : 'toxicity', mode: stored.mode === 'predict' ? 'predict' : 'learn',
    scenario: 0, position: [0, 0, 0], selected: new Set(), checked: false, result: null, drawn: null,
    hintToggle: false, hintHeld: false, hintUsed: false, hover: null, custom: false,
    statsByMode: stored.statsByMode || {duel: {...blankStats(), ...(stored.stats || {})}}, stats: blankStats() };
  let transform = null, markers = [], itemMarkers = [], renderFrame = null;
  // Stock item->icon images, the same assets used by cg_simpleItems.
  const itemDefinitions = {
    item_armor_body: { icon: 'iconr_red', name: 'Красная броня' },
    item_armor_combat: { icon: 'iconr_yellow', name: 'Жёлтая броня' },
    item_health_mega: { icon: 'iconh_mega', name: 'Мега' },
    weapon_rocketlauncher: { icon: 'iconw_rocket', name: 'Rocket Launcher' },
    weapon_lightning: { icon: 'iconw_lightning', name: 'Lightning Gun' },
    weapon_railgun: { icon: 'iconw_railgun', name: 'Railgun' },
  };
  const itemIcons = new Map();
  for (const definition of Object.values(itemDefinitions)) {
    const image = new Image();
    image.addEventListener('load', () => requestAnimationFrame(draw));
    image.src = 'icons/' + definition.icon + '.png';
    itemIcons.set(definition.icon, image);
  }
  const canvas = $('map-canvas'), ctx = canvas.getContext('2d');
  const map = () => data.maps[state.map];
  const prediction = () => model.compute(map().spawns,state.position,data.defaults.ratio,data.defaults.minimum);
  const reveal = () => state.mode === 'learn' || state.checked || state.hintToggle || state.hintHeld;
  const save = () => { try { localStorage.setItem(storageKey, JSON.stringify({ map: state.map, mode: state.mode, stats: state.statsByMode.duel, statsByMode: state.statsByMode })); } catch (_) {} };
  function announce(text) { $('announcement').textContent = text; }
  function option(value, text) { const el = document.createElement('option'); el.value = value; el.textContent = text; return el; }
  function resetRound() { Object.assign(state, { selected: new Set(), checked: false, result: null, drawn: null, hintToggle: false, hintHeld: false, hintUsed: false, hover: null }); }
  function setScenario(index) {
    state.scenario = index; state.position = map().scenarios[index].position.slice(); state.custom = false;
    resetRound(); render();
  }
  function selectPosition(index) { setScenario(index); }
  function populateMapList() {
    const keys=Object.keys(data.maps).sort((a,b)=>data.maps[a].name.localeCompare(data.maps[b].name));
    $('map-select').replaceChildren(...keys.map(key=>option(key,data.maps[key].name)));
    if(!keys.includes(state.map))state.map='toxicity';
  }
  function populateMap() {
    $('scenario-select').replaceChildren(...map().scenarios.map((s, i) => option(i, s.label)));
    const zs = map().spawns.map(s => s.origin[2]);
    const extra = map().scenarios.map(s => s.position[2]);
    $('height-range').min = Math.floor(Math.min(...zs, ...extra) - 90);
    $('height-range').max = Math.ceil(Math.max(...zs, ...extra) + 90);
  }
  function setMode(mode) { state.mode = mode; resetRound(); save(); render(); }
  function next() {
    const count = map().scenarios.length;
    let index = Math.floor(Math.random() * (count - 1)); if (index >= state.scenario) index++;
    setScenario(Math.min(index, count - 1)); announce('Новая позиция. ' + (state.mode === 'predict' ? 'Отметь возможные респауны.' : 'Пул обновлён.'));
  }
  function togglePoint(id) {
    if (state.mode !== 'predict' || state.checked) return;
    const needed = prediction().pool.length;
    if (state.selected.has(id)) state.selected.delete(id);
    else if (state.selected.size < needed) state.selected.add(id);
    else { announce(`Уже выбрано ${needed} точек. Сними одну отметку.`); return; }
    render();
  }
  function setHint(value, held = false) {
    if (state.mode !== 'predict' || state.checked) return;
    state[held ? 'hintHeld' : 'hintToggle'] = value;
    if (value) state.hintUsed = true;
    render();
  }
  function check() {
    const p = prediction();
    if (state.mode === 'learn') { state.drawn = model.draw(p.pool); render(); return; }
    if (state.checked || state.selected.size !== p.pool.length) return;
    const result = model.grade(p.pool, state.selected);
    state.checked = true; state.result = result; state.drawn = model.draw(p.pool);
    if (state.hintUsed) state.stats.aided++;
    else { state.stats.rounds++; state.stats.perfect += Number(result.perfect); state.stats.hits += result.hits.length; state.stats.possible += result.total; }
    save(); render(); announce(`${result.hits.length} из ${result.total} верно. Выпала точка ${state.drawn}.`);
  }
  function pointStatus(id, p) {
    if (state.checked) {
      if (state.result.hits.includes(id)) return 'correct';
      if (state.result.extra.includes(id)) return 'extra';
      if (state.result.missed.includes(id)) return 'missed';
      return 'other';
    }
    if (reveal() && p.pool.some(s => s.id === id)) return 'pool';
    return state.selected.has(id) ? 'selected' : 'other';
  }
  function render() {
    const learn=state.mode==='learn',m=map(),p=prediction();
    $('mode-predict').disabled = false;
    $('pool-count').parentElement.hidden = false;
    $('check-button').hidden = false;
    $('ranking-details').hidden = !reveal();
    document.querySelector('.stats-section').hidden = false;
    $('map-select').value = state.map;
    $('point-count').textContent = m.spawns.length; $('pool-count').textContent = p.pool.length;
    $('pool-word').textContent=p.pool.length%10===1&&p.pool.length%100!==11?'кандидат':[2,3,4].includes(p.pool.length%10)&&![12,13,14].includes(p.pool.length%100)?'кандидата':'кандидатов';
    $('mode-learn').setAttribute('aria-pressed', String(learn)); $('mode-predict').setAttribute('aria-pressed', String(!learn));
    $('mode-description').textContent = learn ? 'Меняй позицию и наблюдай, какие точки входят в пул.' : 'Отметь все возможные точки. Затем проверь свой прогноз.';
    $('scenario-select').value = state.custom ? '' : String(state.scenario);
    $('scenario-source').textContent = state.custom ? 'Свободная учебная позиция' : m.scenarios[state.scenario].source === 'demo' ? 'Реальная позиция из разобранной демки' : 'Учебная позиция у маркера карты';
    $('coordinates').replaceChildren(...state.position.map((v, i) => {
      const el = document.createElement('span'); el.className = 'coordinate'; const label = document.createElement('span'); label.textContent = ['X','Y','Z'][i]; el.append(label, String(Math.round(v))); return el;
    }));
    $('height-range').value = Math.round(state.position[2]); $('height-value').textContent = Math.round(state.position[2]); $('height-range').disabled = !learn;
    $('position-note').textContent = learn ? 'Клик по схеме меняет позицию. Стрелки — сдвиг точки.' : 'Для каждого задания позиция зафиксирована.';
    $('map-container').classList.toggle('is-learn', learn);
    $('hint-button').hidden = learn || state.checked; $('hint-button').setAttribute('aria-pressed', String(state.hintToggle || state.hintHeld));
    $('hint-button').textContent = state.hintToggle ? 'Скрыть подсказку · H' : 'Подсказка · H';
    $('check-button').disabled = !learn && (state.checked || state.selected.size !== p.pool.length);
    $('check-button').textContent = learn ? 'Показать пример появления' : state.checked ? 'Прогноз проверен' : 'Проверить прогноз';
    $('next-button').textContent = learn ? 'Другая позиция →' : 'Следующее задание →';
    $('legend-pool').hidden = !reveal(); $('legend-selected').hidden = learn || state.checked;
    $('selection-count').textContent = learn ? `Пул: ${p.pool.map(s => s.id).join(', ')}` : state.checked ? '✓ верно · + пропущено · − лишнее' : `Выбрано ${state.selected.size} из ${p.pool.length}`;
    $('round-kicker').textContent = learn ? 'НАБЛЮДАЙ ЗА ПУЛОМ' : state.checked ? (state.hintUsed ? 'ПРОВЕРКА С ПОДСКАЗКОЙ' : 'РЕЗУЛЬТАТ ПРОГНОЗА') : 'СНАЧАЛА ТВОЙ ВЫБОР';
    $('round-title').textContent = learn ? `${p.pool.length} из ${m.spawns.length}: где может появиться соперник` : state.checked ? (state.result.perfect ? 'Весь пул определён правильно' : `${state.result.hits.length} из ${state.result.total} точек верно`) : `Где появится соперник? Выбери ${p.pool.length} точки`;
    const description = learn ? 'Состав группы меняется вместе с твоей позицией. Каждая выделенная точка — допустимый вариант.' : state.checked ?
      [state.result.missed.length ? `Пропущены: ${state.result.missed.join(', ')}.` : '', state.result.extra.length ? `Лишние: ${state.result.extra.join(', ')}.` : '', state.result.perfect ? 'Ты верно определил набор возможных появлений.' : '', state.hintUsed ? 'Этот раунд сохранён отдельно от самостоятельных ответов.' : ''].filter(Boolean).join(' ') : 'Отмечай точки на схеме или кнопками ниже. Текущая позиция во время ответа не меняется.';
    $('round-description').textContent = description;
    $('single-result').hidden = !state.drawn;
    $('single-result').textContent = state.drawn ? `Учебный жребий: ${state.drawn}.` : '';
    $('stat-perfect').textContent = `${state.stats.perfect} / ${state.stats.rounds}`;
    $('stat-points').textContent = state.stats.possible ? Math.round(100 * state.stats.hits / state.stats.possible) + '%' : '—';
    $('hint-stat').textContent = `С подсказкой: ${state.stats.aided}. Статистика сохраняется в этом браузере.`;
    const focused = document.activeElement?.dataset?.spawn;
    $('spawn-buttons').replaceChildren(...m.spawns.map(s => {
      const button = document.createElement('button'); button.className = 'spawn-button'; const status = pointStatus(s.id, p);
      if (status !== 'other') button.classList.add('is-' + status);
      if (state.drawn === s.id) button.classList.add('is-drawn');
      const symbol = { correct:'✓ ',missed:'+ ',extra:'− ' }[status] || '';
      const id = document.createElement('span'); id.className = 'spawn-id'; id.textContent = symbol + s.id;
      const z = document.createElement('span'); z.className = 'spawn-z'; z.textContent = 'Z ' + s.origin[2];
      button.append(id, z); button.dataset.spawn = s.id;
      button.setAttribute('aria-pressed', String(state.selected.has(s.id))); button.setAttribute('aria-label', `${s.id}, высота ${s.origin[2]}${symbol ? ', ' + ({correct:'верно',missed:'пропущена',extra:'лишняя'}[status]) : ''}`);
      button.addEventListener('click', () => learn ? selectPosition(m.scenarios.findIndex(sc => sc.id === 'spawn-' + s.id)) : togglePoint(s.id));
      button.addEventListener('focus', () => { state.hover = s.id; draw(); }); button.addEventListener('blur', () => { state.hover = null; draw(); });
      return button;
    }));
    if (focused) $('spawn-buttons').querySelector(`[data-spawn="${focused}"]`)?.focus({preventScroll:true});
    $('ranking-details').hidden = !reveal();
    if (!reveal()) { $('ranking-details').open = false; $('ranking-body').replaceChildren(); }
    else $('ranking-body').replaceChildren(...p.ranked.map(s => {
      const tr = document.createElement('tr'); for (const text of [s.rank, s.id, Math.round(s.distance), s.inPool ? 'Да' : '—']) { const td = document.createElement('td'); td.textContent = text; tr.append(td); } return tr;
    }));
    $('map-tooltip').hidden = true; draw();
  }
  function draw() {
    const box = canvas.getBoundingClientRect(); if (!box.width || !box.height) return;
    const width = box.width, height = box.height, dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(width*dpr) || canvas.height !== Math.round(height*dpr)) { canvas.width = Math.round(width*dpr); canvas.height = Math.round(height*dpr); }
    ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,width,height);
    const m = map(), p = prediction();
    const positions = [...m.spawns,...m.items].map(s => s.origin);
    const bounds = [0,1].map(i => [Math.min(...positions.map(x => x[i]))-210,Math.max(...positions.map(x => x[i]))+210]);
    const padding = width < 500 ? 29 : 42;
    const scale = Math.min((width-2*padding)/(bounds[0][1]-bounds[0][0]),(height-2*padding)/(bounds[1][1]-bounds[1][0]));
    const ox = (width-(bounds[0][1]-bounds[0][0])*scale)/2, oy = (height-(bounds[1][1]-bounds[1][0])*scale)/2;
    const project = pos => [ox+(pos[0]-bounds[0][0])*scale,height-oy-(pos[1]-bounds[1][0])*scale];
    transform = { project, unproject: (x,y) => [bounds[0][0]+(x-ox)/scale,bounds[1][0]+(height-oy-y)/scale], width, height, bounds };
    ctx.strokeStyle = '#18252f'; ctx.lineWidth = .6;
    for (let x=Math.ceil(bounds[0][0]/256)*256;x<=bounds[0][1];x+=256) { const a=project([x,bounds[1][0]]),b=project([x,bounds[1][1]]);ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke(); }
    for (let y=Math.ceil(bounds[1][0]/256)*256;y<=bounds[1][1];y+=256) { const a=project([bounds[0][0],y]),b=project([bounds[0][1],y]);ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke(); }
    const zs=m.spawns.map(s=>s.origin[2]),minZ=Math.min(...zs)-40,maxZ=Math.max(...zs)+40;
    for(const triangle of m.floors){
      const z=triangle[0];
      const t=Math.max(0,Math.min(1,(z-minZ)/(maxZ-minZ||1)));
      ctx.fillStyle=`rgb(${Math.round(26+t*20)},${Math.round(40+t*25)},${Math.round(49+t*27)})`;
      ctx.strokeStyle='#52687922';ctx.lineWidth=.45;
      ctx.beginPath();for(let i=1;i<7;i+=2){const v=project([triangle[i],triangle[i+1]]);i===1?ctx.moveTo(...v):ctx.lineTo(...v)}ctx.closePath();ctx.fill();ctx.stroke();
    }
    const labels=m.spawns.map(s=>{const [x,y]=project(s.origin);return[x-11,y-11,22,22]});
    {const [x,y]=project(state.position);labels.push([x-17,y-17,34,34]);}
    function label(position,text,color){
      const [x,y]=project(position);ctx.font='11px "Segoe UI", sans-serif';const w=ctx.measureText(text).width+4;
      const alternatives=[[16,-10],[16,19],[-w-15,-10],[-w-15,19],[16,-27],[-w-15,36]];
      let chosen=alternatives.find(([dx,dy])=>x+dx>=3&&x+dx+w<width-3&&y+dy>13&&y+dy<height-8&&labels.every(b=>x+dx+w<b[0]||b[0]+b[2]<x+dx||y+dy<b[1]||b[1]+b[3]<y+dy-12));
      chosen=chosen||alternatives[0]; labels.push([x+chosen[0],y+chosen[1]-12,w,15]);
      ctx.lineWidth=3;ctx.strokeStyle='#0c131ae6';ctx.strokeText(text,x+chosen[0],y+chosen[1]);ctx.fillStyle=color;ctx.fillText(text,x+chosen[0],y+chosen[1]);
    }
    itemMarkers=[];
    for (const item of m.items) {
      const definition=itemDefinitions[item.classname];if(!definition)continue;
      const [x,y]=project(item.origin),major=['item_armor_body','item_health_mega'].includes(item.classname);
      const size=width<500?(major?25:21):(major?29:25);
      const image=itemIcons.get(definition.icon);
      labels.push([x-size/2-2,y-size/2-2,size+4,size+4]);
      if(image.complete&&image.naturalWidth){
        ctx.save();ctx.shadowColor='#04080d';ctx.shadowBlur=5;ctx.drawImage(image,x-size/2,y-size/2,size,size);ctx.restore();
      }
      itemMarkers.push({x,y,size,name:definition.name,z:item.origin[2]});
    }
    markers=[];
    for(const s of m.spawns){
      const [x,y]=project(s.origin),status=pointStatus(s.id,p);
      const colors={pool:'#ffd08c',correct:'#ffd08c',selected:'#83b7ff',missed:'#f1c578',extra:'#ff9297',other:'#7c8f9c'};
      const active=status!=='other',color=colors[status];
      const lo=Math.min(...zs),hi=Math.max(...zs);
      const radius=6+6*(hi===lo?0.5:(s.origin[2]-lo)/(hi-lo));
      ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fillStyle=active?color:'#344854';ctx.fill();ctx.lineWidth=active?1.6:1;ctx.strokeStyle=active?(['pool','correct'].includes(status)?'#ffe6b457':'#b4ffe757'):'#788c9980';ctx.stroke();
      if(state.drawn===s.id){ctx.beginPath();ctx.arc(x,y,radius+5,0,Math.PI*2);ctx.strokeStyle='#f1c578';ctx.lineWidth=2.4;ctx.stroke()}
      if(state.hover===s.id){ctx.beginPath();ctx.arc(x,y,radius+3,0,Math.PI*2);ctx.strokeStyle='#edf3f6';ctx.lineWidth=1;ctx.stroke()}
      label(s.origin,({correct:'✓ ',missed:'+ ',extra:'− '}[status]||'')+s.id,active?color:'#b1c1ca'); markers.push({id:s.id,x,y});
    }
    const [px,py]=project(state.position);
    ctx.beginPath();ctx.moveTo(px,py-13.5);ctx.lineTo(px+13.5,py);ctx.lineTo(px,py+13.5);ctx.lineTo(px-13.5,py);ctx.closePath();ctx.fillStyle='#71e4cf';ctx.fill();ctx.lineWidth=3;ctx.strokeStyle='#0b1015';ctx.stroke();
    label(state.position,'ТЫ','#71e4cf');
  }
  function pointerPosition(event){const r=canvas.getBoundingClientRect();return[event.clientX-r.left,event.clientY-r.top]}
  function hitAt(x,y){return markers.map(m=>({...m,d:Math.hypot(m.x-x,m.y-y)})).filter(m=>m.d<19).sort((a,b)=>a.d-b.d)[0]}
  canvas.addEventListener('click',event=>{
    if(!transform)return;const [x,y]=pointerPosition(event),hit=hitAt(x,y);
    if(state.mode==='predict'){if(hit)togglePoint(hit.id);return}
    if(hit){const index=map().scenarios.findIndex(s=>s.id==='spawn-'+hit.id);setScenario(index);return}
    const [px,py]=transform.unproject(x,y);state.position=[px,py,state.position[2]];state.custom=true;resetRound();render();
  });
  canvas.addEventListener('pointermove',event=>{
    const [x,y]=pointerPosition(event),hit=hitAt(x,y);
    const itemHit=!hit&&itemMarkers.find(item=>Math.abs(item.x-x)<item.size/2+3&&Math.abs(item.y-y)<item.size/2+3);
    state.hover=hit?.id||null;const tip=$('map-tooltip');tip.hidden=!hit&&!itemHit;
    if(hit){const s=map().spawns.find(s=>s.id===hit.id),entry=prediction().ranked.find(s=>s.id===hit.id);tip.textContent=`${hit.id} · высота ${s.origin[2]}`+(reveal()?` · ранг ${entry?.rank??'—'}, расстояние ${Math.round(entry?.distance??0)}`:'')}
    else if(itemHit){tip.textContent=`${itemHit.name} · высота ${itemHit.z}`}
    if(hit||itemHit){tip.style.left=Math.min(transform.width-220,Math.max(8,x+15))+'px';tip.style.top=Math.max(8,y-43)+'px'}
    if(!renderFrame)renderFrame=requestAnimationFrame(()=>{renderFrame=null;draw()});
  });
  canvas.addEventListener('pointerleave',()=>{state.hover=null;$('map-tooltip').hidden=true;draw()});
  $('map-select').addEventListener('change',()=>{state.map=$('map-select').value;populateMap();setScenario(0);save()});
  $('scenario-select').addEventListener('change',()=>selectPosition(Number($('scenario-select').value)));
  $('mode-learn').addEventListener('click',()=>setMode('learn'));$('mode-predict').addEventListener('click',()=>setMode('predict'));
  $('height-range').addEventListener('input',()=>{if(state.mode!=='learn')return;state.position[2]=Number($('height-range').value);state.custom=true;resetRound();render()});
  $('check-button').addEventListener('click',check);$('next-button').addEventListener('click',next);
  $('hint-button').addEventListener('click',()=>setHint(!state.hintToggle));
  document.addEventListener('keydown',event=>{
    if(event.target.matches('input,select,textarea'))return;
    if(event.code==='KeyH'&&!event.repeat){setHint(true,true);event.preventDefault()}
    if(event.code==='KeyN'&&!event.repeat){next();event.preventDefault()}
    if(state.mode==='learn'&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.code)){
      event.preventDefault();const amount=event.shiftKey?10:65;
      const axis=['ArrowLeft','ArrowRight'].includes(event.code)?0:1;
      state.position[axis]+=amount*(['ArrowLeft','ArrowDown'].includes(event.code)?-1:1);
      if(transform)state.position[axis]=Math.max(transform.bounds[axis][0]+20,Math.min(transform.bounds[axis][1]-20,state.position[axis]));
      state.custom=true;resetRound();render();
    }
  });
  document.addEventListener('keyup',event=>{if(event.code==='KeyH')setHint(false,true)});
  window.addEventListener('blur',()=>{state.hintHeld=false;render()});
  new ResizeObserver(draw).observe($('map-container'));
  state.stats=state.statsByMode.duel ||= blankStats();
  populateMapList();populateMap();setScenario(0);
  // Read-only state is useful for local verification and reproducing a training case.
  window.RespawnTrainer={snapshot:()=>({map:state.map,mode:state.mode,position:state.position.slice(),selected:[...state.selected],checked:state.checked,hintUsed:state.hintUsed,drawn:state.drawn,stats:{...state.stats},pool:prediction().pool.map(s=>s.id),markers:markers.map(m=>({...m}))})};
})();
