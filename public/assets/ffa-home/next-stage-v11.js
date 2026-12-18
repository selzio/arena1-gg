/* Latest public ARENA1 stage on the standalone FFA landing. */
(() => {
  "use strict";
  const PHASES = ["registration", "checkin", "groups", "final", "published", "scheduled", "live", "running"];
  const ACTIVE = ["live", "running", "groups", "final"];
  const STALE_AFTER = 15 * 60;
  const copy = {
    ru: {next:"Ближайший этап", current:"Текущий этап", later:"Следующий этап пока не объявлен.", unavailable:"Не удалось подтвердить актуальность расписания.", loading:"Проверяем расписание…", list:"Все этапы", details:"Участники и расписание", register:"Регистрация в Discord", checkinAction:"Подтвердить участие в Discord", noDate:"Дата уточняется", registration:"Регистрация открыта", checkin:"Идёт подтверждение участия", groups:"Групповой этап", final:"Финал", published:"Анонсирован", scheduled:"Запланирован", live:"Идёт", running:"Идёт"},
    en: {next:"Next stage", current:"Current stage", later:"The next stage hasn’t been announced yet.", unavailable:"Couldn’t verify the latest schedule.", loading:"Checking the schedule…", list:"All stages", details:"Players and schedule", register:"Register on Discord", checkinAction:"Check in on Discord", noDate:"Date to be announced", registration:"Registration open", checkin:"Check-in open", groups:"Group stage", final:"Final", published:"Announced", scheduled:"Scheduled", live:"Live", running:"Live"}
  };
  function validDate(v) { return typeof v==="number" && Number.isFinite(v) && v>0 && v<8.64e12; }
  function select(events, now) {
    const valid=events.filter(e=>e && typeof e.id==="string" && e.id.length>0 && typeof e.title==="string" && e.title.trim() && PHASES.includes(e.phase));
    return valid.find(e=>["live","running"].includes(e.phase))
      || valid.filter(e=>ACTIVE.includes(e.phase) && validDate(e.starts) && e.starts<=now).sort((a,b)=>b.starts-a.starts)[0]
      || valid.filter(e=>validDate(e.starts) && e.starts>=now).sort((a,b)=>a.starts-b.starts)[0]
      || valid.find(e=>!validDate(e.starts))
      || null;
  }
  let feed=null, fetched=false, section=null, signature="", pending=false;
  const node=(tag, label, cls)=>{
    const x=document.createElement(tag);
    if(label!==null) x.textContent=label;
    if(cls) x.className=cls;
    return x;
  };
  const link=(label,href,cls)=>{
    const a=node("a",label,cls);a.href=href;return a;
  };

const FFA_MAP_PREVIEWS = Object.freeze({
  almostlost: ["Almost Lost", "/assets/ffa-editorial/map-almost-lost-720-v1.webp"],
  campgrounds: ["Campgrounds", "/assets/ffa-editorial/map-campgrounds-720-v1.webp"],
  asylum: ["Asylum", "/assets/ffa-editorial/map-asylum-720-v1.webp"],
  bloodrun: ["Blood Run", "/assets/ffa-editorial/map-blood-run-720-v1.webp"]
});

function stageMapImage(stage, lang, className) {
  const explicit = [stage.map, stage.map_name].find(value => typeof value === "string" && value.trim());
  const key = explicit ? explicit.toLowerCase().trim().replace(/[\s_-]+/g, "") :
    !Object.hasOwn(stage, "map") && !Object.hasOwn(stage, "map_name") && stage.id === "f14bce14771e82b7" ? "almostlost" : "";
  const selected = Object.hasOwn(FFA_MAP_PREVIEWS, key) ? FFA_MAP_PREVIEWS[key] : null;
  if (!selected) return null;
  const [name, src] = selected;
  const image = document.createElement("img");
  image.className = className;
  image.alt = lang === "ru" ? `Скриншот карты ${name}` : `Screenshot of the ${name} map`;
  image.width = 320;
  image.height = 180;
  image.loading = "lazy";
  image.decoding = "async";
  image.addEventListener("error", () => image.remove(), {once:true});
  image.src = src;
  return image;
}

  function copyField(e,key,lang){const value=lang==="en"?e[key+"_en"]:null;return typeof value==="string"&&value.trim()?value:e[key];}
  let countdown = null;
  const countdownCopy = {
    ru: {label:"До старта ближайшего этапа", short:["дни","часы","мин","сек"], full:["дней","часов","минут","секунд"]},
    en: {label:"Next stage starts in", short:["days","hrs","min","sec"], full:["days","hours","minutes","seconds"]}
  };
  const quietMotion=window.matchMedia("(prefers-reduced-motion: reduce)");
  function flipFace(kind,value) {
    const half=node("span",null,"ffa-flip-half "+kind);
    const glyph=node("span",value,"ffa-flip-glyph");
    half.append(glyph);
    return {half,glyph};
  }
  function writeDigits(group, text) {
    if(group.dataset.value===text) return;
    const chars=Array.from(text), prev=Array.from(group.dataset.value??"");
    if(chars.length!==group.childElementCount) {
      group.replaceChildren(...chars.map(char=>{
        const tile=node("span",null,"ffa-flip-digit");
        tile.append(flipFace("ffa-flip-top",char).half,flipFace("ffa-flip-bottom",char).half);
        return tile;
      }));
    } else {
      chars.forEach((char,i)=>{
        if(char===prev[i]) return;
        const tile=group.children[i];
        for(const flap of tile.querySelectorAll(".ffa-flip-flap"))flap.remove();
        const top=tile.firstElementChild.firstElementChild;
        const bottom=tile.children[1].firstElementChild;
        top.textContent=char;
        if(quietMotion.matches||document.hidden||!prev[i]) {
          bottom.textContent=char;
          return;
        }
        bottom.textContent=prev[i];
        const falling=flipFace("ffa-flip-top ffa-flip-flap ffa-flip-out",prev[i]).half;
        const landing=flipFace("ffa-flip-bottom ffa-flip-flap ffa-flip-in",char).half;
        const finish=()=>{
          if(landing.parentElement!==tile) return;
          bottom.textContent=char;
          falling.remove();landing.remove();
        };
        landing.addEventListener("animationend",finish,{once:true});
        landing.addEventListener("animationcancel",finish,{once:true});
        tile.append(falling,landing);
      });
    }
    group.dataset.value=text;
  }
  function countdownNode(start, lang) {
    const t=countdownCopy[lang];
    const timer=node("div",null,"ffa-countdown ffa-home-countdown");
    timer.setAttribute("role","timer");
    timer.setAttribute("aria-live","off");
    timer.append(node("span",t.label,"ffa-countdown-label"));
    const row=node("span",null,"ffa-countdown-row");
    const numbers=t.short.map(unit=>{
      const item=node("span",null,"ffa-countdown-item");
      const number=node("span","","ffa-countdown-value");
      item.append(number,node("span",unit,"ffa-countdown-unit"));
      row.append(item);
      return number;
    });
    row.setAttribute("aria-hidden","true");
    timer.append(row);
    countdown={timer,start,t,numbers,last:null};
    return timer;
  }
  function tick() {
    if(!countdown) return;
    const {timer,t,numbers,start,last}=countdown, now=Date.now()/1000;
    if(now>=start || !feed || now-feed.updated_at>=STALE_AFTER) {
      countdown=null;
      timer.remove();
      render();
      refresh();
      return;
    }
    const left=Math.ceil(start-now);
    if(left===last) return;
    countdown.last=left;
    const parts=[Math.floor(left/86400),Math.floor(left/3600)%24,Math.floor(left/60)%60,left%60];
    parts.forEach((v,i)=>{
      const text=String(v).padStart(2,"0");
      writeDigits(numbers[i],text);
    });
    timer.setAttribute("aria-label",t.label+": "+parts.map((v,i)=>v+" "+t.full[i]).join(", "));
  }
  function render() {
    const hero=document.querySelector(".ffa-wrap .ffa-hero");
    if(!hero) return;
    const lang=document.documentElement.lang==="en"?"en":"ru", t=copy[lang], now=Date.now()/1000;
    const trustworthy=feed && validDate(feed.updated_at) && now-feed.updated_at<STALE_AFTER;
    const e=trustworthy?select(feed.events,now):null;
    const key=JSON.stringify([lang,fetched,!!trustworthy,e]);
    if(section?.isConnected && key===signature) return;
    if(!section?.isConnected) {
      section=node("section",null,"ffa-next-stage");
      section.setAttribute("aria-labelledby","ffa-next-title");
      hero.after(section);
    }
    signature=key;
    countdown?.timer.remove();
    countdown=null;
    hero.classList.toggle("ffa-stage-banner-ready",fetched);
    const label=e && ACTIVE.includes(e.phase) && (!validDate(e.starts)||e.starts<=now)?t.current:t.next;
    const text=node("div",null,"ffa-next-text");
    const heading=node("h2",label,"ffa-next-kicker");heading.id="ffa-next-title";
    text.append(heading);
    const actions=node("div",null,"ffa-next-actions");
    const url="/tournaments/?lang="+lang;
    if(e) {
      text.append(node("p",copyField(e,"title",lang),"ffa-next-name"));
      const display=validDate(e.starts)?new Intl.DateTimeFormat(lang,{dateStyle:"long",timeStyle:"short",timeZoneName:undefined}).format(new Date(e.starts*1000)):t.noDate;
      text.append(node("p",t[e.phase]+" · "+display,"ffa-next-meta"));
      if(!ACTIVE.includes(e.phase) && validDate(e.starts) && e.starts>now)
        section.before(countdownNode(e.starts,lang));
      const description=copyField(e,"description",lang);
      if(typeof description==="string" && description.trim()) text.append(node("p",description,"ffa-next-description"));
      if(["registration","checkin"].includes(e.phase) && typeof e.announcement_url==="string" && /^https:\/\/discord\.com\/channels\/\d+\/\d+\/\d+$/.test(e.announcement_url)) {
        actions.append(link(e.phase==="checkin"?t.checkinAction:t.register,e.announcement_url,"ffa-next-primary"));
      }
      actions.append(link(t.details,url+"&stage="+encodeURIComponent(e.id),"ffa-next-more"));
    } else {
      text.append(node("p",!fetched?t.loading:trustworthy?t.later:t.unavailable,"ffa-next-name"));
      actions.append(link(t.list,url,"ffa-next-more"));
    }
    const shot=e?stageMapImage(e,lang,"ffa-next-map"):null;
    section.classList.toggle("ffa-next-with-map",Boolean(shot));
    section.replaceChildren(...(shot?[shot,text,actions]:[text,actions]));
    tick();
  }
  async function refresh(){
    if(pending) return; pending=true;
    try {
      const res=await fetch("/tournaments/data.json",{cache:"no-store",headers:{Accept:"application/json"}});
      if(!res.ok) throw Error("feed");
      const replacement=await res.json();
      if(!Array.isArray(replacement?.events)) throw Error("events");
      feed=replacement;
    } catch { /* Keep the last snapshot only while still fresh. */ }
    finally {pending=false;fetched=true;render();}
  }
  const style=node("style",null);
  style.textContent=".ffa-stage-banner-ready .ffa-status{display:none}.ffa-next-stage{display:flex;align-items:center;justify-content:space-between;gap:1rem 2rem;margin:.35rem 0 1.2rem;padding:clamp(1rem,3vw,1.75rem);border:1px solid var(--a1-rule,#3c3937);border-left:3px solid var(--a1-accent,#ff785f);background:var(--a1-panel,#171717);color:var(--a1-text,#eee);overflow-wrap:anywhere}.ffa-next-text{min-width:0}.ffa-next-kicker{margin:0 0 .35rem;color:var(--a1-accent,#ff785f);font:700 .78rem/1.35 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.12em}.ffa-next-name{margin:0;font:800 clamp(1.25rem,4vw,2.05rem)/1.13 Xolonium,system-ui,sans-serif;color:var(--a1-heading,#fff)}.ffa-next-meta,.ffa-next-description{margin:.45rem 0 0;line-height:1.5}.ffa-next-meta{color:var(--a1-muted,#aaa)}.ffa-next-description{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;white-space:pre-line}.ffa-next-actions{display:flex;flex-wrap:wrap;align-items:center;gap:.7rem 1rem;flex:0 1 auto}.ffa-next-actions a{font-weight:700;line-height:1.35}.ffa-next-primary{display:inline-block;color:white!important;background:#464fc2;padding:.6rem .8rem;text-decoration:none}.ffa-next-more{color:var(--a1-accent,#ff785f)!important;text-underline-offset:.2em}@media(max-width:680px){.ffa-next-stage{align-items:flex-start;flex-direction:column}}";
  style.textContent += ".ffa-next-map{width:clamp(96px,17vw,182px);height:auto;aspect-ratio:16/9;object-fit:cover;flex:none;border-radius:.32rem}.ffa-next-with-map .ffa-next-text{flex:1;min-width:0}@media(max-width:680px){.ffa-next-with-map{display:grid;grid-template-columns:92px minmax(0,1fr);align-items:start;gap:.7rem}.ffa-next-map{width:92px}.ffa-next-with-map .ffa-next-actions{grid-column:1/-1}}";
  style.textContent += `
    .ffa-countdown{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .75rem;width:fit-content;max-width:100%;margin:.75rem 0 .55rem;padding:.42rem .68rem .42rem .55rem;background:#0002}
    html[data-theme="light"] .ffa-countdown{background:#0001}
    .ffa-countdown-label,.ffa-countdown-unit{font:700 .64rem/1.25 ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase}
    .ffa-countdown-label{color:var(--a1-accent,#ff785f)}
    .ffa-countdown-unit{color:var(--a1-muted,#aaa)}
    .ffa-countdown-row{display:flex;gap:clamp(.42rem,1.4vw,.8rem)}
    .ffa-countdown-item{display:flex;align-items:baseline;gap:.22rem;white-space:nowrap}
    .ffa-countdown-value{font:700 clamp(.9rem,2.4vw,1.15rem)/1.05 Xolonium,system-ui,sans-serif;font-variant-numeric:tabular-nums;font-feature-settings:"tnum";color:var(--a1-heading,#fff)}
  `;
  style.textContent += `
    .ffa-wrap > .ffa-home-countdown{display:grid;justify-items:center;gap:clamp(.45rem,1vw,.72rem);width:100%;margin:clamp(17px,2.2vw,29px) 0 0;padding:clamp(.55rem,1.35vw,1rem) 0 .25rem;box-sizing:border-box;background:none;text-align:center}
    .ffa-wrap > .ffa-home-countdown{
      width:min(100%,40rem);
      margin-inline:auto;
      padding:clamp(.8rem,2vw,1.25rem) clamp(.5rem,2.25vw,1.5rem) clamp(.85rem,2.3vw,1.4rem);
      --rivet:radial-gradient(circle at center,#181613 0 16%,#9a8872a3 19%,#716352 27%,#24201c 45%,transparent 53%);
      background:
        var(--rivet) 5px 5px/14px 14px no-repeat,
        var(--rivet) calc(100% - 5px) 5px/14px 14px no-repeat,
        var(--rivet) 5px calc(100% - 5px)/14px 14px no-repeat,
        var(--rivet) calc(100% - 5px) calc(100% - 5px)/14px 14px no-repeat,
        repeating-linear-gradient(174deg,transparent 0 3px,#eecda704 4px,transparent 5px 8px),
        radial-gradient(ellipse at 18% 0,#84674738,transparent 52%),
        linear-gradient(175deg,#302b25,#201d1a 48%,#191715);
      border:1px solid #595045;
      border-radius:3px;
      box-shadow:inset 0 1px 1px #ddbd9229,inset 0 -1px 0 #050403,0 9px 20px #0007;
    }
    html[data-theme="light"] .ffa-wrap > .ffa-home-countdown{background-color:#292420}
    html[data-theme="light"] .ffa-home-countdown :is(.ffa-countdown-label,.ffa-countdown-unit){color:#e7d7c4}
    @media (forced-colors:active){.ffa-wrap > .ffa-home-countdown{background:Canvas;border-color:CanvasText;box-shadow:none}}
    .ffa-home-countdown .ffa-countdown-label{color:var(--a1-muted,#d1bda3);font-size:clamp(.66rem,1.35vw,.84rem);letter-spacing:.12em}
    .ffa-home-countdown .ffa-countdown-row{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:clamp(.5rem,2vw,1.7rem);width:min(100%,35rem)}
    .ffa-home-countdown .ffa-countdown-item{display:grid;justify-items:center;gap:.45rem}
    .ffa-home-countdown .ffa-countdown-value{display:flex;gap:clamp(2px,.6vw,5px);font-size:clamp(1.36rem,4.9vw,2.95rem);letter-spacing:-.035em;color:#faf4e8;line-height:1}
    .ffa-home-countdown .ffa-countdown-unit{font-size:clamp(.58rem,1.3vw,.72rem)}
    .ffa-flip-digit{position:relative;display:block;width:.98em;height:1.28em;perspective:5em;border-radius:.13em;box-shadow:0 2px 6px #0007;background:#211e1c}
    .ffa-flip-digit::after{content:"";position:absolute;z-index:6;top:50%;inset-inline:-1px;height:1px;background:#0f0c0a;box-shadow:0 1px 0 #f4dec41c;pointer-events:none}
    .ffa-flip-half{position:absolute;inset-inline:0;height:50%;overflow:hidden;backface-visibility:hidden;display:block;border:1px solid #fff1;box-sizing:border-box}
    .ffa-flip-top{top:0;border-radius:.13em .13em 0 0;border-bottom:0;background:linear-gradient(#38322c,#282421);transform-origin:50% 100%}
    .ffa-flip-bottom{bottom:0;border-radius:0 0 .13em .13em;border-top:0;background:linear-gradient(#211e1b,#342d27);transform-origin:50% 0}
    .ffa-flip-glyph{position:absolute;inset-inline:0;height:1.28em;display:grid;place-items:center;text-shadow:0 1px 1px #090705ce}
    .ffa-flip-top .ffa-flip-glyph{top:-1px}
    .ffa-flip-bottom .ffa-flip-glyph{bottom:-1px}
    .ffa-flip-out{z-index:4;animation:ffa-hinge-down .24s ease-in both}
    .ffa-flip-in{z-index:5;animation:ffa-hinge-land .24s .24s ease-out both}
    @keyframes ffa-hinge-down{from{transform:rotateX(0deg)}to{transform:rotateX(-90deg);filter:brightness(.55)}}
    @keyframes ffa-hinge-land{from{transform:rotateX(90deg);filter:brightness(.55)}to{transform:rotateX(0deg)}}
    @media(prefers-reduced-motion:reduce){.ffa-flip-flap{animation:none;display:none}}
    @media(forced-colors:active){.ffa-flip-half{background:Canvas;color:CanvasText;border-color:CanvasText}.ffa-flip-glyph{text-shadow:none}}
  `;
  document.head.append(style);
  const root=document.getElementById("root");
  if(root) new MutationObserver(render).observe(root,{childList:true,subtree:true});
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
  render();refresh();window.setInterval(refresh,60000);window.setInterval(tick,1000);
})();
