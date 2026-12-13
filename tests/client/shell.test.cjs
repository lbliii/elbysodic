const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const shell = fs.readFileSync("src/elbysodic/web/static/elbysodic-shell.js", "utf8");

test("director actions survive form serialization and the guard preserves disabled controls", () => {
  const events = {};
  const listen = (name, handler) => { events[name] = handler; };
  const control = (value, disabled = false) => ({
    value, name: "_action", disabled, dataset: {},
    setAttribute() {}, removeAttribute() {},
  });
  const accept = control("accept_application");
  const revise = control("request_revision");
  const restricted = control("blocked", true);
  const buttons = [accept, revise, restricted];
  const form = {
    dataset: {}, addEventListener: listen, closest: () => null,
    setAttribute() {}, removeAttribute() {},
    querySelectorAll: (query) => query.startsWith("button") ? buttons : [],
  };
  const document = {
    documentElement: {dataset: {theme: "dark"}},
    addEventListener: listen, body: { addEventListener: listen },
    querySelector: () => null,
    querySelectorAll: (query) => query.startsWith("form[") ? [form] : [],
  };
  vm.runInNewContext(shell, {document, location: {hash: ""}, window: {addEventListener: listen}});
  let prevented = false;
  const event = {submitter: accept, preventDefault() { prevented = true; }};
  events.submit(event);
  assert.equal(prevented, false);
  assert.equal(accept.disabled, false);
  assert.equal(revise.disabled, true);
  events.submit(event);
  assert.equal(prevented, true);
  events.pageshow();
  assert.equal(revise.disabled, false);
  assert.equal(restricted.disabled, true);
});
