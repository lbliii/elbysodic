(function () {
  const linkPattern = /\[([^\]\n]+)\]\(([^)\s]+)\)/g;
  const mentionPattern = /(?<![\w-])@([A-Za-z0-9][\w-]*)/g;
  const draftStoragePrefix = "elbysodic:draft:";
  const draftStorageVersion = 2;

  function browserStorage() {
    try {
      return window.localStorage || null;
    } catch (_error) {
      return null;
    }
  }

  // Keep form values and ordered cast IDs only. Picker results, request
  // tokens and the roster of available characters do not belong in a draft.
  function draftSnapshot(draft) {
    const snapshot = {
      body: typeof draft.body === "string" ? draft.body : "",
      title: typeof draft.title === "string" ? draft.title : "",
    };
    const scene = draft.scene;
    if (scene) {
      snapshot.scene = {
        status: scene.status,
        visibility: scene.visibility,
        posting_mode: scene.posting_mode,
        location: scene.location,
        timeline: scene.timeline,
        summary: scene.summary,
        cast: Array.isArray(scene.cast) ? scene.cast.map(item => item?.id ?? item) : [],
        review: Boolean(scene.review),
      };
    }
    return snapshot;
  }

  function snapshotsMatch(left, right) {
    if (left.body !== right.body || left.title !== right.title) return false;
    return JSON.stringify(draftSnapshot(left).scene) === JSON.stringify(draftSnapshot(right).scene);
  }

  function restoredScene(saved, config) {
    const scene = { ...config.scene, cast: [], review: Boolean(saved?.review) };
    const options = config.sceneOptions;
    for (const name of ["status", "visibility", "posting_mode"]) {
      if (options[name].includes(saved?.[name])) scene[name] = saved[name];
      else scene.review = true;
    }
    for (const name of ["location", "timeline", "summary"]) {
      if (typeof saved?.[name] === "string") scene[name] = saved[name];
      else scene.review = true;
    }
    const seen = new Set();
    if (!Array.isArray(saved?.cast)) scene.review = true;
    else for (const id of saved.cast) {
      const handle = options.cast[id];
      if (!Number.isSafeInteger(id) || !handle || seen.has(id)) {
        scene.review = true;
        continue;
      }
      seen.add(id);
      scene.cast.push({kind:"character", id, tag:"@" + handle, label:handle});
    }
    return scene;
  }

  function draftText(record, options) {
    const {title, body, scene} = draftSnapshot(record);
    const parts = [title, body];
    if (scene) {
      const cast = scene.cast.map(id => options?.cast[id] ? "@" + options.cast[id] : "Unavailable character");
      parts.push([scene.status, scene.visibility, scene.posting_mode].join(" · ").replaceAll("_", " "),
        scene.location, scene.timeline, scene.summary, cast.join(", "));
    }
    return parts.filter(Boolean).join("\n\n");
  }

  function stripDraftAcknowledgement(url) {
    url.searchParams.delete("draft_ack");
    const visibleUrl = `${url.pathname}${url.search}${url.hash}`;
    try {
      if (window.history && typeof window.history.replaceState === "function") {
        window.history.replaceState(window.history.state, "", visibleUrl);
      }
    } catch (_error) {
      // A restricted history API must not prevent the composer from loading.
    }
  }

  function consumeDraftAcknowledgement() {
    if (!window.location || !window.location.href) {
      return;
    }
    let url;
    try {
      url = new URL(window.location.href);
    } catch (_error) {
      return;
    }
    const token = url.searchParams.get("draft_ack");
    if (!token) {
      return;
    }

    const storage = browserStorage();
    try {
      if (storage && typeof storage.key === "function") {
        const keys = [];
        for (let index = 0; index < storage.length; index += 1) {
          const key = storage.key(index);
          if (key && key.startsWith(draftStoragePrefix)) {
            keys.push(key);
          }
        }
        for (const key of keys) {
          try {
            const saved = storage.getItem(key);
            if (!saved) {
              continue;
            }
            const draft = JSON.parse(saved);
            if (!draft || typeof draft !== "object") {
              continue;
            }
            if (!draft.submitted || draft.submitted.token !== token) {
              continue;
            }
            if (snapshotsMatch(draftSnapshot(draft), draftSnapshot(draft.submitted))) {
              storage.removeItem(key);
            } else {
              delete draft.submitted;
              storage.setItem(key, JSON.stringify(draft));
            }
          } catch (_error) {
            continue;
          }
        }
      }
    } catch (_error) {
      // Receipt cleanup is best effort; failure must not block writing.
    } finally {
      stripDraftAcknowledgement(url);
    }
  }

  consumeDraftAcknowledgement();

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#x27;");
  }

  function safeHref(value) {
    if (value.startsWith("/") || value.startsWith("#")) {
      return value;
    }
    try {
      const parsed = new URL(value, window.location.origin);
      if (["http:", "https:", "mailto:"].includes(parsed.protocol)) {
        return value;
      }
    } catch (_error) {
      return null;
    }
    return null;
  }

  function renderEmphasis(value) {
    return value
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
  }

  function renderMentions(value, mentions) {
    let rendered = "";
    let lastEnd = 0;
    for (const match of value.matchAll(mentionPattern)) {
      rendered += renderEmphasis(escapeHtml(value.slice(lastEnd, match.index)));
      const mention = mentions.get(match[1].toLowerCase());
      if (mention) {
        rendered += `<a class="elbysodic-mention-link" data-mention-kind="${escapeHtml(
          mention.kind,
        )}" href="${escapeHtml(mention.href)}" title="${escapeHtml(mention.label)}">${escapeHtml(
          mention.tag,
        )}</a>`;
      } else {
        rendered += renderEmphasis(escapeHtml(match[0]));
      }
      lastEnd = match.index + match[0].length;
    }
    rendered += renderEmphasis(escapeHtml(value.slice(lastEnd)));
    return rendered;
  }

  function renderInline(value, mentions) {
    let rendered = "";
    let lastEnd = 0;
    for (const match of value.matchAll(linkPattern)) {
      rendered += renderMentions(value.slice(lastEnd, match.index), mentions);
      const href = safeHref(match[2]);
      if (href) {
        rendered += `<a class="eb-link" href="${escapeHtml(href)}">${renderEmphasis(
          escapeHtml(match[1]),
        )}</a>`;
      } else {
        rendered += renderMentions(match[0], mentions);
      }
      lastEnd = match.index + match[0].length;
    }
    rendered += renderMentions(value.slice(lastEnd), mentions);
    return rendered;
  }

  function stripQuoteMarker(value) {
    let stripped = value.trimStart().slice(1);
    if (stripped.startsWith(" ")) {
      stripped = stripped.slice(1);
    }
    return stripped;
  }

  function paragraphs(lines, mentions) {
    const chunks = [[]];
    for (const line of lines) {
      if (line.trim()) {
        chunks[chunks.length - 1].push(line);
      } else if (chunks[chunks.length - 1].length > 0) {
        chunks.push([]);
      }
    }
    return chunks
      .filter((chunk) => chunk.length > 0)
      .map((chunk) => `<p>${chunk.map((line) => renderInline(line, mentions)).join("<br>")}</p>`)
      .join("");
  }

  function renderPostBody(value, mentions) {
    const lines = String(value).replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    const blocks = [];
    let index = 0;
    while (index < lines.length) {
      const line = lines[index];
      if (!line.trim()) {
        index += 1;
      } else if (line.trimStart().startsWith(">")) {
        const quoteLines = [];
        while (index < lines.length && lines[index].trimStart().startsWith(">")) {
          quoteLines.push(stripQuoteMarker(lines[index]));
          index += 1;
        }
        blocks.push(`<blockquote>${paragraphs(quoteLines, mentions)}</blockquote>`);
      } else {
        const paragraphLines = [];
        while (
          index < lines.length &&
          lines[index].trim() &&
          !lines[index].trimStart().startsWith(">")
        ) {
          paragraphLines.push(lines[index].trim());
          index += 1;
        }
        blocks.push(paragraphs(paragraphLines, mentions));
      }
    }
    return blocks.join("");
  }

  function formatBody(value, start, end, kind) {
    const selected = value.slice(start, end);
    if (kind === "bold") {
      return wrapSelection(value, start, end, selected || "bold text", "**", "**");
    }
    if (kind === "italic") {
      return wrapSelection(value, start, end, selected || "italic text", "*", "*");
    }
    if (kind === "quote") {
      return quoteSelection(value, start, end, selected || "quoted text");
    }
    if (kind === "link") {
      return linkSelection(value, start, end, selected || "link text");
    }
    return {
      end: end,
      next: value,
      start: start,
    };
  }

  function wrapSelection(value, start, end, selected, prefix, suffix) {
    const insertion = `${prefix}${selected}${suffix}`;
    const innerStart = start + prefix.length;
    return {
      end: innerStart + selected.length,
      next: value.slice(0, start) + insertion + value.slice(end),
      start: innerStart,
    };
  }

  function quoteSelection(value, start, end, selected) {
    const insertion = selected
      .split("\n")
      .map((line) => `> ${line}`)
      .join("\n");
    return {
      end: start + insertion.length,
      next: value.slice(0, start) + insertion + value.slice(end),
      start: start,
    };
  }

  function linkSelection(value, start, end, selected) {
    const url = "https://";
    const insertion = `[${selected}](${url})`;
    const urlStart = start + selected.length + 3;
    return {
      end: urlStart + url.length,
      next: value.slice(0, start) + insertion + value.slice(end),
      start: urlStart,
    };
  }

  function register(name, factory) {
    if (window._chirpAlpineData) {
      window._chirpAlpineData(name, factory);
      return;
    }
    document.addEventListener("alpine:init", function () {
      Alpine.data(name, factory);
    });
  }

  function readConfig(configId) {
    const configElement = document.getElementById(configId);
    return configElement ? JSON.parse(configElement.textContent || "{}") : {};
  }

  function removeManagedClasses(element, prefixes) {
    if (!element) {
      return;
    }
    for (const className of Array.from(element.classList)) {
      if (prefixes.some((prefix) => className.startsWith(prefix))) {
        element.classList.remove(className);
      }
    }
  }

  register("elbysodicPostStylePreview", function (configId) {
    const config = readConfig(configId);
    const initial = config.initial || {};

    return {
      accentSource: initial.accentSource || "inherit",
      customAccent: initial.customAccent || "",
      inheritedAccentColor: config.inheritedAccentColor || "",
      inheritedAccentLabel: config.inheritedAccentLabel || "Inherit from community direction",
      name: initial.name || "",
      postAccentStyle: initial.postAccentStyle || "soft",
      postBorderStyle: initial.postBorderStyle || "hairline",
      postDensity: initial.postDensity || "calm",
      postProfileVariant: initial.postProfileVariant || "bio",
      postTitleStyle: initial.postTitleStyle || "standard",
      posterAlt: initial.posterAlt || "",
      posterUrl: initial.posterUrl || "",
      presets: config.presets || {},
      stylePreset: initial.stylePreset || "",
      summary: initial.summary || "",
      tagline: initial.tagline || "",
      writer: initial.writer || "",

      accentLabel() {
        if (this.accentSource === "custom" && this.customAccent.trim()) {
          return "Custom accent";
        }
        return this.inheritedAccentLabel;
      },

      applyPreset() {
        const preset = this.presets[this.stylePreset];
        if (!preset) {
          return;
        }
        this.postProfileVariant = preset.post_profile_variant || this.postProfileVariant;
        this.postAccentStyle = preset.post_accent_style || this.postAccentStyle;
        this.postBorderStyle = preset.post_border_style || this.postBorderStyle;
        this.postTitleStyle = preset.post_title_style || this.postTitleStyle;
        this.postDensity = preset.post_density || this.postDensity;
      },

      displayInitial() {
        return this.displayName().trim().slice(0, 1) || "?";
      },

      displayName() {
        return this.name.trim() || "New face";
      },

      displaySummary() {
        return this.summary.trim() || "A quick character note will live here.";
      },

      hasPoster() {
        return this.posterUrl.trim().length > 0;
      },

      previewAccent() {
        if (this.accentSource === "custom" && this.customAccent.trim()) {
          return this.customAccent.trim();
        }
        return this.inheritedAccentColor;
      },

      previewAlt() {
        return this.posterAlt.trim() || this.displayName();
      },

      previewBodyLead() {
        return `${this.displayName()} paused at the doorway. On the other side, someone was humming a tune that had been lost for years.`;
      },

      syncPreviewClasses(shell) {
        const accent = this.previewAccent();
        if (shell) {
          removeManagedClasses(shell, [
            "elbysodic-post-accent--",
            "elbysodic-post-border--",
            "elbysodic-post-title--",
            "elbysodic-post-density--",
          ]);
          shell.classList.add(
            `elbysodic-post-accent--${this.postAccentStyle || "soft"}`,
            `elbysodic-post-border--${this.postBorderStyle || "hairline"}`,
            `elbysodic-post-title--${this.postTitleStyle || "standard"}`,
            `elbysodic-post-density--${this.postDensity || "calm"}`,
          );
          if (accent) {
            shell.style.setProperty("--elbysodic-character-accent", accent);
          } else {
            shell.style.removeProperty("--elbysodic-character-accent");
          }
        }
        if (this.$refs.previewRail) {
          removeManagedClasses(this.$refs.previewRail, ["elbysodic-post-profile--"]);
          this.$refs.previewRail.classList.add(
            `elbysodic-post-profile--${this.postProfileVariant || "bio"}`,
          );
        }
        if (this.$refs.previewSwatch) {
          if (accent) {
            this.$refs.previewSwatch.style.setProperty("--elbysodic-accent-source-color", accent);
          } else {
            this.$refs.previewSwatch.style.removeProperty("--elbysodic-accent-source-color");
          }
        }
      },
    };
  });

  register("elbysodicMentionPicker", function (configId) {
    const config = readConfig(configId);

    return {
      config: config,
      highlightedIndex: 0,
      loading: false,
      open: false,
      query: "",
      requestGeneration: 0,
      results: [],
      selected: config.selected || [],
      allowedCast: null,

      selectedKey(item) {
        return `${item.kind}:${item.id}`;
      },

      selectedKeys() {
        return new Set(this.selected.map((item) => this.selectedKey(item)));
      },

      close() {
        this.requestGeneration += 1;
        this.loading = false;
        this.open = false;
        this.highlightedIndex = 0;
      },

      chooseHighlighted() {
        if (!this.open || this.results.length === 0) {
          return;
        }
        this.select(this.results[this.highlightedIndex] || this.results[0]);
      },

      move(delta) {
        if (!this.open || this.results.length === 0) {
          return;
        }
        this.highlightedIndex =
          (this.highlightedIndex + delta + this.results.length) % this.results.length;
      },

      remove(item) {
        const key = this.selectedKey(item);
        this.selected = this.selected.filter((selectedItem) => this.selectedKey(selectedItem) !== key);
        const input = this.$refs.search;
        this.$nextTick(() => input?.focus());
      },

      select(item) {
        if (!this.selectedKeys().has(this.selectedKey(item))) {
          this.selected = [...this.selected, item];
        }
        this.query = "";
        this.results = [];
        this.close();
        const input = this.$refs.search;
        this.$nextTick(() => input?.focus());
      },

      async search() {
        const generation = (this.requestGeneration += 1);
        const term = this.query.trim().replace(/^@+/, "");
        if (!term) {
          this.results = [];
          this.close();
          return;
        }
        this.loading = true;
        const params = new URLSearchParams({
          q: term,
          scope: this.config.scope || "all",
        });
        try {
          const response = await fetch(`${this.config.endpoint}?${params.toString()}`, {
            credentials: "same-origin",
          });
          if (generation !== this.requestGeneration) {
            return;
          }
          if (!response.ok) {
            this.results = [];
            this.close();
            return;
          }
          const payload = await response.json();
          if (generation !== this.requestGeneration) {
            return;
          }
          const selected = this.selectedKeys();
          this.results = (payload.items || []).filter(
            (item) => !selected.has(this.selectedKey(item)) && (!this.allowedCast || this.allowedCast[item.id]),
          );
          this.highlightedIndex = 0;
          this.open = this.results.length > 0;
        } catch (_error) {
          if (generation === this.requestGeneration) {
            this.results = [];
            this.close();
          }
        } finally {
          if (generation === this.requestGeneration) {
            this.loading = false;
          }
        }
      },
    };
  });

  register("elbysodicComposer", function (configId) {
    const config = readConfig(configId);

    // Per-instance baselines distinguish our last write from another tab's changes.
    const baselines = new Map();
    const pending = new Map();
    const cloud = new Map();
    let closed = false;
    let composerForm;
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };
    function track(key, state) {
      if (state) pending.set(key, state);
      else pending.delete(key);
      if (pending.size) window.addEventListener?.("beforeunload", warn);
      else window.removeEventListener?.("beforeunload", warn);
    }
    return {
      body: config.initialBody || "",
      bodyMentionFieldId: "",
      bodyMentionHighlightedIndex: 0,
      bodyMentionOpen: false,
      bodyMentionQuery: "",
      bodyMentionRequestGeneration: 0,
      bodyMentionResults: [],
      config: config,
      scene: config.scene ? {...config.scene, review:false} : null,
      sceneOptions: config.sceneOptions,
      draftState: "",
      cloudState: "",
      cloudText: "",
      staleEdit: false,
      copyNotice: "",
      otherDraft: "",
      knownMentionables: {},
      memoryDrafts: {},
      previousCharacterId: String(config.selectedCharacterId || ""),
      restoringDraft: false,
      selectedCharacterId: String(config.selectedCharacterId || ""),
      title: config.initialTitle || "",
      viewMode: "write",

      get previewMode() {
        return this.viewMode === "preview";
      },

      init() {
        composerForm = this.$root;
        composerForm?.addEventListener?.("submit", event => {
          const slot = this.cloudFor(this.selectedCharacterId);
          if (config.draftEndpoint && slot.busy && !this.staleEdit && this.draftState !== "conflict") {
            // Acknowledge the exact version being published, even during autosave.
            event.preventDefault();
            event.stopImmediatePropagation();
            slot.publish = { submitter:event.submitter, snapshot:draftSnapshot(this) };
            return;
          }
          if (this.staleEdit || this.cloudState === "conflict") {
            event.preventDefault();
            event.stopImmediatePropagation();
            composerForm.querySelector(".elbysodic-draft-status")?.focus();
          }
        }, true);
        if (config.validationFailed) {
          // The server has returned the exact failed submission. Never replace it on mount.
          this.saveDraft();
        } else {
          this.resumeFace();
          this.loadDraft(this.selectedCharacterId, true);
        }
        // Ignore only the values applied by a face switch. A paste or edit
        // before Alpine's next tick must still be persisted immediately.
        this.openCloud(true);
        const autosave = () => {
          if (!this.restoringDraft || !snapshotsMatch(this.restoringDraft, this)) {
            this.saveDraft();
            this.queueCloud();
          }
        };
        this.$watch("body", autosave);
        this.$watch("title", autosave);
        if (config.scene) this.$watch("scene", autosave);
        this.$watch("selectedCharacterId", (characterId, previousCharacterId) => {
          const outgoingCharacterId = previousCharacterId || this.previousCharacterId;
          // A blank, untouched opener must not displace a real draft on return.
          if (!config.scene || this.body || this.title || baselines.get(this.storageKey(outgoingCharacterId)) ||
              !snapshotsMatch(this, {body:"", title:"", scene:config.scene})) {
            this.saveDraft(outgoingCharacterId);
          }
          this.loadDraft(characterId, false);
          this.openCloud();
          this.restoringDraft = draftSnapshot(this);
          this.previousCharacterId = String(characterId || "");
          this.viewMode = "write";
          this.closeBodyMention();
          const label = document.querySelector?.("[data-reply-label]");
          if (label) label.textContent = "Reply as " + this.character().name;
          this.$nextTick(() => {
            this.restoringDraft = false;
          });
        });
      },

      destroy() {
        closed = true;
        for (const slot of cloud.values()) clearTimeout(slot.timer);
        window.removeEventListener?.("beforeunload", warn);
      },

      resumeFace() {
        // An explicit Desk or “reply as” link owns the posting identity.
        const params = new URLSearchParams(window.location?.search);
        if (!config.draftOwnerId || params.has("as") || params.has("resume")) return;
        const storage = browserStorage();
        let newest = 0;
        for (const face of config.characters) {
          try {
            const record = JSON.parse(storage?.getItem(this.storageKey(face.id)) || "null");
            if (record?.savedAt > newest && (record.body || record.title || record.scene)) {
              newest = record.savedAt;
              this.selectedCharacterId = String(face.id);
            }
          } catch (_error) {
            // Unreadable drafts are handled when that character is selected.
          }
        }
        this.previousCharacterId = this.selectedCharacterId;
        const label = document.querySelector?.("[data-reply-label]");
        if (label) label.textContent = "Reply as " + this.character().name;
      },

      sceneLabel() {
        const audience = {public_preview:"Public preview · First 4 posts", members:"Realm members", private:"Private location"};
        const membersOnly = this.scene.status === "private" && this.scene.visibility === "public_preview";
        return [this.character().name, membersOnly ? "Realm members" : audience[this.scene.visibility],
          this.scene.status === "open" ? "Open to join" : "",
          this.scene.posting_mode === "posting_order" ? "Posting order" : ""].filter(Boolean).join(" · ");
      },

      character() {
        const selected = this.config.characters.find(
          (character) => String(character.id) === String(this.selectedCharacterId),
        );
        return selected || this.config.characters[0] || {};
      },

      applyFormat(kind, fieldId) {
        const field = document.getElementById(fieldId);
        if (!field) {
          return;
        }
        const start = field.selectionStart || 0;
        const end = field.selectionEnd || start;
        const formatted = formatBody(this.body, start, end, kind);
        this.body = formatted.next;
        this.$nextTick(() => {
          field.focus();
          field.setSelectionRange(formatted.start, formatted.end);
          this.saveDraft();
        });
      },

      bodyMentionKeydown(event, fieldId) {
        if (!this.bodyMentionOpen) {
          return;
        }
        if (event.key === "ArrowDown") {
          event.preventDefault();
          this.moveBodyMention(1);
        } else if (event.key === "ArrowUp") {
          event.preventDefault();
          this.moveBodyMention(-1);
        } else if (event.key === "Enter") {
          event.preventDefault();
          this.chooseBodyMention(fieldId);
        } else if (event.key === "Escape") {
          event.preventDefault();
          this.closeBodyMention();
        }
      },

      chooseBodyMention(fieldId) {
        if (!this.bodyMentionOpen || this.bodyMentionResults.length === 0) {
          return;
        }
        this.insertBodyMention(
          this.bodyMentionResults[this.bodyMentionHighlightedIndex] || this.bodyMentionResults[0],
          fieldId,
        );
      },

      clearDraft(characterId) {
        const key = this.storageKey(characterId);
        track(key, "");
        baselines.delete(key);
        delete this.memoryDrafts[key];
        const storage = browserStorage();
        if (!storage) {
          this.draftState = "unavailable";
          return false;
        }
        try {
          storage.removeItem(this.storageKey(characterId));
          this.draftState = "";
          return true;
        } catch (_error) {
          this.draftState = "unavailable";
          return false;
        }
      },


      // Each face owns its own in-flight request, version fence and local edits.
      // Late responses can update that face's metadata but never a different composer.
      cloudFor(id) {
        const key = this.storageKey(id);
        if (!cloud.has(key)) cloud.set(key, {id:String(id), version:null, state:"", remote:null});
        return cloud.get(key);
      },

      showCloud(slot, state) {
        slot.state = state;
        if (String(this.selectedCharacterId) !== slot.id) return;
        this.cloudState = state;
        this.cloudText = slot.remote ? draftText(slot.remote, this.sceneOptions) : "";
        const field = composerForm.querySelector("[name=draft_version]");
        if (field) field.value = state === "conflict" || state === "offline" || slot.busy
          ? "" : String(slot.version ?? "");
      },

      finishPublish(slot) {
        if (!slot.publish || slot.busy) return;
        const pendingPost = slot.publish;
        slot.publish = null;
        if (!closed && this.storageKey(slot.id) === this.storageKey() &&
            slot.state !== "conflict" && snapshotsMatch(pendingPost.snapshot,this)) {
          composerForm.requestSubmit(pendingPost.submitter ?? undefined);
        }
      },

      async exchange(slot, action, payload) {
        const token = composerForm.querySelector("[name=_csrf_token]")?.value;
        const response = await fetch(config.draftEndpoint, {
          method:"POST", credentials:"same-origin", redirect:"error", cache:"no-store",
          headers:{"X-CSRF-Token":token},
          body:new URLSearchParams({scope:config.draftKey, owner:config.draftOwnerId,
            character:slot.id, version:slot.version ?? 0, action, payload:JSON.stringify(payload ?? null)}),
          signal:AbortSignal.timeout(10000),
        });
        if (!response.ok) throw new Error("Sync unavailable");
        return response.json();
      },

      currentPostVersion() {
        return composerForm.querySelector("[name=post_version]")?.value || "";
      },

      cloudSnapshot() {
        const value = draftSnapshot(this);
        if (config.draftKey.startsWith("edit-post:")) value.postVersion = this.currentPostVersion();
        return value;
      },

      applyCloud(slot, value) {
        const key = this.storageKey(slot.id);
        if (slot.id !== String(this.selectedCharacterId)) return;
        this.staleEdit = false;
        if (value) {
          this.applyDraftRecord(value);
          this.memoCloud(slot);
          if (this.draftState === "saved") this.draftState = "restored";
        } else {
          const storage = browserStorage();
          try {
            if (storage && storage.getItem(key) !== (baselines.get(key) ?? null)) {
              this.saveDraft(slot.id);
              return;
            }
            storage?.removeItem(key);
          } catch (_error) {
            this.draftState = "unavailable";
            return;
          }
          baselines.set(key,null);
          delete this.memoryDrafts[key];
          track(key,"");
          this.resetDraft();
          if (config.draftKey.startsWith("edit-post:")) this.body = config.initialBody;
          this.draftState = "";
        }
        this.restoringDraft = draftSnapshot(this);
        this.$nextTick(() => { this.restoringDraft = false; });
      },

      memoCloud(slot) {
        // Mark only the local bytes we actually synced. Leave another tab's copy alone.
        if (slot.id !== String(this.selectedCharacterId) || !snapshotsMatch(slot.remote,this)) return;
        slot.clean = true;
        this.saveDraft(slot.id);
        slot.clean = false;
      },

      async openCloud(initial = false) {
        if (!config.draftEndpoint) return;
        const slot = this.cloudFor(this.selectedCharacterId);
        const key = this.storageKey();
        if (slot.busy || slot.queued || slot.state === "conflict") {
          this.showCloud(slot,slot.state);
          return;
        }
        slot.busy = true;
        this.showCloud(slot,"checking");
        try {
          const result = await this.exchange(slot,"read");
          slot.remote = result.payload;
          slot.version = result.version;
          if (closed || slot.id !== String(this.selectedCharacterId)) return;
          const local = this.memoryDrafts[key];
          const params = new URLSearchParams(window.location.search);
          if (initial && !local && !slot.queued && !config.validationFailed && !params.has("as")
              && !params.has("resume") && result.recent && result.recent !== Number(slot.id)
              && config.characters.some(face=>face.id===result.recent)) {
            this.selectedCharacterId = String(result.recent);
            return;
          }
          const current = this.cloudSnapshot();
          const staleEdit = slot.remote && current.postVersion && slot.remote.postVersion !== current.postVersion;
          const different = slot.remote ? !snapshotsMatch(current,slot.remote) : Boolean(slot.version);
          const untouched = !slot.queued && !pending.has(key) && !config.validationFailed &&
            (!local || local.synced || (!local.body && !local.title && !local.scene));
          if (staleEdit || (different && !untouched && local?.remoteVersion !== slot.version)) {
            slot.queued = null;
            slot.state = "conflict";
          } else if (untouched && (slot.remote || local?.synced)) {
            if (!this.staleEdit || !slot.remote) this.applyCloud(slot,slot.remote);
            slot.state = slot.remote ? "synced" : "";
          } else if (slot.remote && !different) {
            this.memoCloud(slot);
            slot.state = "synced";
          } else {
            slot.state = "";
            if (!this.staleEdit && local && !local.synced && local.remoteVersion === slot.version) slot.queued = current;
          }
        } catch (_error) {
          slot.state = "offline";
        } finally {
          slot.busy = false;
          this.showCloud(slot,slot.state);
          if (slot.queued && !["conflict","offline"].includes(slot.state)) this.flushCloud(slot);
          this.finishPublish(slot);
        }
      },

      queueCloud() {
        if (!config.draftEndpoint || this.draftState === "conflict" || this.staleEdit) return;
        const slot = this.cloudFor(this.selectedCharacterId);
        if (slot.state === "conflict") return;
        slot.queued = this.cloudSnapshot();
        clearTimeout(slot.timer);
        if (slot.state === "offline") return;
        this.showCloud(slot,"saving");
        slot.timer = setTimeout(()=>this.flushCloud(slot),700);
      },

      async flushCloud(slot, discard = false) {
        if (closed || slot.busy || slot.version === null || slot.state === "conflict") return;
        const submitted = slot.queued;
        if (!discard && !submitted) return;
        slot.queued = null;
        slot.busy = true;
        this.showCloud(slot,"saving");
        try {
          const result = await this.exchange(slot,discard?"discard":"save",submitted);
          slot.version = result.version;
          slot.remote = result.payload;
          if (result.conflict) {
            slot.queued = null;
            slot.state = "conflict";
          } else if (discard && !slot.queued) {
            this.applyCloud(slot,null);
            slot.state = "";
          } else {
            if (!slot.queued && slot.remote) this.memoCloud(slot);
            slot.state = "synced";
          }
        } catch (_error) {
          slot.queued ||= submitted;
          slot.state = "offline";
        } finally {
          slot.busy = false;
          this.showCloud(slot,slot.state);
          if (slot.queued && slot.state === "synced") this.flushCloud(slot);
          this.finishPublish(slot);
        }
      },

      resolveCloud(action) {
        const slot = this.cloudFor(this.selectedCharacterId);
        if (slot.busy || this.draftState === "conflict") return;
        if (action === "retry") {
          this.openCloud();
          return;
        }
        slot.state = "";
        slot.queued = null;
        if (action === "discard") this.flushCloud(slot,true);
        if (action === "keep") this.staleEdit = false;
        if (action === "keep") {
          this.queueCloud();
          this.flushCloud(slot);
        }
        if (action === "use") {
          this.applyCloud(slot,slot.remote);
          this.showCloud(slot,slot.remote ? "synced" : "");
        }
      },

      submitDraft() {
        if (config.draftEndpoint) {
          const slot = this.cloudFor(this.selectedCharacterId);
          clearTimeout(slot.timer);
          slot.queued = null;
          this.showCloud(slot,slot.state);
        }
        this.saveDraft(this.selectedCharacterId, this.submissionToken());
      },

      retryDraft(replace = false) {
        const saved = this.saveDraft(this.selectedCharacterId, "", replace);
        if (saved) {
          this.queueCloud();
          const status = this.$root.querySelector(".elbysodic-draft-status");
          this.$nextTick(() => status?.focus({preventScroll:true}));
        }
      },

      async copyDraft() {
        const snapshot = draftSnapshot(this);
        const key = this.storageKey();
        try {
          await window.navigator.clipboard.writeText(draftText(snapshot, this.sceneOptions));
          if (key === this.storageKey() && snapshotsMatch(snapshot, this) && pending.has(key)) {
            this.copyNotice = "Copied.";
          }
        } catch (_error) {
          if (key === this.storageKey()) this.copyNotice = "Select the text and copy it manually.";
        }
      },

      closeBodyMention() {
        this.bodyMentionRequestGeneration += 1;
        this.bodyMentionOpen = false;
        this.bodyMentionHighlightedIndex = 0;
      },

      draftRecord(submissionToken, previousRecord) {
        const record = {
          version: this.config.draftStorageVersion || draftStorageVersion,
          ...draftSnapshot(this),
        };
        if (config.draftOwnerId) {
          // Switching away must not promote an older draft to the newest.
          record.savedAt = previousRecord && snapshotsMatch(record, previousRecord)
            ? previousRecord.savedAt : Date.now();
        }
        if (submissionToken) {
          record.submitted = {
            token: submissionToken,
            ...draftSnapshot(record),
          };
        } else if (previousRecord && previousRecord.submitted) {
          record.submitted = previousRecord.submitted;
        }
        return record;
      },

      applyDraftRecord(record) {
        const snapshot = draftSnapshot(record);
        this.body = snapshot.body;
        this.title = snapshot.title;
        if (config.scene) {
          this.scene = restoredScene(record.scene, config);
          if (this.scene.review) {
            const setup = this.$root.querySelector(".elbysodic-scene-setup-disclosure");
            if (setup) setup.open = true;
          }
        }
      },

      rememberDraftRecord(characterId, record) {
        this.memoryDrafts[this.storageKey(characterId)] = record;
      },

      loadMemoryDraft(characterId, preserveInitial) {
        const record = this.memoryDrafts[this.storageKey(characterId)];
        if (record) {
          this.applyDraftRecord(record);
        } else if (!preserveInitial) {
          this.resetDraft();
          this.rememberDraftRecord(characterId, this.draftRecord("", null));
        }
        this.draftState = "unavailable";
        return Boolean(record);
      },

      resetDraft() {
        this.body = "";
        this.title = "";
        if (config.scene) {
          // A validation response contains only the submitting face's values.
          // Never use those as a starting point for a second character.
          this.scene = {
            status: config.validationFailed ? "active" : config.scene.status,
            visibility: config.sceneOptions.visibility.includes("members") ? "members" : "private",
            posting_mode: "freeform", location: "", timeline: "", summary: "",
            cast: [], review: false,
          };
        }
      },

      initializeEmptyDraft(characterId) {
        this.resetDraft();
        if (!config.scene) this.saveDraft(characterId);
        else this.draftState = "";
        return false;
      },

      wordCountLabel() {
        const words = this.body.trim().match(/\S+/gu)?.length || 0;
        return words === 1 ? "1 word" : words.toLocaleString() + " words";
      },

      hasPreview() {
        return this.body.trim().length > 0;
      },

      activeBodyMention(fieldId) {
        const field = document.getElementById(fieldId);
        if (!field) {
          return null;
        }
        const cursor = field.selectionStart || 0;
        const before = this.body.slice(0, cursor);
        const match = before.match(/(?:^|[^\w-])@([A-Za-z0-9][\w-]*)$/);
        if (!match) {
          return null;
        }
        return {
          end: cursor,
          query: match[1],
          start: cursor - match[1].length - 1,
        };
      },

      insertBodyMention(item, fieldId) {
        const active = this.activeBodyMention(fieldId);
        const field = document.getElementById(fieldId);
        if (!active || !field) {
          return;
        }
        this.rememberMention(item);
        const insertion = `${item.tag} `;
        this.body =
          this.body.slice(0, active.start) + insertion + this.body.slice(active.end);
        const nextCursor = active.start + insertion.length;
        this.closeBodyMention();
        this.$nextTick(() => {
          field.focus();
          field.setSelectionRange(nextCursor, nextCursor);
          this.saveDraft();
        });
      },

      loadDraft(characterId, preserveInitial) {
        const key = this.storageKey(characterId);
        this.copyNotice = "";
        // A quota failure can leave an older, readable copy in storage.
        if (pending.has(key)) {
          this.applyDraftRecord(this.memoryDrafts[key]);
          this.draftState = pending.get(key);
          if (this.draftState === "conflict") this.saveDraft(characterId);
          return true;
        }
        const storage = browserStorage();
        if (!storage) {
          return this.loadMemoryDraft(characterId, preserveInitial);
        }
        let saved;
        try {
          saved = storage.getItem(key);
          // Only owned-face drafts can safely migrate. A post edit may have
          // belonged to a staff member working on another author's text.
          baselines.set(key, saved);
          if (!saved && config.draftOwnerId && /^(reply|thread):/.test(config.draftKey)) {
            const legacy = config.draftStorageKey + ":" + characterId;
            const old = storage.getItem(legacy);
            if (old) {
              saved = old;
              try {
                storage.setItem(key, old);
                baselines.set(key, old);
                storage.removeItem(legacy);
              } catch (_writeError) {
                // Let the writer read the original even if storage is full.
                saved = old;
              }
            }
          }
        } catch (_error) {
          return this.loadMemoryDraft(characterId, preserveInitial);
        }
        if (!saved) {
          if (!preserveInitial) {
            return this.initializeEmptyDraft(characterId);
          }
          this.draftState = "";
          return false;
        }
        try {
          const draft = JSON.parse(saved);
          if (!draft || typeof draft.body !== "string" || typeof draft.title !== "string") {
            throw new TypeError("invalid draft record");
          }
          this.rememberDraftRecord(characterId, draft);
          if (config.draftKey.startsWith("edit-post:") && composerForm?.querySelector && this.currentPostVersion()) {
            this.staleEdit = draft.postVersion !== this.currentPostVersion();
          }
          this.applyDraftRecord(draft);
          this.draftState = "restored";
          return true;
        } catch (_error) {
          try {
            storage.removeItem(key);
            baselines.set(key, null);
          } catch (_storageError) {
            return this.loadMemoryDraft(characterId, preserveInitial);
          }
          if (!preserveInitial) {
            return this.initializeEmptyDraft(characterId);
          }
          this.draftState = "";
          return false;
        }
      },

      confirmEdit() {
        this.staleEdit = false;
        this.saveDraft();
        this.queueCloud();
      },

      draftStatusText() {
        if (this.staleEdit) return "The post changed. Compare before saving.";
        if (this.draftState === "conflict") return "Saved copy changed. Your edits are only in this tab.";
        if (this.cloudState === "conflict") return "Drafts differ. Review both before posting.";
        if (this.cloudState === "offline" && this.draftState !== "unavailable") return this.draftState ? "Saved locally · Sync paused" : "Sync paused";
        if (this.cloudState === "synced" && this.draftState === "saved") return "Synced privately";
        if (this.draftState === "restored") {
          return this.scene?.review ? "Writing restored. Check scene setup." : "Draft restored";
        }
        if (this.draftState === "saved") {
          return "Saved locally";
        }
        if (this.draftState === "unavailable") {
          return "Draft autosave unavailable. Keep this tab open.";
        }
        return "";
      },

      renderPreview() {
        return renderPostBody(this.body, this.mentionMap());
      },

      savedText() {
        try {
          const record = JSON.parse(this.otherDraft);
          return draftText(record, this.sceneOptions) || "Empty draft";
        } catch (_error) {
          return "No readable copy remains.";
        }
      },

      saveDraft(characterId, submissionToken, replace = false) {
        this.copyNotice = "";
        const key = this.storageKey(characterId);
        const storage = browserStorage();
        let storageReadable = Boolean(storage);
        let previous = null;
        let previousRecord = null;
        try {
          previous = storage ? storage.getItem(key) : null;
          if (previous) {
            try {
              const parsed = JSON.parse(previous);
              previousRecord = parsed && typeof parsed === "object" ? parsed : null;
            } catch (_error) {
              previousRecord = null;
            }
          }
        } catch (_error) {
          storageReadable = false;
        }
        const record = this.draftRecord(submissionToken, previousRecord);
        if (config.draftEndpoint) {
          const slot = this.cloudFor(characterId ?? this.selectedCharacterId);
          record.remoteVersion = slot.state === "conflict" ? previousRecord?.remoteVersion : (slot.version ?? previousRecord?.remoteVersion);
          record.synced = Boolean(slot.clean || (previousRecord?.synced && snapshotsMatch(record, previousRecord)));
        }
        if (config.draftKey.startsWith("edit-post:") && composerForm?.querySelector) {
          record.postVersion = this.staleEdit ? previousRecord?.postVersion : this.currentPostVersion();
        }
        this.rememberDraftRecord(characterId, record);
        if (!storage || !storageReadable) {
          this.draftState = "unavailable";
          if (record.title || record.body || record.scene || baselines.get(key)) track(key, this.draftState);
          return false;
        }
        const baseline = baselines.get(key) ?? null;
        if (previous !== baseline && !(previousRecord && snapshotsMatch(record, previousRecord))
            && !(replace && previous === this.otherDraft)) {
          this.draftState = "conflict";
          this.otherDraft = previous;
          track(key, this.draftState);
          return false;
        }
        try {
          const encoded = JSON.stringify(record);
          storage.setItem(key, encoded);
          baselines.set(key, encoded);
          track(key, "");
          this.draftState = "saved";
          return true;
        } catch (_error) {
          this.draftState = "unavailable";
          if (record.title || record.body || record.scene || baseline) track(key, this.draftState);
          return false;
        }
      },

      storageKey(characterId) {
        const configuredKey =
          this.config.draftStorageKey || `${draftStoragePrefix}${this.config.draftKey}`;
        const owner = this.config.draftOwnerId ? ":member:" + this.config.draftOwnerId : "";
        return configuredKey + owner + ":" + (characterId ?? this.selectedCharacterId);
      },

      submissionToken() {
        const form = this.$root;
        if (!form || typeof form.querySelector !== "function") {
          return "";
        }
        const tokenField = form.querySelector(
          "[name='draft_token'], [name='idempotency_key']",
        );
        return tokenField ? String(tokenField.value || "") : "";
      },

      mentionKey(item) {
        return `${item.kind}:${item.id}`;
      },

      mentionMap() {
        const mentions = new Map();
        for (const item of Object.values(this.knownMentionables)) {
          mentions.set(String(item.handle).toLowerCase(), item);
        }
        return mentions;
      },

      moveBodyMention(delta) {
        if (!this.bodyMentionOpen || this.bodyMentionResults.length === 0) {
          return;
        }
        this.bodyMentionHighlightedIndex =
          (this.bodyMentionHighlightedIndex + delta + this.bodyMentionResults.length) %
          this.bodyMentionResults.length;
      },

      rememberMention(item) {
        this.knownMentionables = {
          ...this.knownMentionables,
          [this.mentionKey(item)]: item,
        };
      },

      rememberMentions(items) {
        const next = { ...this.knownMentionables };
        for (const item of items) {
          next[this.mentionKey(item)] = item;
        }
        this.knownMentionables = next;
      },

      async searchBodyMention(fieldId) {
        const generation = (this.bodyMentionRequestGeneration += 1);
        const active = this.activeBodyMention(fieldId);
        if (!active || !active.query) {
          this.bodyMentionResults = [];
          this.closeBodyMention();
          return;
        }
        this.bodyMentionFieldId = fieldId;
        this.bodyMentionQuery = active.query;
        const params = new URLSearchParams({
          q: active.query,
          scope: this.config.mentionScope || "all",
        });
        try {
          const response = await fetch(`${this.config.mentionEndpoint}?${params.toString()}`, {
            credentials: "same-origin",
          });
          if (generation !== this.bodyMentionRequestGeneration) {
            return;
          }
          if (!response.ok) {
            this.bodyMentionResults = [];
            this.closeBodyMention();
            return;
          }
          const payload = await response.json();
          if (generation !== this.bodyMentionRequestGeneration) {
            return;
          }
          this.bodyMentionResults = payload.items || [];
          this.rememberMentions(this.bodyMentionResults);
          this.bodyMentionHighlightedIndex = 0;
          this.bodyMentionOpen = this.bodyMentionResults.length > 0;
        } catch (_error) {
          if (generation === this.bodyMentionRequestGeneration) {
            this.bodyMentionResults = [];
            this.closeBodyMention();
          }
        }
      },
    };
  });

  register("elbysodicSceneContextLayout", function () {
    var key = "elbysodic-scene-context-inspector";
    function readStoredOpen() {
      if (typeof localStorage === "undefined") {
        return false;
      }
      return localStorage.getItem(key) === "open";
    }
    return {
      inspectorOpen: readStoredOpen(),
      toggleInspector() {
        this.inspectorOpen = !this.inspectorOpen;
        if (this.inspectorOpen) {
          this.$nextTick(() => this.$root.querySelector(".elbysodic-scene-grounding__close-panel")?.focus());
        }
        if (typeof localStorage !== "undefined") {
          localStorage.setItem(key, this.inspectorOpen ? "open" : "closed");
        }
      },
      closeInspector() {
        if (!this.inspectorOpen) {
          return;
        }
        this.inspectorOpen = false;
        this.$root.querySelector(".elbysodic-scene-context-inspector-toggle")?.focus();
        if (typeof localStorage !== "undefined") {
          localStorage.setItem(key, "closed");
        }
      },
    };
  });

})();
