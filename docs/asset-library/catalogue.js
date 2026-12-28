// Live Asset Library. Render remote data as DOM text, never as HTML.
(() => {
  'use strict';
  const repo = 'UniEnvOrg/unienv-sim-asset-renders';
  const hub = `https://huggingface.co/datasets/${repo}/resolve/`;
  const preferredMedia = ['ray-traced-pbr', 'raster-pbr', 'raster-no-pbr', 'frame'];
  const sections = { robots: 'Robots', objects: 'Objects', fixtures: 'Fixtures and props', scenes: 'Scenes',
    hdri: 'HDRI', textures: 'Textures', tests: 'Test assets' };
  // Storage sections in schema 1, not the public collection list. The exporter
  // preserves their shard paths for old clients and incremental releases.
  const objectSections = new Set(['ycb', 'gso', 'objects']);
  const collectionPageSize = 60;
  const collectionName = id => /^objects\/([a-z0-9_]+)\//.exec(id)?.[1] || '';
  const collectionLabel = name => !name ? 'Uncategorized' :
    name.split('_').filter(Boolean).map(word => /^[a-z]{1,3}$/.test(word) ? word.toUpperCase() :
      word === 'simready' ? 'SimReady' : word[0].toUpperCase() + word.slice(1)).join(' ') || name;
  // Pictures for the overview; a section falls back to its first asset with a render.
  const covers = { robots: 'robots/assembled/unitree_r1_a7_d__dex3', objects: 'objects/ycb_improved/mustard_bottle',
    scenes: 'layouts/living_room_2', hdri: 'hdri/art_studio', textures: 'material/oak_wood_planks' };
  const lexical = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const backends = { mujoco: 'MuJoCo', mjwarp: 'MJWarp', mjx: 'MJX', genesis: 'Genesis',
    'isaaclab-newton': 'Isaac Newton', ovphysx: 'OvPhysX' };
  const backendPath = { genesis: 'genesis', 'isaaclab-newton': 'isaac-lab', ovphysx: 'isaac-lab' };
  const explanations = {
    collision_geometry: 'The audit could not compare the collision shapes the simulator actually uses.',
    collision_filter: 'The audit could not verify which pairs of shapes the simulator allows to collide.',
    equality_parameters: 'The audit could not verify the solver settings for constraints that tie parts together.',
    'actuator_response.impedance': 'The drive response was measured, but the audit could not inspect resistance at that pose.',
    kinematics: 'The older OvPhysX harness could not read back the loaded link poses to compare them.'
  };
  const matrixRows = {fr3__franka_hand: 'E1', fr3__robotiq_2f85: 'E2', fr3__allegro_right: 'E3_allegro',
    fr3__dex3_right: 'E3_dex3', fr3__aloha_gripper: 'E3_aloha_gripper', fr3__leap_v1_right: 'E3_leap_v1'};
  const el = (tag, cls = '', text = '') => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== '') node.textContent = text;
    return node;
  };
  const link = (url, name, cls = '') => { const node = el('a', cls, name); node.href = url; return node; };
  const catalogueLink = (url, name) => {
    const node = link(url, name);
    // Material instant navigation otherwise ignores changes to the query on
    // the same static shell. An explicit target keeps native navigation.
    node.target = '_self';
    return node;
  };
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
    const labels = rows.isaaclab ? { ...backends, isaaclab: 'Isaac Sim (retired)' } : backends;
    for (const [backend, name] of Object.entries(labels)) {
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
    if (card.kind === 'layout') classes = classes.filter(c => c.key !== 'frame');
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
      const renderer = entry?.renderer === 'ovphysx.ovrtx' ? 'OVRTX (OvPhysX)' : klass.renderer;
      tab.title = [renderer, entry?.note].filter(Boolean).join(' · ');
      tab.append(el('span', 'av-tab-class', klass.label));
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
        frame.append(img(entry.still, `${card.title} — ${klass.label}`), el('span', 'av-renderer', renderer));
        if (media(entry.motion)) {
          const video = el('video'); video.muted = true; video.loop = true; video.playsInline = true; video.preload = 'none';
          video.setAttribute('aria-hidden', 'true'); video.dataset.src = entry.motion; video.dataset.poster = entry.still;
          frame.append(video, el('span', 'av-motion-badge', 'Motion'));
        }
      } else {
        const pending = klass.route === 'mujoco.filament' && card.filament_pending;
        const classPending = Array.isArray(card.preview_pending) && card.preview_pending.includes(klass.key);
        const correction = classPending && Array.isArray(card.preview_corrections) && card.preview_corrections.includes(klass.key);
        const placeholder = el('div', 'av-placeholder');
        placeholder.append(el('span', '', pending ? 'Filament preview pending' :
          correction ? 'Preview pending correction' : classPending ? 'Preview pending' : 'Not rendered yet'));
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
    const gatedPreview = nc && typeof card.no_public_preview === 'string' && card.no_public_preview;
    const article = el('article', `av-card${compact ? ' av-card--media' : ''}`);
    article.id = slug(card.id); article.dataset.avCard = ''; article.dataset.kind = card.kind;
    if (compact && !gatedPreview) {
      const thumb = el('div', `av-thumb av-thumb--${card.kind}`);
      if (media(card.media.preview?.still)) thumb.append(img(card.media.preview.still, card.title, 640, card.kind === 'hdri' ? 320 : 640));
      article.append(thumb);
    } else if ((!layout || Object.keys(card.media).length) && !card.correction_pending && !gatedPreview) {
      article.append(mediaPanel(card, classes));
    }
    const body = el('div', 'av-body'), header = el('header', 'av-head');
    const more = details('Details', 'av-details av-more');
    header.append(el('h3', 'av-title', card.title), el('span', 'av-version', `v${card.version}`));
    body.append(header, el('code', 'av-id', card.id));
    if (card.subtitle) body.append(el('p', 'av-sub', card.subtitle));
    if (layout) body.append(el('p', 'av-note', 'Scene layout recipe with pinned assets and placements.'));
    for (const [data, label] of [[card.scan_artifact, 'Upstream scan artifact'],
      [card.collision_limitation, 'Collision limitation']]) {
      if (data?.label !== label || typeof data.detail !== 'string') continue;
      const note = el('p', 'av-note');
      note.append(el('strong', '', label), document.createTextNode(` — ${data.detail}`));
      body.append(note);
    }
    if (card.correction_pending) body.append(el('p', 'av-note', 'Preview correction pending. No preview is shown for this version.'));
    if (gatedPreview) {
      body.append(el('p', 'av-note', 'No public preview. The available preview evidence is gated.'),
        el('p', 'av-note', `Verification — ${gatedPreview}`));
    }
    const tags = el('div', 'av-badges'); tags.append(badge(nc ? 'nc' : 'public', nc ? 'NC · gated package' : 'Public'));
    const min = card.min_unienv_sim;
    if (newer(min, root.dataset.loader) || Number(card.asset_spec || 1) > Number(root.dataset.spec)) {
      tags.append(badge('staged', 'Requires newer UniEnv Sim docs / loader'));
      body.append(el('p', 'av-note', [min && `Requires UniEnv Sim ${min} or later`, card.asset_spec && `asset spec ${card.asset_spec}`]
        .filter(Boolean).join(' · ')));
    }
    body.append(tags);
    if (nc) {
      const note = el('p', 'av-note', layout ? 'To load the NC layout, ' :
        `${gatedPreview ? '' : 'Previews are public. '}To load the NC package, `);
      note.append(link('https://huggingface.co/datasets/UniEnvOrg/unienv-sim-assets-nc', 'request access on Hugging Face'),
        document.createTextNode(' and authenticate your local client.')); body.append(note);
    }
    const row = entry.versions.find(v => v.version === card.version);
    const fullRef = (r) => r && /^UniEnvOrg\/unienv-sim-assets(?:-nc)?$/.test(r.repo) && semver(r.version) &&
      /^sha256:[a-f0-9]{64}$/.test(r.digest) ? `hf://${r.repo}/${card.id}@${r.version}#${r.digest}` : null;
    const alternatives = entry.versions.filter(v => v.version !== card.version && fullRef(v));
    for (const [label, pre] of [['Older published versions', false], ['Prereleases (exact opt-in)', true]]) {
      const refs = alternatives.filter(v => Boolean(semver(v.version)[4]) === pre);
      if (!refs.length) continue;
      const other = details(label, 'av-details'); const names = el('ul');
      for (const v of refs) {
        const li = el('li'); li.append(el('code', '', fullRef(v))); names.append(li);
      }
      other.append(names); more.append(other);
    }
    more.append(el('p', 'av-licence-line', `Licences: ${(card.licenses || []).join(', ')}`));
    if (card.license_rows?.length) {
      const backing = details('Licence files and parts', 'av-details'), table = el('table', 'av-licences');
      for (const row of card.license_rows) {
        const tr = el('tr'); tr.append(el('th', '', row.file || row.part), el('td', '', row.license || '—')); table.append(tr);
      }
      backing.append(table); more.append(backing);
    }
    const showcase = showcaseNotes(card);
    if (showcase) more.append(showcase);
    if (!nc && !compact && !layout) {
      more.append(parity(card.parity || {}, 'Loaded parity (G7)', base, context));
      const mr = card.id.startsWith('robots/assembled/') && matrixRows[card.id.split('/').at(-1)];
      if (mr && context.matrix?.[mr]) more.append(parity(context.matrix[mr], `Collection checks · ${mr.replaceAll('_', ' ')}`, base, context));
    }
    if (layout && card.layout_parts?.length) {
      const parts = details('Pinned scene assets', 'av-details'); const list = el('ul');
      for (const ref of card.layout_parts) {
        if (typeof ref !== 'string') continue;
        const item = el('li'); item.append(el('code', '', ref)); list.append(item);
      }
      parts.append(list); more.append(parts);
    }
    const source = !nc && web(card.source?.url);
    if (source) { const p = el('p', 'av-sub', 'Source '); p.append(link(source, source.hostname)); if (card.source.rev) p.append(el('code', '', ` @ ${card.source.rev}`)); more.append(p); }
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
      const button = el('button', 'av-copy', 'Copy load code'); button.type = 'button'; button.dataset.avCopy = '';
      button.setAttribute('aria-label', `Copy load code for ${card.title}`);
      snippet.append(pre); more.append(snippet);
      const actions = el('div', 'av-actions'); actions.append(button); body.append(actions);
    }
    body.append(more); article.append(body); return article;
  }
  const json = async (url, signal) => {
    const r = await fetch(url, { credentials: 'omit', signal: signal || AbortSignal.timeout(15000) });
    if (!r.ok) throw new Error(`Catalogue request failed (${r.status})`);
    return [await r.json(), r];
  };
  function objectCollections(index) {
    const collections = new Map(), locations = new Map();
    for (const entry of index.assets) {
      if (!objectSections.has(entry.section)) continue;
      const name = collectionName(entry.id);
      if (!collections.has(name)) collections.set(name, []);
      collections.get(name).push(entry);
    }
    for (const [name, entries] of collections) {
      entries.sort((a, b) => lexical(a.id, b.id));
      entries.forEach((entry, i) => locations.set(entry.id, { name, page: 1 + Math.floor(i / collectionPageSize) }));
    }
    const ordered = [...collections].sort(([a], [b]) => lexical(collectionLabel(a), collectionLabel(b)) || lexical(a, b));
    return { collections: new Map(ordered), locations };
  }
  function sectionURL(base, section, page = 1, collection, filters) {
    const u = new URL(`${section}/`, base);
    if (collection !== undefined) u.searchParams.set('collection', collection);
    if (page > 1) u.searchParams.set('page', page);
    if (filters?.term) u.searchParams.set('filter', filters.term);
    if (filters?.kind) u.searchParams.set('kind', filters.kind);
    return u;
  }
  function target(base, entry, objects) {
    const location = objects.locations.get(entry.id);
    const u = location ? sectionURL(base, 'objects', location.page, location.name) :
      sectionURL(base, entry.section, entry.page);
    u.hash = slug(entry.id);
    return u;
  }
  function collectionLinks(base, objects, current) {
    const groups = el('ul', 'av-section-links');
    for (const [name, group] of objects.collections) {
      const anchor = catalogueLink(sectionURL(base, 'objects', 1, name), `${collectionLabel(name)} (${group.length})`);
      if (name === current) anchor.setAttribute('aria-current', 'page');
      const li = el('li'); li.append(anchor); groups.append(li);
    }
    return groups;
  }
  function overview(index, root, base, objects) {
    const body = root.querySelector('[data-av-content]');
    const groups = el('ul', 'av-sections');
    const number = n => n.toLocaleString('en-US');
    const total = Object.entries(index.sections).filter(([k]) => k !== 'tests').reduce((sum, [, v]) => sum + v.count, 0);
    const tests = index.sections.tests.count;
    const counts = el('p', 'av-muted', `${number(total)} assets, plus ${number(tests)} test ${tests === 1 ? 'asset' : 'assets'} counted separately.`);
    for (const [s, title] of Object.entries(sections)) {
      const count = s === 'objects' ? objects.locations.size : index.sections[s].count;
      const members = index.assets.filter(a => (s === 'objects' ? objectSections.has(a.section) : a.section === s) && media(a.still));
      const picture = members.find(a => a.id === covers[s]) || members[0];
      const card = link(sectionURL(base, s), '');
      const frame = el('span', 'av-section-image');
      if (picture) frame.append(img(picture.still, ''));
      card.append(frame, el('strong', '', title), el('span', 'av-muted', number(count)));
      const li = el('li'); li.append(card); groups.append(li);
    }
    const input = el('input', 'av-search'); input.type = 'search'; input.placeholder = 'Search all asset names and IDs';
    input.setAttribute('aria-label', input.placeholder);
    const results = el('ul', 'av-search-results'); const more = el('p', 'av-muted');
    function search() {
      results.replaceChildren(); more.textContent = '';
      const term = input.value.trim().toLowerCase(); if (!term) return;
      const matches = index.assets.filter(a => searchable(a).includes(term));
      for (const a of matches.slice(0, 60)) {
        const li = el('li'); li.append(catalogueLink(target(base, a, objects), a.title), el('code', '', a.id)); results.append(li);
      }
      more.textContent = matches.length > 60 ? `Showing 60 of ${matches.length} matches; refine your search.` :
        matches.length ? `${matches.length} matches.` : 'No assets match.';
    }
    input.addEventListener('input', search); body.append(input, more, results, counts, groups);
  }
  const searchable = entry => [entry.id, entry.title, ...entry.search].join(' ').toLowerCase();
  function pageLinks(count, current, pageURL) {
    const nav = el('nav', 'av-pagination'); nav.setAttribute('aria-label', 'Catalogue pages');
    for (let page = 1; page <= count; page++) {
      if (page !== 1 && page !== count && Math.abs(page - current) > 2) {
        if (nav.lastChild?.tagName !== 'SPAN') nav.append(el('span', 'av-muted', '…'));
        continue;
      }
      const anchor = catalogueLink(pageURL(page), String(page));
      anchor.setAttribute('aria-label', `Page ${page}`);
      if (page === current) anchor.setAttribute('aria-current', 'page');
      nav.append(anchor);
    }
    return nav;
  }
  async function section(root, index, revision, base, objects) {
    const name = root.dataset.section, body = root.querySelector('[data-av-content]');
    const params = new URL(location.href).searchParams;
    const collection = name === 'objects' && params.has('collection') ? params.get('collection') : undefined;
    if (name === 'objects') {
      body.append(collectionLinks(base, objects, collection));
      if (collection !== undefined && !objects.collections.has(collection)) {
        body.append(el('p', '', 'No published assets in this collection.'));
        return;
      }
      if (collection !== undefined) body.append(el('h2', '', collectionLabel(collection)));
    }
    const entries = collection !== undefined ? objects.collections.get(collection) :
      index.assets.filter(a => name === 'objects' ? objectSections.has(a.section) : a.section === name)
        .sort((a, b) => lexical(a.id, b.id));
    const form = el('form', 'av-toolbar');
    form.setAttribute('aria-label', 'Filter assets');
    const kinds = ['', ...new Set(entries.map(a => a.kind))];
    const kind = el('select', 'av-kind-filter'); kind.setAttribute('aria-label', 'Asset kind');
    for (const k of kinds) {
      const opt = el('option', '', k ? k[0].toUpperCase() + k.slice(1) : 'All kinds'); opt.value = k; kind.append(opt);
    }
    kind.value = kinds.includes(params.get('kind')) ? params.get('kind') : '';
    const input = el('input', 'av-search'); input.type = 'search';
    input.placeholder = collection !== undefined ? 'Search this collection' : 'Search this section';
    input.setAttribute('aria-label', input.placeholder); input.value = params.get('filter') || '';
    const search = el('button', 'av-filter-submit', 'Search'); search.type = 'submit';
    form.append(kind, input, search);
    const summary = el('p', 'av-muted'); summary.setAttribute('role', 'status');
    const pageNav = el('div');
    const grid = el('div', `av-grid${['hdri', 'textures'].includes(name) ? ' av-grid--media' : name === 'robots' ? ' av-grid--wide' : ''}`);
    body.append(form, summary, grid, pageNav);

    const shards = new Map();
    let context, generation = 0, debounce;
    function cardShard(section, page) {
      if (!Object.hasOwn(sections, section) && !objectSections.has(section)) throw new Error('Invalid catalogue section');
      const path = `catalog/${section}${page > 1 ? `-${page}` : ''}.json`;
      const ref = index.sections[section]?.pages.find(row => row.number === page);
      if (!Number.isSafeInteger(page) || page < 1 || ref?.path !== path) throw new Error('Invalid catalogue shard path');
      if (!shards.has(path)) {
        shards.set(path, json(`${hub}${revision}/${path}`).then(([shard]) => {
          if (shard.schema !== 1 || shard.section !== section || shard.page !== page || shard.cards.length !== ref.count) {
            throw new Error('The catalogue shard did not match the index');
          }
          return new Map(shard.cards.map(card => [card.id, card]));
        }).catch(error => { shards.delete(path); throw error; }));
      }
      return shards.get(path);
    }
    async function show(wanted, updateURL) {
      const pass = ++generation, term = input.value.trim().toLowerCase();
      const matches = entries.filter(a => (!kind.value || a.kind === kind.value) && (!term || searchable(a).includes(term)));
      const pages = Math.ceil(matches.length / collectionPageSize);
      const current = Math.min(Math.max(1, Number.isSafeInteger(wanted) ? wanted : 1), pages || 1);
      const start = (current - 1) * collectionPageSize;
      const visible = matches.slice(start, start + collectionPageSize);
      const url = page => sectionURL(base, name, page, collection, { term, kind: kind.value });
      if (updateURL) history.replaceState(history.state, '', url(current));
      pageNav.replaceChildren(...(pages > 1 ? [pageLinks(pages, current, url)] : []));
      grid.replaceChildren();
      summary.textContent = visible.length ? 'Loading matching assets…' : `No matches · ${entries.length} assets in this view`;
      if (!visible.length) return;
      try {
        context ||= json(new URL('viewer-context.json', base)).then(([data]) => data).catch(() => ({}));
        const [records, metadata] = await Promise.all([
          Promise.all(visible.map(entry => cardShard(entry.section, entry.page).then(cards => cards.get(entry.id)))), context]);
        if (!root.isConnected || pass !== generation) return;
        const nodes = visible.map((entry, i) => {
          const card = records[i];
          if (!card || entry.version !== card.version || entry.kind !== card.kind || !/^[a-z0-9_\/-]+$/.test(card.id)) {
            throw new Error('The catalogue card did not match the index');
          }
          return cardNode(card, entry, index.classes, root, base, metadata);
        });
        grid.replaceChildren(...nodes);
        const number = n => n.toLocaleString('en-US');
        summary.textContent = `${number(start + 1)}–${number(start + visible.length)} of ${number(matches.length)} ` +
          (matches.length === entries.length ? 'assets' : `matches, from ${number(entries.length)} assets`);
        document.dispatchEvent(new Event('unienv:catalogue-mounted'));
        if (location.hash) requestAnimationFrame(() => document.getElementById(location.hash.slice(1))?.scrollIntoView());
      } catch (error) {
        if (!root.isConnected || pass !== generation) return;
        console.warn('Asset catalogue:', error.message);
        const retry = el('button', 'av-filter-submit', 'Retry'); retry.type = 'button';
        retry.addEventListener('click', () => show(current, false));
        summary.textContent = 'The matching asset cards could not be loaded. ';
        summary.append(retry);
      }
    }
    form.addEventListener('submit', event => { event.preventDefault(); clearTimeout(debounce); show(1, true); });
    kind.addEventListener('change', () => { clearTimeout(debounce); show(1, true); });
    input.addEventListener('input', () => {
      ++generation; clearTimeout(debounce); debounce = setTimeout(() => show(1, true), 180);
    });
    // A link to one asset opens the page that holds it, whatever page size the link was made with.
    const linked = location.hash ? entries.findIndex(a => `#${slug(a.id)}` === location.hash) : -1;
    const filtered = Boolean(input.value || kind.value);
    await show(linked >= 0 && !filtered ? 1 + Math.floor(linked / collectionPageSize) : Number(params.get('page') || 1), false);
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
      if (index.schema !== 1 || !/^[a-f0-9]{40}$/.test(revision) || !Array.isArray(index.assets) ||
          [...Object.keys(sections), ...objectSections].some(key => !index.sections[key])) {
        throw new Error('This docs version cannot read the catalogue format');
      }
      if (!root.isConnected) return;
      const objects = objectCollections(index);
      if (root.dataset.section) await section(root, index, revision, base, objects);
      else overview(index, root, base, objects);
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
