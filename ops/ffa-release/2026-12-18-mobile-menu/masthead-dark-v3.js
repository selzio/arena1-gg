(() => {
  if (window.self !== window.top) return;
  const doc = document.documentElement;
  const body = document.body;
  const mode = body.dataset.arenaShell;
  if (!mode) return;
  const links = [
    ['/', 'Главная', 'Home', ['/']],
    ['/tournaments/', 'Турниры', 'Tournaments', ['/tournaments']],
    ['/skill/demos', 'Демовьюер', 'Demo Viewer', ['/skill/demos', '/demo-viewer']],
    ['/skill/respawn-lab', 'Респауны', 'Respawn Lab', ['/skill/respawn-lab', '/respawn-lab']],
    ['/skill/trainer', 'Тайминги', 'Timing Trainer', ['/skill/trainer']]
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
  const toggle = make('button','a1-menu-toggle');
  toggle.type = 'button';
  toggle.setAttribute('aria-controls','a1-primary-links');
  toggle.setAttribute('aria-expanded','false');
  const icon = make('span','a1-menu-icon');
  icon.setAttribute('aria-hidden','true');
  icon.append(make('i',''),make('i',''),make('i',''));
  toggle.append(icon);
  controls.append(toggle);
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
  const backdrop = make('div','a1-menu-backdrop');
  backdrop.setAttribute('aria-hidden','true');
  backdrop.addEventListener('click',() => {
    toggle.focus();
    setOpen(false);
  });
  header.append(bar,nav,backdrop);
  header.classList.add('a1-has-menu-toggle');
  const mobile = matchMedia('(max-width:700px)');
  const expanded = () => toggle.getAttribute('aria-expanded') === 'true';
  const setOpen = value => toggle.setAttribute('aria-expanded',String(value && mobile.matches));
  toggle.addEventListener('click',() => {
    if (!expanded()) toggle.focus({preventScroll:true});
    setOpen(!expanded());
  });
  nav.addEventListener('click',event => {
    if (event.target.closest('a') && expanded()) {
      toggle.focus();
      setOpen(false);
    }
  });
  document.addEventListener('pointerdown',event => {
    if (expanded() && !header.contains(event.target)) setOpen(false);
  });
  window.addEventListener('keydown',event => {
    if (event.key !== 'Escape' || !expanded()) return;
    if (header.contains(document.activeElement)) toggle.focus();
    setOpen(false);
  },{capture:true});
  window.addEventListener('pageshow',event => { if (event.persisted) setOpen(false); });
  mobile.addEventListener('change',() => {
    if (mobile.matches && nav.contains(document.activeElement)) toggle.focus();
    setOpen(false);
  });
  const reactHeader = () => document.querySelector('#root > div > header');
  const syncLang = () => {
    const btn = Array.from(reactHeader()?.querySelectorAll('button') || []).find(b => b.textContent.trim().toLowerCase() === lang);
    if (btn) btn.click();
  };
  const render = () => {
    mark.setAttribute('src','/assets/arena1-unified/brand-dark-v1.svg');
    toggle.setAttribute('aria-label',lang === 'ru' ? 'Меню' : 'Menu');
    nav.setAttribute('aria-label',lang === 'ru' ? 'Главное меню' : 'Main menu');
    brand.setAttribute('aria-label',lang === 'ru' ? 'ARENA1 — главная' : 'ARENA1 — home');
    langButtons.forEach(b => b.setAttribute('aria-pressed',String(b.lang === lang)));
    entries.forEach((a,i) => a.textContent = links[i][lang === 'ru' ? 1 : 2]);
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
