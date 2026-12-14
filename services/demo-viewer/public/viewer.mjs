import { parseCfg, safePath, normalizeHudEntries, hudReferences } from './hud.mjs';
import { unzipSync } from './vendor/fflate.mjs';
import { ResourceCache } from './resource-cache.mjs';
import { createLibraryUI } from './library-ui.mjs';
import { PlaybackEndTracker } from './playback-end.mjs';
import { visualSettings, visualCommands, fovCommands, visualsFromCfg } from './visual-settings.mjs?v=5f37563e77bca7c0';
import { createSettingsSession } from './settings-session.mjs';
import { createScreenAwake } from './screen-awake.mjs';
import { createAudioUnlock, createFullscreen, brightnessValue } from './player-platform.mjs';

const $ = id => document.getElementById(id);
const BASE = '/demo-viewer';
if (new URLSearchParams(location.search).get('embed') === '1') {
  document.querySelector('.heading').hidden = true;
}
const decoder = new TextDecoder();
let engine, starting = false, busy = false, demoFile, profileFiles = [], customCommands = [];
let xray = true, lastState = {}, lastPoll = 0, loadedResources = new Set(), pendingFailure = false;
let reportedProfile = false;
const endTracker = new PlaybackEndTracker();
const screenAwake = createScreenAwake();
window.addEventListener('pagehide',()=>screenAwake.release());
let savedVisuals = {};
try {savedVisuals = JSON.parse(localStorage.getItem('arena1-visual-settings') || '{}') || {};} catch {}
let visuals = visualSettings(savedVisuals), visualRestart = 0;
let currentLibraryId = null, pendingResume = 0, lastPositionSave = 0;
const demoLibrary = createLibraryUI(openDemo);
const originalHudFiles = new Map();
const session = crypto.randomUUID();
const logs = [];
const controls = ['pause','back','forward','seek','speed','volume','frag-prev','frag-next'];

function log(text) {
  logs.push(String(text));
  if (logs.length > 1000) logs.shift();
  $('log').textContent = logs.join('\n');
  const plain = String(text).replace(/\x1b\[[0-9;]*m/g, '');
  const ended=endTracker.signal(plain);
  if (ended) {
    $('screen').classList.remove('demo-playing');
    queueMicrotask(()=>showDemoEnd(ended));
  }
  if (!pendingFailure && /Com_Error\(\):|Hunk_Alloc failed|Z_Malloc.*failed/i.test(plain)) {
    error(`Engine error: ${plain}`);
  }
}
function error(text) {
  pendingFailure = true;
  screenAwake.update(false);$('screen').classList.remove('demo-playing');
  $('message').textContent = String(text);
  $('message').hidden = false;
  $('loading').hidden = true;
  busy = false;
  controls.forEach(id => $(id).disabled = true);
  log(text);
}
function status(text, percent = null) {
  $('loading').hidden = false;
  $('status').textContent = 'Loading';
  if (percent === null) $('progress').removeAttribute('value');
  else $('progress').value = percent;
}
async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = `Server error: ${response.status}`;
    try { message = (await response.json()).message || message; } catch {}
    throw new Error(message);
  }
  return response.json();
}
const resourceCache = new ResourceCache({report: log});
function writeFile(module, path, data) {
  module.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')));
  module.FS.writeFile(path, data);
}
async function loadResource(module, file, label) {
  if (loadedResources.has(file.src)) return false;
  const bytes = await resourceCache.read(file.src, {size: file.size, label, progress: status});
  writeFile(module, file.dst, bytes);
  loadedResources.add(file.src);
  return true;
}
const knownPlayers = new Set();
async function ensurePlayers(model, head) {
  const names = [...new Set([model, head].map(n => n.replace(/^\*/, '').replace(/^heads\//, '').split('/')[0].toLowerCase())
    .filter(n => /^[a-z0-9_-]{1,64}$/.test(n) && !knownPlayers.has(n)))];
  if (!names.length) return 0;
  const wasBusy = busy; busy = true;
  try {
    const {files} = await request(`${BASE}/api/players/prepare`, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({models: names})
    });
    let changed = false;
    for (const file of files) changed = await loadResource(engine, file, 'player models') || changed;
    names.forEach(n => knownPlayers.add(n));
    return changed ? 1 : 0;
  } finally { busy = wasBusy; }
}
async function ensureMap(name, workshops) {
  busy = true;
  status(`Checking map ${name}`);
  let job = await request(`${BASE}/api/maps/prepare`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({map: name, workshops})
  });
  const deadline = Date.now() + 300000;
  while (job.state !== 'ready') {
    if (job.state === 'error') throw new Error(job.message);
    if (Date.now() > deadline) throw new Error('Map preparation took more than five minutes. Try opening the demo again.');
    status(`${job.message} · ${name}`);
    await new Promise(resolve => setTimeout(resolve, 600));
    job = await request(`${BASE}/api/jobs/${job.id}`);
  }
  let changed = false;
  for (const file of job.files) changed = await loadResource(engine, file, `Map ${name}`) || changed;
  status('Starting demo');
  setTimeout(() => { busy = false; }, 250);
  return changed ? 1 : 0;
}
function command(text) {
  if (!engine || busy || starting) return;
  engine.ccall('arena_command', null, ['string'], [text]);
}
let standaloneCfg = [];
let cfgName = '', hudName = '';
let lastFragTarget = null, fragJumpPending = false, pendingFragTarget = null;
function refreshProfileLabel() {
  $('profile-name').textContent = cfgName || hudName ? 'Custom profile' : 'Default';
  $('profile-description').textContent = [cfgName, hudName].filter(Boolean).join(' · ') || 'Quake Live · stock HUD';
  $('profile-badge').textContent = cfgName || hudName ? 'SELECTED' : 'ACTIVE';
  $('reset-hud').hidden = !cfgName && !hudName;
}
function profileSettings() {
  // Only the imported HUD bundle should override the selected HUD path.
  return [...customCommands, ...standaloneCfg];
}
function profileCommand() {
  return ['exec default.cfg', 'exec arena-viewer.cfg', ...profileSettings().map(c => `seta ${c.name} "${c.value}"`),
    `set cg_wh ${xray ? 4 : 0}`, 'set cg_fxThreads 0', 'set cg_freecam 0',
    'set s_sdlCapture 0', 'set s_alCapture 0', 'set cl_voip 0',
    'set s_mixahead 0.25', 'set s_mixPreStep 0.05', 'set s_useTimescale 0', 'set s_forceScale 0', 'set com_maxfps 60', visualCommands(visuals)].join('\n');
}
function mountCustom(module) {
  for (const [name, data] of profileFiles) {
    const path = `/baseq3/${name}`;
    if (!originalHudFiles.has(path)) originalHudFiles.set(path,
      module.FS.analyzePath(path).exists ? module.FS.readFile(path).slice() : null);
    writeFile(module, path, data);
  }
  writeFile(module, '/baseq3/visitor-profile.cfg', new TextEncoder().encode(profileCommand()));
}
function restoreHudFiles() {
  if (!engine) return;
  for (const [path, data] of originalHudFiles) {
    if (data === null) { try { engine.FS.unlink(path); } catch {} }
    else writeFile(engine, path, data);
  }
  originalHudFiles.clear();
}
async function openDemo(file, options = {}) {
  if (!file || starting || busy) return;
  if (!/\.dm_(68|73|90|91)$/i.test(file.name)) return error('Choose a Quake Live / Quake III demo in a supported format.');
  if (file.size > 256 * 1024**2) return error('The demo exceeds 256 MB.');
  if (file.size < 12) return error('The demo file is empty or corrupt.');
  if (!$('settings').hidden && !settings(false)) return;
  $('message').hidden = true; pendingFailure = false;
  endTracker.reset(); lastState = {}; visualRestart=0; lastFragTarget=null;
  pendingFragTarget=options.fragTarget ?? null; fragJumpPending=pendingFragTarget!==null;
  $('demo-ended').hidden = true; $('screen').classList.remove('demo-ended','demo-playing');screenAwake.update(false);
  $('empty').hidden = true; controls.forEach(id => $(id).disabled = true);
  $('filename').textContent = file.name;
  demoFile = file;
  currentLibraryId = options.libraryId || null; pendingResume = options.resumeMs || 0;
  reportedProfile = false;
  starting = true;
  status('Preparing player');
  try {
    const bytes = options.reuseDemo === true && engine ? null : new Uint8Array(await file.arrayBuffer());
    const extension = file.name.match(/\.dm_\d+$/i)[0].toLowerCase();
    const filename = `visitor${extension}`;
    if (engine) {
      // Disconnect first, then replace the old file while no demo handle is open.
      if (bytes) {
        engine.ccall('arena_command', null, ['string'], ['disconnect']);
        await new Promise(resolve => setTimeout(resolve, 150));
        writeFile(engine, `/baseq3/demos/${filename}`, bytes);
      }
      // For the same file, 'demo' performs its own disconnect without
      // throwing a console disconnect error in the web bridge.
      mountCustom(engine);
      engine.ccall('arena_command', null, ['string'], [`set cl_freezeDemo 0\nset timescale 1\nexec visitor-profile.cfg\ndemo ${filename}`]);
    } else {
      const manifest = await request(`${BASE}/api/manifest`);
      if (!manifest.engineReady) throw new Error('The browser player build is not installed on the server yet.');
      const factory = (await import(`./engine/arena-wolfcam_opengl2.js?v=${manifest.engineVersion}`)).default;
      engine = await factory({
        canvas: $('canvas'),
        arguments: ['+set','fs_basepath','/','+set','fs_homepath','/',
          '+set','fs_homestatepath','/','+set','com_basegame','baseq3',
          '+set','net_enabled','0','+set','sv_pure','0',
          // Demo playback never needs an input device. Set before sound initialization.
          '+set','s_sdlCapture','0','+set','s_alCapture','0','+set','cl_voip','0',
          // Give Safari's main-thread SDL audio callback more headroom during effects.
          '+set','s_sdlDevSamps','4096',
          '+set','com_hunkMegs','512','+set','com_zoneMegs','128',
          '+set','r_picmip',String(visuals.picmip),'+set','r_vertexLight',visuals.vertexLight ? '1' : '0',
          '+set','r_mode','-1','+set','r_customwidth','1280','+set','r_customheight','720',
          '+set','r_fullscreen','0','+set','cl_downloadWorkshops','0',
          '+exec','visitor-profile.cfg','+demo',filename],
        locateFile: name => `${BASE}/engine/${name}?v=${manifest.engineVersion}`,
        print: log, printErr: text => {
          log(text);
          if (/program exited \(with status: [1-9]|Aborted\(/.test(String(text))) error(`Engine error: ${text}`);
        },
        onAbort: text => error(`Player stopped: ${text}`),
        arenaError: error,
        arenaEnsureMap: ensureMap,
        arenaEnsurePlayers: ensurePlayers,
        preRun: [module => {
          // Set the instance before C calls the asynchronous resource callback.
          engine = module;
          module.addRunDependency('arena-files');
          (async () => {
            try {
              for (const resource of manifest.files) await loadResource(module, resource, 'shared files');
              for (const resource of await request(manifest.profile)) await loadResource(module, resource, 'default HUD');
              writeFile(module, `/baseq3/demos/${filename}`, bytes);
              mountCustom(module);
            } catch (err) { error(err.message); throw err; }
            finally { module.removeRunDependency('arena-files'); }
          })();
        }]
      });
    }
    if (bytes && !pendingFailure && !currentLibraryId) {
      const row = await demoLibrary.save(file, bytes, options.origin);
      currentLibraryId = row?.id || null;
    }
    log(`Opened locally: ${file.name} (${file.size} bytes). Session ${session}`);
  } catch (err) { error(err.message); }
  finally { starting = false; }
}

async function importHud(files) {
  if (!files.length || busy || starting) return;
  try {
    let entries = [];
    for (const file of files) {
      if (file.size > 32 * 1024**2) throw new Error('The HUD bundle exceeds 32 MB.');
      const data = new Uint8Array(await file.arrayBuffer());
      if (/\.zip$/i.test(file.name)) {
        let expanded = 0;
        const unpacked = unzipSync(data, { filter: info => {
          expanded += info.originalSize;
          if (expanded > 64 * 1024**2) throw new Error('The extracted HUD exceeds 64 MB.');
          return !info.name.endsWith('/');
        }});
        entries.push(...Object.entries(unpacked));
      } else entries.push([file.name, data]);
    }
    entries = normalizeHudEntries(entries);
    if (entries.length > 512) throw new Error('The HUD bundle contains more than 512 files.');
    const commands = [], ignored = [], staged = [];
    for (const [name, data] of entries) {
      safePath(name);
      if (/\.cfg$/i.test(name) && !/^ui\//i.test(name) && !/loadMenu\s*\{/i.test(decoder.decode(data))) {
        const result = parseCfg(decoder.decode(data));
        commands.push(...result.applied); ignored.push(...result.ignored);
      } else if (/\.(menu|cfg|h|ttf|otf|tga|jpg|jpeg|png)$/i.test(name)) {
        if (/\.(menu|cfg)$/i.test(name) && /\b(?:onOpen|onClose|onESC|action|run)\s*\{/i.test(decoder.decode(data)))
          throw new Error('This HUD contains executable menu actions. Importing this version is not supported yet.');
        staged.push([name, data]);
      } else ignored.push(name);
    }
    const menuFiles = staged.filter(([name]) => name.endsWith('.menu'));
    if (menuFiles.length && !commands.some(c => c.name.toLowerCase() === 'cg_hudfiles')) {
      const menuCfg = staged.find(([name]) => name.endsWith('.cfg'));
      if (menuCfg) commands.push({name: 'cg_hudFiles', value: menuCfg[0]});
      else {
        staged.push(['ui/visitor.cfg', new TextEncoder().encode(`{ loadMenu { ${menuFiles.map(([name]) => `"${name}"`).join(' ')} } }`)]);
        commands.push({name:'cg_hudFiles',value:'ui/visitor.cfg'});
      }
    }
    const missing = [];
    const names = new Set(staged.map(([name]) => name.toLowerCase()));
    for (const [name, data] of staged.filter(([name]) => /\.(cfg|menu)$/i.test(name))) {
      for (const ref of hudReferences(decoder.decode(data))) {
        if (/\.(menu|ttf|otf)$/i.test(ref) && !names.has(ref.toLowerCase()) &&
            !(engine && engine.FS.analyzePath('/baseq3/'+ref).exists) && !/^(fonts|wcfonts)\//i.test(ref)) missing.push(`${name} → ${ref}`);
      }
    }
    if (missing.length) throw new Error(`Missing HUD files:\n${missing.join('\n')}`);
    if (!staged.length && !commands.length) throw new Error('No supported settings or HUD files found.');
    const resetPrevious = customCommands.map(c => `reset ${c.name}`).join('\n');
    restoreHudFiles();
    profileFiles = staged; customCommands = commands;
    if (engine) {
      mountCustom(engine);
      command(resetPrevious + '\nexec visitor-profile.cfg\nloadhud');
    }
    hudName=files.map(f => f.name).join(', ');
    refreshProfileLabel();
    $('hud-report').hidden = false;
    $('hud-report-content').textContent = `Settings: ${commands.length}. Files: ${staged.length}. Skipped: ${ignored.length}.` + (ignored.length ? `\n${ignored.slice(0,30).join('\n')}` : '');
    $('hud-report-content').style.whiteSpace = 'pre-wrap';
    $('message').hidden = true;
  } catch (err) {
    $('message').textContent = `Profile import: ${err.message}`; $('message').hidden = false;
  } finally { $('hud').value = ''; }
}

for (const id of ['demo','demo-next','demo-ended-file']) $(id).addEventListener('change', event => {
  const file=event.target.files[0]; event.target.value=''; openDemo(file);
});
$('demo-replay').addEventListener('click',()=>{
  if (demoFile) openDemo(demoFile,{libraryId:currentLibraryId,resumeMs:0});
});
$('demo-ended-library').addEventListener('click',()=>{
  if ($('library-panel').hidden) $('library-toggle').click();
});
$('screen').addEventListener('dragover', event => { event.preventDefault(); $('screen').classList.add('drag'); });
$('screen').addEventListener('dragleave', () => $('screen').classList.remove('drag'));
$('screen').addEventListener('drop', event => { event.preventDefault(); $('screen').classList.remove('drag'); openDemo(event.dataTransfer.files[0]); });
$('hud').addEventListener('change', event => importHud([...event.target.files]));
$('cfg').addEventListener('change', async event => {
  const file=event.target.files[0];
  event.target.value='';
  if (!file || busy || starting) return;
  try {
    if (!/\.cfg$/i.test(file.name) || file.size > 1024*1024) throw Error('Choose a .cfg file up to 1 MB.');
    const parsed=parseCfg(await file.text());
    if (busy || starting) throw Error('Wait for playback to finish loading and retry the import.');
    const allowed=parsed.applied.filter(c=>c.name.toLowerCase()!=='cg_hudfiles');
    if (!allowed.length) throw Error('No supported visual settings found.');
    const reset=standaloneCfg.map(c=>`reset ${c.name}`).join('\n');
    standaloneCfg=allowed; cfgName=file.name;
    const next=visualsFromCfg(visuals,allowed);
    const restart=next.picmip!==visuals.picmip || next.vertexLight!==visuals.vertexLight;
    visuals=next;beginSettings();
    if (engine) {
      mountCustom(engine);
      command(reset+'\nexec visitor-profile.cfg\nloadhud'+(restart && lastState.active?'\nvid_restart':''));
    }
    refreshProfileLabel();
    $('message').hidden=true;
    $('hud-report').hidden=false;
    const skipped=[...parsed.ignored,...parsed.applied.filter(c=>c.name.toLowerCase()==='cg_hudfiles').map(c=>c.name+' (use Import HUD)')];
    $('hud-report-content').textContent=`CFG settings: ${allowed.length}. Skipped: ${skipped.length}.`+
       (skipped.length ? '\n'+skipped.slice(0,30).join('\n') : '');
    $('hud-report-content').style.whiteSpace='pre-wrap';
  } catch (err) {
    $('message').textContent=`CFG import: ${err.message}`; $('message').hidden=false;
  }
});
$('reset-hud').addEventListener('click', () => {
  const resetPrevious = profileSettings().map(c => `reset ${c.name}`).join('\n');
  restoreHudFiles();
  profileFiles = []; customCommands = []; standaloneCfg=[]; cfgName=''; hudName='';
  refreshProfileLabel(); $('hud-report').hidden = true;
  if (engine) mountCustom(engine);
  command(resetPrevious + '\n' + profileCommand() + '\nloadhud');
});
$('xray').addEventListener('click', () => {
  xray = !xray; $('xray').classList.toggle('on', xray); $('xray').setAttribute('aria-checked', xray);
  command(`set cg_wh ${xray ? 4 : 0}`);
});
$('pause').addEventListener('click', togglePause);
$('speed').addEventListener('change', event => command(`timescale ${Number(event.target.value)}`));
let previousVolume=Number($('volume').value) || 60;
function updateAudioState() {
  const running=audio.state()==='running';
  const active=Boolean(lastState.active && !pendingFailure);
  $('audio-unlock').hidden=!active || running || Number($('volume').value)===0;
  $('sound-toggle').classList.toggle('sound-blocked',active && !running);
  const label=!running ? 'Enable sound' : Number($('volume').value)===0 ? 'Unmute' : 'Mute';
  $('sound-toggle').setAttribute('aria-label',label);$('sound-toggle').title=label;
}
const audio=createAudioUnlock({getEngine:()=>engine,onState:()=>updateAudioState()});
// Do not await unlock before requesting fullscreen: Safari needs the original gesture.
$('screen').addEventListener('pointerdown',event=>{
  screenAwake.retry();
  // The sound button decides between unlock and mute on click; do not change
  // its state in pointerdown first, or the first tap could immediately mute.
  if (event.target?.closest?.('#sound-toggle, #audio-unlock')) return;
  audio.unlock().catch(log);
},{capture:true});
$('audio-unlock').addEventListener('click',()=>{audio.unlock().catch(log);});
$('sound-toggle').addEventListener('click',()=>{
  if (audio.state()!=='running') {audio.unlock().catch(log);return;}
  const volume=Number($('volume').value);
  if (volume>0) {previousVolume=volume;$('volume').value='0';}
  else $('volume').value=String(previousVolume);
  command(`s_volume ${Number($('volume').value)/100}`);updateAudioState();
});
$('volume').addEventListener('input',event=>{
  audio.unlock().catch(log);command(`s_volume ${Number(event.target.value)/100}`);updateAudioState();
});
function applyBrightness(value) {
  const level=brightnessValue(value);$('brightness').value=String(level);
  $('brightness-value').textContent=`${level}%`; $('canvas').style.filter=`brightness(${level/100})`;
}
let storedBrightness=135;
try {storedBrightness=localStorage.getItem('arena1-brightness') || 135;} catch {}
let committedBrightness=brightnessValue(storedBrightness);
function readSettings() {
  return {visuals:visualSettings({picmip:$('picmip').value,models:$('player-models').value,
    fov:$('fov-number').value,vertexLight:$('vertex-light').checked}),brightness:brightnessValue($('brightness').value)};
}
function settingsDirty() {
  const draft=readSettings();
  return JSON.stringify(draft.visuals)!==JSON.stringify(visuals) || draft.brightness!==committedBrightness;
}
function updateSettingsStatus() {
  const dirty=settingsDirty();$('settings-status').textContent=visualRestart ? 'Applying…' : dirty && (starting || busy) ? 'Loading… changes pending' : dirty ? 'Unsaved changes' : 'Up to date';
  $('apply-visuals').parentElement.classList.toggle('dirty',dirty);
  $('apply-visuals').disabled=!dirty || starting || busy || Boolean(visualRestart);
}
function beginSettings() {
  $('picmip').value=$('picmip-value').textContent=String(visuals.picmip);
  $('player-models').value=visuals.models;$('vertex-light').checked=visuals.vertexLight;
  $('fov').value=$('fov-number').value=String(visuals.fov);applyBrightness(committedBrightness);updateSettingsStatus();
}
function saveVisuals() {
  try {localStorage.setItem('arena1-visual-settings',JSON.stringify(visuals));localStorage.setItem('arena1-brightness',String(committedBrightness));} catch {}
  if(engine) writeFile(engine,'/baseq3/visitor-profile.cfg',new TextEncoder().encode(profileCommand()));
}
function applySettings({engineApply=true}={}) {
  if(!settingsDirty()) return true;
  if(engineApply && (starting || busy || visualRestart)) {$('settings-status').textContent='Wait for loading to finish';return false;}
  const next=readSettings();
  const changed=JSON.stringify(next.visuals)!==JSON.stringify(visuals);
  const restart=next.visuals.picmip!==visuals.picmip || next.visuals.vertexLight!==visuals.vertexLight || next.visuals.models!==visuals.models;
  visuals=next.visuals;committedBrightness=next.brightness;applyBrightness(committedBrightness);saveVisuals();
  if(engine && changed && engineApply) {
    if(restart && lastState.active) {
      visualRestart=Date.now();status('Loading');controls.forEach(id=>$(id).disabled=true);
    }
    engine.ccall('arena_command',null,['string'],[restart ? visualCommands(visuals)+'\nvid_restart' : fovCommands(visuals)]);
  }
  updateSettingsStatus();return true;
}
const settingsSession=createSettingsSession({begin:beginSettings,commit:()=>applySettings(),show:open=>{
  $('settings').hidden=!open;$('settings-toggle').setAttribute('aria-expanded',String(open));
  $('screen').classList.toggle('settings-open',open);showControls();
  (open ? $('settings-close') : $('screen')).focus({preventScroll:true});
}});
beginSettings();
$('brightness').addEventListener('input',event=>{applyBrightness(event.target.value);updateSettingsStatus();});
$('fov').addEventListener('input',event=>{$('fov-number').value=event.target.value;updateSettingsStatus();});
$('fov-number').addEventListener('input',updateSettingsStatus);
$('fov-number').addEventListener('change',event=>{
  $('fov').value=$('fov-number').value=String(visualSettings({fov:event.target.value}).fov);updateSettingsStatus();
});
$('picmip').addEventListener('input',event=>{$('picmip-value').textContent=event.target.value;updateSettingsStatus();});
for(const id of ['player-models','vertex-light']) $(id).addEventListener('change',updateSettingsStatus);
$('apply-visuals').addEventListener('click',()=>settings(false));
$('library-toggle').addEventListener('click',()=>settings(false));
function seek(ms) {
  lastFragTarget=null;
  const target = Math.max(lastState.start, Math.min(ms, lastState.end - 1));
  command(`seek ${(target - lastState.start) / 1000}`);
}
function stepFrag(direction) {
  if (!lastState.active || busy || starting || fragJumpPending || typeof engine?._arena_frag_after!=='function') return;
  const state=JSON.parse(engine.ccall('arena_state','string',[],[]));
  const time=state.paused && lastFragTarget!==null ? lastFragTarget : state.time;
  const target=engine.ccall('arena_frag_after','number',['number','number'],[time,direction]);
  if (target<0) return;
  // The browser port can fail during a native backwards seek. Re-open the
  // cached demo, and then seek forward from its start instead.
  if (target<=state.time) {
    void openDemo(demoFile,{libraryId:currentLibraryId,fragTarget:target,reuseDemo:true});
    return;
  }
  lastFragTarget=target;
  fragJumpPending=true;
  command(`set cl_freezeDemo 0\nseekservertime ${target}\nset cl_freezeDemo 1`);
  setTimeout(()=>{fragJumpPending=false;},250);
}
$('frag-prev').addEventListener('click',()=>stepFrag(-1));
$('frag-next').addEventListener('click',()=>stepFrag(1));
$('back').addEventListener('click', () => skip(-10));
$('forward').addEventListener('click', () => skip(10));
$('seek').addEventListener('change', event => seek(lastState.start + (lastState.end-lastState.start) * Number(event.target.value) / 1000));
const fullscreenController=createFullscreen({screen:$('screen'),onChange:active=>{
  $('fullscreen').setAttribute('aria-label',active ? 'Exit fullscreen' : 'Fullscreen');
  $('fullscreen').title=active ? 'Exit fullscreen (F)' : 'Fullscreen (F)';
  $('fullscreen').setAttribute('aria-pressed',String(active));
}});
function fullscreen() { return fullscreenController.toggle().catch(log); }
$('fullscreen').addEventListener('click', fullscreen);
function settings(open) {
  clearTimeout(clickTimer);lastTap={time:0,side:0};
  if(open) {settingsSession.open();return true;}
  return settingsSession.close();
}
$('settings-toggle').addEventListener('click', () => settings($('settings').hidden));
$('settings-close').addEventListener('click', () => settings(false));
let feedbackTimer, clickTimer, idleTimer, lastTap = {time:0, side:0};
function showControls() {
  $('screen').classList.remove('idle');
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    if (lastState.active && !lastState.paused && $('settings').hidden) $('screen').classList.add('idle');
  }, 2500);
}
function skip(seconds) {
  lastFragTarget=null;
  if (!lastState.active || busy) return;
  command(`${seconds < 0 ? 'rewind' : 'fastforward'} ${Math.abs(seconds)}`);
  $('seek-feedback').textContent = `${seconds > 0 ? '+' : '−'}${Math.abs(seconds)} seconds`;
  $('seek-feedback').classList.toggle('left', seconds < 0);
  $('seek-feedback').hidden = false;
  clearTimeout(feedbackTimer);
  feedbackTimer = setTimeout(() => $('seek-feedback').hidden = true, 650);
  showControls();
}
function togglePause() {
  lastFragTarget=null;
  if (lastState.active) command('pause');
  showControls();
}
$('screen').addEventListener('pointermove', showControls);
$('screen').addEventListener('focusin', showControls);
$('gestures').addEventListener('click', event => {
  if (!$('settings').hidden) {settings(false);showControls();return;}
  if (!lastState.active) return;
  $('screen').focus({preventScroll:true});
  showControls();
  const bounds = $('gestures').getBoundingClientRect();
  const side = (event.clientX - bounds.left) / bounds.width < .35 ? -1 :
    (event.clientX - bounds.left) / bounds.width > .65 ? 1 : 0;
  const now = Date.now();
  clearTimeout(clickTimer);
  if (now - lastTap.time < 300 && side === lastTap.side) {
    if (side) skip(side * 10);
    else fullscreen();
    lastTap = {time:0,side:0};
  } else {
    lastTap = {time:now,side};
    clickTimer = setTimeout(togglePause, 300);
  }
});
window.addEventListener('keydown', event => {
  if(event.key==='Escape') {
    event.preventDefault();event.stopImmediatePropagation();
    if(!$('settings').hidden) settings(false);
    else if(!$('library-panel').hidden) $('library-close').click();
    else if($('fullscreen').getAttribute('aria-pressed')==='true') fullscreen();
    return;
  }
  if (!lastState.active || event.altKey || event.ctrlKey || event.metaKey) return;
  if (/^(INPUT|SELECT|TEXTAREA)$/.test(event.target?.tagName)) return;
  const key = event.key.toLowerCase();
  if (!$('library-panel').hidden) { if (key === 'escape') $('library-close').click(); return; }
  const actions = {arrowleft:()=>skip(-5),arrowright:()=>skip(5),j:()=>skip(-10),l:()=>skip(10),
    ' ':togglePause,k:togglePause,f:fullscreen,escape:()=>settings(false)};
  if (!actions[key]) return;
  event.preventDefault(); event.stopImmediatePropagation(); actions[key]();
}, true);
window.addEventListener('keyup',event=>{if(event.key==='Escape')event.stopImmediatePropagation();},true);
function showDemoEnd(result) {
  applySettings({engineApply:false});settingsSession.dismiss();
  visualRestart=0;busy=false;lastState={...lastState,active:0};screenAwake.update(false);
  $('screen').classList.remove('demo-playing');
  $('loading').hidden=true; $('empty').hidden=true; $('audio-unlock').hidden=true;
  $('settings').hidden=true; $('screen').classList.remove('settings-open','idle');
  $('settings-toggle').setAttribute('aria-expanded','false');
  $('demo-ended-title').textContent=result.completed ? 'Demo finished' : 'Playback stopped';
  $('demo-ended-name').textContent=demoFile?.name || '';
  $('demo-ended').hidden=false; $('screen').classList.add('demo-ended');
  controls.forEach(id=>$(id).disabled=true);
  if (result.completed) {
    $('seek').value='1000';
    $('time').textContent=`${clock(result.duration)} / ${clock(result.duration)}`;
    if (currentLibraryId) demoLibrary.position(currentLibraryId,0);
  }
  showControls(); $('demo-replay').focus({preventScroll:true});
}
const clock = ms => { const s = Math.max(0,Math.floor(ms/1000)); return `${Math.floor(s/60).toString().padStart(2,'0')}:${(s%60).toString().padStart(2,'0')}`; };
setInterval(() => {
  updateSettingsStatus();
  if(endTracker.ended) {screenAwake.update(false);return;}
  if (!engine || starting || busy || pendingFailure) return;
  try {
    const state = JSON.parse(engine.ccall('arena_state', 'string', [], []));
    if (visualRestart) {
      if (!state.active) {
        $('screen').classList.remove('demo-playing');screenAwake.update(false);
        if (Date.now()-visualRestart>30000) {visualRestart=0;error('Could not apply player settings. Open the demo again.');}
        return;
      }
      visualRestart=0;$('apply-visuals').disabled=false;
    }
    const ended=endTracker.observe(state);
    lastState = state;
    $('screen').classList.toggle('demo-playing',Boolean(state.active));
    screenAwake.update(Boolean(state.active && !state.paused));
    if (ended) {showDemoEnd(ended);return;}
    updateAudioState();
    if (state.active && pendingFragTarget !== null) {
      const target=pendingFragTarget;
      pendingFragTarget=null;
      lastFragTarget=target;
      if (target > state.time) command(`set cl_freezeDemo 0\nseekservertime ${target}\nset cl_freezeDemo 1`);
      else command('set cl_freezeDemo 1');
      setTimeout(()=>{fragJumpPending=false;},250);
      return;
    }
    if (state.active && pendingResume > 0) {
      const offset = Math.min(pendingResume, Math.max(0,state.end-state.start-1000));
      pendingResume = 0; if (offset > 0) command(`fastforward ${offset / 1000}`);
    }
    if (state.active && currentLibraryId && Date.now() - lastPositionSave > 5000) {
      lastPositionSave = Date.now(); demoLibrary.position(currentLibraryId, state.time-state.start);
    }
    if (state.active && !pendingFailure) {
      if (!reportedProfile) {
        reportedProfile = true;
        command('cg_hudFiles\ncg_lagometer\ncg_drawSpeed\ncg_drawCrosshair\ncg_crosshairAlpha');
      }
      $('empty').hidden = true; $('loading').hidden = true;
      controls.forEach(id => $(id).disabled = false);
      const fragTime=state.paused && lastFragTarget!==null ? lastFragTarget : state.time;
      for (const [id,direction] of [['frag-prev',-1],['frag-next',1]]) {
        $(id).hidden=typeof engine?._arena_frag_after!=='function';
        $(id).disabled=fragJumpPending || $(id).hidden ||
          engine.ccall('arena_frag_after','number',['number','number'],[fragTime,direction])<0;
      }
      $('pause').dataset.paused=String(Boolean(state.paused));
      const playbackLabel=state.paused ? 'Play' : 'Pause';
      $('pause').setAttribute('aria-label',playbackLabel);
      $('pause').title=`${playbackLabel} (Space)`;
      $('screen').classList.toggle('paused', !!state.paused);
      $('speed').value = String(state.speed);
      $('time').textContent = `${clock(state.time-state.start)} / ${clock(state.end-state.start)}`;
      if (document.activeElement !== $('seek')) $('seek').value = (state.time-state.start)/Math.max(1,state.end-state.start)*1000;
    }
  } catch (err) { if (Date.now()-lastPoll > 5000) { log(err.message); lastPoll = Date.now(); } }
}, 250);
