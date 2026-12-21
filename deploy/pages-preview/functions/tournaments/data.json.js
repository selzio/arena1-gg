// Preview-only fixture: no Discord or Steam IDs, private profiles, or live results.
export function onRequestGet() {
  const now = Math.floor(Date.now() / 1000);
  const starts = Math.floor(now / 86400) * 86400 + 7 * 86400 + 15 * 3600;
  return Response.json({
    updated_at: now,
    events: [{
      id: 'preview-ffa',
      title: 'Тестовый этап · ARENA1 FFA',
      title_en: 'Preview stage · ARENA1 FFA',
      description: 'Демонстрационные данные. Регистрация в тестовой копии отключена.',
      description_en: 'Sample data. Registration is disabled in this preview.',
      phase: 'scheduled',
      starts,
      map: 'Almost Lost',
      players: [],
      groups: [],
      matches: [],
      results: []
    }]
  },{headers:{'Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow, noarchive'}});
}
