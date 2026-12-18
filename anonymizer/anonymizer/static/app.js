/* Anonymizer front-end: plain JavaScript, no build step, no external downloads. */
const Anon = (() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c != null) node.append(c instanceof Node ? c : document.createTextNode(c));
    return node;
  }

  async function api(url, body) {
    const opts = body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Anonymizer": "1" },
      body: JSON.stringify(body),
    };
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || res.statusText);
    return data;
  }

  // Copy buttons (setup page)
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-copy]");
    if (!btn) return;
    navigator.clipboard.writeText(btn.dataset.copy).then(() => {
      const old = btn.textContent; btn.textContent = "copied ✓";
      setTimeout(() => (btn.textContent = old), 1200);
    });
  });

  /* ------------------------------------------------------------ New run */
  function newRunPage() {
    const form = $("#run-form");
    const thr = $("#threshold");
    thr.addEventListener("input", () => ($("#threshold-out").textContent = Number(thr.value).toFixed(2)));
    $$("input[name=default_mode]").forEach((r) =>
      r.addEventListener("change", () => $("#custom-wrap").classList.toggle("hidden", r.value !== "custom" || !r.checked)));
    $$("[data-check]").forEach((a) => a.addEventListener("click", (e) => {
      e.preventDefault();
      $$(`input[name=${a.dataset.check}]`).forEach((c) => (c.checked = a.dataset.on === "1"));
    }));
    for (const key of ["source", "target"]) {
      const saved = localStorageGet(`anon.${key}`);
      if (saved) form[key].value = saved;
    }

    // Folder browser
    const dlg = $("#browser");
    let field = null, current = null;
    async function openDir(path) {
      try {
        const data = await api(`/api/dirs${path ? `?path=${encodeURIComponent(path)}` : ""}`);
        current = data.path;
        $("#dir-path").textContent = data.path;
        $("#dir-up").disabled = !data.parent;
        $("#dir-up").onclick = () => openDir(data.parent);
        const list = $("#dir-list"); list.replaceChildren();
        if (!data.dirs.length) list.append(el("li", { class: "muted" }, "(no subfolders)"));
        data.dirs.forEach((d) => list.append(el("li", { onclick: () => openDir(d.path) }, "📁 ", d.name)));
      } catch (err) { alert(err.message); }
    }
    $$("[data-browse]").forEach((b) => b.addEventListener("click", () => {
      field = form[b.dataset.browse];
      dlg.showModal();
      openDir(field.value || null);
    }));
    $("#dir-choose").addEventListener("click", () => { field.value = current; dlg.close(); });
    $("[data-close]", dlg).addEventListener("click", () => dlg.close());

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const err = $("#form-error"); err.classList.add("hidden");
      const checked = (name) => $$(`input[name=${name}]:checked`).map((c) => c.value);
      const hidden = {};
      $$("input[name=hidden]").forEach((c) => (hidden[c.value] = c.checked));
      const body = {
        source: form.source.value.trim(), target: form.target.value.trim(),
        languages: checked("languages"), entities: checked("entities"),
        threshold: Number(thr.value), default_mode: checked("default_mode")[0] || "replaced",
        default_custom: form.default_custom.value, conflict: form.conflict.value, hidden_data: hidden,
        name_parts: form.name_parts.checked,
        start_state: checked("start_state")[0] || "approve", use_saved: form.use_saved.checked,
      };
      try {
        const { id } = await api("/api/runs", body);
        localStorageSet("anon.source", body.source); localStorageSet("anon.target", body.target);
        location.href = `/runs/${id}`;
      } catch (ex) { err.textContent = ex.message; err.classList.remove("hidden"); }
    });
  }

  function localStorageGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function localStorageSet(k, v) { try { localStorage.setItem(k, v); } catch { /* ignore */ } }

  /* ------------------------------------------------------------ Run page (live log) */
  function runPage(runId) {
    const log = $("#log");
    const es = new EventSource(`/api/runs/${runId}/events`);
    es.onmessage = (msg) => {
      const ev = JSON.parse(msg.data);
      if (ev.type === "log") {
        log.append(el("span", { class: `l-${ev.level}` }, `${ev.t}  ${ev.msg}\n`));
        if ($("#autoscroll").checked) log.scrollTop = log.scrollHeight;
      } else if (ev.type === "state") updateState(ev);
    };
    function updateState(s) {
      const badge = $("#state");
      badge.textContent = s.state; badge.className = `badge state-${s.state}`;
      const { done, total } = s.progress;
      $("#bar").style.width = total ? `${Math.round((100 * done) / total)}%` : (s.state === "done" ? "100%" : "0%");
      const label = { created: "Starting…", analyzing: "Detecting personal data", review: "Waiting for your review",
        applying: "Writing anonymized files", done: "Finished", failed: "Failed — see log" }[s.state] || s.state;
      $("#progress-text").textContent = total ? `${label} · ${done}/${total} files` : label;
      $("#to-review").classList.toggle("hidden", s.state !== "review");
      $("#report").classList.toggle("hidden", s.state !== "done");
      $("#again").classList.toggle("hidden", !["done", "failed"].includes(s.state));
      if (s.state === "done" && s.summary) {
        const sum = $("#summary"); sum.classList.remove("hidden");
        sum.replaceChildren(
          stat(s.summary.written, "files written"), stat(s.summary.replacements, "replacements"),
          stat(s.summary.skipped, "skipped"), stat(s.summary.errors, "errors"),
          el("p", { class: "hint" }, "Report and log: ", el("code", {}, s.report_dir)));
      }
    }
    const stat = (n, label) => el("div", { class: "stat" }, el("b", {}, String(n)), el("span", {}, label));
  }

  /* ------------------------------------------------------------ Review page */
  function reviewPage(runId) {
    let data = null, focusId = null;
    const excluded = new Set();
    const open = new Set();
    const tbody = $("#groups tbody");
    const ENTITY_TYPES = JSON.parse(document.getElementById("entity-types").textContent);
    const MODE_LABEL = { tag: "<TYPE>", numbered: "<TYPE_n>", replaced: "<replaced>", custom: "Custom…" };

    // Start with clean filters (browsers may restore old values when going back).
    $("#q").value = ""; $("#f-type").value = ""; $("#f-status").value = ""; $("#sort").value = "type";

    async function load() {
      data = await api(`/api/runs/${runId}/groups`);
      excluded.clear();
      data.groups.forEach((g) => g.occurrences.forEach((o) => !o.included && excluded.add(o.id)));
      $("#default-mode").value = data.default_mode;
      $("#default-custom").value = data.default_custom || "";
      $("#default-custom").classList.toggle("hidden", data.default_mode !== "custom");
      render();
    }

    function preview(g) {
      const mode = g.mode === "default" ? data.default_mode : g.mode;
      if (mode === "numbered") return `<${g.type}_n>`;
      if (mode === "replaced") return "<replaced>";
      if (mode === "custom") return (g.mode === "custom" ? g.custom : data.default_custom) || "<replaced>";
      return `<${g.type}>`;
    }

    const SORTS = {
      type: (a, b) => a.type.localeCompare(b.type) || b.count - a.count || a.value.localeCompare(b.value),
      score: (a, b) => a.score - b.score || a.value.localeCompare(b.value),
      count: (a, b) => b.count - a.count || a.value.localeCompare(b.value),
      value: (a, b) => a.value.localeCompare(b.value, undefined, { sensitivity: "base" }),
    };

    function visible() {
      const q = $("#q").value.trim().toLowerCase(), t = $("#f-type").value, s = $("#f-status").value;
      return data.groups
        .filter((g) => (!q || g.value.toLowerCase().includes(q)) && (!t || g.type === t)
          && (!s || (s === "auto" ? !!g.auto : g.status === s)))
        .sort(SORTS[$("#sort").value]);
    }

    function setStatus(groups, status) { groups.forEach((g) => (g.status = status)); render(); }
    const toggle = (g) => setStatus([g], g.status === "approve" ? "reject" : "approve");

    function typeBar() {
      const bar = $("#type-bar"), sel = $("#f-type"), keep = sel.value;
      const types = {};
      data.groups.forEach((g) => {
        types[g.type] = types[g.type] || { n: 0, on: 0 };
        types[g.type].n++;
        if (g.status === "approve") types[g.type].on++;
      });
      const names = Object.keys(types).sort();
      sel.replaceChildren(el("option", { value: "" }, "All types"), ...names.map((t) => el("option", { value: t }, t)));
      sel.value = names.includes(keep) ? keep : "";
      bar.replaceChildren(...names.map((t) => {
        const all = data.groups.filter((g) => g.type === t);
        return el("span", { class: `type-chip ${sel.value === t ? "active" : ""}` },
          el("button", { class: "chip-name", title: "Show only this type",
            onclick: () => { sel.value = sel.value === t ? "" : t; render(); } }, t, " ",
            el("small", {}, `${types[t].on}/${types[t].n}`)),
          el("button", { class: "chip-act ok", title: `Tick all ${t}`, onclick: () => setStatus(all, "approve") }, "✓"),
          el("button", { class: "chip-act bad", title: `Untick all ${t}`, onclick: () => setStatus(all, "reject") }, "✕"));
      }));
    }

    function render() {
      typeBar();
      const rows = visible();
      tbody.replaceChildren();
      $("#empty").classList.toggle("hidden", data.groups.length > 0);
      const all = $("#all");
      const on = rows.filter((g) => g.status === "approve").length;
      all.checked = rows.length > 0 && on === rows.length;
      all.indeterminate = on > 0 && on < rows.length;
      for (const g of rows) {
        const modeSel = el("select", { class: "small", onchange: (e) => { g.mode = e.target.value; render(); } },
          el("option", { value: "default" }, `Default (${MODE_LABEL[data.default_mode]})`),
          ...Object.entries(MODE_LABEL).map(([k, v]) => el("option", { value: k }, v)));
        modeSel.value = g.mode;
        const prev = el("code", { class: "preview" }, preview(g));
        const custom = el("input", { class: `small ${g.mode === "custom" ? "" : "hidden"}`, value: g.custom,
          placeholder: "custom text", oninput: (e) => { g.custom = e.target.value; prev.textContent = preview(g); } });
        const box = el("input", { type: "checkbox", class: "dec-box", title: "Ticked = replace, unticked = keep",
          checked: g.status === "approve", onchange: () => toggle(g) });
        box.indeterminate = g.status === "pending";
        const isOpen = open.has(g.id);
        const row = el("tr", { class: `g-${g.status} ${focusId === g.id ? "focused" : ""}`, tabindex: "0", "data-id": g.id,
          onfocus: () => { focusId = g.id; } },
          el("td", { class: "c-dec" }, box),
          el("td", { class: "value" }, g.value, g.auto ? el("span", { class: "auto", title: "Pre-decided by your saved lists or rules" }, g.auto) : null),
          el("td", {}, typeSelect(g)),
          el("td", { class: "num" }, g.score.toFixed(2)),
          el("td", { class: "num" }, `${g.count}× in ${g.files} file${g.files === 1 ? "" : "s"}`),
          el("td", {}, el("div", { class: "row" }, modeSel, custom, "→", prev)),
          el("td", { class: "c-rem" }, el("button", {
            class: `rem ${g.remember ? "on" : ""}`, disabled: g.status === "pending",
            title: g.status === "reject" ? "Remember: never replace this value in future runs"
              : "Remember: always replace this value in future runs",
            onclick: () => { g.remember = !g.remember; render(); } }, g.remember ? "★" : "☆")),
          el("td", {}, el("button", { class: "btn ghost tiny", onclick: () => { isOpen ? open.delete(g.id) : open.add(g.id); render(); } }, isOpen ? "▾ hide" : "▸ context")));
        tbody.append(row);
        if (isOpen) {
          const list = el("ul", { class: "occ" }, g.occurrences.map((o) => el("li", { class: excluded.has(o.id) ? "off" : "" },
            el("input", { type: "checkbox", checked: !excluded.has(o.id), title: "Include this occurrence",
              onchange: (e) => { e.target.checked ? excluded.delete(o.id) : excluded.add(o.id); render(); } }),
            el("span", { class: "file", title: o.file }, o.file, o.where && o.where !== "body" ? el("small", { class: "where" }, o.where) : null),
            el("span", { class: "ctx" }, "…", o.before, " ", el("mark", {}, o.match), " ", o.after, "…"),
            el("span", { class: `src src-${o.source}` }, o.source), el("span", { class: "muted small" }, o.score.toFixed(2)))));
          tbody.append(el("tr", { class: "detail" }, el("td", { colspan: 8 }, list)));
        }
      }
      if (focusId) tbody.querySelector(`tr[data-id="${focusId}"]`)?.focus({ preventScroll: true });
      updateCounts();
    }

    function typeSelect(g) {
      const types = [...new Set([g.type, ...ENTITY_TYPES])];
      const sel = el("select", { class: "small type", title: "Change the entity type if the model got it wrong",
        onchange: (e) => { g.type = e.target.value; render(); } }, types.map((t) => el("option", { value: t }, t)));
      sel.value = g.type;
      return sel;
    }

    function updateCounts() {
      const c = { pending: 0, approve: 0, reject: 0 };
      data.groups.forEach((g) => c[g.status]++);
      const rem = data.groups.filter((g) => g.remember && g.status !== "pending").length;
      $("#counts").textContent = `${data.groups.length} values · ${c.approve} replace · ${c.reject} keep`
        + (c.pending ? ` · ${c.pending} undecided` : "") + (rem ? ` · ${rem} remembered` : "") + ` · ${data.files_analyzed} files`;
      $("#apply").disabled = c.pending > 0;
      $("#apply").title = c.pending ? "Decide on every value first" : "";
    }

    function payload(saveOnly) {
      return {
        groups: data.groups.map((g) => ({ id: g.id, status: g.status, mode: g.mode, custom: g.custom, type: g.type, remember: g.remember })),
        excluded: [...excluded], default_mode: $("#default-mode").value,
        default_custom: $("#default-custom").value, save_only: saveOnly,
      };
    }

    ["#q", "#f-type", "#f-status", "#sort"].forEach((s) => $(s).addEventListener("input", render));
    $("#all").addEventListener("change", (e) => setStatus(visible(), e.target.checked ? "approve" : "reject"));
    $("#default-mode").addEventListener("change", (e) => {
      data.default_mode = e.target.value;
      $("#default-custom").classList.toggle("hidden", e.target.value !== "custom");
      render();
    });
    $("#default-custom").addEventListener("input", (e) => { data.default_custom = e.target.value; render(); });

    // Keyboard: arrows move between rows, space ticks, enter shows context, m remembers.
    tbody.addEventListener("keydown", (e) => {
      const tr = e.target.closest("tr[data-id]");
      if (!tr || e.target !== tr) return;
      const g = data.groups.find((x) => x.id === tr.dataset.id);
      const rows = [...tbody.querySelectorAll("tr[data-id]")];
      const i = rows.indexOf(tr);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const next = rows[i + (e.key === "ArrowDown" ? 1 : -1)];
        if (next) { focusId = next.dataset.id; next.focus(); }
      } else if (e.key === " ") { toggle(g); }
      else if (e.key === "Enter") { open.has(g.id) ? open.delete(g.id) : open.add(g.id); render(); }
      else if (e.key === "m" && g.status !== "pending") { g.remember = !g.remember; render(); }
      else return;
      e.preventDefault();
    });

    $("#manual-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api(`/api/runs/${runId}/decisions`, payload(true)); // keep decisions made so far
        const { added } = await api(`/api/runs/${runId}/manual`, { value: $("#m-value").value, entity_type: $("#m-type").value });
        $("#m-value").value = "";
        await load();
        $("#apply-error").textContent = added ? "" : "No (new) occurrences found for that text.";
      } catch (ex) { $("#apply-error").textContent = ex.message; }
    });

    $("#apply").addEventListener("click", async () => {
      $("#apply").disabled = true;
      try {
        await api(`/api/runs/${runId}/decisions`, payload(false));
        location.href = `/runs/${runId}`;
      } catch (ex) { $("#apply-error").textContent = ex.message; updateCounts(); }
    });

    load().catch((ex) => ($("#apply-error").textContent = ex.message));
  }

  /* ------------------------------------------------------------ Lists & rules page */
  function listsPage() {
    let data = null;
    const msg = (text, ok = true) => {
      const m = $("#msg");
      m.textContent = text; m.className = `alert ${ok ? "ok" : "error"}`;
      clearTimeout(msg.t); msg.t = setTimeout(() => m.classList.add("hidden"), 5000);
    };
    const call = async (url, body, done) => {
      try { const r = await api(url, body); if (done) msg(done(r)); await load(); }
      catch (ex) { msg(ex.message, false); }
    };

    async function load() {
      data = await api("/api/lists");
      renderRules(); renderList("deny"); renderList("allow"); renderLearning();
    }

    function renderRules() {
      const tb = $("#rules tbody");
      tb.replaceChildren(...data.rules.map((r) => el("tr", { class: r.enabled ? "" : "off" },
        el("td", {}, el("input", { type: "checkbox", checked: r.enabled,
          onchange: (e) => call("/api/rules/change", { id: r.id, enabled: e.target.checked }) })),
        el("td", {}, r.name),
        el("td", {}, el("code", {}, r.pattern), r.case_insensitive ? el("small", { class: "muted" }, " (ignore case)") : null),
        el("td", {}, el("span", { class: "type" }, r.type)),
        el("td", {}, r.action === "replace" ? "replace" : "ignore"),
        el("td", {}, el("button", { class: "btn ghost tiny", onclick: () => call("/api/rules/change", { id: r.id, delete: true }, () => "Rule deleted") }, "delete")))));
      if (!data.rules.length) tb.append(el("tr", {}, el("td", { colspan: 6, class: "muted" }, "No rules yet.")));
    }

    function renderList(kind) {
      const sec = $(`section[data-kind=${kind}]`);
      const q = $(".filter", sec).value.trim().toLowerCase();
      const items = data[kind].filter((e) => !q || e.value.toLowerCase().includes(q));
      $(".count", sec).textContent = `(${data[kind].length})`;
      const tb = $(".entries tbody", sec);
      tb.replaceChildren(...items.slice(0, 500).map((e) => el("tr", {},
        el("td", { class: "value" }, e.value),
        el("td", {}, el("span", { class: "type" }, e.type === "*" ? "any" : e.type)),
        el("td", { class: "muted" }, e.added), el("td", { class: "muted" }, e.source),
        el("td", {}, el("button", { class: "btn ghost tiny", onclick: () => call("/api/lists/remove", { kind, value: e.value, type: e.type }) }, "remove")))));
      if (items.length > 500) tb.append(el("tr", {}, el("td", { colspan: 5, class: "muted" }, `…and ${items.length - 500} more (use search)`)));
      if (!items.length) tb.append(el("tr", {}, el("td", { colspan: 5, class: "muted" }, q ? "No match." : "Empty.")));
    }

    function renderLearning() {
      const tb = $("#learning tbody");
      tb.replaceChildren(...data.suggestions.map((s) => el("tr", {},
        el("td", {}, el("span", { class: "type" }, s.type)),
        el("td", { class: "num" }, String(s.approved)), el("td", { class: "num" }, String(s.rejected)),
        el("td", {}, s.threshold != null
          ? el("span", {}, s.threshold.toFixed(2), " ", el("button", { class: "btn ghost tiny", onclick: () => call("/api/thresholds", { type: s.type, value: null }, () => `${s.type}: back to the run threshold`) }, "reset"))
          : el("span", { class: "muted" }, "run threshold")),
        el("td", {}, s.suggested != null
          ? el("span", {}, `${s.suggested.toFixed(2)} `, el("small", { class: "muted" }, `(${s.reason}) `),
            el("button", { class: "btn small", onclick: () => call("/api/thresholds", { type: s.type, value: s.suggested }, () => `${s.type} threshold set to ${s.suggested.toFixed(2)}`) }, "Apply"))
          : el("small", { class: "muted" }, s.reason || (s.approved + s.rejected < 20 ? "needs ≥ 20 decisions" : "no change needed"))))));
      if (!data.suggestions.length) tb.append(el("tr", {}, el("td", { colspan: 5, class: "muted" }, "No decisions recorded yet. They are counted when you anonymize with “Use saved lists & rules” ticked.")));
    }

    // Rules
    $("#rule-form").addEventListener("submit", (e) => {
      e.preventDefault();
      call("/api/rules", { name: $("#r-name").value, pattern: $("#r-pattern").value, type: $("#r-type").value,
        action: $("#r-action").value, case_insensitive: $("#r-ci").checked }, () => "Rule added");
      $("#r-name").value = ""; $("#r-pattern").value = "";
    });
    async function testRule() {
      const text = $("#r-sample").value, pattern = $("#r-pattern").value, out = $("#r-result");
      if (!text || !pattern) { out.replaceChildren(); return; }
      try {
        const { matches } = await api("/api/rules/test", { pattern, text, case_insensitive: $("#r-ci").checked });
        const parts = []; let pos = 0;
        matches.forEach((m) => { parts.push(text.slice(pos, m.start), el("mark", {}, text.slice(m.start, m.end))); pos = m.end; });
        parts.push(text.slice(pos));
        out.replaceChildren(el("div", { class: "muted small" }, `${matches.length} match${matches.length === 1 ? "" : "es"}`), el("pre", {}, ...parts));
      } catch (ex) { out.replaceChildren(el("div", { class: "bad" }, ex.message)); }
    }
    ["#r-sample", "#r-pattern", "#r-ci"].forEach((s) => $(s).addEventListener("input", testRule));

    // Lists
    for (const kind of ["deny", "allow"]) {
      const sec = $(`section[data-kind=${kind}]`);
      const form = $(".add-form", sec);
      $(".filter", sec).addEventListener("input", () => renderList(kind));
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        call("/api/lists/add", { kind, value: form.elements["value"].value, type: form.elements["type"].value || "*" },
          (r) => (r.added ? "Added" : "Already on the list"));
        form.elements["value"].value = "";
      });
      $("input[type=file]", sec).addEventListener("change", (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => call("/api/lists/import", { kind, text: reader.result, default_type: form.elements["type"].value || "*" },
          (r) => `Imported ${r.added} value${r.added === 1 ? "" : "s"}${r.skipped ? ` (${r.skipped} already on the list)` : ""}`);
        reader.readAsText(file);
        e.target.value = "";
      });
      $("[data-clear]", sec).addEventListener("click", () => {
        if (data[kind].length && window.confirm(`Remove all ${data[kind].length} values from this list?`)) {
          call("/api/lists/clear", { kind }, () => "List cleared");
        }
      });
    }
    $("#reset-stats").addEventListener("click", () => call("/api/stats/reset", {}, () => "Statistics reset"));
    load().catch((ex) => msg(ex.message, false));
  }

  /* ------------------------------------------------------------ Home: responsibility statement */
  function homePage() {
    const box = $("#accept-box"), btn = $("#accept-btn");
    if (!box) return;                       // already accepted
    box.addEventListener("change", () => (btn.disabled = !box.checked));
    $("#accept-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/accept", { accepted: box.checked });
        location.href = "/new";
      } catch (ex) { alert(ex.message); }
    });
  }

  /* ------------------------------------------------------------ Instructions tabs */
  function instructionsPage() {
    const isWin = navigator.userAgent.includes("Windows"), isLinux = /Linux/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent);
    const show = (name) => {
      $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
      $$(".tabpanel").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== name));
    };
    $$(".tab").forEach((t) => t.addEventListener("click", () => show(t.dataset.tab)));
    show(isWin ? "win" : isLinux ? "linux" : "mac");
  }

  return { homePage, newRunPage, runPage, reviewPage, listsPage, instructionsPage };
})();
