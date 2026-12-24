(() => {
  if (window.self !== window.top) return;
  const doc = document.documentElement;
  const body = document.body;
  const mode = body.dataset.arenaShell;
  if (!mode) return;
  const links = [
    ['/', 'Главная', 'Home', ['/']],
    ['/tournaments/', 'Турниры', 'Tournaments', ['/tournaments']],
    ['/skill/demos/', 'Демовьюер', 'Demo Viewer', ['/skill/demos', '/demo-viewer']],
    ['/skill/respawn-lab/', 'Респауны', 'Respawn Lab', ['/skill/respawn-lab', '/respawn-lab']],
    ['/skill/trainer/', 'Тайминги', 'Timing Trainer', ['/skill/trainer']]
  ];
  const current = location.pathname.replace(/\/+$/, '') || '/';
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const store = (key,value) => { try { localStorage.setItem(key,value); } catch {} };
  const explicitLang = current === '/tournaments' && new URLSearchParams(location.search).get('lang');
  let lang = explicitLang === 'en' || explicitLang === 'ru' ? explicitLang : read('arena1-lang') === 'en' ? 'en' : 'ru';
  // Older installs may still have a saved light preference. Normalize it before React loads.
  const keepDark = () => {
    if (doc.dataset.theme !== 'dark') doc.dataset.theme = 'dark';
  };
  store('arena1-theme', 'dark');
  keepDark();
  new MutationObserver(keepDark).observe(doc,{attributes:true,attributeFilter:['data-theme']});
  const make = (tag,className,label) => {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (label) el.textContent = label;
    return el;
  };
  const header = make('header','a1-menu');
  const bar = make('div','a1-menu-bar');
  const brand = make('a','a1-brand');
  const mark = make('img','a1-brand-mark');
  mark.alt = '';
  mark.width = 936;
  mark.height = 200;
  brand.append(mark);
  brand.href = '/';
  const controls = make('div','a1-controls');
  const langButtons = ['ru','en'].map(l => {
    const btn = make('button','',l.toUpperCase());
    btn.type = 'button';
    btn.lang = l;
    btn.onclick = () => { lang = l; store('arena1-lang',lang); render(); syncLang(); };
    return btn;
  });
  controls.append(...langButtons);
  bar.append(brand,controls);
  const nav = make('nav','a1-links');
  nav.id = 'a1-primary-links';
  const entries = links.map(([url,, ,matches]) => {
    const a = make('a','');
    a.href = url;
    if (matches.includes(current)) a.setAttribute('aria-current','page');
    nav.append(a);
    return a;
  });
  header.append(bar,nav);
  const mobile = matchMedia('(max-width:700px)');
  const revealCurrent = () => {
    const active = nav.querySelector('[aria-current="page"]');
    if (!mobile.matches || !active) return;
    const row = nav.getBoundingClientRect();
    const link = active.getBoundingClientRect();
    if (link.left < row.left + 8) nav.scrollLeft += link.left - row.left - 8;
    else if (link.right > row.right - 8) nav.scrollLeft += link.right - row.right + 8;
  };
  mobile.addEventListener('change', revealCurrent);
  window.addEventListener('resize', revealCurrent);
  const reactHeader = () => document.querySelector('#root > div > header');
  const syncLang = () => {
    const btn = Array.from(reactHeader()?.querySelectorAll('button') || []).find(b => b.textContent.trim().toLowerCase() === lang);
    if (btn) btn.click();
  };
  const render = () => {
    mark.setAttribute('src','/assets/arena1-unified/brand-dark-v1.svg');
    nav.setAttribute('aria-label',lang === 'ru' ? 'Главное меню' : 'Main menu');
    brand.setAttribute('aria-label',lang === 'ru' ? 'ARENA1 — главная' : 'ARENA1 — home');
    langButtons.forEach(b => b.setAttribute('aria-pressed',String(b.lang === lang)));
    entries.forEach((a,i) => a.textContent = links[i][lang === 'ru' ? 1 : 2]);
    requestAnimationFrame(revealCurrent);
    if (mode === 'tournaments') {
      doc.lang = lang;
      window.dispatchEvent(new CustomEvent('arena1:language', {detail: lang}));
    }
  };
  body.prepend(header);
  body.classList.add('a1-unified');
  render();
  const root = document.getElementById('root');
  if (root) {
    const observer = new MutationObserver(() => {
      if (!reactHeader()) return;
      observer.disconnect();
      syncLang();
    });
    if (reactHeader()) syncLang();
    else observer.observe(root,{childList:true,subtree:true});
  }
})();
