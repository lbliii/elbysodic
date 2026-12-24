const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const composerSource = fs.readFileSync(
  "src/elbysodic/web/static/elbysodic-composer.js",
  "utf8",
);

function createStorage() {
  const values = new Map();
  return {
    values,
    get length() {
      return values.size;
    },
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    key(index) {
      return Array.from(values.keys())[index] || null;
    },
    removeItem(key) {
      values.delete(key);
    },
    setItem(key, value) {
      values.set(key, String(value));
    },
  };
}

function loadComposer({ config, storage = createStorage(), href, fields = {} }) {
  const factories = {};
  const replacedUrls = [];
  const window = {
    _chirpAlpineData(name, factory) {
      factories[name] = factory;
    },
    history: {
      state: null,
      replaceState(_state, _title, url) {
        replacedUrls.push(url);
      },
    },
    localStorage: storage,
  };
  if (href) {
    window.location = { href, origin: new URL(href).origin };
  }
  const context = {
    URL,
    URLSearchParams,
    console,
    document: {
      addEventListener() {},
      getElementById(id) {
        if (id === "config") {
          return { textContent: JSON.stringify(config) };
        }
        return fields[id] || null;
      },
    },
    window,
  };
  vm.runInNewContext(composerSource, context);
  return { context, factories, replacedUrls, storage };
}

function makeComposer(loaded, token = "") {
  const composer = loaded.factories.elbysodicComposer("config");
  const watchers = {};
  composer.$nextTick = (callback) => callback();
  composer.$root = {
    querySelector(selector) {
      return token && selector.includes("draft_token") ? { value: token } : null;
    },
  };
  composer.$watch = (name, callback) => {
    watchers[name] = callback;
  };
  return { composer, watchers };
}

const baseConfig = {
  characters: [{ id: 1 }, { id: 2 }],
  draftKey: "reply:7:11",
  mentionEndpoint: "/mentionables/search",
  selectedCharacterId: 1,
};

test("face switches save outgoing empty and nonempty drafts and initialize a missing face", () => {
  const loaded = loadComposer({ config: baseConfig });
  const { composer, watchers } = makeComposer(loaded);
  composer.init();

  composer.body = "Rogue's private reply";
  watchers.body();
  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");

  assert.equal(composer.body, "");
  assert.equal(composer.title, "");
  assert.deepEqual(JSON.parse(loaded.storage.values.get("elbysodic:draft:reply:7:11:1")), {
    version: 2,
    body: "Rogue's private reply",
    title: "",
  });
  assert.deepEqual(JSON.parse(loaded.storage.values.get("elbysodic:draft:reply:7:11:2")), {
    version: 2,
    body: "",
    title: "",
  });

  composer.body = "Logan's private reply";
  watchers.body();
  composer.body = "";
  watchers.body();
  composer.selectedCharacterId = "1";
  watchers.selectedCharacterId("1", "2");

  assert.equal(composer.body, "Rogue's private reply");
  assert.deepEqual(JSON.parse(loaded.storage.values.get("elbysodic:draft:reply:7:11:2")), {
    version: 2,
    body: "",
    title: "",
  });

  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");
  assert.equal(composer.body, "");
  assert.equal(composer.draftState, "restored");
});

test("a matching redirect receipt removes the exact submitted draft across destinations", () => {
  const storage = createStorage();
  const origin = loadComposer({ config: baseConfig, storage });
  const { composer } = makeComposer(origin, "token-123");
  composer.body = "Posted exactly once";
  composer.submitDraft();

  assert.equal(storage.values.size, 1);
  loadComposer({
    config: { ...baseConfig, draftKey: "reply:7:created-thread" },
    storage,
    href: "https://realm.test/boards/danger-room/threads/new-thread?view=latest&draft_ack=token-123#post-1",
  });

  assert.equal(storage.values.size, 0);
});

test("a corrupt null record cannot block receipt cleanup for a later valid record", () => {
  const storage = createStorage();
  storage.setItem("elbysodic:draft:reply:7:corrupt:1", "null");
  const origin = loadComposer({ config: baseConfig, storage });
  const { composer } = makeComposer(origin, "token-after-corrupt");
  composer.body = "Valid submitted draft";
  composer.submitDraft();

  const destination = loadComposer({
    config: baseConfig,
    storage,
    href: "https://realm.test/boards/danger-room/threads/scene?draft_ack=token-after-corrupt#post-8",
  });

  assert.equal(storage.values.get("elbysodic:draft:reply:7:corrupt:1"), "null");
  assert.equal(storage.values.has("elbysodic:draft:reply:7:11:1"), false);
  assert.deepEqual(destination.replacedUrls, ["/boards/danger-room/threads/scene#post-8"]);
});

test("a redirect receipt preserves edits made after the submitted snapshot and strips itself", () => {
  const storage = createStorage();
  const origin = loadComposer({ config: baseConfig, storage });
  const { composer } = makeComposer(origin, "token-newer");
  composer.body = "Submitted snapshot";
  composer.submitDraft();
  composer.body = "Submitted snapshot plus a newer paragraph";
  composer.saveDraft();

  const destination = loadComposer({
    config: baseConfig,
    storage,
    href: "https://realm.test/boards/danger-room/threads/scene?draft_ack=token-newer&view=latest#post-8",
  });

  const retained = JSON.parse(storage.values.get("elbysodic:draft:reply:7:11:1"));
  assert.equal(retained.body, "Submitted snapshot plus a newer paragraph");
  assert.equal(retained.submitted, undefined);
  assert.deepEqual(destination.replacedUrls, [
    "/boards/danger-room/threads/scene?view=latest#post-8",
  ]);
});

test("storage failures leave the composer usable and report that autosave is unavailable", () => {
  const storage = {
    getItem() {
      throw new Error("SecurityError");
    },
    removeItem() {
      throw new Error("SecurityError");
    },
    setItem() {
      throw new Error("SecurityError");
    },
  };
  const loaded = loadComposer({ config: baseConfig, storage });
  const { composer, watchers } = makeComposer(loaded);

  assert.doesNotThrow(() => composer.init());
  assert.deepEqual(Object.keys(watchers).sort(), ["body", "selectedCharacterId", "title"]);
  composer.body = "Rogue remains private in memory";
  watchers.body();
  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");
  assert.equal(composer.body, "");
  composer.body = "Logan remains private in memory";
  watchers.body();
  composer.selectedCharacterId = "1";
  watchers.selectedCharacterId("1", "2");
  assert.equal(composer.body, "Rogue remains private in memory");
  assert.equal(composer.draftStatusText(), "Draft autosave unavailable. Keep this tab open.");
});

test("body mentions apply only the latest request generation", async () => {
  const bodyField = { selectionStart: 3 };
  const loaded = loadComposer({ config: baseConfig, fields: { body: bodyField } });
  const { composer } = makeComposer(loaded);
  const requests = [];
  loaded.context.fetch = () => new Promise((resolve) => requests.push(resolve));

  composer.body = "@al";
  const older = composer.searchBodyMention("body");
  composer.body = "@bo";
  const newer = composer.searchBodyMention("body");
  requests[1]({
    json: async () => ({ items: [{ handle: "bob", id: 2, kind: "character" }] }),
    ok: true,
  });
  await newer;
  requests[0]({
    json: async () => ({ items: [{ handle: "alice", id: 1, kind: "character" }] }),
    ok: true,
  });
  await older;

  assert.equal(composer.bodyMentionResults.length, 1);
  assert.equal(composer.bodyMentionResults[0].handle, "bob");
});

test("closing body mentions invalidates a pending response", async () => {
  const bodyField = { selectionStart: 3 };
  const loaded = loadComposer({ config: baseConfig, fields: { body: bodyField } });
  const { composer } = makeComposer(loaded);
  const requests = [];
  loaded.context.fetch = () => new Promise((resolve) => requests.push(resolve));

  composer.body = "@al";
  composer.bodyMentionOpen = true;
  const pending = composer.searchBodyMention("body");
  composer.closeBodyMention();
  requests[0]({
    json: async () => ({ items: [{ handle: "alice", id: 1, kind: "character" }] }),
    ok: true,
  });
  await pending;

  assert.equal(composer.bodyMentionOpen, false);
  assert.equal(composer.bodyMentionResults.length, 0);
});

test("standalone mention picker applies only the latest request generation", async () => {
  const loaded = loadComposer({
    config: { endpoint: "/mentionables/search", scope: "all", selected: [] },
  });
  const picker = loaded.factories.elbysodicMentionPicker("config");
  const requests = [];
  loaded.context.fetch = () => new Promise((resolve) => requests.push(resolve));

  picker.query = "al";
  const older = picker.search();
  picker.query = "bo";
  const newer = picker.search();
  requests[1]({
    json: async () => ({ items: [{ handle: "bob", id: 2, kind: "character" }] }),
    ok: true,
  });
  await newer;
  requests[0]({
    json: async () => ({ items: [{ handle: "alice", id: 1, kind: "character" }] }),
    ok: true,
  });
  await older;

  assert.equal(picker.results.length, 1);
  assert.equal(picker.results[0].handle, "bob");
});

test("closing the standalone picker invalidates a pending response", async () => {
  const loaded = loadComposer({
    config: { endpoint: "/mentionables/search", scope: "all", selected: [] },
  });
  const picker = loaded.factories.elbysodicMentionPicker("config");
  const requests = [];
  loaded.context.fetch = () => new Promise((resolve) => requests.push(resolve));

  picker.query = "al";
  picker.open = true;
  const pending = picker.search();
  picker.close();
  requests[0]({
    json: async () => ({ items: [{ handle: "alice", id: 1, kind: "character" }] }),
    ok: true,
  });
  await pending;

  assert.equal(picker.open, false);
  assert.equal(picker.results.length, 0);
  assert.equal(picker.loading, false);
});

test("draft length follows the active character and preview returns to writing on a switch", () => {
  const loaded = loadComposer({ config: baseConfig });
  const { composer, watchers } = makeComposer(loaded);
  composer.init();
  composer.body = "A sound.   Then silence.";
  assert.equal(composer.wordCountLabel(), "4 words");
  composer.viewMode = "preview";
  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");
  assert.equal(composer.viewMode, "write");
  assert.equal(composer.wordCountLabel(), "0 words");
});

test("a readable stale copy cannot overwrite edits after a quota failure", () => {
  const storage = createStorage();
  const { composer, watchers } = makeComposer(loadComposer({ config: baseConfig, storage }));
  composer.init();
  composer.body = "Earlier draft";
  composer.saveDraft();
  const write = storage.setItem;
  storage.setItem = () => { throw Error("Quota exceeded"); };
  composer.body = "The latest paragraph";
  watchers.body();
  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");
  assert.equal(composer.body, "");
  composer.selectedCharacterId = "1";
  watchers.selectedCharacterId("1", "2");
  assert.equal(composer.body, "The latest paragraph");
  assert.equal(composer.draftState, "unavailable");
  storage.setItem = write;
  composer.retryDraft();
  assert.equal(composer.draftState, "saved");
  const next = makeComposer(loadComposer({ config: baseConfig, storage })).composer;
  next.init();
  assert.equal(next.body, "The latest paragraph");
});

test("conflicting drafts require review again if the other copy has changed", () => {
  const storage = createStorage();
  const tab = () => makeComposer(loadComposer({ config: baseConfig, storage })).composer;
  const a = tab(), b = tab();
  a.init();
  b.init();
  a.body = "First";
  a.saveDraft();
  b.body = "Second";
  b.saveDraft();
  assert.equal(b.draftState, "conflict");
  assert.equal(b.savedText(), "First");
  a.body = "First revised";
  a.saveDraft();
  b.retryDraft(true);
  assert.equal(b.draftState, "conflict");
  assert.equal(b.savedText(), "First revised");
  b.retryDraft(true);
  assert.equal(b.draftState, "saved");
  const c = tab();
  c.init();
  assert.equal(c.body, "Second");
});

test("validation errors preserve returned text and title over stale autosaves", () => {
  const storage = createStorage();
  const { composer } = makeComposer(loadComposer({ config: baseConfig, storage }));
  composer.body = "Old version";
  composer.saveDraft();
  const config = {...baseConfig, validationFailed:true, initialTitle:"New title", initialBody:"Revised"};
  const received = makeComposer(loadComposer({ config, storage })).composer;
  received.init();
  assert.equal(received.body, "Revised");
  assert.equal(received.title, "New title");
  assert.equal(received.savedText(), "Old version");
});

const sceneConfig = {
  ...baseConfig,
  draftKey: "thread:7:19",
  draftStorageKey: "elbysodic:draft:thread:7:19",
  draftOwnerId: 42,
  draftStorageVersion: 3,
  scene: {
    status:"active", visibility:"members", posting_mode:"freeform",
    location:"", timeline:"", summary:"", cast:[],
  },
  sceneOptions: {
    status:["open", "active"], visibility:["members", "public_preview"],
    posting_mode:["posting_order", "freeform"], cast:{"8":"iris", "9":"june"},
  },
};

function opening(storage, config = sceneConfig) {
  const {composer} = makeComposer(loadComposer({config, storage}), "opening-receipt");
  composer.init();
  return composer;
}

test("only the editing membership in the same realm can reopen a face's complete scene", () => {
  const storage = createStorage();
  const first = opening(storage);
  first.selectedCharacterId = "2";
  first.body = "At dawn.";
  first.scene = {
    status:"open", visibility:"public_preview", posting_mode:"posting_order",
    location:"Port", timeline:"Now", summary:"The ship returns.",
    cast:[{id:9, avatar_url:"private"}, {id:8}],
  };
  first.saveDraft();
  const encoded = storage.getItem(first.storageKey());
  assert.equal(encoded.includes("avatar_url"), false);
  assert.deepEqual(JSON.parse(encoded).scene.cast, [9, 8]);
  const restored = opening(storage);
  assert.equal(restored.selectedCharacterId, "2");
  assert.equal(restored.body, first.body);
  assert.equal(restored.scene.timeline, "Now");
  assert.equal(restored.scene.summary, "The ship returns.");
  assert.equal(restored.scene.cast[0].tag, "@june");
  assert.equal(restored.scene.cast[1].tag, "@iris");
  assert.equal(restored.scene.review, false);
  for (const config of [
    {...sceneConfig, draftOwnerId: 43},
    {...sceneConfig, draftStorageKey:"elbysodic:draft:thread:8:19"},
  ]) {
    const other = opening(storage, config);
    assert.equal(other.body, "");
    assert.equal(other.scene.cast.length, 0);
    assert.equal(other.scene.visibility, "members");
  }
});

test("a changed audience or unavailable cast requires review without losing prose", () => {
  const storage = createStorage();
  const first = opening(storage);
  first.body = "A private scene";
  first.scene.visibility = "public_preview";
  first.scene.cast = [{id:8}, {id:9}];
  first.saveDraft();
  const config = {...sceneConfig, scene:{...sceneConfig.scene,visibility:"private"},
    sceneOptions:{...sceneConfig.sceneOptions,visibility:["private"],cast:{"9":"june"}}};
  const corrected = opening(storage,config);
  assert.equal(corrected.scene.review,true);
  assert.equal(corrected.body,"A private scene");
  assert.equal(corrected.scene.visibility,"private");
  assert.equal(corrected.scene.cast.length,1);
  assert.equal(corrected.scene.cast[0].id,9);
  corrected.saveDraft();
  assert.equal(opening(storage,config).scene.review,true);
  corrected.scene.review = false;
  corrected.saveDraft();
  assert.equal(opening(storage,config).scene.review,false);
});

test("cross-tab conflict and redirect cleanup compare setup and cast even when prose matches", () => {
  const storage = createStorage();
  const first = opening(storage);
  first.body = "Opening post";
  first.saveDraft();
  const second = opening(storage);
  first.scene.location = "Dock";
  first.saveDraft();
  second.scene.visibility = "public_preview";
  assert.equal(second.saveDraft(),false);
  assert.equal(second.draftState,"conflict");
  assert.match(second.savedText(),/Dock/);
  second.retryDraft(true);
  second.submitDraft();
  second.scene.cast = [{id:8}];
  second.saveDraft();
  const ack = () => loadComposer({storage,config:sceneConfig,href:"https://realm.test/latest?draft_ack=opening-receipt"});
  ack();
  const newer = opening(storage);
  assert.equal(newer.scene.cast[0].id,8);
  assert.equal(newer.scene.visibility,"public_preview");
  newer.submitDraft();
  ack();
  assert.equal(storage.values.size,0);
});

test("legacy scene text is recoverable while ambiguous old post edits stay unassigned", () => {
  const storage = createStorage();
  const old = JSON.stringify({version:2,body:"Text only",title:"A ship"});
  storage.setItem(sceneConfig.draftStorageKey+":1", old);
  const migrated = opening(storage);
  assert.equal(migrated.body,"Text only");
  assert.equal(migrated.scene.review,true);
  const config = {...baseConfig, draftOwnerId:42,draftKey:"edit-post:7:19",draftStorageKey:"elbysodic:draft:edit-post:7:19"};
  storage.setItem(config.draftStorageKey+":1",old);
  assert.equal(opening(storage,config).body,"");
});

test("a returned validation error never seeds private scene choices onto another face", () => {
  const storage = createStorage();
  const config = {...sceneConfig, validationFailed:true, initialBody:"Unsubmitted", scene:{
    ...sceneConfig.scene, status:"open", visibility:"public_preview", location:"Private dock",
    cast:[{id:9,tag:"@june"}], summary:"Private hook",
  }};
  const {composer, watchers} = makeComposer(loadComposer({config, storage}));
  composer.init();
  composer.selectedCharacterId = "2";
  watchers.selectedCharacterId("2", "1");
  assert.equal(composer.body,"");
  assert.equal(composer.scene.status,"active");
  assert.equal(composer.scene.visibility,"members");
  assert.equal(composer.scene.location,"");
  assert.equal(composer.scene.summary,"");
  assert.equal(composer.scene.cast.length,0);
});

test("staff and writer post edits stay separate when editing the same author's post", () => {
  const storage = createStorage();
  const config = {...baseConfig, draftOwnerId:42, draftKey:"edit-post:7:19",draftStorageKey:"elbysodic:draft:edit-post:7:19"};
  const staff = opening(storage,config);
  staff.body = "Staff working copy";
  staff.saveDraft();
  const writer = opening(storage,{...config,draftOwnerId:44});
  assert.equal(writer.body,"");
  writer.body = "Writer working copy";
  writer.saveDraft();
  assert.equal(opening(storage,config).body,"Staff working copy");
});
