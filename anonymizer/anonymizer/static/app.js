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
        threshold: Number(thr.value), default_mode: checked("default_mode")[0] || "tag",
        default_custom: form.default_custom.value, conflict: form.conflict.value, hidden_data: hidden,
        name_parts: form.name_parts.checked,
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
    let data = null;
    const excluded = new Set();
    const open = new Set();
    const tbody = $("#groups tbody");
    const ENTITY_TYPES = JSON.parse(document.getElementById("entity-types").textContent);
    const MODE_LABEL = { tag: "<TYPE>", numbered: "<TYPE_n>", replaced: "<replaced>", custom: "Custom…" };

    async function load() {
      data = await api(`/api/runs/${runId}/groups`);
      excluded.clear();
      data.groups.forEach((g) => g.occurrences.forEach((o) => !o.included && excluded.add(o.id)));
      $("#default-mode").value = data.default_mode;
      $("#default-custom").value = data.default_custom || "";
      $("#default-custom").classList.toggle("hidden", data.default_mode !== "custom");
      const types = [...new Set(data.groups.map((g) => g.type))].sort();
      const sel = $("#f-type"), keep = sel.value;
      sel.replaceChildren(el("option", { value: "" }, "All types"), ...types.map((t) => el("option", { value: t }, t)));
      sel.value = types.includes(keep) ? keep : "";
      render();
    }

    function preview(g) {
      const mode = g.mode === "default" ? data.default_mode : g.mode;
      if (mode === "numbered") return `<${g.type}_n>`;
      if (mode === "replaced") return "<replaced>";
      if (mode === "custom") return (g.mode === "custom" ? g.custom : data.default_custom) || "<replaced>";
      return `<${g.type}>`;
    }

    function visible() {
      const q = $("#q").value.trim().toLowerCase(), t = $("#f-type").value, s = $("#f-status").value;
      return data.groups.filter((g) => (!q || g.value.toLowerCase().includes(q)) && (!t || g.type === t) && (!s || g.status === s));
    }

    function render() {
      tbody.replaceChildren();
      $("#empty").classList.toggle("hidden", data.groups.length > 0);
      for (const g of visible()) {
        const decide = (status) => { g.status = g.status === status ? "pending" : status; render(); };
        const modeSel = el("select", { class: "small", onchange: (e) => { g.mode = e.target.value; render(); } },
          el("option", { value: "default" }, `Default (${MODE_LABEL[data.default_mode]})`),
          ...Object.entries(MODE_LABEL).map(([k, v]) => el("option", { value: k }, v)));
        modeSel.value = g.mode;
        const custom = el("input", { class: `small ${g.mode === "custom" ? "" : "hidden"}`, value: g.custom,
          placeholder: "custom text", oninput: (e) => { g.custom = e.target.value; prev.textContent = preview(g); } });
        const prev = el("code", { class: "preview" }, preview(g));
        const isOpen = open.has(g.id);
        const row = el("tr", { class: `g-${g.status}` },
          el("td", { class: "c-dec" },
            el("button", { class: `dec ok ${g.status === "approve" ? "on" : ""}`, title: "Approve: replace", onclick: () => decide("approve") }, "✓"),
            el("button", { class: `dec bad ${g.status === "reject" ? "on" : ""}`, title: "Reject: keep", onclick: () => decide("reject") }, "✕")),
          el("td", { class: "value" }, g.value),
          el("td", {}, typeSelect(g)),
          el("td", { class: "num" }, g.score.toFixed(2)),
          el("td", { class: "num" }, `${g.count}× in ${g.files} file${g.files === 1 ? "" : "s"}`),
          el("td", {}, el("div", { class: "row" }, modeSel, custom, "→", prev)),
          el("td", {}, el("button", { class: "btn ghost tiny", onclick: () => { isOpen ? open.delete(g.id) : open.add(g.id); render(); } }, isOpen ? "▾ hide" : "▸ context")));
        tbody.append(row);
        if (isOpen) {
          const list = el("ul", { class: "occ" }, g.occurrences.map((o) => el("li", { class: excluded.has(o.id) ? "off" : "" },
            el("input", { type: "checkbox", checked: !excluded.has(o.id), title: "Include this occurrence",
              onchange: (e) => { e.target.checked ? excluded.delete(o.id) : excluded.add(o.id); render(); } }),
            el("span", { class: "file", title: o.file }, o.file, o.where && o.where !== "body" ? el("small", { class: "where" }, o.where) : null),
            el("span", { class: "ctx" }, "…", o.before, " ", el("mark", {}, o.match), " ", o.after, "…"),
            el("span", { class: `src src-${o.source}` }, o.source), el("span", { class: "muted small" }, o.score.toFixed(2)))));
          tbody.append(el("tr", { class: "detail" }, el("td", { colspan: 7 }, list)));
        }
      }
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
      $("#counts").textContent = `${data.groups.length} values · ${c.approve} approved · ${c.reject} rejected · ${c.pending} pending · ${data.files_analyzed} files`;
      $("#apply").disabled = c.pending > 0;
      $("#apply").title = c.pending ? "Decide on every value first" : "";
    }

    function payload(saveOnly) {
      return {
        groups: data.groups.map((g) => ({ id: g.id, status: g.status, mode: g.mode, custom: g.custom, type: g.type })),
        excluded: [...excluded], default_mode: $("#default-mode").value,
        default_custom: $("#default-custom").value, save_only: saveOnly,
      };
    }

    ["#q", "#f-type", "#f-status"].forEach((s) => $(s).addEventListener("input", render));
    $("#bulk-approve").addEventListener("click", () => { visible().forEach((g) => (g.status = "approve")); render(); });
    $("#bulk-reject").addEventListener("click", () => { visible().forEach((g) => (g.status = "reject")); render(); });
    $("#default-mode").addEventListener("change", (e) => {
      data.default_mode = e.target.value;
      $("#default-custom").classList.toggle("hidden", e.target.value !== "custom");
      render();
    });
    $("#default-custom").addEventListener("input", (e) => { data.default_custom = e.target.value; render(); });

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

  return { newRunPage, runPage, reviewPage, instructionsPage };
})();
