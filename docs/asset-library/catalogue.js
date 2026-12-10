// Live Asset Library. Render remote data as DOM text, never as HTML.
(() => {
  'use strict';
  const repo = 'UniEnvOrg/unienv-sim-asset-renders';
  const hub = `https://huggingface.co/datasets/${repo}/resolve/`;
  const preferredMedia = ['ray-traced-pbr', 'raster-pbr', 'raster-no-pbr', 'frame'];
  const sections = { robots: 'Robots', ycb: 'Objects · YCB', gso: 'Objects · GSO', objects: 'Objects · Other',
    fixtures: 'Fixtures and props', scenes: 'Scenes', hdri: 'HDRI', textures: 'Textures', tests: 'Test assets' };
  const backends = { mujoco: 'MuJoCo', mjwarp: 'MJWarp', mjx: 'MJX', genesis: 'Genesis',
    isaaclab: 'Isaac Lab', 'isaaclab-newton': 'Isaac Newton', ovphysx: 'OvPhysX' };
  const backendPath = { genesis: 'genesis', isaaclab: 'isaac-lab', 'isaaclab-newton': 'isaac-lab', ovphysx: 'isaac-lab' };
  const explanations = {
    collision_geometry: 'The audit could not compare the collision shapes the simulator actually uses.',
    collision_filter: 'The audit could not verify which pairs of shapes the simulator allows to collide.',
    equality_parameters: 'The audit could not verify the solver settings for constraints that tie parts together.',
    'actuator_response.impedance': 'The drive response was measured, but the audit could not inspect resistance at that pose.',
    kinematics: 'The older OvPhysX harness could not read back the loaded link poses to compare them.'
  };
  const matrixRows = {fr3__franka_hand: 'E1', fr3__robotiq_2f85: 'E2', fr3__allegro: 'E3_allegro',
    fr3__dex3: 'E3_dex3', fr3__aloha_gripper: 'E3_aloha_gripper', fr3__leap_v1: 'E3_leap_v1'};
  const el = (tag, cls = '', text = '') => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== '') node.textContent = text;
    return node;
  };
  const link = (url, name, cls = '') => { const node = el('a', cls, name); node.href = url; return node; };
  const web = (value) => {
    try { const u = new URL(value); return ['http:', 'https:'].includes(u.protocol) && !u.username && !u.password ? u : null; }
    catch { return null; }
  };
  const media = (value) => typeof value === 'string' && value.startsWith(hub) &&
    /^[a-f0-9]{40}\/renders\/[A-Za-z0-9_./+%\-]+\/(still\.webp|motion\.webm)$/.test(value.slice(hub.length)) &&
    !value.includes('/../') ? value : null;
  const slug = (id) => `av-${id.replaceAll('/', '-').replaceAll('_', '-')}`;
  const details = (name, cls) => { const d = el('details', cls); d.append(el('summary', '', name)); return d; };
  const img = (url, alt, width = 640, height = 480) => {
    const n = el('img'); n.src = url; n.alt = alt; n.width = width; n.height = height; n.loading = 'lazy'; n.decoding = 'async'; return n;
  };
  const inspect = (row) => (row.inspection_notes || []).length || row.cause === 'coverage';
  const cause = (v) => v === 'coverage' ? 'inspection coverage' : v;
  const showStatus = (row) => {
    let s = row.status || '';
    if (s === 'incomplete' && row.cause === 'coverage' && row.inspection_notes?.length) s = 'passed';
    const css = !s || s === 'not_verified' ? 'none' : ['pass', 'passed'].includes(s) ? 'ok' :
      ['passed_with_approximation', 'passed_with_documented_gaps', 'approximated'].includes(s) ? 'qualified' :
        s === 'unexplained' ? 'bad' : 'refused';
    return [css, s ? s.replaceAll('_', ' ') : 'not run'];
  };
  const badge = (css, text) => el('span', `av-badge av-badge--${css}`, text);
  function sharp(row, backend, base) {
    const box = el('div', 'av-inspection-body');
    const gaps = row.inspection_notes || row.coverage_gaps || [];
    box.append(el('p', '', row.inspection_notes?.length && showStatus(row)[0] === 'ok' ?
      'The checks that could be inspected were measured and passed. No pass is claimed for the checks below.' :
      gaps.length ? 'This result remains incomplete. The recorded gaps are listed below.' :
        'This result remains incomplete. No per-check inspection notes were recorded.'));
    const list = el('ul', 'av-inspection-list');
    for (const gap of gaps) {
      const li = el('li');
      li.append(el('code', '', gap.check), el('span', '', gap.detail),
        el('span', '', explanations[gap.check] || 'The backend did not expose enough information to inspect this check.'));
      const key = gap.ledger_key;
      if (backendPath[backend] && /^[a-z0-9_.-]+$/.test(key || '')) {
        li.append(link(new URL(`../backends/${backendPath[backend]}/#inspection-${backend}-${key}`, base), `Sharp bits: ${key}`));
      } else li.append(el('span', 'av-muted', 'No Sharp bits reference recorded for this check.'));
      list.append(li);
    }
    if (gaps.length) box.append(list);
    return box;
  }
  function reference(value, base, context) {
    const u = web(value);
    if (u) return link(u, value);
    const local = /^docs\/((?:[\w.-]+\/)*[\w.-]+)\.md(?:#([\w.-]+))?$/.exec(value);
    if (local && !local[1].split('/').includes('..')) {
      return link(new URL(`../${local[1].replace(/\/?index$/, '')}/${local[2] ? `#${local[2]}` : ''}`, base), value);
    }
    if (Object.hasOwn(context.repros || {}, value)) {
      return link(new URL(`../backends/upstream/repros/${context.repros[value]}/`, base), value);
    }
    return el('code', '', value);
  }
  function parity(rows, name, base, context) {
    const box = el('div', 'av-parity');
    box.append(el('div', 'av-label', name));
    if (!Object.keys(rows).length) { box.append(el('p', 'av-empty', 'No parity rows recorded.')); return box; }
    const chips = el('ul');
    const notes = details('Notes per backend', 'av-details av-notes');
    const list = el('ul', 'av-notes-list');
    for (const [backend, name] of Object.entries(backends)) {
      const row = rows[backend] || {};
      const [css, status] = showStatus(row);
      const line = el('li', `av-note--${css}`);
      const fields = ['variant', 'rung', 'cause', 'tracking'].filter(k => row[k] && !(k === 'variant' && row[k] === '*'));
      const tooltip = [`${name}: ${status}`, ...fields.map(k => `${k} ${k === 'cause' ? cause(row[k]) : row[k]}`),
        ...(row.references || []).map(r => `reference ${r.reference}`)].join('; ');
      const dot = () => el('span', 'av-dot');
      const chip = el('li', `av-chip av-chip--${css}`); chip.title = tooltip;
      chip.append(dot(), document.createTextNode(name), el('span', 'av-sr', ` ${status}`));
      line.append(el('strong', 'av-note-name', name), document.createTextNode(` ${status}`));
      for (const k of fields) {
        line.append(document.createTextNode(` · ${k} `), k === 'tracking' ? reference(row[k], base, context) :
          document.createTextNode(k === 'cause' ? cause(row[k]) : row[k]));
      }
      for (const r of row.references || []) {
        line.append(document.createTextNode(' · reference '), reference(r.reference, base, context));
        if (r.check) line.append(document.createTextNode(` (${r.check}${r.subject ? `: ${r.subject}` : ''})`));
      }
      if (row.give_up?.detail) line.append(document.createTextNode(` · gave up ${row.give_up.detail}`));
      if (row.give_up?.reference) line.append(document.createTextNode(' · reference '), reference(row.give_up.reference, base, context));
      if (inspect(row)) {
        const extra = details('', 'av-inspection');
        const summary = extra.firstChild; summary.className = `av-chip av-chip--${css}`; summary.title = tooltip;
        summary.append(dot(), document.createTextNode(name), el('span', 'av-inspection-tag', `${status} · inspection notes`));
        extra.append(sharp(row, backend, base));
        const holder = el('li', 'av-inspection-chip'); holder.append(extra); chips.append(holder);
        const below = details('Inspection notes', 'av-inspection av-note-inspection');
        below.append(sharp(row, backend, base)); line.append(below);
      } else chips.append(chip);
      list.append(line);
    }
    notes.append(list); box.append(chips, notes); return box;
  }
  function mediaPanel(card, classes) {
    const id = slug(card.id);
    classes = preferredMedia.map(key => classes.find(c => c.key === key)).filter(Boolean);
    const first = Math.max(0, classes.findIndex(k => media(card.media[k.key]?.still)));
    const box = el('div', 'av-media'); box.dataset.avMedia = '';
    const stage = el('div', 'av-stage');
    const tabs = el('div', 'av-tabs'); tabs.setAttribute('role', 'presentation');
    const tablist = el('div'); tablist.setAttribute('role', 'tablist'); tablist.setAttribute('aria-label', 'Rendering class or keyframe pose');
    tablist.append(tabs);
    const poses = el('div', 'av-poses'); poses.append(el('span', 'av-label', 'Pose'));
    const add = (parent, klass, entry, i, pose = false) => {
      const tab = el('button'); tab.type = 'button'; tab.id = `${id}-tab${i}`; tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-selected', String(i === first)); tab.tabIndex = i === first ? 0 : -1;
      tab.title = [klass.renderer, entry?.note].filter(Boolean).join(' · ');
      tab.append(el('span', 'av-tab-class', klass.label));
      if (!pose) tab.append(el('span', 'av-tab-name', klass.renderer));
      if (klass.key === 'raster-no-pbr' && i !== first && entry?.motion_version === 2 &&
          media(entry.motion) && !media(card.media[classes[first]?.key]?.motion)) {
        tab.append(el('span', 'av-tab-name', 'Simulated motion'));
      }
      const frame = el('div', 'av-frame'); frame.id = `${id}-panel${i}`;
      tab.setAttribute('aria-controls', frame.id); frame.setAttribute('aria-labelledby', tab.id);
      frame.setAttribute('role', 'tabpanel'); frame.hidden = i !== first;
      if (media(entry?.still)) {
        if (entry.note?.startsWith('Visual-only still:')) {
          tab.append(el('span', 'av-tab-name', 'Visual-only still'));
        }
        frame.append(img(entry.still, `${card.title} — ${klass.label}`));
        if (media(entry.motion)) {
          const video = el('video'); video.muted = true; video.loop = true; video.playsInline = true; video.preload = 'none';
          video.setAttribute('aria-hidden', 'true'); video.dataset.src = entry.motion; video.dataset.poster = entry.still;
          frame.append(video, el('span', 'av-motion-badge', 'Motion'));
        }
      } else {
        const pending = klass.route === 'mujoco.filament' && card.filament_pending;
        const placeholder = el('div', 'av-placeholder');
        placeholder.append(el('span', '', pending ? 'Filament preview pending' : 'Not rendered yet'));
        if (pending) placeholder.append(el('code', '', `${pending.reason}; until ${pending.until}`));
        frame.append(placeholder);
      }
      stage.append(frame); parent.append(tab);
    };
    classes.forEach((k, i) => add(tabs, k, card.media[k.key], i));
    Object.values(card.media).filter(e => e.keyframe && media(e.still))
      .sort((a, b) => (a.keyframe_index ?? Infinity) - (b.keyframe_index ?? Infinity) || a.keyframe.localeCompare(b.keyframe))
      .forEach((e, i) => add(poses, {label: e.keyframe, renderer: 'MuJoCo Filament'}, e, classes.length + i, true));
    if (poses.childElementCount > 1) tablist.append(poses);
    box.append(stage, tablist); return box;
  }
  const semver = (v) => /^(\d+)\.(\d+)\.(\d+)(?:-([^+]+))?(?:\+.+)?$/.exec(v || '');
  function newer(a, b) {
    a = semver(a); b = semver(b); if (!a || !b) return false;
    for (let i = 1; i <= 3; i++) if (+a[i] !== +b[i]) return +a[i] > +b[i];
    if (!a[4] || !b[4]) return !a[4] && Boolean(b[4]);
    const x = a[4].split('.'), y = b[4].split('.');
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      if (x[i] === y[i]) continue;
      const nx = /^\d+$/.test(x[i]), ny = /^\d+$/.test(y[i]);
      return nx && ny ? +x[i] > +y[i] : nx !== ny ? !nx : x[i] > y[i];
    }
    return x.length > y.length;
  }
  function showcaseNotes(card) {
    const report = Object.values(card.media).find(entry => entry.showcase)?.showcase;
    if (!report) return null;
    const detailsNode = details('Simulated showcase (MuJoCo)', 'av-details av-showcase');
    detailsNode.append(el('p', 'av-note', 'Fixed base, gravity off, authored self-collision active. The clip shows the simulated state, not the commanded keys.'));
    if (report.external_pull?.length) detailsNode.append(el('p', 'av-note', `Showcase: external pull, no authored actuator (${report.external_pull.join(', ')}).`));
    if (report.undriven?.length) detailsNode.append(el('p', 'av-note', `No supported showcase drive for ${report.undriven.join(', ')}.`));
    if (report.stopped) detailsNode.append(el('p', 'av-note', report.stopped));
    const list = el('ul');
    for (const s of report.segments || []) {
      if (!s.remaining.length) continue;
      const distances = s.remaining.map(({joint,distance,unit}) => `${joint}: ${unit === 'm' ? (distance * 1000).toFixed(2) + ' mm' : distance.toFixed(3) + ' rad'}`);
      const contacts = s.self_contacts.map(pair => pair.join(' ↔ '));
      list.append(el('li', '', `${s.key} did not reach its target: ${distances.join(', ')}.${contacts.length ? ` Self-contact observed: ${contacts.join(', ')}.` : ''}`));
    }
    for (const row of report.loop_closure || []) {
      const angle = Object.hasOwn(row, 'max_rotation_residual_rad') ? `; ${(row.max_rotation_residual_rad).toPrecision(3)} rad rotation` : '';
      list.append(el('li', '', `${row.name}: maximum closure gap ${(row.max_anchor_residual_m * 1000).toPrecision(3)} mm${angle}.`));
    }
    if (list.childElementCount) detailsNode.append(list);
    return detailsNode;
  }
  function cardNode(card, entry, classes, root, base, context) {
    const compact = ['hdri', 'texture'].includes(card.kind);
    const layout = card.kind === 'layout';
    const nc = card.nc || card.tier === 'nc';
    const article = el('article', `av-card${compact ? ' av-card--media' : ''}`);
    article.id = slug(card.id); article.dataset.avCard = ''; article.dataset.kind = card.kind;
    const inspection = Object.values(card.parity || {}).some(inspect);
    article.dataset.search = [card.id, card.title, ...entry.search, ...(inspection ? ['inspection coverage'] : [])].join(' ').toLowerCase();
    if (compact) {
      const thumb = el('div', `av-thumb av-thumb--${card.kind}`);
      if (media(card.media.preview?.still)) thumb.append(img(card.media.preview.still, card.title, 640, card.kind === 'hdri' ? 320 : 640));
      article.append(thumb);
    } else if (!layout && !card.correction_pending) article.append(mediaPanel(card, classes));
    const body = el('div', 'av-body'), header = el('header', 'av-head');
    header.append(el('h3', 'av-title', card.title), el('span', 'av-version', `v${card.version}`));
    body.append(header, el('code', 'av-id', card.id));
    if (card.subtitle) body.append(el('p', 'av-sub', card.subtitle));
    if (layout) body.append(el('p', 'av-note', 'Scene layout recipe. It pins the assets and placements; it has no standalone preview.'));
    for (const [data, label] of [[card.scan_artifact, 'Upstream scan artifact'],
      [card.collision_limitation, 'Collision limitation']]) {
      if (data?.label !== label || typeof data.detail !== 'string') continue;
      const note = el('p', 'av-note');
      note.append(el('strong', '', label), document.createTextNode(` — ${data.detail}`));
      body.append(note);
    }
    if (card.correction_pending) body.append(el('p', 'av-note', 'Preview correction pending. Older previews do not show this published version.'));
    const tags = el('div', 'av-badges'); tags.append(badge(nc ? 'nc' : 'public', nc ? 'NC · gated package' : 'Public'));
    const min = card.min_unienv_sim;
    if (newer(min, root.dataset.loader) || Number(card.asset_spec || 1) > Number(root.dataset.spec)) {
      tags.append(badge('staged', 'Requires newer UniEnv Sim docs / loader'));
      body.append(el('p', 'av-note', [min && `Requires UniEnv Sim ${min} or later`, card.asset_spec && `asset spec ${card.asset_spec}`]
        .filter(Boolean).join(' · ')));
    }
    body.append(tags);
    if (nc) {
      const note = el('p', 'av-note', layout ? 'To load the NC layout, ' : 'Previews are public. To load the NC package, ');
      note.append(link('https://huggingface.co/datasets/UniEnvOrg/unienv-sim-assets-nc', 'request access on Hugging Face'),
        document.createTextNode(' and authenticate your local client.')); body.append(note);
    }
    const row = entry.versions.find(v => v.version === card.version);
    const fullRef = (r) => r && /^UniEnvOrg\/unienv-sim-assets(?:-nc)?$/.test(r.repo) && semver(r.version) &&
      /^sha256:[a-f0-9]{64}$/.test(r.digest) ? `hf://${r.repo}/${card.id}@${r.version}#${r.digest}` : null;
    if (entry.versions.length > 1) {
      const old = details('Older published versions', 'av-details'); const names = el('ul');
      for (const v of entry.versions.filter(v => v.version !== card.version)) {
        if (!fullRef(v)) continue;
        const li = el('li'); li.append(el('code', '', fullRef(v))); names.append(li);
      }
      old.append(names); body.append(old);
    }
    body.append(el('p', 'av-licence-line', `Licences: ${(card.licenses || []).join(', ')}`));
    if (card.license_rows?.length) {
      const backing = details('Licence files and parts', 'av-details'), table = el('table', 'av-licences');
      for (const row of card.license_rows) {
        const tr = el('tr'); tr.append(el('th', '', row.file || row.part), el('td', '', row.license || '—')); table.append(tr);
      }
      backing.append(table); body.append(backing);
    }
    const showcase = showcaseNotes(card);
    if (showcase) body.append(showcase);
    if (!nc && !compact && !layout) {
      body.append(parity(card.parity || {}, 'Loaded parity (G7)', base, context));
      const mr = card.id.startsWith('robots/assembled/') && matrixRows[card.id.split('/').at(-1)];
      if (mr && context.matrix?.[mr]) body.append(parity(context.matrix[mr], `Collection checks · ${mr.replaceAll('_', ' ')}`, base, context));
    }
    if (layout && card.layout_parts?.length) {
      const parts = details('Pinned scene assets', 'av-details'); const list = el('ul');
      for (const ref of card.layout_parts) {
        if (typeof ref !== 'string') continue;
        const item = el('li'); item.append(el('code', '', ref)); list.append(item);
      }
      parts.append(list); body.append(parts);
    }
    const source = !nc && web(card.source?.url);
    if (source) { const p = el('p', 'av-sub', 'Source '); p.append(link(source, source.hostname)); if (card.source.rev) p.append(el('code', '', ` @ ${card.source.rev}`)); body.append(p); }
    if (fullRef(row)) {
      const assembly = card.kind === 'assembled';
      const snippet = el('div', 'av-snippet highlight'); const pre = el('pre');
      const lines = layout ? ['from unienv_sim_assets import resolve', 'from unienv_sim_assets.layout import read_layout', '',
        'package = resolve(', `    "hf://${row.repo}/"`, `    "${card.id}@${row.version}"`, `    "#${row.digest}")`,
        'layout = read_layout(package.path / "layout.json", pinned=True)'] :
        [assembly ? 'from unienv_sim_collection.embodiments import Embodiment' : 'from unienv_sim import Asset', '',
          `${assembly ? 'robot = Embodiment.from_assembled' : 'asset = Asset.load'}(`,
          `    "hf://${row.repo}/"`, `    "${card.id}@${row.version}"`, `    "#${row.digest}")`];
      pre.append(el('code', '', lines.join('\n')));
      const button = el('button', 'av-copy', 'Copy'); button.type = 'button'; button.dataset.avCopy = '';
      button.setAttribute('aria-label', 'Copy exact load snippet'); snippet.append(pre, button); body.append(snippet);
    }
    article.append(body); return article;
  }
  const json = async (url, signal) => {
    const r = await fetch(url, { credentials: 'omit', signal: signal || AbortSignal.timeout(15000) });
    if (!r.ok) throw new Error(`Catalogue request failed (${r.status})`);
    return [await r.json(), r];
  };
  function target(base, entry) {
    const u = new URL(`${entry.section}/`, base); if (entry.page > 1) u.searchParams.set('page', entry.page);
    u.hash = slug(entry.id); return u;
  }
  function overview(index, root, base) {
    const body = root.querySelector('[data-av-content]');
    const groups = el('ul', 'av-section-links');
    const total = Object.entries(index.sections).filter(([k]) => k !== 'tests').reduce((sum, [, v]) => sum + v.count, 0);
    body.append(el('p', '', `${total} catalogue assets · ${index.sections.tests.count} test assets (separate count)`));
    for (const [s, title] of Object.entries(sections)) {
      const li = el('li'); li.append(link(new URL(`${s}/`, base), `${title} (${index.sections[s].count})`)); groups.append(li);
    }
    const input = el('input', 'av-search'); input.type = 'search'; input.placeholder = 'Search all asset names and IDs';
    input.setAttribute('aria-label', input.placeholder);
    const results = el('ul', 'av-search-results'); const more = el('p', 'av-muted');
    function search() {
      results.replaceChildren(); more.textContent = '';
      const term = input.value.trim().toLowerCase(); if (!term) return;
      const matches = index.assets.filter(a => [a.id, a.title, ...a.search].join(' ').toLowerCase().includes(term));
      for (const a of matches.slice(0, 60)) {
        const li = el('li'); li.append(link(target(base, a), a.title), el('code', '', a.id)); results.append(li);
      }
      more.textContent = matches.length > 60 ? `Showing 60 of ${matches.length} matches; refine your search.` :
        matches.length ? `${matches.length} matches.` : 'No assets match.';
    }
    input.addEventListener('input', search); body.append(groups, input, more, results);
  }
  function pageLinks(info, current, root, base) {
    const nav = el('nav', 'av-pagination'); nav.setAttribute('aria-label', 'Catalogue pages');
    for (const row of info.pages) {
      const u = new URL(`${root.dataset.section}/`, base); if (row.number > 1) u.searchParams.set('page', row.number);
      const a = link(u, String(row.number)); if (row.number === current) a.setAttribute('aria-current', 'page'); nav.append(a);
    }
    return nav;
  }
  async function section(root, index, revision, base) {
    const name = root.dataset.section, info = index.sections[name];
    const body = root.querySelector('[data-av-content]');
    const requested = Number(new URL(location.href).searchParams.get('page') || 1);
    const page = info.pages.find(p => p.number === requested);
    if (!page) {
      body.append(el('p', '', info.count ? 'This catalogue page does not exist.' : 'No published assets in this section.'));
      if (info.count) body.append(pageLinks(info, 0, root, base));
      return;
    }
    if (page.path !== `catalog/${name}${requested > 1 ? `-${requested}` : ''}.json`) throw new Error('Invalid catalogue shard path');
    const [[shard], [context]] = await Promise.all([
      json(`${hub}${revision}/${page.path}`), json(new URL('viewer-context.json', base)).catch(() => [{}])]);
    if (shard.schema !== 1 || shard.section !== name || shard.page !== requested || shard.cards.length !== page.count) {
      throw new Error('The catalogue shard did not match the index');
    }
    if (!root.isConnected) return;
    const entries = index.assets.filter(a => a.section === name);
    const byId = new Map(entries.map(a => [a.id, a]));
    const toolbar = el('div', 'av-toolbar');
    const filters = el('div', 'av-filters'); filters.setAttribute('role', 'group'); filters.setAttribute('aria-label', 'Filter by kind');
    let kind = '';
    for (const k of ['', ...new Set(entries.map(a => a.kind))]) {
      const button = el('button', '', k ? k[0].toUpperCase() + k.slice(1) : 'All'); button.type = 'button';
      button.setAttribute('aria-pressed', String(!k));
      button.addEventListener('click', () => {
        kind = k; [...filters.children].forEach(b => b.setAttribute('aria-pressed', String(b === button))); apply();
      }); filters.append(button);
    }
    const input = el('input', 'av-search'); input.type = 'search'; input.placeholder = 'Search this section';
    input.setAttribute('aria-label', input.placeholder);
    const other = el('ul', 'av-search-results'), summary = el('p', 'av-muted');
    const grid = el('div', `av-grid${['hdri', 'textures'].includes(name) ? ' av-grid--media' : name === 'robots' ? ' av-grid--wide' : ''}`);
    for (const card of shard.cards) {
      const entry = byId.get(card.id);
      if (!entry || entry.version !== card.version || entry.page !== requested || !/^[a-z0-9_\/-]+$/.test(card.id)) {
        throw new Error('The catalogue card did not match the index');
      }
      grid.append(cardNode(card, entry, index.classes, root, base, context));
    }
    function apply() {
      const term = input.value.trim().toLowerCase(); let shown = 0;
      for (const card of grid.children) {
        card.hidden = Boolean((kind && kind !== card.dataset.kind) || (term && !card.dataset.search.includes(term)));
        if (!card.hidden) shown++;
      }
      other.replaceChildren();
      const elsewhere = (kind || term) ? entries.filter(a => a.page !== requested && (!kind || a.kind === kind) &&
        (!term || [a.id, a.title, ...a.search].join(' ').toLowerCase().includes(term))) : [];
      for (const a of elsewhere.slice(0, 30)) {
        const li = el('li'); li.append(link(target(base, a), `${a.title} (page ${a.page})`)); other.append(li);
      }
      summary.textContent = `${shown} on this page${elsewhere.length ? ` · ${elsewhere.length} matching assets on other pages` : ''}`;
    }
    input.addEventListener('input', apply); toolbar.append(filters, input);
    body.append(toolbar, summary, other);
    if (info.pages.length > 1) body.append(pageLinks(info, requested, root, base));
    body.append(grid); apply();
    document.dispatchEvent(new Event('unienv:catalogue-mounted'));
    if (location.hash) requestAnimationFrame(() => document.getElementById(location.hash.slice(1))?.scrollIntoView());
  }
  let liveIndex;
  async function mount(root) {
    if (root.dataset.mounted) return;
    root.dataset.mounted = '1';
    const status = root.querySelector('[data-av-status]'), content = root.querySelector('[data-av-content]');
    const base = new URL(root.dataset.library, location.href);
    try {
      liveIndex ||= json(`${hub}main/catalog/index.json`).catch(error => { liveIndex = null; throw error; });
      const [index, response] = await liveIndex;
      const revision = response.headers.get('X-Repo-Commit') || '';
      if (index.schema !== 1 || !/^[a-f0-9]{40}$/.test(revision) || Object.keys(sections).some(k => !index.sections[k])) {
        throw new Error('This docs version cannot read the catalogue format');
      }
      if (!root.isConnected) return;
      if (root.dataset.section) await section(root, index, revision, base);
      else overview(index, root, base);
      status.hidden = true;
    } catch (error) {
      if (!root.isConnected) return;
      console.warn('Asset catalogue:', error.message);
      content.replaceChildren();
      status.textContent = 'The live asset catalogue could not be loaded from Hugging Face. Check your connection and try again.';
      const retry = el('button', '', 'Retry'); retry.type = 'button';
      retry.addEventListener('click', () => { delete root.dataset.mounted; liveIndex = null;
        status.textContent = 'Loading the live asset catalogue from Hugging Face…'; mount(root); });
      status.append(document.createTextNode(' '), retry);
    }
  }
  const start = () => document.querySelectorAll('[data-av-catalogue]').forEach(mount);
  if (typeof document$ !== 'undefined') document$.subscribe(start);
  else if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
