/*
  The help-page librarian's box (docs/agent-contract.md, "The help-page
  librarian").  docs/mkdocs_hooks.py adds this file to every page, with
  the librarian's agent id filled in below, only when the box sets DOCS_LIBRARIAN_AGENT.  Unset,
  the site carries no box and no script.

  What it sends: one POST to <site>/ask, the edge's /help/ask route, which
  adds the key and forwards to the front office's Agents API.  The body is
  the OpenAI shape with one user message, "Page: <title> (<path>)" and then
  the question.  No history: each question stands alone, and the panel shows
  one exchange at a time so it never looks like it remembers.  No cookie
  goes with it (credentials: "omit"), so a signed-in reader's session never
  rides along beside the key, and nothing is written to the browser.

  What it draws: the answer as text, never as HTML.  The model is told never
  to write an address; the box links the page titles it finds in the answer,
  from the site's own search index, and a section heading of those pages or
  of this one.  Anything else stays text, a URL included.
*/
(function () {
  "use strict";

  var AGENT = __AGENT__;
  var MAX_QUESTION = 1000;
  var TIMEOUT_MS = 120000;

  // Waiting on @nora's read (board, 2026-11-30): what the box keeps.
  var NOTICE = "Ask where to find something.  What you type goes to the model's provider, so leave out anything private.";

  var cfg = {};
  try { cfg = JSON.parse(document.getElementById("__config").textContent); } catch (e) { /* not Material */ }
  var ROOT = new URL((cfg.base || ".") + "/", location.href);

  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    for (var k in attrs || {}) n.setAttribute(k, attrs[k]);
    if (text != null) n.textContent = text;
    return n;
  }

  // The page the reader is on: its H1 without the permalink mark, and its
  // path on the site.
  function here() {
    var h1 = document.querySelector(".md-content h1");
    var title = "";
    if (h1) {
      var c = h1.cloneNode(true);
      c.querySelectorAll(".headerlink").forEach(function (a) { a.remove(); });
      title = c.textContent.trim();
    }
    return { title: title || document.title, path: location.pathname };
  }

  // ---- the box ---------------------------------------------------------

  var open = el("button", { type: "button", "class": "librarian-open", "aria-expanded": "false", "aria-controls": "librarian" }, "Ask the librarian");
  var panel = el("section", { id: "librarian", "class": "librarian", role: "dialog", "aria-modal": "false", "aria-labelledby": "librarian-title", hidden: "" });
  var head = el("div", { "class": "librarian-head" });
  head.appendChild(el("h2", { id: "librarian-title" }, "Ask the librarian"));
  var close = el("button", { type: "button", "class": "librarian-close", "aria-label": "Close" }, "×");
  head.appendChild(close);
  panel.appendChild(head);
  panel.appendChild(el("p", { "class": "librarian-hint" }, "It points you to the page that answers your question.  It can't do anything for you here."));

  var form = el("form", { "class": "librarian-form" });
  var label = el("label", { "for": "librarian-q", "class": "librarian-sr" }, "Your question");
  var q = el("textarea", { id: "librarian-q", rows: "3", maxlength: String(MAX_QUESTION), placeholder: "Where do I find my API key?", autocomplete: "off", spellcheck: "true" });
  var row = el("div", { "class": "librarian-row" });
  var send = el("button", { type: "submit", "class": "librarian-ask" }, "Ask");
  var stop = el("button", { type: "button", "class": "librarian-stop", hidden: "" }, "Stop");
  row.appendChild(send);
  row.appendChild(stop);
  form.appendChild(label);
  form.appendChild(q);
  form.appendChild(row);
  panel.appendChild(form);

  var out = el("div", { "class": "librarian-out", "aria-live": "polite" });
  panel.appendChild(out);
  panel.appendChild(el("p", { "class": "librarian-notice" }, NOTICE));

  document.body.appendChild(open);
  document.body.appendChild(panel);

  function show(yes) {
    panel.hidden = !yes;
    open.hidden = yes;
    open.setAttribute("aria-expanded", String(yes));
    if (yes) q.focus(); else open.focus();
  }
  open.addEventListener("click", function () { show(true); });
  close.addEventListener("click", function () { show(false); });
  panel.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { e.stopPropagation(); show(false); }
  });
  // Enter asks; Shift+Enter is a new line.
  q.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  // ---- asking ------------------------------------------------------------

  var busy = null;

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var question = q.value.trim();
    if (!question || busy) return;
    ask(question);
  });
  stop.addEventListener("click", function () { if (busy) busy.abort(); });

  function ask(question) {
    var at = here();
    var ctl = new AbortController();
    busy = ctl;
    var timer = setTimeout(function () { ctl.abort("timeout"); }, TIMEOUT_MS);
    var started = Date.now();

    out.replaceChildren(el("p", { "class": "librarian-asked" }, question));
    var wait = el("p", { "class": "librarian-wait" }, "Looking through the pages…");
    out.appendChild(wait);
    var tick = setInterval(function () {
      wait.textContent = "Looking through the pages… " + Math.round((Date.now() - started) / 1000) + " s";
    }, 1000);
    send.disabled = true;
    stop.hidden = false;

    fetch(new URL("ask", ROOT), {
      method: "POST",
      credentials: "omit",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({
        model: AGENT,
        stream: false,
        messages: [{ role: "user", content: "Page: " + at.title + " (" + at.path + ")\n" + question }]
      }),
      signal: ctl.signal
    }).then(function (r) {
      if (!r.ok) throw { status: r.status };
      return r.json();
    }).then(function (data) {
      var text = answerOf(data);
      if (!text) throw { status: 0 };
      return linked(text, at.path).then(function (nodes) {
        var p = el("p", { "class": "librarian-answer" });
        nodes.forEach(function (n) { p.appendChild(n); });
        wait.replaceWith(p);
        q.value = "";
      });
    }).catch(function (err) {
      wait.replaceWith(el("p", { "class": "librarian-error", role: "status" }, trouble(err, ctl)));
    }).finally(function () {
      clearTimeout(timer);
      clearInterval(tick);
      busy = null;
      send.disabled = false;
      stop.hidden = true;
    });
  }

  function answerOf(data) {
    var msg = data && data.choices && data.choices[0] && data.choices[0].message;
    if (!msg) return "";
    var c = msg.content;
    if (Array.isArray(c)) {
      c = c.map(function (p) { return p && p.type === "text" ? p.text : ""; }).join("");
    }
    return typeof c === "string" ? c.trim() : "";
  }

  function trouble(err, ctl) {
    if (ctl.signal.aborted) {
      return ctl.signal.reason === "timeout"
        ? "That took too long, so the box stopped waiting.  Try again, or use the search at the top of the page."
        : "Stopped.";
    }
    var s = err && err.status;
    if (s === 413) return "That's too long for this box.  Ask in a sentence or two.";
    if (s === 429) return "Too many questions from here just now.  Try again in a few minutes, or use the search at the top of the page.";
    return "The librarian isn't answering right now.  The search at the top of the page still works.";
  }

  // ---- links, from the site's own index ----------------------------------

  var index = null;
  function pages() {
    if (!index) {
      index = fetch(new URL("search/search_index.json", ROOT), { credentials: "omit" })
        .then(function (r) { return r.ok ? r.json() : { docs: [] }; })
        .then(function (j) { return j.docs || []; })
        .catch(function () { return []; });
    }
    return index;
  }

  // Markdown the model wasn't asked for, read as the words it carries: a
  // link is its text alone, emphasis and code marks go.
  function plain(text) {
    return text
      .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/(\*\*|__|`)/g, "")
      .replace(/(^|\s)\*(\S[^*]*)\*/g, "$1$2");
  }

  // An index title can carry markup (a heading with code in it); its words.
  function words(html) {
    return new DOMParser().parseFromString(html, "text/html").body.textContent.trim();
  }

  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  function linked(raw, path) {
    var text = plain(raw);
    return pages().then(function (docs) {
      // Page titles, and the sections of this page and of any page named.
      var targets = [];
      var byPage = {};
      docs.forEach(function (d) {
        if (!d.title || typeof d.location !== "string") return;
        d = { location: d.location, title: words(d.title) };
        var page = d.location.split("#")[0];
        (byPage[page] = byPage[page] || []).push(d);
      });
      var lower = text.toLowerCase();
      var near = Object.keys(byPage).filter(function (p) { return new URL(p, ROOT).pathname === path; });
      Object.keys(byPage).forEach(function (p) {
        byPage[p].forEach(function (d) {
          // Not the home page: its title is the platform's name, which the
          // answer says in "Sign in to ..." and isn't a page to read.
          if (p && d.location.indexOf("#") < 0 && d.title.length >= 4 && lower.indexOf(d.title.toLowerCase()) >= 0) {
            targets.push(d);
            if (near.indexOf(p) < 0) near.push(p);
          }
        });
      });
      near.forEach(function (p) {
        byPage[p].forEach(function (d) {
          if (d.location.indexOf("#") >= 0 && d.title.length >= 4) targets.push(d);
        });
      });
      // Longest first, so "What actually costs" wins over a shorter title
      // inside it; first come keeps a page title over a heading that
      // shares its words.
      targets.sort(function (a, b) { return b.title.length - a.title.length; });
      var taken = [];
      targets.forEach(function (d) {
        var re = new RegExp("(^|[^\\w])(" + esc(d.title) + ")(?![\\w])", "i");
        var m = re.exec(text);
        if (!m) return;
        var start = m.index + m[1].length, end = start + m[2].length;
        for (var i = 0; i < taken.length; i++) {
          if (start < taken[i].end && end > taken[i].start) return;
        }
        taken.push({ start: start, end: end, href: new URL(d.location, ROOT).href });
      });
      taken.sort(function (a, b) { return a.start - b.start; });
      var nodes = [], at = 0;
      taken.forEach(function (t) {
        if (t.start > at) nodes.push(document.createTextNode(text.slice(at, t.start)));
        nodes.push(el("a", { href: t.href }, text.slice(t.start, t.end)));
        at = t.end;
      });
      if (at < text.length) nodes.push(document.createTextNode(text.slice(at)));
      return nodes;
    });
  }
})();
