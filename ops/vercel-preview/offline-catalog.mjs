export function route(c, url, options, origin) {
  const p = new URL(url, origin).pathname;
  if (p.endsWith('/api/manifest')) return c.manifest;
  if (p.endsWith('/api/maps/prepare')) {
    const name = String(JSON.parse(options?.body || '{}').map || '').toLowerCase();
    if (!Object.hasOwn(c.maps,name)) throw new Error('This test copy supports only Almost Lost, Blood Run and 6plus.');
    return {state:'ready',files:[c.maps[name]]};
  }
  if (p.endsWith('/api/players/prepare')) {
    const models = JSON.parse(options?.body || '{}').models;
    if (!Array.isArray(models)) return {files:[]};
    return {files:[...new Set(models)].filter(n=>Object.hasOwn(c.players,n)).map(n=>c.players[n])};
  }
  return null;
}
