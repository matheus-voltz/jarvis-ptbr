// Modo demonstração: simula o Jarvis para o orbe funcionar sozinho no navegador.
(() => {
  const CYCLE = [
    { orb: 'idle', dur: 2500 },
    { orb: 'listening', dur: 2500 },
    { orb: 'listening', dur: 1500, user: 'Jarvis, o que tenho na agenda hoje?' },
    { orb: 'processing', dur: 1800, user: 'Jarvis, o que tenho na agenda hoje?' },
    { orb: 'speaking', dur: 7000, user: 'Jarvis, o que tenho na agenda hoje?',
      reply: 'Senhor, hoje o senhor tem reunião às dez horas, almoço ao meio-dia e um lembrete para ligar pro João às quatro da tarde.' },
    { orb: 'idle', dur: 2500 },
    { orb: 'listening', dur: 1500, user: 'Toca uma música pra mim' },
    { orb: 'processing', dur: 1200, user: 'Toca uma música pra mim', task: 'executing', label: 'Spotify' },
    { orb: 'speaking', dur: 3500, user: 'Toca uma música pra mim', task: 'done', label: 'Spotify',
      reply: 'Pronto, senhor. Tocando sua playlist favorita.' },
  ];
  const total = CYCLE.reduce((a, s) => a + s.dur, 0);
  const t0 = performance.now();
  let paused = false;
  const LOGS = [
    ['voice', '🗣 Ouvi: "Jarvis, o que tenho na agenda hoje?"'], ['llm', 'Modelo respondeu em 1,2 s'],
    ['tts', 'Falando com a voz Piper (pt-BR)'], ['memory', 'Lembrou: reunião às 10h'],
    ['voice', '🗣 Ouvi: "Toca uma música pra mim"'], ['jarvis', 'Ferramenta: tocar música (Spotify)'],
    ['tts', 'Falando com a voz Piper (pt-BR)'], ['state', 'Ouvindo de novo'],
  ];
  function state() {
    let t = (performance.now() - t0) % total, i = 0;
    while (t > CYCLE[i].dur) { t -= CYCLE[i].dur; i++; }
    const s = CYCLE[i], p = t / s.dur;
    const lvl = s.orb === 'speaking' ? 0.35 + 0.35 * Math.abs(Math.sin(t / 90)) * (0.6 + 0.4 * Math.sin(t / 470)) : null;
    return { orb: paused ? 'idle' : s.orb, level: lvl, progress: s.orb === 'speaking' ? Math.min(1, p * 1.15) : null,
             mic: { paused, applied: paused }, task: s.task || null, task_label: s.label || null,
             subtitle: paused ? {} : { user: s.user || null, reply: s.reply || null } };
  }
  const json = (o) => Promise.resolve(new Response(JSON.stringify(o), { headers: { 'Content-Type': 'application/json' } }));
  const realFetch = window.fetch.bind(window);
  window.fetch = (url, opts) => {
    const u = String(url);
    if (u.endsWith('/state')) return json(state());
    if (u.endsWith('/mic')) { try { paused = JSON.parse(opts.body).paused; } catch (_) {} return json({ ok: true }); }
    if (u.endsWith('/system')) { const mem = 52 + 6 * Math.sin(performance.now() / 4000);
      return json({ cpu: 18 + 10 * Math.random(), mem, mem_used_gb: (mem * 0.16).toFixed(1), mem_total_gb: 16 }); }
    if (u.endsWith('/logs')) { const n = Math.floor((performance.now() - t0) / 2500) % LOGS.length;
      return json({ mtime: Date.now() / 1000, lines: LOGS.slice(0, n + 1).map(([tag, text]) => ({ tag, text })) }); }
    if (u.endsWith('/memory')) return json({ items: [
      { kind: 'lembrou', text: 'Reunião às 10h' }, { kind: 'guardou', text: 'Prefere ser chamado de senhor' },
      { kind: 'aprendeu', text: 'Gosta de música enquanto trabalha' } ] });
    return realFetch(url, opts);
  };
})();
