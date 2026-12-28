// The keys of the labelling page (P16-20), without a browser: app.js runs against a stand-in for the
// page that knows nothing else.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const SCRIPT = new URL("../../backend/app/tools/annotation/static/app.js", import.meta.url);

function sentBy(pressed) {
  const sent = [];
  const node = { value: "left_knee", addEventListener() {}, classList: { toggle() {} } };
  const document = { getElementById: () => node, addEventListener() {} };
  const page = vm.createContext({
    document,
    window: { addEventListener() {} },
    location: { pathname: "/token/" },
    fetch: () => new Promise(() => {}), // the server never answers
  });
  vm.runInContext(readFileSync(SCRIPT, "utf8"), page);
  page.send = (what) => sent.push(what);
  const keys = { ctrlKey: false, metaKey: false, altKey: false, shiftKey: false };
  page.key({ ...keys, target: { closest: () => null }, preventDefault() {}, ...pressed });
  return sent;
}

test("Ctrl+Z and Cmd+Z take one step back", () => {
  assert.deepEqual(sentBy({ key: "z", ctrlKey: true }), ["undo"]);
  assert.deepEqual(sentBy({ key: "z", metaKey: true }), ["undo"]);
  assert.deepEqual(sentBy({ key: "Z", ctrlKey: true }), ["undo"]); // Caps Lock
});

test("the redo keys of other programs never take a second step back", () => {
  assert.deepEqual(sentBy({ key: "Z", ctrlKey: true, shiftKey: true }), []);
  assert.deepEqual(sentBy({ key: "z", metaKey: true, shiftKey: true }), []);
  assert.deepEqual(sentBy({ key: "y", ctrlKey: true }), []);
  assert.deepEqual(sentBy({ key: "z", ctrlKey: true, altKey: true }), []); // AltGr on Windows
});
