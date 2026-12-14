'use strict';
/* Vorschau im Online-Design-Tool: die echte Launcher-Oberflaeche (app.js) mit erfundenen Beispieldaten
   statt des Python-Teils. Es wird nichts installiert, nichts geladen und nichts gespeichert. */
(() => {
  // --- Beispielbilder: kleine Landschaften, alle hier gezeichnet -------------------------------
  const SKIES = [['#2b1a3d', '#e0673c', '#ffd08a'], ['#0d2436', '#1f7a8c', '#bfe3d0'], ['#1a1326', '#7a3b69', '#f2a65a'],
    ['#10261c', '#3d7a4a', '#e8d68a'], ['#1d1a2f', '#3f5aa8', '#a9c9ff'], ['#2a120e', '#a63d2f', '#f7b267'],
    ['#0f1c2e', '#48639c', '#f0c6b0'], ['#221a12', '#8a6a3a', '#f3e2b3']];
  function art(seed, w = 800, h = 450) {
    let s = seed * 9301 + 49297;
    const rnd = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
    const [dark, mid, light] = SKIES[seed % SKIES.length];
    const ridge = (base, amp, steps) => {
      let d = `M0 ${h}V${(base * h).toFixed(0)}`;
      for (let i = 1; i <= steps; i++) d += `L${(i * w / steps).toFixed(0)} ${((base + (rnd() - .5) * amp) * h).toFixed(0)}`;
      return `${d}V${h}Z`;
    };
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" preserveAspectRatio="xMidYMid slice">
      <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${dark}"/><stop offset=".55" stop-color="${mid}"/><stop offset="1" stop-color="${light}"/></linearGradient></defs>
      <rect width="${w}" height="${h}" fill="url(#g)"/><circle cx="${(.2 + rnd() * .6) * w}" cy="${(.3 + rnd() * .2) * h}" r="${Math.min(w, h) * (.06 + rnd() * .07)}" fill="${light}" opacity=".9"/>
      <path d="${ridge(.62, .3, 9)}" fill="${mid}" opacity=".75"/><path d="${ridge(.74, .26, 12)}" fill="${dark}" opacity=".72"/><path d="${ridge(.88, .14, 16)}" fill="${dark}"/></svg>`;
    return `data:image/svg+xml,${encodeURIComponent(svg)}`;
  }

  // --- Beispieldaten (Spiele, Assets und Projekte sind erfunden) ---------------------------------
  const now = Date.now() / 1000, HOUR = 3600, DAY = 86400;
  const game = (n, title, developer, extra = {}) => ({ appName: `game${n}`, kind: 'game', title, developer, image: art(n, 600, 800), installed: false, version: '1.4.2', path: `D:\\Games\\${title}`, ...extra });
  const engine = (v, extra = {}) => ({ appName: `UE_${v}`, kind: 'engine', title: `Unreal Engine ${v}`, installed: true, version: `${v}.1-0`, path: `D:\\Unreal\\UE_${v}`, image: null, plugins: [], ...extra });
  const library = { updated: now - 12 * 60, items: [
    game(1, 'Copper Skies', 'Lanternfield', { installed: true }), game(2, 'Frostline Harbor', 'Nine Pines', { installed: true, updateAvailable: true }),
    game(3, 'Emberwood', 'Moth & Co.', { installed: true }), game(4, 'Tidebreaker', 'Saltworks'), game(5, 'Northern Relay', 'Nine Pines'),
    game(6, 'The Quiet Orbit', 'Parsec Yard'), game(7, 'Saffron Road', 'Lanternfield'), game(8, 'Glasshouse', 'Oddment'),
    engine('5.7', { plugins: ['Map Tools'] }), engine('5.6', { updateAvailable: true }), engine('4.27'),
    { appName: 'kit1', kind: 'tool', title: 'Emberwood Mod Kit', installed: true, version: '2.8.0', path: 'E:\\DevKits\\Emberwood', image: art(11) },
  ] };
  const project = (n, name, eng, age, thumb = true) => ({ uproject: `D:\\Projects\\${name}\\${name}.uproject`, displayName: name, name, engineLabel: `UE ${eng}`, association: eng,
    dir: `D:\\Projects\\${name}`, lastOpened: now - age, created: now - 90 * DAY, modified: now - age, hasThumb: thumb, canOpen: true, art: n });
  const projects = [project(21, 'CanyonTest', '5.7', 3 * HOUR), project(22, 'HarborTown', '5.6', 2 * DAY), project(23, 'Prototype', '5.7', 6 * DAY, false), project(24, 'OldForest', '4.27', 40 * DAY)];
  const asset = (n, title, seller, type, cat, engines, extra = {}) => ({ assetId: `a${n}`, title, seller, type, categories: [cat], engines: engines.map((e) => `UE_${e}`),
    image: art(n + 30), downloadable: true, versions: [{ artifactId: `v${n}`, downloadable: true, engines: [] }], kind: 'ASSET_PACK', ...extra });
  const fab = { updated: now - 2 * HOUR, epicCached: [], items: [
    asset(1, 'Canyon Rocks Vol. 2', 'Stonecut', '3D', 'Environments', ['5.4', '5.5', '5.6', '5.7']), asset(2, 'Harbor Props', 'Nine Pines', '3D', 'Props', ['5.5', '5.6']),
    asset(3, 'Weather Toolkit', 'Cloudworks', 'Plugin', 'Tools', ['5.6', '5.7'], { kind: 'CODE_PLUGIN' }), asset(4, 'Pine Forest', 'Stonecut', '3D', 'Environments', ['5.3', '5.4', '5.5']),
    asset(5, 'Market Stalls', 'Oddment', '3D', 'Props', ['4.27', '5.4']), asset(6, 'Cave Ambience', 'Low Tide Audio', 'Audio', 'Ambience', ['5.7']),
    asset(7, 'Rusty Machines', 'Saltworks', '3D', 'Props', ['5.6', '5.7']), asset(8, 'Alpine Village', 'Stonecut', '3D', 'Environments', ['5.5', '5.6', '5.7'])] };
  const free = { items: [1, 2, 3].map((n) => ({ title: ['Desert Ruins', 'Wooden Bridges', 'Sci-Fi Doors'][n - 1], seller: ['Stonecut', 'Oddment', 'Parsec Yard'][n - 1],
    image: art(n + 50), url: 'https://www.fab.com/', price: [39.99, 14.99, 24.99][n - 1], currency: 'USD', until: new Date(Date.now() + 6 * DAY * 1000).toISOString(), owned: n === 2 })) };
  const recent = [['game3', 0.5 * HOUR], ['UE_5.7', 3 * HOUR], ['kit1', DAY]].map(([id, age]) => {
    const i = library.items.find((x) => x.appName === id);
    return { appName: id, title: i.title, image: i.kind === 'game' ? art(9, 1600, 900) : i.image, time: now - age };
  });
  const job = (id, title, label, status, extra) => ({ id, appName: `job${id}`, title, label, status, action: 'install', message: '', progress: 0, speed: 0, eta: '', downloadedMb: 0, downloadMb: 0, ...extra });
  const jobs = [
    job(1, 'Emberwood Mod Kit', 'Update', 'done', { doneSummary: { files: 1840, downloadedMb: 3120, writtenMb: 7200, seconds: 260 }, message: 'Done.' }),
    job(2, 'Glasshouse', 'Installation', 'failed', { message: 'Connection lost. Nothing is broken – just try again.' }),
    job(3, 'Harbor Props', 'Fab', 'paused', { progress: 24, downloadedMb: 310, downloadMb: 1290, message: 'Paused.' }),
    job(4, 'Tidebreaker', 'Installation', 'running', { progress: 63, speed: 118.4, eta: '02:41', downloadedMb: 12800, downloadMb: 20300, writtenMb: 18200, writeSpeed: 160, readSpeed: 12, message: 'Downloading …' })];
  const plugin = (id, name, description, permissions, extra = {}) => ({ id, name, version: '1.2.0', author: 'Siccora Studio', description, permissions, active: true, enabled: true, status: 'ok', source: 'file', tier: 'official', ...extra });
  const plugins = { enabled: true, items: [plugin('image-resizer', 'Image Resizer', 'Resize textures without losing quality.', { folder: { access: 'readwrite', types: ['png'] } })] };
  const settings = { language: 'en', theme: 'siccora', showGames: true, autostart: 'normal', closeToTray: true, installDir: 'D:\\Games', vaultDir: 'D:\\Vault', keepAssets: true,
    useEpicVault: true, epicVaultDirs: [], speedLimit: 0, speedChoices: [0, 10, 25, 50, 100], maxWorkers: 16, workerChoices: [8, 16, 32], ramGb: 32, verifyAfter: false,
    pluginsEnabled: true, pluginDevMode: false, menuExpanded: false, platform: 'windows', gameRunners: [], antiCheat: [],
    themes: [{ id: 'siccora', name: 'Siccora', names: {}, base: 'siccora', light: false, extras: [], order: 0, user: false }] };
  const demo = {
    settings: () => ({ ...settings }), save_settings: (c) => Object.assign(settings, c), set_language: () => settings,
    account: () => ({ loggedIn: true, name: 'Your account' }), library: () => library, check_updates: () => library, fab: () => fab,
    projects: () => ({ items: projects }), project_thumb: (key) => ({ url: art(projects.find((p) => p.uproject === key)?.art || 21) }),
    home: () => ({ recent, projects: projects.slice(0, 3), updates: library.items.filter((i) => i.updateAvailable).map((i) => ({ ...i, latest: i.kind === 'game' ? '1.5.0' : '5.6.2' })), assetUpdates: [], libraryUpdated: now - 12 * 60 }),
    home_storage: () => ({ drives: [{ drive: 'D:', freeGb: 812, totalGb: 2000, usedPct: 59 }, { drive: 'E:', freeGb: 74, totalGb: 1000, usedPct: 92 }], vaultMb: 8400 }),
    free_assets: () => free, downloads_list: () => ({ jobs }), self_update: () => ({ available: false, current: '1.2.0' }), plugins_state: () => plugins,
    design_catalog: () => ({ status: 'missing', items: [] }), local_assets: () => ({ items: [] }), crash_reports: () => ({ items: [] }), cleanup_scan: () => ({ items: [] }), cleanup_progress: () => ({}),
  };
  const backend = new Proxy({}, { get: (_, name) => (name === 'then' ? undefined : async (...args) => (demo[name] ? demo[name](...args) : {})) });

  // --- Verbindung zum Werkzeug drumherum ----------------------------------------------------------
  let parts = [], editing = true, onSelect = () => {}, picked = null;
  const ring = (cls) => { const el = document.createElement('div'); el.className = cls; el.hidden = true; document.body.append(el); return el; };
  const style = document.createElement('style');
  style.textContent = `.pv-ring{position:fixed;z-index:2147483000;pointer-events:none;outline:1px solid #4DB8FF;outline-offset:3px}
    .pv-ring.pv-hover{outline-style:dashed;opacity:.9}.pv-ring::after{content:attr(data-label);position:absolute;left:-4px;bottom:calc(100% + 4px);padding:2px 7px;background:#4DB8FF;color:#00131f;font:600 12px/1.5 system-ui,sans-serif;white-space:nowrap}
    .pv-ring.pv-low::after{bottom:auto;top:0;left:0}.pv-edit *{cursor:pointer!important;transition:none!important}`;
  document.head.append(style);
  const hover = ring('pv-ring pv-hover'), chosen = ring('pv-ring');

  /* Das passende Bauteil zu einem Element: von innen nach aussen das erste, das die Liste kennt */
  function partAt(el) {
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      const p = parts.find((x) => e.matches(x.hit));
      if (p) return { part: p, el: e };
    }
    return parts.length ? { part: parts.find((x) => x.id === 'background'), el: document.body } : null;
  }
  function place(box, hit) {
    box.hidden = !hit || !hit.el.isConnected;
    if (box.hidden) return;
    const r = hit.el.getBoundingClientRect();
    // Linie liegt 3 px neben dem Teil, damit Ecken und Rand sichtbar bleiben - am Fensterrand rueckt sie nach innen
    const x = Math.max(r.left, 4), y = Math.max(r.top, 4);
    Object.assign(box.style, { left: `${x}px`, top: `${y}px`, width: `${Math.min(r.right, innerWidth - 4) - x}px`, height: `${Math.min(r.bottom, innerHeight - 4) - y}px` });
    box.dataset.label = hit.part.name;
    box.classList.toggle('pv-low', r.top < 28);
  }
  const blocked = (e) => { e.preventDefault(); e.stopImmediatePropagation(); };
  document.addEventListener('mousemove', (e) => { place(hover, editing ? partAt(e.target) : null); place(chosen, picked); }, true);  // die gewaehlte Karte kann sich beim Darueberfahren heben
  document.documentElement.addEventListener('mouseleave', () => { place(hover, null); requestAnimationFrame(() => place(chosen, picked)); });
  addEventListener('scroll', () => { place(hover, null); place(chosen, picked); }, true);
  addEventListener('resize', () => place(chosen, picked));
  for (const type of ['mousedown', 'mouseup', 'dblclick', 'change']) document.addEventListener(type, (e) => { if (editing) blocked(e); }, true);
  document.addEventListener('click', (e) => {
    if (editing) {
      blocked(e);
      picked = partAt(e.target);
      place(chosen, picked);
      onSelect(picked?.part.id, picked?.el.matches('.active, .nav.active') ? 'active' : 'normal');
      return;
    }
    // Ausprobieren: Menue, Reiter und Schalter gehen, alles andere tut nichts
    if (e.target.closest('.nav:not([data-view="store"]):not(.nav-plugin), .tab, [data-view-go], [data-tool-start], [data-more], .switch, select, input, summary, #ask-ok, #ask-cancel')) return;
    if (e.target.closest('button, a')) { blocked(e); toast('This is only a preview.'); }
  }, true);
  document.addEventListener('keydown', (e) => { if (e.key === 'F5') e.stopImmediatePropagation(); }, true);

  window.SiccoraPreview = {
    ready: null,
    parts(list, cb) { parts = list; onSelect = cb; },
    /* Das Design im echten Launcher-Ablauf anwenden: eigene CSS nach allen mitgelieferten */
    apply(info, css) {
      const entry = { ...info, names: {}, user: true, order: 100 };
      const heroBefore = themeHas('hero');
      state.themes = [entry];
      css = shapeFallback(css);  // z. B. Safari und Firefox kennen border-shape noch nicht
      userCss[entry.id] = css;
      settings.theme = entry.id;
      settings.themes = [entry];
      state.settings = null;
      applyTheme(entry.id, false);
      $('#user-theme').textContent = css;
      if (state.view === 'home' && heroBefore !== themeHas('hero')) render();
      requestAnimationFrame(() => place(chosen, picked));
    },
    async show(view) {
      picked = null; place(chosen, null); place(hover, null);
      for (const id of ['askdlg', 'toast']) $(`#${id}`).hidden = true;
      if (view === 'dialog') {
        await show('home');
        askConfirm('Delete this project?\n\nThis is what questions and messages look like in your design.\n\nThe folder is deleted from your drive.', { ok: 'Löschen', danger: true });
        document.activeElement?.blur();
        $('#toast').textContent = 'Saved.';
        $('#toast').hidden = false;
      } else await show(view);
    },
    /* Bauteil aus der Liste des Werkzeugs hervorheben */
    mark(id) {
      const p = parts.find((x) => x.id === id);
      const el = p && [...document.querySelectorAll(p.hit)].find((x) => x.offsetParent !== null || x === document.body);
      picked = el ? { part: p, el } : null;
      if (el && id !== 'background') el.scrollIntoView({ block: 'nearest' });
      place(chosen, picked);
      return !!el;
    },
    edit(on) { editing = on; document.body.classList.toggle('pv-edit', on); place(hover, null); if (!on) { picked = null; place(chosen, null); } },
  };
  window.SiccoraPreview.ready = boot(backend).then(() => window.SiccoraPreview.edit(true));
})();
