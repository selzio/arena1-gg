(() => {
  'use strict';
  const doc = document.documentElement;
  const nav = document.querySelector('.a1-menu .a1-links');
  if (!nav) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const mobile = matchMedia('(max-width: 700px)');
  const key = 'arena1-mobile-motion';
  let enabled = false;
  try { enabled = localStorage.getItem(key) === 'full'; } catch {}
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'a1-motion-toggle';
  function sync() {
    const active = reduce.matches && mobile.matches;
    button.hidden = !active;
    if (active && enabled) doc.dataset.arenaMotion = 'full';
    else delete doc.dataset.arenaMotion;
    button.textContent = doc.lang === 'en' ? 'Dust and clock animation' : 'Пыль и анимация часов';
    button.setAttribute('aria-pressed', String(enabled));
  }
  button.addEventListener('click', () => {
    enabled = !enabled;
    try { localStorage.setItem(key, enabled ? 'full' : 'system'); } catch {}
    sync();
  });
  for (const query of [reduce, mobile]) {
    if (query.addEventListener) query.addEventListener('change', sync);
    else query.addListener(sync);
  }
  new MutationObserver(sync).observe(doc,{attributes:true,attributeFilter:['lang']});
  window.addEventListener('pageshow', () => {
    try { enabled = localStorage.getItem(key) === 'full'; } catch {}
    sync();
  });
  nav.append(button);
  sync();
})();
