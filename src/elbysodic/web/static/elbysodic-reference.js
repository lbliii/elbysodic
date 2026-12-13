// Enhance ordinary local links. Only a deliberate preview can request data.

const kinds = { characters: 'Character', boards: 'Place', wanted: 'Wanted', world: 'Lore' };
const text = (el) => el?.textContent.trim().replace(/\s+/g, ' ') || '';
function identify(link) {
  if (!link || link.closest('[inert],.elbysodic-prose-body,[contenteditable]')) return;
  const inline = link.hasAttribute('data-reference-inline');
  if (!inline && link.closest('form')) return;
  if (!URL.canParse(link.href, location.href)) return;
  const url = new URL(link.href, location.href);
  if (url.origin !== location.origin || url.username || url.password) return;
  if (link.closest('.elbysodic-public-scene-preview')) {
    const slug = url.searchParams.get('profile');
    if (
      !slug ||
      url.pathname !== location.pathname ||
      !link.closest('.rb-public-cast,.elbysodic-post__poster')
    )
      return;
    const post = link.closest('article');
    const title = text(
      link.querySelector('strong') || post?.querySelector('.elbysodic-post__poster-name'),
    );
    if (!title) return;
    const body = post?.querySelector('.elbysodic-post-content');
    const summary = [...(body?.querySelectorAll('p') || [])].map(text).join(' ') || text(body);
    return {
      key: slug,
      kind: 'Character',
      title,
      href: link.href,
      local: {
        title,
        kind: 'In this scene',
        image: (post || link).querySelector('img')?.src,
        subtitle: text(post?.querySelector('.elbysodic-post__poster-tagline')),
        summary: summary.length > 220 ? summary.slice(0, 220) + '…' : summary,
        traits: [],
      },
    };
  }
  const realm = location.pathname.match(/^\/c\/[\w-]+(?=\/|$)/)?.[0] || '';
  if (!url.pathname.startsWith(realm + '/') || url.pathname === location.pathname) return;
  const path = url.pathname.slice(realm.length);
  if (path.endsWith('/new')) return;
  if (!/^\/(characters\/[\w-]+(\/hooks\/[\w-]+)?|(wanted|world|boards)\/[\w-]+)$/.test(path)) return;
  const kind = path.includes('/hooks/') ? 'Plot hook' : kinds[path.split('/')[1]];
  const title =
    (inline && link.closest('[data-elbysodic-spotlight-item]')?.dataset.elbysodicSpotlightTitle) ||
    text(link.closest('.rb-hook')?.querySelector('summary')).replace(/^Hook · /, '') ||
    text(link.querySelector('h2,h3,strong')) ||
    link.ariaLabel ||
    link.title ||
    text(link) ||
    path.split('/').pop().replaceAll('-', ' ');
  return {
    key: path,
    kind,
    title: title.replace(/^View (.*)[’']s profile$/, '$1').slice(0, 100),
    href: url.pathname,
  };
}
function element(tag, value) {
  const el = document.createElement(tag);
  el.textContent = value;
  return el;
}
function render(content, card) {
  const copy = element('div', '');
  copy.append(element('small', card.kind), element('h2', card.title));
  for (const value of [card.subtitle, card.summary]) if (value) copy.append(element('p', value));
  if (card.traits?.length) copy.append(element('small', card.traits.join(' · ')));
  if (card.note) copy.append(element('p', card.note));
  content.replaceChildren(copy);
  if (card.image && /^(https?:\/\/|\/(?!\/))/i.test(card.image)) {
    const img = new Image();
    img.alt = '';
    img.referrerPolicy = 'no-referrer';
    img.onerror = () => img.remove();
    img.src = card.image;
    content.prepend(img);
  }
}
async function fetchCard(item, signal) {
  const response = await fetch(item.href + '?view=reference', {
    signal,
    cache: 'no-store',
    redirect: 'error',
    mode: 'same-origin',
  });
  if (!response.ok) throw Error('Unavailable');
  return response.json();
}
export function setupGuide(panel, resolve = identify, load = fetchCard) {
  const find = (name) => panel.querySelector('[data-reference-' + name + ']');
  const search = panel.querySelector('form'),
    index = find('index'),
    guide = panel.querySelector('[data-reference]');
  const list = find('list'),
    detail = find('detail'),
    back = find('back'),
    content = find('content'),
    retry = find('retry'),
    open = find('open');
  let request, current, previous;
  const focus = (el) => el?.focus({ preventScroll: true });
  function cancel() {
    request?.abort();
    request = null;
  }
  function mode(view) {
    cancel();
    const searching = view === 'Search';
    panel.ariaLabel = view;
    search.hidden = !searching;
    guide.hidden = searching;
    index.hidden = !searching || !list.childElementCount;
    list.hidden = view !== 'On this page';
    detail.hidden = view !== 'Preview';
    back.querySelector('span').textContent = list.hidden ? 'On this page' : 'Search';
    if (!panel.matches(':popover-open')) panel.showPopover();
    panel.scrollTop = 0;
  }
  function browse() {
    mode('On this page');
    const row = previous || list.firstElementChild;
    focus(row);
    row?.scrollIntoView({ block: 'nearest' });
  }
  async function show(item) {
    current = item;
    mode('Preview');
    focus(back);
    retry.hidden = true;
    open.href = item.href;
    open.textContent = item.kind === 'Character' ? 'Open profile' : 'Open full page';
    if (item.local) {
      render(content, item.local);
      return;
    }
    content.textContent = 'Loading ' + item.title + '…';
    const controller = (request = new AbortController());
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const card = await load(item, controller.signal);
      if (!card.title) throw Error('Unavailable');
      if (request === controller) render(content, card);
    } catch {
      if (request !== controller) return;
      content.textContent = 'Couldn’t load this preview. The page may have changed.';
      retry.hidden = false;
    } finally {
      clearTimeout(timer);
    }
  }
  index.onclick = () => {
    browse();
  };
  back.onclick = () => {
    if (list.hidden) browse();
    else {
      mode('Search');
      focus(search.querySelector('input[type=search]'));
    }
  };
  find('close').onclick = () => panel.hidePopover();
  retry.onclick = () => show(current);
  panel.addEventListener('beforetoggle', (event) => {
    if (event.newState !== 'closed') return;
    cancel();
    previous = current = null;
    content.replaceChildren();
    guide.hidden = true;
    search.hidden = false;
    index.hidden = !list.childElementCount;
    panel.ariaLabel = 'Search';
  });
  function shortcut(event) {
    if (event.key !== 'Enter' || !event.altKey || event.defaultPrevented) return;
    const item = resolve(event.target.closest('a[href]'));
    if (!item) return;
    event.preventDefault();
    show(item);
  }
  return function refresh(main) {
    main.addEventListener('keydown', shortcut);
    const items = new Map();
    const links = new WeakMap();
    for (const link of main.querySelectorAll('a[href]')) {
      const item = resolve(link);
      if (!item) continue;
      links.set(link, item);
      if (link.hasAttribute('data-reference-inline')) {
        link.setAttribute('aria-haspopup', 'dialog');
        link.onclick = (event) => {
          if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
          event.preventDefault();
          focus(link);
          show(item);
        };
      }
      link.setAttribute('aria-keyshortcuts', 'Alt+Enter');
      if (!items.has(item.key) || item.local?.summary || link.matches('h2 a,h3 a'))
        items.set(item.key, item);
    }
    list.replaceChildren();
    for (const item of items.values()) {
      const row = element('button', '');
      row.type = 'button';
      row.append(element('small', item.kind), element('span', item.title));
      row.onclick = () => {
        previous = row;
        show(item);
      };
      list.append(row);
    }
    index.querySelector('span').textContent = items.size;
    index.hidden = !items.size;
    for (const button of main.querySelectorAll('[data-reference-action],[data-reference-guide]')) {
      const item = links.get(button.closest('[data-reference-card]')?.querySelector('a[href]'));
      button.hidden = button.hasAttribute('data-reference-action') ? !item : !items.size;
      button.onclick = () => {
        focus(button);
        item ? show(item) : browse();
      };
    }
  };
}
const panels = new WeakMap();
function init() {
  const panel = document.getElementById('ribbon-search'),
    main = document.getElementById('main');
  if (!main || !panel?.showPopover || !panel.querySelector('[data-reference]')) return;
  if (!panels.has(panel)) panels.set(panel, setupGuide(panel));
  if (!panel.matches(':popover-open')) panels.get(panel)(main);
}
document.addEventListener('htmx:beforeSwap', (event) => {
  if (event.detail?.target?.matches('body,main,#page-root'))
    document.querySelector('#ribbon-search:popover-open')?.hidePopover();
});
document.addEventListener('htmx:afterSettle', init);
init();
