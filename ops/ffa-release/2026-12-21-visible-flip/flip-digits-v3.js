(() => {
  "use strict";
  const quietMotion=window.matchMedia("(prefers-reduced-motion: reduce)");
  const node=(tag, text, cls)=>{
    const el=document.createElement(tag);
    el.className=cls;
    if(text!==null) el.textContent=text;
    return el;
  };
  function flipFace(kind,value) {
    const half=node("span",null,"ffa-flip-half "+kind);
    const glyph=node("span",value,"ffa-flip-glyph");
    half.append(glyph);
    return {half,glyph};
  }
  function writeDigits(group, text) {
    if(group.dataset.value===text) return;
    const chars=Array.from(text), prev=Array.from(group.dataset.value??"");
    if(chars.length!==group.childElementCount || !group.firstElementChild?.classList.contains("ffa-flip-digit")) {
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
        // Drive the hinge visibly frame by frame, independently of CSS animation timing.
        const started=performance.now();
        const turn=now=>{
          if(landing.parentElement!==tile) return;
          if(quietMotion.matches || document.hidden) { finish(); return; }
          const phase=Math.min(1,(now-started)/680);
          if(phase<.5) {
            const fall=phase*2;
            falling.style.transform="rotateX("+(-90*fall)+"deg)";
            falling.style.filter="brightness("+(1-.46*fall)+")";
          } else {
            falling.hidden=true;
            landing.style.visibility="visible";
            const land=(phase-.5)*2;
            landing.style.transform="rotateX("+(90*(1-land))+"deg)";
            landing.style.filter="brightness("+(1-.42*(1-land))+")";
          }
          if(phase===1) finish();
          else requestAnimationFrame(turn);
        };
        landing.style.visibility="hidden";
        tile.append(falling,landing);
        requestAnimationFrame(turn);
        window.setTimeout(finish,760);
      });
    }
    group.dataset.value=text;
  }
  const forms = {
    ru: [["день","дня","дней"],["час","часа","часов"],["минута","минуты","минут"],["секунда","секунды","секунд"]],
    en: [["day","days"],["hour","hours"],["minute","minutes"],["second","seconds"]]
  };
  const plurals = {ru: new Intl.PluralRules("ru"), en: new Intl.PluralRules("en")};
  const format = (parts, lang) => parts.map((n,i) => {
    const category = plurals[lang].select(n);
    return n + " " + forms[lang][i][category==="one"?0:category==="few"||lang==="en"?1:2];
  }).join(", ");
  const schedule = tick => {
    let timeout;
    function sync() {
      window.clearTimeout(timeout);
      tick();
      // Match the wall-clock second on both pages, rather than each page's load time.
      timeout = window.setTimeout(sync, 1016-Date.now()%1000);
    }
    window.addEventListener("pageshow",sync);
    document.addEventListener("visibilitychange",()=>{if(!document.hidden) sync();});
    sync();
  };
  window.arena1FlipClock={writeDigits,format,schedule};
})();
