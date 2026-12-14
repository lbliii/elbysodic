import { sections } from './catalog.js?v=continuity-1';

const $ = (id) => document.getElementById(id);
const sprite = '../icons/sidebar.svg#elbysodic-icon-';
const icon = (name) =>
  '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="' + sprite + name + '"></use></svg>';
for (const el of document.querySelectorAll('[data-icon]')) el.innerHTML = icon(el.dataset.icon);
const records = Object.entries(sections).flatMap(([group, items]) =>
  items.map(([id, title, lead, states, sources, keys, transition]) => ({
    id,
    group,
    title,
    lead,
    sources: sources.split(' '),
    keys,
    transition,
    states: states.split('|').map((s) => s.split('=')),
  })),
);
let entry,
  fixtures,
  primary,
  secondary,
  compare = false;
const root = document.documentElement;
const compact = matchMedia('(max-width:880px)');
const reduce = matchMedia('(prefers-reduced-motion:reduce)');
const pressed = (id) => $(id).getAttribute('aria-pressed') === 'true';
const toggle = (id, value = !pressed(id)) => $(id).setAttribute('aria-pressed', String(value));
const create = (tag, txt, cls) => {
  const el = document.createElement(tag);
  if (txt) el.textContent = txt;
  if (cls) el.className = cls;
  return el;
};
function menu(open) {
  $('library').classList.toggle('open', open);
  $('menu').setAttribute('aria-expanded', String(open));
  $('piece').inert = open;
  if (open) $('filter').focus();
}
function list() {
  const fragment = document.createDocumentFragment();
  const q = $('filter').value.trim().toLowerCase();
  let prev = '';
  for (const r of records) {
    const match = [
      r.group,
      r.title,
      r.lead,
      r.states.map((s) => s[0]).join(' '),
      r.keys,
      ...r.sources,
      ...r.sources.flatMap((f) => fixtures.api[f]),
    ]
      .join(' ')
      .toLowerCase();
    if (!match.includes(q)) continue;
    if (prev !== r.group) fragment.append(create('h2', r.group));
    prev = r.group;
    const link = create('a', r.title);
    link.href = '#' + r.id;
    if (entry === r) link.setAttribute('aria-current', 'page');
    fragment.append(link);
  }
  if (!prev) fragment.append(create('p', 'No matching components. Try “post” or “claim”.'));
  $('list').replaceChildren(fragment);
}
function sync() {
  document.querySelectorAll('iframe').forEach((f) => {
    const r = f.contentDocument?.documentElement;
    if (!r) return;
    r.dataset.theme = root.dataset.theme;
    r.toggleAttribute('data-still', root.hasAttribute('data-still'));
    f.contentWindow.dispatchEvent(new Event('gallerychange'));
  });
}
function motion() {
  $('motion').disabled = reduce.matches;
  root.toggleAttribute('data-still', reduce.matches || pressed('motion'));
  $('motion').title = reduce.matches ? 'Reduced by your device' : 'Reduce motion';
  sync();
}
function stateName(which) {
  return entry.states[which][1];
}
function write(frame, which) {
  const [base, variant = ''] = stateName(which).split('.');
  frame.title = entry.title + ' · ' + entry.states[which][0];
  frame.example = { base, variant, fixtures };
  frame.srcdoc =
    '<!doctype html><html lang="en" data-theme="' +
    root.dataset.theme +
    '" ' +
    (root.hasAttribute('data-still') ? 'data-still' : '') +
    '><head><title>' +
    frame.title +
    '</title>' +
    '<meta http-equiv="Content-Security-Policy" content="connect-src &#39;none&#39;; form-action &#39;none&#39;; object-src &#39;none&#39;">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="../elbysodic-theme.css?v=continuity-1">' +
    '<link rel="stylesheet" href="specimen.css"></head><body class="rb-shell"><main id="example"></main><p id="status" role="status"></p>' +
    '<script src="specimen.js?v=system-2"></script><script src="../elbysodic-shell.js?v=continuity-1"></script>' +
    (base === 'references' ? '<script type="module" src="references.js?v=system-2"></script>' : '') +
    (base === 'composer'
      ? '<script src="../elbysodic-composer.js?v=continuity-1"></script><script src="https://cdn.jsdelivr.net/npm/alpinejs@3.15.8/dist/cdn.min.js"></script>'
      : '') +
    '</body></html>';
}
function frame(side, keep = false) {
  const holder = keep ? $('stage').firstElementChild : create('div', '', 'frame');
  const f = keep ? holder.querySelector('iframe') : create('iframe');
  holder.querySelector('.cap')?.remove();
  if (compare && side) {
    const cap = create('label', null, 'cap');
    const select = create('select');
    cap.append('Compare with', select);
    entry.states.forEach(([label], i) => select.add(new Option(label, i)));
    select.selectedIndex = secondary;
    select.setAttribute('aria-label', 'Comparison state');
    select.onchange = () => {
      secondary = select.selectedIndex;
      write(f, secondary);
      address();
    };
    holder.prepend(cap);
  } else if (compare) {
    holder.prepend(create('div', entry.states[primary][0], 'cap'));
  }
  if (!keep) {
    holder.append(f);
    $('stage').append(holder);
    write(f, side ? secondary : primary);
  }
}
function paint(keep = false) {
  $('feedback').textContent = '';
  $('probe').textContent = 'Hover, press or focus a component to inspect its state.';
  $('stage').classList.toggle('pair', compare);
  if (!keep) $('stage').replaceChildren();
  else $('stage').children[1]?.remove();
  frame(false, keep);
  if (compare) frame(true);
  mark();
}
function mark() {
  [...$('states').children].forEach((b, i) => b.setAttribute('aria-pressed', i === primary));
}
function address() {
  history.replaceState(
    null,
    '',
    '#' + entry.id + '/' + stateName(primary) + (compare ? '/' + stateName(secondary) : ''),
  );
}
function render() {
  const [id, first, other] = location.hash.slice(1).split('/');
  entry = records.find((r) => r.id === id) || records[0];
  const n = records.indexOf(entry);
  primary = Math.max(
    0,
    entry.states.findIndex((s) => s[1] === first),
  );
  secondary = entry.states.findIndex((s) => s[1] === other);
  compare = secondary >= 0;
  if (!compare) secondary = (primary + 1) % entry.states.length;
  toggle('compare', compare);
  document.title = entry.title + ' · Elbysodic gallery';
  $('prev').href = '#' + records[(n + records.length - 1) % records.length].id;
  $('next').href = '#' + records[(n + 1) % records.length].id;
  $('title').textContent = entry.title;
  $('path').replaceChildren(
    entry.group,
    create('span', String(n + 1).padStart(2, '0') + ' / ' + records.length),
  );
  $('lead').textContent = entry.lead;
  $('keys').textContent = entry.keys;
  $('transition').textContent =
    entry.transition ||
    'Links respond on hover and show a separate focus ring. Switching examples replaces the content immediately.';
  $('states').replaceChildren(
    ...entry.states.map(([label], i) => {
      const b = create('button', label);
      b.onclick = () => {
        const frame = $('stage').querySelector('iframe');
        const prior = stateName(primary);
        primary = i;
        mark();
        address();
        $('feedback').textContent = '';
        $('probe').textContent = 'Hover, press or focus a component to inspect its state.';
        const next = stateName(i);
        if (
          ['post', 'post.note', 'post.hook'].includes(prior) &&
          ['post', 'post.note', 'post.hook'].includes(next) &&
          frame.contentDocument.querySelector('[data-view-tab]')
        ) {
          const doc = frame.contentDocument;
          doc.querySelector('[data-view-tab="' + (next === 'post' ? 0 : 1) + '"]').click();
          const hook = doc.querySelector('.rb-hook');
          if (hook) hook.open = next === 'post.hook';
          b.focus({ preventScroll: true });
          frame.title = entry.title + ' · ' + entry.states[i][0];
        } else write(frame, i);
        if (compare) $('stage').querySelector('.cap').textContent = label;
      };
      return b;
    }),
  );
  $('api').replaceChildren(
    create(
      'p',
      'Source modules and inputs · ' +
        entry.sources.length +
        ' linked. Fixed demo data replaces live requests. Parentheses show template defaults.',
    ),
  );
  for (const file of entry.sources) {
    const section = create('section'),
      link = create('a', file);
    link.href =
      'https://github.com/lbliii/elbysodic/blob/codex/plume-writer/src/elbysodic/web/' +
      (file.endsWith('plume') ? 'views/' : 'pages/_components/') +
      file;
    link.target = '_blank';
    link.rel = 'noopener';
    section.append(link, create('code', fixtures.api[file].join('\n') || 'No caller inputs'));
    $('api').append(section);
  }
  const roles = create('p', 'Variants · ' + entry.states.map((s) => s[0]).join(' / '));
  $('api').prepend(roles);
  $('contract').open = false;
  menu(false);
  $('filter').value = '';
  list();
  paint();
  const active = $('list').querySelector('[aria-current]');
  if (active) active.scrollIntoView({ block: 'nearest' });
  window.scrollTo(0, 0);
}
$('inspect').onclick = () => {
  toggle('inspect');
  $('probe').hidden = !pressed('inspect');
};
$('width').onclick = () => {
  toggle('width');
  $('stage').classList.toggle('phone', pressed('width'));
};
$('reset').onclick = () => {
  paint();
  $('feedback').textContent = 'Example reset.';
};
$('theme').onclick = () => {
  const light = root.dataset.theme !== 'light';
  const roots = [
    root,
    ...Array.from(document.querySelectorAll('iframe'), (f) => f.contentDocument?.documentElement).filter(
      Boolean,
    ),
  ];
  roots.forEach((el) => el.setAttribute('data-changing-palette', ''));
  root.dataset.theme = light ? 'light' : 'dark';
  $('theme').innerHTML = icon(light ? 'sun' : 'moon');
  $('theme').setAttribute('aria-label', ($('theme').title = light ? 'Dark theme' : 'Light theme'));
  sync();
  for (const el of roots) {
    void el.offsetHeight;
    el.removeAttribute('data-changing-palette');
  }
};
$('compare').onclick = () => {
  compare = !compare;
  toggle('compare', compare);
  if (compare && primary === secondary) secondary = (primary + 1) % entry.states.length;
  paint(true);
  address();
};
$('motion').onclick = () => {
  toggle('motion');
  motion();
};
$('filter').oninput = list;
$('menu').onclick = () => menu(!$('library').classList.contains('open'));
$('list').onclick = (e) => {
  if (e.target.matches('a')) {
    const same = e.target.hash === location.hash;
    if (same) menu(false);
    $('filter').value = '';
    if (same) list();
    requestAnimationFrame(() => $('piece').focus({ preventScroll: true }));
  }
};
document.onkeydown = (e) => {
  if (e.key === '/' && !e.metaKey && !e.ctrlKey && e.target !== $('filter')) {
    e.preventDefault();
    if (compact.matches) menu(true);
    $('filter').focus();
  }
  if (e.key === 'Enter' && e.target === $('filter')) $('list').querySelector('a')?.click();
  if (e.key === 'Escape') {
    $('filter').value = '';
    list();
    if (compact.matches) {
      menu(false);
      $('menu').focus();
    }
  }
};
compact.onchange = () => menu(false);
reduce.onchange = motion;
motion();
fetch('fixtures.json?v=continuity-1')
  .then((r) => r.json())
  .then((data) => {
    fixtures = data;
    render();
    window.addEventListener('hashchange', render);
  })
  .catch(() => {
    $('lead').textContent = 'The examples could not load. Refresh to retry.';
  });
