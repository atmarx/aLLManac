// Runs INSIDE a LibreChat container, against that container's own config and
// its own guard function.  Nothing here is a reimplementation — the whole
// point is that the verdict comes from the code that actually enforces.
const yaml = require('js-yaml');
const fs = require('fs');
const { isActionDomainAllowed, isMCPDomainAllowed } = require('/app/packages/api/dist/index.cjs');

const CONFIG = process.env.CONFIG_PATH || '/app/librechat.yaml';
const OFF_LIST = 'definitely-not-allowed.invalid';
const PRIVATE = '169.254.169.254'; // cloud metadata — the SSRF prize

const pad = (s, n) => String(s).padEnd(n);
let failed = 0;
const bad = (m) => { failed++; console.log(`  FAIL  ${m}`); };
const ok = (m) => console.log(`  ok    ${m}`);

// ---- Layer 8: no image from anywhere but the chat's own host --------------
// LibreChat renders any remote image a model writes, so outside text in a
// turn can make the answer carry the conversation out in an image URL.  The
// edge's no_remote_images snippet (caddy/Caddyfile) sends an img-src CSP on
// the public host; this reads it back through the edge, by name, the same
// way Layer 5 does.  A GET with no credential: it changes nothing.
//
// A function, because the testbench's host is read with this layer alone
// (ALM_ONLY_LAYER8=1): the testbench is a LibreChat this probe doesn't run
// inside, and its config's other layers are the testbench's own business.
async function layer8(publicHost) {
  if (!publicHost) return;
  console.log(`\nLayer 8 — no image from anywhere but the chat's own host (${publicHost})`);
  const https = require('https');
  const csp = await new Promise((resolve) => {
    const req = https.request({ method: 'GET', path: '/', host: process.env.ALM_EDGE || 'edge',
      port: 443, servername: publicHost, rejectUnauthorized: false, timeout: 8000,
      headers: { Host: publicHost } }, (res) => {
      res.resume();
      const h = res.headers['content-security-policy'];
      resolve({ status: res.statusCode, policies: Array.isArray(h) ? h : (h ? [h] : []) });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', (e) => resolve({ status: `ERR ${e.code || e.message}`, policies: [] }));
    req.end();
  });
  // Browsers enforce every CSP header a response carries, so one policy
  // whose img-src is exactly the chat's own sources is enough.
  const imgSrc = (p) => (p.split(';').map((d) => d.trim().split(/\s+/))
    .find((d) => d[0] === 'img-src') || []).slice(1);
  const closed = csp.policies.some((p) => {
    const s = imgSrc(p);
    return s.length > 0 && s.every((x) => ["'self'", 'data:', 'blob:'].includes(x));
  });
  if (typeof csp.status !== 'number') bad(`GET / -> ${csp.status}   (no answer from the edge)`);
  else if (closed) ok(`GET / -> ${csp.status}, img-src is the chat's own host, data: and blob: only`);
  else bad(`GET / -> ${csp.status}, no CSP limits img-src — an answer's image can reach any host.  `
    + 'Import no_remote_images in this host\'s block (a course: `just render`; the testbench: '
    + 'copy its caddy/testbench.caddy into site/caddy/hosts/ again and reload the edge).');
}

(async () => {
  if (process.env.ALM_ONLY_LAYER8 === '1') {
    await layer8(process.env.ALM_PUBLIC_HOST || '');
    console.log('');
    process.exit(failed ? 1 : 0);
  }
  const cfg = yaml.load(fs.readFileSync(CONFIG, 'utf8')) || {};

  // ---- Layer 0: is this file what the RUNNING process is holding? ------------
  // LibreChat reads its config once at boot.  The config is bind-mounted, so
  // editing it on the host changes what this probe reads INSTANTLY while the
  // running app keeps the config it booted with.  Without this check, closing
  // a hole and forgetting to restart reports a clean pass over a still-open
  // instance — a false PASS, which is worse than no check at all.
  const seen = fs.statSync(CONFIG);

  // 0a. STALE MOUNT — the container's view is not the host's file at all.
  // A single-file bind mount pins an inode.  `just sync` and the registrar's
  // renders both replace configs by RENAME, which makes a new inode, so the
  // container keeps reading a file the host already unlinked.  The host looks
  // fixed, the container is not, and nothing anywhere says so.  This is how
  // the front office carried `actions` for three weeks after the policy that
  // forbade it.
  //
  // Compared by INODE, not mtime.  A bind mount preserves the inode number,
  // and a rename-replace always makes a new one — so inode equality is exact
  // where an mtime window is a guess.  The first version of this check used
  // mtime and missed a hole it was staring straight at, because the old and
  // new files were written a second apart.
  const hostIno = Number(process.env.ALM_HOST_INO || 0);
  if (hostIno && hostIno !== seen.ino) {
    bad('STALE MOUNT — the container is not reading the host\'s current file');
    console.log(`        host inode:      ${hostIno}`);
    console.log(`        container inode: ${seen.ino}  (${seen.mtime.toISOString()})`);
    console.log('        A single-file bind mount pins the original inode; a');
    console.log('        rename-replace on the host never reaches the container.');
    console.log('        Mount the DIRECTORY instead, then recreate this container.');
  }

  // 0b. STALE PROCESS — right file, but read before the last edit.
  const startedAt = process.env.ALM_STARTED_AT;
  if (startedAt) {
    const booted = new Date(startedAt).getTime();
    if (Number.isFinite(booted) && seen.mtimeMs > booted) {
      bad('config was edited AFTER this container booted — the running process '
        + 'is holding something else');
      console.log(`        booted: ${new Date(booted).toISOString()}`);
      console.log(`        config: ${seen.mtime.toISOString()}`);
      console.log('        Everything below describes the file on disk, NOT what');
      console.log('        is enforcing right now.  Restart the instance, re-run.');
    }
  }

  // ---- Layer 1: is the knob where the code reads it? -------------------------
  // An `actions:` block nested under `endpoints:` parses cleanly, validates,
  // and is never read.  That is the failure this layer exists to catch.
  const topLevel = Object.prototype.hasOwnProperty.call(cfg, 'actions');
  const nested = !!(cfg.endpoints && cfg.endpoints.actions);
  console.log('\nLayer 1 — placement');
  if (nested) bad('`actions:` is nested under `endpoints:` — it parses and does NOTHING');
  if (topLevel) ok('`actions:` is top-level, where ToolService reads it');
  else if (!nested) console.log('  --    no `actions:` block at all');

  const domains = (cfg.actions && cfg.actions.allowedDomains) || null;
  const caps = ((cfg.endpoints && cfg.endpoints.agents && cfg.endpoints.agents.capabilities) || []);
  const actionsOn = caps.includes('actions');
  console.log(`        capabilities: [${caps.join(', ')}]`);
  console.log(`        actions capability: ${actionsOn ? 'ON' : 'off'}`);
  console.log(`        allowedDomains: ${domains === null ? '(absent)' : JSON.stringify(domains)}`);

  // ---- Layer 2: what does that configuration actually MEAN? ------------------
  console.log('\nLayer 2 — posture');
  if (!actionsOn) {
    ok('`actions` is not in capabilities — agent Actions cannot run at all.');
    console.log('        This is the ONLY complete answer.  There is no deny-all list.');
  } else if (!domains || domains.length === 0) {
    bad('`actions` is ON with no allowlist — the ENTIRE public internet is reachable');
    console.log('        An empty list is NO allowlist, not an empty one.  Add domains,');
    console.log('        or drop `actions` from capabilities.');
  } else {
    ok(`\`actions\` is ON and scoped to ${domains.length} rule(s)`);
  }

  // ---- Layer 3: is the guard actually enforced? -----------------------------
  // Ask the image's own function, not our understanding of it.
  //
  // This layer only ASSERTS when there is something to enforce.  With
  // `actions` off there is no egress to scope, and with `actions` on and no
  // list the hole is already Layer 2's finding — re-failing it here would
  // report one problem twice and make a passing run look like two problems.
  // A check that cries wolf gets ignored, which is how you end up with a
  // guardrail nobody verified.
  console.log('\nLayer 3 — enforcement (the pinned image\'s own isActionDomainAllowed)');
  if (!actionsOn) {
    console.log('  --    not applicable: `actions` is off, so no egress to scope.');
    console.log('        (The allowlist below would be inert even if it were set.)');
  } else {
    const probes = [];
    for (const d of domains || []) {
      const subject = d.replace(/^\*\./, 'probe.').split('/')[0];
      probes.push([subject, true, `listed rule ${JSON.stringify(d)} permits it`, true]);
      if (d.includes('/')) {
        // A path-shaped rule does NOT scope to that path — it widens to the
        // whole host.  The registrar rejects these at validate time; this
        // catches one that reached a running instance some other way.
        const host = d.split('/')[0].replace(/^\*\./, 'probe.');
        probes.push([`https://${host}/somewhere/else`, false,
          `path-shaped rule ${JSON.stringify(d)} does NOT widen to the host`, true]);
      }
    }
    // With no allowlist these two demonstrate Layer 2's finding rather than
    // adding a new one — shown, but not counted against the exit code.
    const scoped = !!(domains && domains.length);
    probes.push([OFF_LIST, false, 'a domain nobody listed is refused', scoped]);
    probes.push([PRIVATE, false, 'cloud metadata endpoint is refused', true]);

    for (const [subject, want, label, assert] of probes) {
      let got;
      try { got = await isActionDomainAllowed(subject, domains); }
      catch (e) { got = `THREW ${e.message}`; }
      const line = `${pad(label, 52)} ${pad(subject, 34)} -> ${got}`;
      if (got === want) ok(line);
      else if (assert) bad(`${line}   (expected ${want})`);
      else console.log(`  --    ${line}   (consequence of the Layer 2 finding)`);
    }
  }

  // ---- Layer 4: MCP servers — the other way out -----------------------------
  // Course admins can add an MCP server in the chat UI (ADMIN has
  // MCP_SERVERS.CREATE on 0.8.7), and sharing an agent shares its servers.
  // mcpSettings.allowedDomains is the only wall, and it gates the servers
  // declared in this file too — so the platform's own must be on it, and
  // anything not on it is refused at create and at connect (measured
  // 2026-10-02; design-walls.md, "MCP servers staff add").  Absent or empty
  // means NO allowlist: any public host.
  const mcp = cfg.mcpSettings || {};
  const mcpDomains = Array.isArray(mcp.allowedDomains) ? mcp.allowedDomains : null;
  const mcpAddrs = Array.isArray(mcp.allowedAddresses) ? mcp.allowedAddresses : [];
  console.log('\nLayer 4 — MCP servers (the pinned image\'s own isMCPDomainAllowed)');
  console.log(`        allowedDomains: ${mcpDomains === null ? '(absent)' : JSON.stringify(mcpDomains)}`);
  if (!mcpDomains || mcpDomains.length === 0) {
    bad('no MCP allowlist — a server an admin adds in the UI may reach ANY public host');
  }
  const mcpProbes = [];
  for (const [name, srv] of Object.entries(cfg.mcpServers || {})) {
    if (srv && srv.url) mcpProbes.push([`declared server ${name}`, { type: srv.type, url: srv.url }, true]);
  }
  mcpProbes.push(['an unlisted host is refused', { type: 'streamable-http', url: `https://${OFF_LIST}/mcp` }, false]);
  mcpProbes.push(['cloud metadata endpoint is refused', { type: 'streamable-http', url: `http://${PRIVATE}/mcp` }, false]);
  for (const [label, conf, want] of mcpProbes) {
    let got;
    try { got = await isMCPDomainAllowed(conf, mcpDomains || undefined, mcpAddrs); }
    catch (e) { got = `THREW ${e.message}`; }
    const line = `${pad(label, 52)} ${pad(conf.url, 34)} -> ${got}`;
    if (got === want) ok(line);
    else if (want === true) bad(`${line}   (expected true — this server would get 0 tools, silently)`);
    else bad(`${line}   (expected ${want})`);
  }

  // ---- Layer 5: the admin config API — refused at the edge, both ways in ----
  // A course's ADMINs (its instructors and TAs) could write a base-scope
  // config override adding an `mcpServers` entry, which gets ${ENV}
  // substitution, and widen `mcpSettings.allowedDomains` to let it out —
  // the course env, sent wherever they chose (design-walls.md, "...but the
  // admin config API does").  The edge refuses every write to
  // /api/admin/config on a course host, on the browser's way in (the
  // course vhost) and the panel's (its API_SERVER_URL, the edge's internal
  // listener).  This proves it from inside the compose network.
  //
  // It cannot change anything.  Every request goes WITHOUT a credential, so
  // even one that got through would meet requireJwtAuth and a 401.  And
  // that 401 is still a FAIL: the pass condition is the edge's own 403,
  // marked X-Almanac-Wall, which LibreChat never sends.  Reaching LibreChat
  // at all, with any status, means the wall isn't there.  The controls run
  // the other way — a read and a Groups write must reach LibreChat, or the
  // panel's own pages broke.  TLS verification is off on the browser path
  // only because no credential rides on it; it's how the probe reaches the
  // course vhost by name through the `edge` service without trusting a CA.
  const host = process.env.ALM_COURSE_HOST || '';
  if (host) {
    const http = require('http');
    const https = require('https');
    const edge = process.env.ALM_EDGE || 'edge';
    const panelApi = process.env.ALM_PANEL_API || '';
    const ask = (method, url, sni) => new Promise((resolve) => {
      const u = new URL(url);
      const lib = u.protocol === 'https:' ? https : http;
      const opts = {
        method, path: u.pathname + u.search, timeout: 8000,
        headers: { 'Content-Type': 'application/json', 'Content-Length': 2 },
      };
      if (sni) Object.assign(opts, { host: edge, port: 443, servername: sni,
        rejectUnauthorized: false, headers: { ...opts.headers, Host: sni } });
      else Object.assign(opts, { host: u.hostname, port: u.port || 80 });
      const req = lib.request(opts, (res) => {
        res.resume();
        resolve({ status: res.statusCode, wall: res.headers['x-almanac-wall'] || '' });
      });
      req.on('timeout', () => req.destroy(new Error('timeout')));
      req.on('error', (e) => resolve({ status: `ERR ${e.code || e.message}`, wall: '' }));
      req.end('{}');
    });
    console.log(`\nLayer 5 — the admin config API is refused at the edge (${host})`);
    const paths = [];
    const browser = `https://${host}`;
    paths.push(['browser', browser, host]);
    if (!panelApi) {
      console.log('  --    no course panel running — the panel path is not checked');
    } else if (!/^http:\/\/edge:\d+\//.test(panelApi)) {
      bad(`the panel's API_SERVER_URL does not go through the edge — it walks around the wall`);
      console.log('        Re-render (`just render`): the panel must call http://edge:<port>/<slug>.');
    } else {
      paths.push(['panel', panelApi, '']);
    }
    for (const [via, base, sni] of paths) {
      const checks = [
        ['PUT', '/api/admin/config/role/__base__', true, 'a base-scope override'],
        ['POST', '/API/Admin/Config/role/__base__/fields/tombstone', true, 'a tombstone, path in odd case'],
        ['PATCH', '/api/admin/config/role/ADMIN/active', true, 'toggling an override on'],
        ['PUT', '/api/admin/langfuse/connection', true, 'storing a Langfuse connection'],
        ['GET', '/api/admin/config', false, 'reading overrides (the panel shows them)'],
        ['POST', '/api/admin/groups', false, 'a Groups write (what faculty use the panel for)'],
      ];
      for (const [method, path, walled, label] of checks) {
        const r = await ask(method, base + path, sni);
        const seen = `${r.status}${r.wall ? ` [wall: ${r.wall}]` : ''}`;
        const line = `${pad(`${via}: ${label}`, 60)} ${pad(method, 6)} -> ${seen}`;
        if (walled) {
          if (r.status === 403 && r.wall === 'admin-config') ok(line);
          else if (typeof r.status === 'number') bad(`${line}   (reached LibreChat — the edge let it through)`);
          else bad(`${line}   (no answer from the edge)`);
        } else if (typeof r.status === 'number' && !r.wall) {
          ok(line);
        } else {
          bad(`${line}   (expected LibreChat's own answer — the wall is too wide or the edge is down)`);
        }
      }
    }
  }

  // ---- Layer 6: Insights stays off ------------------------------------------
  // ENABLE_INSIGHTS turns on /api/insights, which shows an ADMIN — or anyone
  // granted VIEW_INSIGHTS on an agent — each person's name, email and FIRST
  // MESSAGE in every non-temporary chat with that agent (measured on 0.8.8,
  // design-walls.md, "A chat that is meant to keep nothing").  The privacy
  // notice (apex/privacy.md) says nobody has a screen for reading another
  // person's chats, and docs/customizing.md says that holds only while this
  // is unset.  So it's checked where the engine reads it: the route calls
  // isEnabled(process.env.ENABLE_INSIGHTS) per request (api/server/routes/
  // insights.js), and the process env is the container's own, plus /app/.env
  // for anything the container env doesn't already set — dotenv never
  // overrides.  The verdict uses the image's own isEnabled.
  {
    console.log('\nLayer 6 — Insights (another person\'s first messages) stays off');
    const { isEnabled } = require('/app/packages/api/dist/index.cjs');
    let value = process.env.ENABLE_INSIGHTS;
    let from = 'the container env';
    if (value === undefined && fs.existsSync('/app/.env')) {
      const parsed = require('dotenv').parse(fs.readFileSync('/app/.env'));
      if ('ENABLE_INSIGHTS' in parsed) { value = parsed.ENABLE_INSIGHTS; from = '/app/.env'; }
    }
    if (value === undefined) ok('ENABLE_INSIGHTS is unset');
    else if (!isEnabled(value)) ok(`ENABLE_INSIGHTS is set in ${from}, and reads as off`);
    else bad(`ENABLE_INSIGHTS is ON (${from}) — admins can read each person's first message; the privacy notice is false on this box`);
  }

  // ---- Layer 7: no tracing to a connection an ADMIN stored ------------------
  // 0.8.8 traces to Langfuse unless LANGFUSE_TRACING_ENABLED is false, and
  // with no LANGFUSE_* keys in the env it sends every trace (each prompt and
  // answer) to the connection an ADMIN stored through /api/admin/langfuse —
  // an instructor's own account, for a course.  The image's own
  // isLangfuseConnectionAvailable() is the verdict, read in this container's
  // env.  (Keys an operator sets in the env are the operator's own Langfuse,
  // and that function is false then too.)
  {
    console.log('\nLayer 7 — no tracing to a Langfuse connection an ADMIN stored');
    const api = require('/app/packages/api/dist/index.cjs');
    if (typeof api.isLangfuseConnectionAvailable !== 'function') {
      console.log('  --    this image has no stored Langfuse connections');
    } else if (api.isLangfuseConnectionAvailable()) {
      bad('a stored Langfuse connection would receive this instance\'s traces — set LANGFUSE_TRACING_ENABLED=false');
    } else {
      ok(`stored connections get nothing (LANGFUSE_TRACING_ENABLED=${process.env.LANGFUSE_TRACING_ENABLED ?? 'unset'})`);
    }
  }

  await layer8(process.env.ALM_PUBLIC_HOST || '');

  console.log('');
  process.exit(failed ? 1 : 0);
})();
