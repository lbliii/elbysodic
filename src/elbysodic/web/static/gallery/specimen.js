// One disposable preview. Never submit a form, follow an app URL or use app storage.
(() => {
  const {
    base,
    variant: v,
    fixtures: { fragments: f, icons },
  } = window.frameElement.example;
  const $ = (s) => document.querySelector(s),
    all = (s) => [...document.querySelectorAll(s)];
  const main = $('#example');
  const say = (text) => ($('#status').textContent = text);
  const memory = new Map();
  Object.defineProperty(window, 'localStorage', {
    value:
      v === 'blocked'
        ? null
        : {
            getItem: (k) => memory.get(k) ?? null,
            setItem: (k, x) => memory.set(k, String(x)),
            removeItem: (k) => memory.delete(k),
            key: (n) => [...memory.keys()][n],
            get length() {
              return memory.size;
            },
          },
  });
  function scriptless(markup) {
    const t = document.createElement('template');
    t.innerHTML = markup;
    for (const a of t.content.querySelectorAll('a')) {
      a.dataset.to ||= a.getAttribute('href');
      a.href = '#';
    }
    main.replaceChildren(t.content);
  }
  const edit =
    '<label class="eb-field"><span class="eb-field__label">Character name</span><input class="eb-field__input" id="name" placeholder="A name for the roster"></label>';
  const examples = {
    prose:
      '<div class="elbysodic-prose-body elbysodic-post-content"><p>“There was a light on in the archive last night.”</p><p>Ren held the tape up to the window. Through the little circle of plastic she could see the entire city, upside down.</p>' +
      (v === 'quote'
        ? '<blockquote>Every wolf in the city lost the same hour.</blockquote>'
        : v === 'long'
          ? '<p>' + 'Even the clock above the door had gone quiet. '.repeat(22) + '</p>'
          : '<p><em>Then who turned it off?</em></p>') +
      '</div>',
    actions:
      '<div class="examples"><button class="eb-btn eb-btn--primary">Start scene</button><button class="eb-btn">Save draft</button><button class="eb-btn eb-btn--danger">Delete</button></div>',
    input: edit,
    inboxEmpty:
      '<div class="elbysodic-empty-policy"><h2>Caught up</h2><p>No notifications are waiting on you.</p></div>',
    save: '<form class="eb-stack"><label class="eb-field">Opening post<textarea class="eb-field__input" rows="4">Before the bell rang, I heard a voice in the stairwell.</textarea></label><div><button class="eb-btn eb-btn--primary">Save draft</button></div><p role="status"></p></form>',
    motion:
      '<div class="eb-stack"><div class="motion"><span></span></div><div class="eb-cluster"><button class="eb-btn eb-btn--primary">Play</button><small></small></div></div>',
    icons:
      '<div class="symbols">' +
      icons
        .map(
          (name) =>
            '<figure><svg aria-hidden="true" viewBox="0 0 24 24" width="' +
            (v ? 16 : 24) +
            '" height="' +
            (v ? 16 : 24) +
            '"><use href="../icons/sidebar.svg#elbysodic-icon-' +
            name +
            '"></use></svg><figcaption>' +
            name +
            '</figcaption></figure>',
        )
        .join('') +
      '</div>',
    type: '<div class="eb-stack"><span class="rb-kicker">Nocturne Row</span><h1 style="font-family:var(--rb-editorial)">The missing hour</h1><h2>Saint Orra Clinic</h2><div class="elbysodic-prose-body elbysodic-post-content"><p>When the moon slipped behind the clouds, the tape began to turn.</p></div><small>May 11 · Mara Voss</small></div>',
    colors: '<div class="tokens"></div>',
    limit:
      '<p role="alert" class="elbysodic-form-error">Too many login attempts. Wait 30 seconds, then try again.</p>',
  };
  let html = f[base] || examples[base];
  if (base === 'references') {
    main.style.minHeight = '34rem';
    html =
      f.guideButton +
      f.guidePanel +
      '<div class="elbysodic-post-list elbysodic-post-list--editorial-wrap">' +
      f.post +
      '</div>';
    main.classList.add('elbysodic-scene-reader-root');
  }
  if (['post', 'guest', 'outside', 'admin'].includes(base))
    html = '<div class="elbysodic-post-list elbysodic-post-list--editorial-wrap">' + html + '</div>';
  if (base === 'roster') html = '<div class="elbysodic-character-grid">' + html + '</div>';
  if (['post', 'outside', 'admin', 'guest', 'prose'].includes(base))
    main.classList.add('elbysodic-scene-reader-root');
  if (base === 'resume') html = '<div class="rb-queue">' + html + '</div>';

  if (base === 'claim') html = '<div role="table" aria-label="Claims">' + html + '</div>';
  if (base === 'admin') html += f.moderation;
  if (base === 'scene') {
    html +=
      '<aside class="gallery-panel" id="scene-inspector" popover role="dialog" aria-label="Scene context">' +
      f.context +
      '</aside>' +
      '<aside class="gallery-panel" id="elbysodic-writer-activity-drawer" popover role="dialog" aria-label="Writer activity"><button popovertarget="elbysodic-writer-activity-drawer" popovertargetaction="hide">Close</button>' +
      f.activity +
      '</aside>';
  }
  if (base === 'search') html += '<div class="results"></div>';
  scriptless(html);
  if (base === 'login') all('button').forEach((b) => (b.disabled = true));
  if (base === 'scene') {
    const close = $('.elbysodic-scene-grounding__close-panel');
    close.setAttribute('popovertarget', 'scene-inspector');
    close.setAttribute('popovertargetaction', 'hide');
    $('.elbysodic-scene-context-inspector-toggle').setAttribute('popovertarget', 'scene-inspector');
  }
  if (base === 'context') $('.elbysodic-scene-grounding__close-panel')?.remove();
  if (base === 'feature') {
    const save = $('button[aria-pressed]');
    if (save) {
      save.dataset.save = '';
      save.onclick = () => {
        const selected = save.getAttribute('aria-pressed') !== 'true';
        save.setAttribute('aria-pressed', String(selected));
        say(selected ? 'Saved in this preview.' : 'Removed from saved realms.');
      };
    }
  }

  if (base === 'composer') {
    const config = document.createElement('script');
    config.id = 'reply-composer-config';
    config.type = 'application/json';
    config.textContent = JSON.stringify({
      ...f.config,
      initialBody:
        v === 'empty' ? '' : 'The last train left at midnight. **Somebody** was still on the platform.',
      draftKey: 'gallery',
      selectedCharacterId:
        v === 'storm'
          ? f.config.characters.find((c) => c.name === 'Storm').id
          : f.config.selectedCharacterId,
    });
    document.body.append(config);
    $('form').removeAttribute('@submit');
    if (['picker', 'storm', 'disabled'].includes(v)) main.classList.add('picker');
    if (v === 'disabled') $('select').disabled = true;
  }
  if (base === 'post') {
    const shell = $('.elbysodic-post-shell');
    if (v === 'edited')
      $('.elbysodic-post__meta-line').insertAdjacentHTML('beforeend', '<span>edited May 12</span>');
    if (v === 'initial') $('.elbysodic-post__poster-media').innerHTML = '<span>R</span>';
    if (['double', 'hairline'].includes(v))
      shell.className = shell.className.replace(/border--\w+/, 'border--' + v);
    if (v === 'compact') shell.className = shell.className.replace(/density--\w+/, 'density--compact');
    if (v === 'block') shell.className = shell.className.replace(/accent--\w+/, 'accent--block');
  }
  if (v === 'open' && $('details')) $('details').open = true;
  if (v === 'system') document.documentElement.dataset.theme = 'system';
  if (v === 'selected') $('input').checked = true;
  function read() {
    $('.elbysodic-notification-card').classList.remove('elbysodic-notification-card--unread');
    $('.elbysodic-cluster span+span')?.remove();
    $('.elbysodic-reader-chip').classList.remove('elbysodic-reader-chip--strong');
  }
  if (base === 'alert' && v === 'read') read();
  function validate(input, reason) {
    const error = document.createElement('p');
    error.id = 'error';
    error.setAttribute('role', 'alert');
    error.textContent = reason;
    main.append(error);
    input.setAttribute('aria-describedby', 'error');
    input.setAttribute('aria-invalid', 'true');
    input.addEventListener('input', () => {
      const ok = input.value.trim() && input.validity.valid;
      error.hidden = !!ok;
      input.setAttribute('aria-invalid', String(!ok));
    });
  }
  if (base === 'palette') {
    const [color, hex] = all('input');
    color.oninput = () => {
      hex.value = color.value;
      hex.dispatchEvent(new Event('input'));
    };
    hex.oninput = () => {
      if (/^#[a-f0-9]{6}$/i.test(hex.value)) color.value = hex.value;
    };
    if (v === 'invalid') {
      hex.value = '#af';
      validate(hex, 'Enter a six-digit color, such as #a3424d.');
    }
  }
  if (base === 'input') {
    if (v === 'filled') $('input').value = 'Rogue';
    if (v === 'disabled') $('input').disabled = true;
    if (v === 'error') validate($('input'), 'Enter a character name.');
  }
  if (base === 'actions') {
    if (v === 'disabled') all('button').forEach((el) => (el.disabled = true));
    if (v === 'busy') {
      $('button').disabled = true;
      $('button').textContent = 'Starting…';
      $('button').setAttribute('aria-busy', 'true');
    }
    if (['press', 'hover', 'focus'].includes(v)) {
      // Pin the same CSS rule used by the app for inspection on touch devices.
      const pseudo = { hover: ':hover', press: ':active', focus: ':focus-visible' }[v];
      const style = document.createElement('style');
      function pin(rules) {
        for (const r of rules) {
          if (r.href?.includes('controls.css')) pin(r.styleSheet.cssRules);
          if (r.selectorText?.includes(pseudo))
            style.textContent += r.cssText.replaceAll(pseudo, '[data-pinned]');
        }
      }
      pin(document.styleSheets[0].cssRules);
      document.head.append(style);
      all('button').forEach((el) => (el.dataset.pinned = ''));
    }
  }
  if (base === 'motion') {
    const timing = '--elbysodic-motion-' + (v || 'feedback');
    $('.motion span').style.transition = 'transform var(' + timing + ')';
    $('small').textContent = getComputedStyle(main).getPropertyValue(timing);
    $('button').onclick = () => $('.motion').classList.toggle('play');
  }
  function save(state) {
    const b = $('button'),
      msg = $('[role=status]');
    b.disabled = state === 'busy' || state === 'saved';
    b.textContent = { error: 'Retry', busy: 'Saving…', saved: 'Saved' }[state] || 'Save draft';
    msg.textContent =
      { error: 'Could not save. Your words are still here.', saved: 'Draft saved in this preview.' }[
        state
      ] || '';
    b.setAttribute('aria-busy', String(state === 'busy'));
  }
  if (base === 'save') {
    save(v);
    $('textarea').oninput = () => save('');
  }
  function search() {
    const term = $('input').value.trim().toLowerCase(),
      found = term === 'rogue';
    $('.results').innerHTML = !term ? '' : found ? f.result : f.noMatch;
    say(!term ? '' : found ? 'One match.' : 'No matches.');
  }
  if (base === 'search') {
    $('input').value = v === 'empty' ? '' : v === 'none' ? 'North' : 'Rogue';
    search();
    $('input').oninput = () => {
      if (!$('input').value) search();
    };
  }
  function colors() {
    const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    function rgb(name) {
      ctx.fillStyle = getComputedStyle(main).getPropertyValue(name);
      ctx.fillRect(0, 0, 1, 1);
      return [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3);
    }
    const lum = (arr) =>
      arr.reduce(
        (n, c, i) =>
          n + [0.2126, 0.7152, 0.0722][i] * (c < 11 ? c / 3294.6 : ((c / 255 + 0.055) / 1.055) ** 2.4),
        0.05,
      );
    const bg = lum(rgb('--eb-bg'));
    const names = v
      ? [
          'needs-reply',
          'waiting',
          'caught-up',
          'watching',
          'private',
          'locked',
          'staff',
          'archived',
          'error',
        ]
      : ['bg', 'bg-subtle', 'text', 'text-muted', 'accent', 'link', 'border', 'border-subtle'];
    $('.tokens').innerHTML = names
      .map((name) => {
        const token = (v ? '--elbysodic-state-' : '--eb-') + name;
        const value = rgb(token),
          ratio = lum(value) / bg;
        return (
          '<figure><i style="background:var(' +
          token +
          ')"></i><figcaption><strong>' +
          token +
          '</strong><small>#' +
          value.map((x) => x.toString(16).padStart(2, '0')).join('') +
          ' · ' +
          Math.max(ratio, 1 / ratio).toFixed(2) +
          ':1</small></figcaption></figure>'
        );
      })
      .join('');
  }
  if (base === 'colors') {
    colors();
    window.addEventListener('gallerychange', colors);
  }
  document.addEventListener(
    'submit',
    (e) => {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (base === 'search') return search();
      if (base === 'alert') {
        read();
        say('Marked read.');
        return;
      }
      if (base === 'save') {
        save('busy');
        setTimeout(() => {
          if ($('button').disabled) save('saved');
        }, 900);
        return;
      }
      if (e.target.closest('details')) e.target.closest('details').open = false;
      say('Preview only. Nothing was sent.');
    },
    true,
  );
  document.addEventListener(
    'click',
    (e) => {
      const a = e.target.closest('a');
      if (a) {
        e.preventDefault();
        if (a.closest('.elbysodic-claim-lenses,.rb-room-tabs,.elbysodic-queue-lens')) {
          a.parentElement.querySelectorAll('a').forEach((x) => {
            x.removeAttribute('aria-current');
            x.classList.remove('is-active');
          });
          a.setAttribute('aria-current', 'page');
          a.classList.add('is-active');
          return;
        }
        const target = a.dataset.to || '';
        if (target.includes('/threads/') && target.includes('/edit')) {
          say('Edit this post · Preview only.');
          return;
        }
        const id =
          target.includes('/characters/') || target.includes('?profile=')
            ? 'profile'
            : target.includes('/members/')
              ? 'roster'
              : target.includes('/threads/')
                ? 'post'
                : target.includes('/boards/')
                  ? 'places'
                  : target.includes('/wanted')
                    ? 'wanted'
                    : target.includes('/applications')
                      ? 'intake'
                      : target.includes('/studio')
                        ? 'tasks'
                        : target.includes('/world')
                          ? 'lore'
                          : target.includes('/discover')
                            ? 'claims'
                            : target.includes('/desk')
                              ? 'desk'
                              : target.includes('/login')
                                ? 'access'
                                : target.includes('/network')
                                  ? 'catalog'
                                  : null;
        if (id && !target.startsWith('#')) parent.location.hash = id;
        else
          say(
            'Preview link · ' + (a.getAttribute('aria-label') || a.textContent.trim() || 'Destination'),
          );
        return;
      }
      const b = e.target.closest('button');
      if (!b) return;
      if (
        base === 'actions' ||
        base === 'staff' ||
        (b.hasAttribute('popovertarget') && !document.getElementById(b.getAttribute('popovertarget')))
      )
        say((b.getAttribute('aria-label') || b.textContent.trim()) + ' · Preview only.');
    },
    true,
  );
  const inspect = parent.document.getElementById('probe');
  const interaction = {
    pointerover: 'Hover',
    pointerdown: 'Pressed',
    pointerup: 'Release',
    focusin: 'Focus',
    change: 'Changed',
    keydown: 'Keyboard',
  };
  for (const [type, state] of Object.entries(interaction)) {
    document.addEventListener(
      type,
      (e) => {
        if (inspect.hidden) return;
        const el =
          e.target.closest(
            'summary,button,a,input,textarea,select,label,article,h1,h2,p,figure,span.eb-badge',
          ) || e.target;
        if (el === document.body) return;
        const style = getComputedStyle(el),
          box = el.getBoundingClientRect();
        const selected = el.matches('[aria-selected=true],[aria-current],[aria-pressed=true],:checked');
        const label =
          el.getAttribute('aria-label') || el.getAttribute('role') || el.classList[0] || el.localName;
        const duration = style.transitionDuration.split(',')[0];
        inspect.textContent = [
          label,
          el.matches(':disabled') ? 'Disabled' : state,
          selected ? 'Selected' : '',
          Math.round(box.width) + ' × ' + Math.round(box.height) + ' px',
          style.fontSize + ' type',
          parseFloat(duration) ? Math.round(1000 * parseFloat(duration)) + ' ms' : 'Instant',
        ]
          .filter(Boolean)
          .join('   ·   ');
      },
      true,
    );
  }
  function resize() {
    if (!window.frameElement) return;
    const height = Math.ceil(main.getBoundingClientRect().height + $('#status').offsetHeight);
    const next = Math.min(1050, Math.max(160, height + 2)) + 'px';
    if (window.frameElement.style.height !== next) window.frameElement.style.height = next;
  }
  const observer = new ResizeObserver(() => requestAnimationFrame(resize));
  observer.observe(main);
  observer.observe($('#status'));
  window.addEventListener('load', () => {
    if (['note', 'hook'].includes(v)) {
      $('[data-view-tab="1"]').click();
      if (v === 'hook') $('.rb-hook').open = true;
    }
    if (base === 'cast' && v === 'open') $('.rb-role').click();
    if (base === 'composer' && v === 'preview') $('.rb-switch label:last-child').click();
    if (v === 'note' || v === 'hook') document.activeElement?.blur();
    if (v === 'focus' && base === 'input') $('input').focus({ preventScroll: true });
    resize();
    main.dataset.ready = 'true';
  });
})();
