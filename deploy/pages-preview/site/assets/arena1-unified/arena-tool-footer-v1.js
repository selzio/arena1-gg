(() => {
  if (window.self !== window.top || document.querySelector(".arena-tool-footer")) return;
  const title = {
    ru: ["Независимый чемпионат сообщества Quake Live.", "Турнир", "Правила", "Как проходит жеребьёвка", "Как участвовать", "Инструменты ARENA1", "Демовьюер", "Respawn Lab", "Тренажёр таймингов", "Связь и партнёрство", "Общий Discord"],
    en: ["An independent Quake Live community championship.", "Tournament", "Rules", "How the group draw works", "How to take part", "ARENA1 tools", "Demo Viewer", "Respawn Lab", "Timing Trainer", "Contact and partnerships", "Community Discord"]
  };
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
  const link=(text,href)=>{const a=el("a",text);a.href=href;return a;};
  const footer=el("footer","","arena-tool-footer");
  function lang() { const active=document.querySelector('.a1-menu button[aria-pressed="true"]'); return (active?.lang ?? document.documentElement.lang)==="en"?"en":"ru"; }
  let previous;
  function render(){
    const code=lang();if(code===previous)return;previous=code;const t=title[code];
    const brand=el("div","","arena-tool-footer-group"), a=link("","/"), im=el("img");
    im.src="/assets/arena1-unified/brand-dark-v1.svg";im.alt="ARENA1";im.width=936;im.height=200;a.append(im);brand.append(a,el("p",t[0]));
    const group=(name,entries)=>{const g=el("div","","arena-tool-footer-group");g.append(el("h2",name),...entries.map(([label,url])=>link(label,url)));return g;};
    footer.lang=code;
    footer.replaceChildren(brand,group(t[1],[[t[2],"/#format"],[t[3],"/#draw"],[t[4],"/#participate"]]),group(t[5],[[t[6],"/demo-viewer/"],[t[7],"/skill/respawn-lab"],[t[8],"/skill/trainer"]]),group(t[9],[[t[10],"https://discord.gg/fGrjNUSkx"]]));
  }
  render();document.body.append(footer);
  const menu=document.querySelector(".a1-menu");
  if(menu)new MutationObserver(render).observe(menu,{subtree:true,attributes:true,attributeFilter:["aria-pressed"]});
})();
