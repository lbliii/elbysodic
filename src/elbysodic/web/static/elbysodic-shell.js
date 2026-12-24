(function () {
  function storageRead(key, fallback) {
    try { return localStorage.getItem(key) || fallback; }
    catch { return fallback; }
  }
  function announce(message) {
    const status = document.getElementById('ribbon-status');
    if (status) status.textContent = message;
  }
  const savedKey = 'elbysodic-saved-realms-v1';
  const saved = new Set(storageRead(savedKey, '').split(' ').filter(Boolean));
  function displaySaved() {
    const section = document.querySelector('.rb-saved');
    if (!section) return;
    const list = section.querySelector('.rb-actions');
    list.replaceChildren();
    const seen = new Set();
    document.querySelectorAll('[data-realm]').forEach((card) => {
      const url = card.getAttribute('href');
      if (!saved.has(url) || seen.has(url)) return;
      seen.add(url);
      const link = document.createElement('a');
      link.className = 'eb-btn';
      link.href = url;
      link.textContent = card.dataset.realm;
      list.append(link);
    });
    section.hidden = !seen.size;
    document.querySelectorAll('[data-save]').forEach((button) => {
      button.setAttribute('aria-pressed', String(saved.has(button.dataset.save)));
    });
  }
  function centerCurrentTab() {
    const selected = document.querySelector('.rb-room-tabs [aria-current]');
    if (selected) {
      const tabs = selected.parentElement;
      tabs.scrollLeft = selected.offsetLeft - (tabs.clientWidth - selected.offsetWidth) / 2;
    }
  }
  window.addEventListener('resize', centerCurrentTab);
  function reflectTheme() {
    const mode = document.documentElement.dataset.theme || 'dark';
    document.querySelectorAll('[data-ribbon-theme]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.ribbonTheme === mode));
    });
  }
  function initRibbon() {
    centerCurrentTab();
    reflectTheme();
    document.querySelectorAll('[data-view-group]').forEach(setupViewGroup);
    displaySaved();
  }
  function chooseTheme(button) {
    const mode = button.dataset.ribbonTheme;
    const root = document.documentElement;
    root.setAttribute("data-changing-palette", "");
    root.dataset.theme = mode;
    // Flush the new palette before restoring hover and focus transitions.
    void root.offsetHeight;
    root.removeAttribute("data-changing-palette");
    reflectTheme();
    closeAppearance(true);
    try {
      localStorage.setItem('elbysodic-theme', mode);
      announce('Appearance set to ' + mode + '.');
    } catch {
      announce('Appearance set to ' + mode + ' for this page only.');
    }
  }
  function closeAppearance(restoreFocus, target) {
    const picker = document.querySelector('.rb-appearance[open]');
    if (!picker || (target && picker.contains(target))) return false;
    picker.open = false;
    if (restoreFocus) picker.querySelector('summary').focus();
    return true;
  }
  document.addEventListener('toggle', (event) => {
    if (event.target.matches?.('details[name="ribbon-menu"]') && !event.target.open) {
      const picker = event.target.querySelector('.rb-appearance');
      if (picker) picker.open = false;
    }
  }, true);
  document.addEventListener('htmx:configRequest', (event) => {
    const csrf = document.querySelector('meta[name="csrf-token"]');
    if (csrf) event.detail.headers['X-CSRF-Token'] = csrf.content;
  });
  document.addEventListener('click', (event) => {
    const link = event.target.closest('[data-open-editor], .elbysodic-queue-focus__metrics a[href^="#"]');
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const section = document.getElementById(link.hash.slice(1))?.closest('details');
    if (!section) return;
    section.open = true;
    section.querySelector('summary').focus();
  });
  // Cross-page links to an advanced editor need the same disclosure as a click.
  function revealSection() {
    const id = location.hash.slice(1);
    const target = id && document.getElementById(id);
    const disclosure = target && target.closest('.rb-customize,.elbysodic-queue-history');
    if (!disclosure || disclosure.open) return;
    disclosure.open = true;
    target.scrollIntoView({block:'start'});
  }
  window.addEventListener('hashchange', revealSection);
  document.addEventListener('htmx:afterSettle', revealSection);
  revealSection();
  // The controls and their two panels belong to this instance, including after an HTMX swap.
  let nextGroup = 0;
  const viewGroups = new WeakMap();
  function setupViewGroup(group) {
    const list = group.querySelector('[data-view-switch]');
    if (!list || viewGroups.has(list)) return;
    const tabs = Array.from(list.querySelectorAll('[data-view-tab]'));
    const panels = Array.from(group.querySelectorAll(':scope > [data-view-panel]'));
    if (tabs.length !== 2 || panels.length !== tabs.length || tabs[0].disabled) return;
    const id = 'rb-view-' + (++nextGroup);
    list.setAttribute('role', 'tablist');
    tabs.forEach((tab, i) => {
      tab.id = id + '-tab-' + i;
      panels[i].id = id + '-panel-' + i;
      tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-controls', panels[i].id);
      panels[i].setAttribute('role', 'tabpanel');
      panels[i].setAttribute('aria-labelledby', tab.id);
      panels[i].tabIndex = 0;
    });
    function select(index, focus = true) {
      if (!tabs[index] || tabs[index].disabled) return;
      // The controls follow the content. Keep them under the pointer when the
      // visible panel changes height, even in a long, scrolled scene.
      const before = focus ? list.getBoundingClientRect().bottom : 0;
      tabs.forEach((tab, i) => {
        tab.setAttribute('aria-selected', String(i === index));
        tab.tabIndex = i === index ? 0 : -1;
        panels[i].hidden = i !== index;
      });
      if (focus) {
        tabs[index].focus({preventScroll:true});
        const after = list.getBoundingClientRect().bottom;
        if (before > 0 && before <= window.innerHeight && after !== before) {
          window.scrollBy({top:after-before, behavior:'instant'});
        }
        tabs[index].scrollIntoView({block:'nearest',behavior:'instant'});
      }
    }
    viewGroups.set(list, select);
    select(0, false);
    list.hidden = false;
    list.addEventListener('click', event => select(tabs.indexOf(event.target.closest('button'))));
    list.addEventListener('keydown', event => {
      const i = tabs.indexOf(event.target);
      if (i < 0 || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        panels[i].focus();
        return;
      }
      const next = {Home:0, End:1, ArrowLeft:1-i, ArrowRight:1-i}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      select(next);
    });
  }
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    const list = event.target.closest('[data-view-group]')?.querySelector('[data-view-switch]');
    if (list?.querySelector('[data-view-tab="1"][aria-selected=true]')) {
      event.preventDefault();
      viewGroups.get(list)?.(0);
    }
  });
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    const jump = event.target.closest('[data-view-panel] a[href^="#post-"]');
    if (!jump) return;
    const target = document.getElementById(jump.hash.slice(1));
    const list = target?.querySelector('[data-view-switch]');
    viewGroups.get(list)?.(0, false);
  });
  // Native details owns the open state, including rapid keyboard toggles.
  const openMenu = () => document.querySelector('details[name="ribbon-menu"][open]');
  // These are nonmodal. When Tab moves on, remove the panel covering the next target.
  document.addEventListener('focusin', (event) => {
    closeAppearance(false, event.target);
    const menu = openMenu();
    if (menu && !menu.contains(event.target)) menu.open = false;
    const panel = document.querySelector('[role=dialog]:popover-open');
    if (panel && !panel.contains(event.target)) panel.hidePopover();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    if (closeAppearance(true)) return;
    const menu = openMenu();
    if (!menu) return;
    menu.open = false;
    menu.querySelector('summary').focus();
  });
  document.addEventListener('click', (event) => {
    closeAppearance(false, event.target);
    const menu = openMenu();
    if (menu && !menu.contains(event.target)) menu.open = false;
    const button = event.target.closest('button');
    if (!button) return;
    if (button.matches('[data-copy-invite], [data-copy-message]')) {
      const note = button.matches('[data-copy-message]') ? document.querySelector('[data-invite-note]') : null;
      const link = document.getElementById('invitation-link');
      const feedback = document.getElementById('invitation-feedback');
      if (!link || !feedback) return;
      const fallback = () => {
        feedback.textContent = 'Use Copy Link Address on the invitation link.';
        link.focus();
      };
      if (!navigator.clipboard?.writeText) return fallback();
      navigator.clipboard.writeText(note ? note.textContent.trim() + '\n\n' + link.href : link.href).then(() => {
        feedback.textContent = note ? 'Invitation message and link copied.' : 'Invitation link copied.';
      }, fallback);
      return;
    }
    if (button.matches('[data-ribbon-theme]')) chooseTheme(button);
    if (button.matches('[data-slide],[data-step]')) {
      const root = button.closest('.rb-billboard');
      const slides = Array.from(root.querySelectorAll('[data-feature]'));
      const current = slides.findIndex((slide) => !slide.hidden);
      const next = button.hasAttribute('data-slide') ? Number(button.dataset.slide)
        : (current + Number(button.dataset.step) + slides.length) % slides.length;
      slides.forEach((slide, i) => {slide.hidden = i !== next;});
      announce(slides[next].querySelector('h1').textContent.trim() + ', ' + (next + 1) + ' of ' + slides.length);
      root.querySelectorAll('[data-slide]').forEach((dot,i) => dot.setAttribute('aria-pressed', String(i===next)));
    }
    if (button.dataset.save) {
      const key = button.dataset.save;
      if (saved.has(key)) saved.delete(key); else saved.add(key);
      try {localStorage.setItem(savedKey, Array.from(saved).join(' '));}
      catch {
        announce(saved.has(key) ? 'Saved for this visit only.' : 'Removed for this visit only.');
      }
      displaySaved();
    }
    if (button.dataset.filter) {
      const queue = button.closest('.rb-queue');
      if (!queue) return;
      queue.querySelectorAll('[data-filter]').forEach((tab) => tab.setAttribute('aria-pressed', String(tab===button)));
      queue.querySelectorAll('[data-turn]').forEach((card) => {
        card.hidden = button.dataset.filter !== 'all' && !card.dataset.turn.split(' ').includes(button.dataset.filter);
      });
      const count = queue.querySelectorAll('[data-turn]:not([hidden])').length;
      queue.querySelector('.rb-nothing').hidden = count > 0;
      announce(button.textContent.trim() + ', ' + count + (count === 1 ? ' scene' : ' scenes'));
    }
  });

  function submitControls(scope) {
    return Array.from(
      scope.querySelectorAll(
        'button[type="submit"], input[type="submit"], button:not([type])',
      ),
    );
  }

  const originalLabels = new WeakMap();

  function setButtonLabel(button, label) {
    if (!button || !label || button.dataset.elbysodicSubmitLabelApplied === "true") {
      return;
    }
    button.dataset.elbysodicSubmitLabelApplied = "true";
    originalLabels.set(button, Array.from(button.childNodes));
    button.textContent = label;
  }

  function setupSubmitGuards(root) {
    const forms = root.querySelectorAll('form[method="post"], form[method="POST"]');
    forms.forEach((form) => {
      if (form.dataset.elbysodicSubmitReady === "true") {
        return;
      }
      form.dataset.elbysodicSubmitReady = "true";
      form.addEventListener("submit", (event) => {
        if (form.dataset.elbysodicSubmitPending === "true") {
          event.preventDefault();
          return;
        }

        form.querySelector?.("[data-submit-failure]")?.remove();
        form.dataset.elbysodicSubmitPending = "true";
        form.setAttribute("aria-busy", "true");
        const group = form.closest("[data-elbysodic-submit-group]") || form;
        const submitter = event.submitter || form.querySelector('button[type="submit"]');
        setButtonLabel(submitter, form.dataset.elbysodicSubmitLabel);
        submitControls(group).forEach((control) => {
          // Named submit buttons carry the selected Chirp action. The browser
          // skips disabled controls when it builds the form after this event.
          if (control.disabled || control === event.submitter && control.name) return;
          control.dataset.elbysodicGuardDisabled = "true";
          control.disabled = true;
          control.setAttribute("aria-disabled", "true");
        });
      });
    });
  }

  function fieldValue(form, name) {
    const field = form.elements.namedItem(name);
    if (!field) {
      return "";
    }
    return String(field.value || "").trim();
  }

  function selectedText(form, name) {
    const field = form.elements.namedItem(name);
    if (!field || !field.options || field.selectedIndex < 0) {
      return fieldValue(form, name);
    }
    return String(field.options[field.selectedIndex].textContent || "").trim();
  }

  function setText(target, value) {
    if (!target) {
      return;
    }
    target.textContent = value;
  }

  function setBadgeText(target, value) {
    if (!target) {
      return;
    }
    const badge = target.querySelector("[class*='eb-badge']");
    setText(badge || target, value);
  }

  function tagEntries(source) {
    return source
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const parts = line.split("|").map((part) => part.trim());
        return {
          key: parts[1] || parts[0] || "",
          label: parts[2] || parts[1] || parts[0] || "",
        };
      })
      .filter((entry) => entry.key && entry.label);
  }

  function updateDiscoveryPreview(form) {
    const card = document.querySelector("[data-elbysodic-discovery-preview-card]");
    if (!card) {
      return;
    }

    const summary = card.querySelector("[data-elbysodic-preview-summary]");
    if (summary && !summary.dataset.elbysodicPreviewDefault) {
      summary.dataset.elbysodicPreviewDefault = summary.textContent.trim();
    }
    const access = card.querySelector("[data-elbysodic-preview-access]");
    const pace = card.querySelector("[data-elbysodic-preview-pace]");
    const tags = document.querySelector("[data-elbysodic-preview-tags]");

    const catalogPitch = fieldValue(form, "catalog_pitch");
    setText(summary, catalogPitch || (summary ? summary.dataset.elbysodicPreviewDefault : ""));
    setBadgeText(access, selectedText(form, "access_model"));
    setBadgeText(pace, fieldValue(form, "activity_pace"));

    if (tags) {
      const entries = tagEntries(fieldValue(form, "discovery_tags"));
      tags.hidden = entries.length === 0;
      tags.replaceChildren(
        ...entries.map((entry) => {
          const link = document.createElement("a");
          link.href = `/network?q=${encodeURIComponent(entry.key)}`;
          link.textContent = entry.label;
          return link;
        }),
      );
    }
  }

  function setupDiscoveryPreview(root) {
    const forms = root.querySelectorAll("[data-elbysodic-discovery-preview-form]");
    forms.forEach((form) => {
      if (form.dataset.elbysodicDiscoveryPreviewReady === "true") {
        return;
      }
      form.dataset.elbysodicDiscoveryPreviewReady = "true";
      updateDiscoveryPreview(form);
      form.addEventListener("input", () => updateDiscoveryPreview(form));
      form.addEventListener("change", () => updateDiscoveryPreview(form));
    });
  }

  function setupSubmitOnChange(root) {
    const controls = root.querySelectorAll("[data-elbysodic-submit-on-change]");
    controls.forEach((control) => {
      if (control.dataset.elbysodicSubmitOnChangeReady === "true") {
        return;
      }
      control.dataset.elbysodicSubmitOnChangeReady = "true";
      control.addEventListener("change", () => {
        const form = control.form;
        if (form && typeof form.requestSubmit === "function") {
          form.requestSubmit();
        }
      });
    });
  }

  function gatewayItems(list) {
    return Array.from(list.querySelectorAll("[data-elbysodic-gateway-curation-item]"));
  }

  function directEmptyState(list) {
    return Array.from(list.children).find((child) =>
      child.matches("[data-elbysodic-spotlight-empty]"),
    );
  }

  function updateSpotlightEmpty(list) {
    const empty = directEmptyState(list);
    if (!empty) {
      return;
    }
    const size = gatewayItems(list).length;
    empty.hidden = size > 0;
    const count = list.closest("details")?.querySelector("[data-library-count]");
    if (count) count.textContent = " · " + size + " available";
  }

  function setSpotlightItemState(item, selected) {
    const input = item.querySelector("[data-elbysodic-gateway-curation-select]");
    if (input) {
      input.checked = selected;
    }
    item.classList.toggle("elbysodic-spotlight-item--selected", selected);
    item.classList.toggle("elbysodic-spotlight-item--available", !selected);
    item.draggable = selected;
  }

  function updateGatewayCurationPositions(list) {
    let selectedIndex = 0;
    gatewayItems(list).forEach((item, index) => {
      const position = (index + 1) * 10;
      const input = item.querySelector("[data-elbysodic-gateway-curation-position]");
      const rank = item.querySelector("[data-elbysodic-gateway-curation-rank]");
      const selected = item.querySelector("[data-elbysodic-gateway-curation-select]");
      if (input) {
        input.value = String(position);
      }
      if (rank) {
        if (selected && selected.checked) {
          selectedIndex += 1;
          rank.textContent = String(selectedIndex).padStart(2, "0");
        } else {
          rank.textContent = "";
        }
      }
    });
    const lane = list.closest(".elbysodic-spotlight-lane");
    const count = lane ? lane.querySelector("[data-elbysodic-spotlight-count]") : null;
    if (count) {
      count.textContent = String(selectedIndex);
    }
    updateSpotlightEmpty(list);
  }

  function moveGatewayCurationItem(item, direction) {
    const list = item.closest("[data-elbysodic-gateway-curation-list]");
    if (!list) {
      return;
    }
    if (direction < 0 && item.previousElementSibling) {
      list.insertBefore(item, item.previousElementSibling);
    }
    if (direction > 0 && item.nextElementSibling) {
      list.insertBefore(item.nextElementSibling, item);
    }
    updateGatewayCurationPositions(list);
    updateSpotlightComposer(list.closest("[data-elbysodic-spotlight-composer]"), true);
    item.focus({ preventScroll: true });
    item.scrollIntoView({ block: "nearest" });
  }

  function gatewayCurationDropTarget(list, y) {
    return gatewayItems(list).find((item) => {
      if (item.getAttribute("aria-grabbed") === "true") {
        return false;
      }
      const box = item.getBoundingClientRect();
      return y < box.top + box.height / 2;
    });
  }

  function moveSpotlightItem(item, selected) {
    const composer = item.closest("[data-elbysodic-spotlight-composer]");
    const currentList = item.closest("[data-elbysodic-spotlight-list-for]");
    if (!composer || !currentList) {
      return;
    }
    const slotType = currentList.dataset.elbysodicSpotlightListFor;
    const selector = selected
      ? "[data-elbysodic-spotlight-selected-list]"
      : "[data-elbysodic-spotlight-library-list]";
    const targetList = composer.querySelector(
      `${selector}[data-elbysodic-spotlight-list-for="${slotType}"]`,
    );
    if (!targetList || targetList === currentList) {
      return;
    }
    const library = targetList.closest(".elbysodic-spotlight-library-section");
    if (library) library.open = true;
    targetList.appendChild(item);
    setSpotlightItemState(item, selected);
    updateSpotlightEmpty(currentList);
    updateSpotlightEmpty(targetList);
    const selectedList = composer.querySelector(
      `[data-elbysodic-spotlight-selected-list][data-elbysodic-spotlight-list-for="${slotType}"]`,
    );
    if (selectedList) {
      updateGatewayCurationPositions(selectedList);
    }
    updateSpotlightComposer(composer, true);
    item.focus({ preventScroll: true });
    item.scrollIntoView({ block: "nearest" });
  }

  function updateSpotlightPreview(composer) {
    if (!composer) {
      return;
    }
    const list = composer.querySelector("[data-elbysodic-spotlight-preview-list]");
    const empty = composer.querySelector("[data-elbysodic-spotlight-preview-empty]");
    if (!list) {
      return;
    }
    const items = Array.from(
      composer.querySelectorAll(
        "[data-elbysodic-spotlight-selected-list] [data-elbysodic-spotlight-item]",
      ),
    );
    list.replaceChildren(
      ...items.slice(0, 6).map((item) => {
        const row = document.createElement("li");
        const type = document.createElement("span");
        const title = document.createElement("strong");
        type.textContent = item.dataset.elbysodicSpotlightType || "Spotlight";
        title.textContent = item.dataset.elbysodicSpotlightTitle || "Untitled";
        row.append(type, title);
        return row;
      }),
    );
    if (empty) {
      empty.hidden = items.length > 0;
    }
  }

  function updateSpotlightComposer(composer, dirty) {
    if (!composer) {
      return;
    }
    composer
      .querySelectorAll("[data-elbysodic-gateway-curation-list]")
      .forEach(updateGatewayCurationPositions);
    composer
      .querySelectorAll("[data-elbysodic-spotlight-library-list]")
      .forEach(updateSpotlightEmpty);
    updateSpotlightPreview(composer);
    if (dirty) {
      const label = composer.querySelector("[data-elbysodic-spotlight-dirty]");
      if (label) {
        label.textContent = "Unsaved spotlight changes";
        label.dataset.elbysodicDirty = "true";
      }
    }
  }

  function setupGatewayCuration(root) {
    const composers = root.querySelectorAll("[data-elbysodic-spotlight-composer]");
    composers.forEach((composer) => {
      if (composer.dataset.elbysodicSpotlightComposerReady === "true") {
        return;
      }
      composer.dataset.elbysodicSpotlightComposerReady = "true";
      composer.addEventListener("click", (event) => {
        const add = event.target.closest("[data-elbysodic-spotlight-add]");
        const remove = event.target.closest("[data-elbysodic-spotlight-remove]");
        if (!add && !remove) {
          return;
        }
        event.preventDefault();
        const item = event.target.closest("[data-elbysodic-spotlight-item]");
        if (item) {
          moveSpotlightItem(item, Boolean(add));
        }
      });
      updateSpotlightComposer(composer, false);
    });

    const lists = root.querySelectorAll("[data-elbysodic-gateway-curation-list]");
    lists.forEach((list) => {
      if (list.dataset.elbysodicGatewayCurationReady === "true") {
        return;
      }
      list.dataset.elbysodicGatewayCurationReady = "true";
      updateGatewayCurationPositions(list);

      list.addEventListener("click", (event) => {
        const up = event.target.closest("[data-elbysodic-gateway-curation-up]");
        const down = event.target.closest("[data-elbysodic-gateway-curation-down]");
        if (!up && !down) {
          return;
        }
        event.preventDefault();
        const item = event.target.closest("[data-elbysodic-gateway-curation-item]");
        if (item) {
          moveGatewayCurationItem(item, up ? -1 : 1);
        }
      });

      list.addEventListener("change", (event) => {
        if (event.target.matches("[data-elbysodic-gateway-curation-select]")) {
          updateGatewayCurationPositions(list);
          updateSpotlightComposer(list.closest("[data-elbysodic-spotlight-composer]"), true);
        }
      });

      list.addEventListener("dragstart", (event) => {
        const item = event.target.closest("[data-elbysodic-gateway-curation-item]");
        if (!item) {
          return;
        }
        item.setAttribute("aria-grabbed", "true");
        event.dataTransfer.effectAllowed = "move";
      });

      list.addEventListener("dragover", (event) => {
        const dragged = list.querySelector("[aria-grabbed='true']");
        if (!dragged) {
          return;
        }
        event.preventDefault();
        const target = gatewayCurationDropTarget(list, event.clientY);
        if (target) {
          list.insertBefore(dragged, target);
        } else {
          list.appendChild(dragged);
        }
        updateGatewayCurationPositions(list);
      });

      list.addEventListener("dragend", () => {
        const dragged = list.querySelector("[aria-grabbed='true']");
        if (dragged) {
          dragged.removeAttribute("aria-grabbed");
        }
        updateGatewayCurationPositions(list);
        updateSpotlightComposer(list.closest("[data-elbysodic-spotlight-composer]"), true);
      });
    });
  }

  function resetSubmitGuard(form) {
    if (!form || form.dataset.elbysodicSubmitPending !== "true") {
      return;
    }
    form.dataset.elbysodicSubmitPending = "false";
    form.removeAttribute("aria-busy");
    const group = form.closest("[data-elbysodic-submit-group]") || form;
    submitControls(group).forEach((control) => {
      if (control.dataset.elbysodicGuardDisabled !== "true") return;
      delete control.dataset.elbysodicGuardDisabled;
      control.disabled = false;
      control.removeAttribute("aria-disabled");
    });
    const labelled = group.querySelectorAll("[data-elbysodic-submit-label-applied='true']");
    labelled.forEach((control) => {
      const original = originalLabels.get(control);
      if (original) control.replaceChildren(...original);
      originalLabels.delete(control);
      delete control.dataset.elbysodicSubmitLabelApplied;
    });
  }

  function setupPalette(form) {
    if (form.dataset.paletteReady) return;
    form.dataset.paletteReady = "true";
    const preview = form.querySelector(".elbysodic-theme-preview");
    const choice = form.querySelector("[data-preview-mode]");
    const pairs = {bg:"bg",surface:"surface",text:"text",text_muted:"muted",border:"border",accent:"accent"};
    const valid = value => /^#[0-9a-f]{6}$/i.test(value);
    function paint() {
      const mode = choice.value;
      for (const [key, property] of Object.entries(pairs)) {
        const value = fieldValue(form, "theme_" + mode + "_" + key);
        if (valid(value)) preview.style.setProperty("--elbysodic-preview-" + property, value);
      }
      preview.querySelector("h3").textContent = fieldValue(form, "theme_name");
    }
    form.addEventListener("input", event => {
      const field = event.target;
      const row = field.closest(".elbysodic-theme-token-field__input");
      if (row) {
        const picker = row.querySelector("input[type=color]");
        const text = row.querySelector("input[name]");
        if (field === picker) text.value = picker.value;
        text.setAttribute("aria-invalid", String(!valid(text.value)));
        if (valid(text.value)) picker.value = text.value;
        choice.value = text.name.startsWith("theme_light_") ? "light" : "dark";
      }
      paint();
    });
    choice.addEventListener("change", paint);
    paint();
  }

  function setupEnhancements() {
    initRibbon();
    document.querySelectorAll("[data-authoring-url]").forEach((field) => {
      if (field.value === "/mcp") field.value = new URL("/mcp", window.location.origin).href;
      field.onfocus = () => field.select();
    });
    document.querySelectorAll("#appearance-theme form:has([data-preview-mode])").forEach(setupPalette);
    setupSubmitGuards(document);
    setupSubmitOnChange(document);
    setupDiscoveryPreview(document);
    setupGatewayCuration(document);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupEnhancements);
  } else {
    setupEnhancements();
  }
  document.body.addEventListener("htmx:afterSettle", () => setupEnhancements());
  function finishSubmission(event) {
    const form = (event.detail?.elt || event.target)?.closest?.("form");
    if (form?.dataset.elbysodicSubmitPending !== "true") return;
    resetSubmitGuard(form);
    if (event.type === "htmx:sendAbort" || event.detail?.successful) return;
    // A lost response does not mean the server rejected the action. Never replay it.
    const message = document.createElement("p");
    message.dataset.submitFailure = "";
    message.className = "eb-field__error";
    message.setAttribute("role", "alert");
    message.textContent = "We couldn’t confirm that change. Check its status before trying again.";
    form.append(message);
  }
  for (const name of ["afterRequest", "responseError", "sendError", "sendAbort", "timeout"]) {
    document.body.addEventListener("htmx:" + name, finishSubmission);
  }
  window.addEventListener("pageshow", () => {
    document
      .querySelectorAll("form[data-elbysodic-submit-pending='true']")
      .forEach((form) => resetSubmitGuard(form));
  });
})();
