// Injected before the app loads: counts every object URL the page creates and revokes.
// Used by tests/e2e/web_blob_lifecycle.md (PROMPT-05 A3). Measures from outside the app, so it
// does not trust the app's own counters.
(() => {
  const created = [];
  const revoked = [];
  const create = URL.createObjectURL.bind(URL);
  const revoke = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = (obj) => {
    const url = create(obj);
    created.push({ url, type: obj && obj.type, size: obj && obj.size });
    return url;
  };
  URL.revokeObjectURL = (url) => {
    revoked.push(url);
    return revoke(url);
  };
  window.__blobAudit = () => ({
    created: created.length,
    revoked: revoked.length,
    alive: created.filter((c) => !revoked.includes(c.url)).length,
    aliveUrls: created.filter((c) => !revoked.includes(c.url)).map((c) => c.size),
  });
})();
