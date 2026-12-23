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
        if((quietMotion.matches && document.documentElement.dataset.arenaMotion!=="full")||document.hidden||!prev[i]) {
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
        window.setTimeout(finish,600);
      });
    }
    group.dataset.value=text;
  }
  window.arena1WriteFlipDigits=writeDigits;
})();
