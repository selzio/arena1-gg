/* The next published stage on the Tournaments list and its detail page. */
(() => {
  "use strict";
  const STALE_AFTER=15*60;
  let countdown=null;
  const mobile=matchMedia("(max-width:700px)");
  const node=(tag,label,cls)=>{
    const x=document.createElement(tag);
    if(label!==null)x.textContent=label;
    x.className=cls;
    return x;
  };
  const countdownCopy = {
    ru: {label:"До старта", short:["дни","часы","мин","сек"], full:["дней","часов","минут","секунд"]},
    en: {label:"Starts in", short:["days","hrs","min","sec"], full:["days","hours","minutes","seconds"]}
  };
  function countdownNode(start, lang, getUpdatedAt) {
    const t=countdownCopy[lang];
    const timer=node("div",null,"ffa-countdown");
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
    countdown={timer,start,t,numbers,last:null,getUpdatedAt};
    tick();
    return timer;
  }
  function tick() {
    if(!countdown) return;
    const {timer,t,numbers,start,last,getUpdatedAt}=countdown, now=Date.now()/1000;
    const updatedAt=getUpdatedAt();
    if(now>=start || !Number.isFinite(updatedAt) || now-updatedAt>=STALE_AFTER) {
      countdown=null;
      timer.remove();
      return;
    }
    const left=Math.ceil(start-now);
    if(left===last) return;
    countdown.last=left;
    const parts=[Math.floor(left/86400),Math.floor(left/3600)%24,Math.floor(left/60)%60,left%60];
    parts.forEach((v,i)=>{
      const text=String(v).padStart(2,"0");
      if(mobile.matches && window.arena1WriteFlipDigits) window.arena1WriteFlipDigits(numbers[i],text);
      else if(numbers[i].childElementCount || numbers[i].textContent!==text) {
        numbers[i].textContent=text;
        delete numbers[i].dataset.value;
      }
    });
    timer.setAttribute("aria-label",t.label+": "+parts.map((v,i)=>v+" "+t.full[i]).join(", "));
  }
  const style=document.createElement("style");
  style.textContent="";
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
  document.head.append(style);
  window.setInterval(tick,1000);
  const reflow=()=>{if(countdown){countdown.last=null;tick();}};
  if(mobile.addEventListener)mobile.addEventListener("change",reflow);
  else mobile.addListener(reflow);
  window.arena1TournamentTimer={mount:countdownNode,clear:()=>{countdown=null}};
})();
