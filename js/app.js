// Exam Practice – a static single-page site. Routes: #/, #/questions, #/q/<id>, #/exams, #/exam/<id>,
// #/interpretation, #/di/<id>. SQL runs in the browser with sql.js on the real course databases.
(function () {
  const D = window.SITE_DATA;
  const byId = Object.fromEntries(D.questions.map((q) => [q.id, q]));
  const main = document.getElementById("main");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // ---------------------------------------------------------------- databases
  let sqlPromise = null;
  const dbCache = {}, refCache = {};
  function sqlJs() {
    sqlPromise = sqlPromise || initSqlJs({ locateFile: (f) => "https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.3/" + f });
    return sqlPromise;
  }
  function loadDb(name, onStatus) {
    if (!dbCache[name]) {
      dbCache[name] = (async () => {
        onStatus && onStatus(`Loading the ${D.dbLabels[name]} database…`);
        const SQL = await sqlJs();
        const res = await fetch(D.dbFiles[name]);
        if (!res.ok) throw new Error("Could not download the database.");
        const buf = await new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
        return new SQL.Database(new Uint8Array(buf));
      })();
      dbCache[name].catch(() => delete dbCache[name]);
    }
    return dbCache[name];
  }
  function stripComments(sql) {
    return sql.replace(/--[^\n]*/g, " ").replace(/\/\*[\s\S]*?\*\//g, " ").trim();
  }
  function runQuery(db, sql) {
    const clean = stripComments(sql).replace(/;\s*$/, "");
    if (!/^(select|with)\b/i.test(clean)) throw new Error("Only SELECT queries can be run here (start with SELECT or WITH).");
    if (/;\s*\S/.test(clean)) throw new Error("Run one query at a time.");
    const out = db.exec(clean);
    return out.length ? out[out.length - 1] : { columns: [], values: [] };
  }
  async function reference(q) {
    if (!refCache[q.id]) {
      const db = await loadDb(q.db);
      refCache[q.id] = runQuery(db, q.ref);
    }
    return refCache[q.id];
  }

  // ---------------------------------------------------------------- small views
  function table(result, limit = 100) {
    if (!result || !result.columns.length) return '<p class="status">The query returned no columns.</p>';
    const rows = result.values.slice(0, limit);
    const isNum = result.columns.map((_, i) => rows.length && rows.every((r) => r[i] === null || typeof r[i] === "number"));
    const head = result.columns.map((c, i) => `<th class="${isNum[i] ? "num" : ""}">${esc(c)}</th>`).join("");
    const body = rows.map((r) => "<tr>" + r.map((v, i) => `<td class="${isNum[i] ? "num" : ""}">${v === null ? '<span class="status">NULL</span>' : esc(typeof v === "number" ? +v.toFixed(6) : v)}</td>`).join("") + "</tr>").join("");
    const more = result.values.length > limit ? `<p class="status">Showing ${limit} of ${result.values.length.toLocaleString("en")} rows.</p>` : `<p class="status">${result.values.length.toLocaleString("en")} row${result.values.length === 1 ? "" : "s"}.</p>`;
    return `<div class="tablewrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>${more}`;
  }
  function verdict(v) {
    const list = (v.hints || []).length ? `<ul>${v.hints.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>` : "";
    return `<div class="verdict ${v.status}" role="status"><strong>${v.status === "correct" ? "Correct" : v.status === "info" ? "Result" : "Not yet"}</strong> – ${v.messages.map(esc).join(" ")}${list}</div>`;
  }
  function files(q) {
    const list = [...(q.files || [])];
    if (q.db && D.dbDownloads[q.db]) list.push({ name: `${q.db} database (.zip, for DB Browser)`, path: D.dbDownloads[q.db] });
    return list.length ? `<p class="files meta">Files: ${list.map((f) => `<a href="${esc(f.path)}" download>${esc(f.name)}</a>`).join("")}</p>` : "";
  }
  function setNav(name) {
    document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === name));
  }

  // ---------------------------------------------------------------- one question (used on its own page and inside exams)
  function questionBlock(q, prefix) {
    const p = prefix || q.id;
    const pill = `<span class="pill ${q.section}">${q.section === "sql" ? "SQL" : "Excel"}</span>`;
    let work = "";
    if (q.section === "sql" && q.browser) {
      work = `
        <label for="${p}-sql" class="meta">Write your query (${esc(D.dbLabels[q.db])}). Tables are loaded in your browser.</label>
        <textarea id="${p}-sql" class="sql" spellcheck="false" placeholder="SELECT …"></textarea>
        <div class="actions">
          <button class="btn" data-act="run">Run query</button>
          <button class="btn ghost" data-act="check">Check my result</button>
          ${q.check === "value" ? `<input class="answer" data-role="answer" placeholder="…or type your answer" aria-label="Your answer"><button class="btn ghost" data-act="checkvalue">Check answer</button>` : ""}
          <button class="btn ghost" data-act="schema">Show tables</button>
          <span class="status" data-role="status"></span>
        </div>`;
    } else if (q.section === "sql") {
      work = `<div class="verdict info">This database is too large to load in the browser (about 70 MB). Download it and run your query in DB Browser for SQLite, then compare with the model solution and its first rows.</div>`;
    } else {
      const input = q.options ? `<select class="answer" data-role="answer"><option value="">Choose…</option>${q.options.map((o) => `<option>${esc(o)}</option>`).join("")}</select>`
        : `<input class="answer" data-role="answer" placeholder="${q.kind === "percent" ? "e.g. 0.1234 or 12.34%" : "Your answer"}" aria-label="Your answer">`;
      work = `<div class="actions">${input}<button class="btn" data-act="checkvalue">Check answer</button><span class="status" data-role="status"></span></div>`;
    }
    return `
      <section class="qblock" data-q="${q.id}" data-p="${p}">
        <p class="meta">${pill}${esc(q.case)}</p>
        <h3>${esc(q.title)}</h3>
        <div class="prompt">${esc(q.prompt)}</div>
        ${files(q)}
        ${work}
        <div data-role="out"></div>
        <details data-role="solution"><summary>Show the model solution</summary><div data-role="solbody"></div></details>
      </section>`;
  }

  function bindQuestion(el) {
    const q = byId[el.dataset.q];
    const out = el.querySelector('[data-role="out"]');
    const status = el.querySelector('[data-role="status"]');
    const ta = el.querySelector("textarea");
    const say = (t) => { if (status) status.textContent = t || ""; };
    let lastResult = null;
    if (ta) {
      try { ta.value = localStorage.getItem("sql:" + q.id) || ""; } catch (e) { /* storage blocked */ }
      ta.addEventListener("input", () => { try { localStorage.setItem("sql:" + q.id, ta.value); } catch (e) { /* ignore */ } });
      ta.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") el.querySelector('[data-act="run"]').click(); });
    }
    el.querySelector('[data-role="solution"]').addEventListener("toggle", function () {
      if (!this.open) return;
      const body = el.querySelector('[data-role="solbody"]');
      if (q.section === "sql") {
        body.innerHTML = `<pre class="solution">${esc(q.ref)}</pre>` + (q.check === "value" ? `<p>Answer: <strong>${esc(q.answer)}</strong></p>` : "") + (q.note ? `<p class="meta">${esc(q.note)}</p>` : "") + (q.preview ? table(q.preview, 15) + `<p class="status">The full result has ${q.rows.toLocaleString("en")} rows.</p>` : "");
      } else {
        body.innerHTML = `<p>Answer: <strong>${esc(fmtAnswer(q))}</strong></p>${q.solution ? `<p class="meta">${esc(q.solution)}</p>` : ""}`;
      }
    });
    el.addEventListener("click", async (e) => {
      const act = e.target.dataset && e.target.dataset.act;
      if (!act) return;
      e.preventDefault();
      const buttons = el.querySelectorAll("button");
      try {
        if (act === "checkvalue") {
          const v = el.querySelector('[data-role="answer"]').value;
          out.innerHTML = verdict(Checker.checkValue(q, v));
          return;
        }
        buttons.forEach((b) => (b.disabled = true));
        const db = await loadDb(q.db, say);
        say("");
        if (act === "schema") {
          const t = db.exec("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name");
          out.innerHTML = `<div class="verdict info"><strong>Tables</strong><pre class="solution">${t.length ? t[0].values.map((r) => esc(r[1])).join("\n\n") : ""}</pre></div>`;
          return;
        }
        if (!ta.value.trim()) { out.innerHTML = verdict({ status: "wrong", messages: ["Write a query first."] }); return; }
        const t0 = performance.now();
        lastResult = runQuery(db, ta.value);
        const ms = Math.round(performance.now() - t0);
        if (act === "run") {
          out.innerHTML = `<p class="status">Ran in ${ms} ms.</p>` + table(lastResult);
          return;
        }
        let v;
        if (q.check === "value") {
          if (lastResult.values.length === 1 && lastResult.values[0].length === 1) v = Checker.checkValue(q, lastResult.values[0][0]);
          else v = { status: "info", messages: ["This question has one answer. Read it from your result and type it in the answer box, or make your query return a single value."] };
        } else {
          v = Checker.compare(q, lastResult, await reference(q));
        }
        out.innerHTML = verdict(v) + table(lastResult, 50);
      } catch (err) {
        out.innerHTML = verdict({ status: "wrong", messages: [err.message || String(err)] });
        say("");
      } finally {
        buttons.forEach((b) => (b.disabled = false));
      }
    });
  }
  function fmtAnswer(q) {
    if (q.kind === "percent" && typeof q.answer === "number") return `${q.answer} (${(q.answer * 100).toFixed(2)}%)`;
    if (typeof q.answer === "number") return q.answer.toLocaleString("en", { maximumFractionDigits: 4 });
    return q.answer;
  }

  // ---------------------------------------------------------------- pages
  function home() {
    setNav("");
    const nSql = D.questions.filter((q) => q.section === "sql" && q.browser).length;
    main.innerHTML = `
      <h1>Practise the Data Analytics in Accounting exam</h1>
      <p class="lead">At the oral exam you get a full data manipulation exam (Excel and SQL) and a full data interpretation exam (regression). Every question here is built from the course cases, and every answer is calculated from the course data.</p>
      <div class="card feature">
        <h3>New: check your SQL result, not just your answer</h3>
        <p>For ${nSql} SQL questions you can write your query on the page and run it on the real course database in your browser. The site compares your result with the result of a model query and tells you <em>what</em> is wrong (missing rows, extra rows, wrong sorting or a wrong calculation) without showing the expected rows. Any correct query passes, so you are not forced to write the same query as the model solution.</p>
      </div>
      <div class="grid" style="margin-top:14px">
        <div class="card"><h3>Question bank</h3><p>${D.questions.length} questions in Excel and SQL from the PWC, IntegrateCo, ETL, Restaurant, CS50 and P-card cases.</p><a class="btn" href="#/questions">Open the question bank</a></div>
        <div class="card"><h3>Exams</h3><p>Mixed Excel and SQL exams with a timer, like the data manipulation part of the oral exam.</p><a class="btn" href="#/exams">Choose an exam</a></div>
        <div class="card"><h3>Data interpretation</h3><p>Read regression output from the restaurant case, predict and interpret.</p><a class="btn" href="#/interpretation">Practise interpretation</a></div>
      </div>`;
  }

  function questionsPage(params) {
    setNav("questions");
    const cases = [...new Set(D.questions.map((q) => q.case))];
    main.innerHTML = `
      <h1>Question bank</h1>
      <p class="lead">Practise single questions. SQL questions marked “check in browser” can be run and checked on this page.</p>
      <div class="filters">
        <select id="f-sec" aria-label="Subject"><option value="">Excel and SQL</option><option value="excel">Excel</option><option value="sql">SQL</option></select>
        <select id="f-case" aria-label="Case"><option value="">All cases</option>${cases.map((c) => `<option>${esc(c)}</option>`).join("")}</select>
        <input id="f-text" placeholder="Search" aria-label="Search">
      </div>
      <ul class="qlist" id="qlist"></ul>`;
    const sec = document.getElementById("f-sec"), cs = document.getElementById("f-case"), tx = document.getElementById("f-text");
    sec.value = params.get("section") || "";
    function draw() {
      const s = sec.value, c = cs.value, t = tx.value.toLowerCase();
      const list = D.questions.filter((q) => (!s || q.section === s) && (!c || q.case === c) && (!t || (q.title + " " + q.prompt).toLowerCase().includes(t)));
      document.getElementById("qlist").innerHTML = list.map((q) => `<li><a href="#/q/${q.id}"><span class="pill ${q.section}">${q.section === "sql" ? "SQL" : "Excel"}</span><span>${esc(q.title)}${q.section === "sql" && q.browser ? ' <span class="status">· check in browser</span>' : ""}</span><span class="case">${esc(q.case)}</span></a></li>`).join("") || '<li><a>No questions match.</a></li>';
    }
    [sec, cs].forEach((x) => x.addEventListener("change", draw));
    tx.addEventListener("input", draw);
    draw();
  }

  function questionPage(id) {
    setNav("questions");
    const q = byId[id];
    if (!q) { main.innerHTML = "<p>Question not found.</p>"; return; }
    const list = D.questions;
    const i = list.indexOf(q);
    const prev = list[i - 1], next = list[i + 1];
    main.innerHTML = `<p class="meta"><a href="#/questions">← Question bank</a></p>${questionBlock(q)}
      <div class="actions">${prev ? `<a class="btn ghost" href="#/q/${prev.id}">← Previous</a>` : ""}${next ? `<a class="btn ghost" href="#/q/${next.id}">Next →</a>` : ""}</div>`;
    bindQuestion(main.querySelector(".qblock"));
  }

  function examsPage() {
    setNav("exams");
    main.innerHTML = `<h1>Data manipulation exams</h1><p class="lead">Each exam mixes Excel and SQL questions from different cases. Download the files, start the timer and answer every question.</p>
      <div class="grid">${D.exams.map((e) => `<div class="card"><h3>${esc(e.title)}</h3><p>${e.questions.length} questions · ${e.minutes} minutes<br>${[...new Set(e.questions.map((id) => byId[id].case))].map(esc).join(" · ")}</p><a class="btn" href="#/exam/${e.id}">Start ${esc(e.title)}</a></div>`).join("")}</div>`;
  }

  let timerHandle = null;
  function examPage(id) {
    setNav("exams");
    const e = D.exams.find((x) => x.id === id);
    if (!e) { main.innerHTML = "<p>Exam not found.</p>"; return; }
    main.innerHTML = `<p class="meta"><a href="#/exams">← Exams</a></p><h1>${esc(e.title)}</h1>
      <div class="timer"><span class="clock" id="clock">${e.minutes}:00</span><button class="btn" id="t-start">Start</button><button class="btn ghost" id="t-reset">Reset</button><span class="status">Time left of ${e.minutes} minutes</span></div>
      ${e.questions.map((qid, n) => `<div class="examq"><p class="meta">Question ${n + 1} of ${e.questions.length}</p>${questionBlock(byId[qid], e.id + "-" + n)}</div>`).join("")}`;
    main.querySelectorAll(".qblock").forEach(bindQuestion);
    let left = e.minutes * 60, running = false;
    const clock = document.getElementById("clock"), start = document.getElementById("t-start");
    const show = () => { clock.textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`; };
    clearInterval(timerHandle);
    start.onclick = () => {
      running = !running;
      start.textContent = running ? "Pause" : "Resume";
      clearInterval(timerHandle);
      if (running) timerHandle = setInterval(() => { left = Math.max(0, left - 1); show(); if (!left) { clearInterval(timerHandle); start.disabled = true; clock.textContent = "Time is up"; } }, 1000);
    };
    document.getElementById("t-reset").onclick = () => { clearInterval(timerHandle); running = false; left = e.minutes * 60; start.disabled = false; start.textContent = "Start"; show(); };
  }

  function interpretationPage() {
    setNav("interpretation");
    main.innerHTML = `<h1>Data interpretation</h1><p class="lead">Read the regression output, make predictions and interpret the results. All output is estimated on the restaurant case data (312 trading days in 2018).</p>
      <div class="grid">${D.interpretation.map((x) => `<div class="card"><h3>${esc(x.title)}</h3><p>${x.questions.length} questions</p><a class="btn" href="#/di/${x.id}">Open</a></div>`).join("")}</div>`;
  }

  function diPage(id) {
    setNav("interpretation");
    const x = D.interpretation.find((d) => d.id === id);
    if (!x) { main.innerHTML = "<p>Exam not found.</p>"; return; }
    const m = x.model;
    const reg = `<div class="tablewrap"><table><thead><tr><th></th><th class="num">Coefficients</th><th class="num">Standard Error</th><th class="num">t Stat</th><th class="num">P-value</th><th class="num">Lower 95%</th><th class="num">Upper 95%</th></tr></thead><tbody>
      ${m.rows.map((r) => `<tr><td>${esc(r.name)}</td><td class="num">${r.coef}</td><td class="num">${r.se}</td><td class="num">${r.t}</td><td class="num">${r.p < 0.0001 ? "&lt;0.0001" : r.p.toFixed(4)}</td><td class="num">${r.lo}</td><td class="num">${r.hi}</td></tr>`).join("")}</tbody></table></div>
      <p class="meta">R Square ${m.r2} · Adjusted R Square ${m.adj_r2} · Standard Error ${m.se} · Observations ${m.n}</p>`;
    main.innerHTML = `<p class="meta"><a href="#/interpretation">← Data interpretation</a></p><h1>${esc(x.title)}</h1><div class="prompt">${esc(x.intro)}</div><h2>Regression output</h2>${reg}
      ${x.questions.map((q, i) => `<section class="qblock di" data-i="${i}"><h3>Question ${i + 1}</h3><div class="prompt">${esc(q.q)}</div>
        <div class="actions">${q.kind === "choice" ? `<select class="answer" data-role="answer"><option value="">Choose…</option>${q.options.map((o) => `<option>${esc(o)}</option>`).join("")}</select>` : '<input class="answer" data-role="answer" placeholder="Your answer" aria-label="Your answer">'}
        <button class="btn" data-act="check">Check answer</button></div><div data-role="out"></div>
        <details><summary>Show the explanation</summary><p>Answer: <strong>${esc(q.answer)}</strong>. ${esc(q.explain)}</p></details></section>`).join("")}`;
    main.querySelectorAll(".qblock.di").forEach((el) => {
      const q = x.questions[+el.dataset.i];
      el.querySelector('[data-act="check"]').onclick = () => {
        el.querySelector('[data-role="out"]').innerHTML = verdict(Checker.checkValue(q, el.querySelector('[data-role="answer"]').value));
      };
    });
  }

  function route() {
    const hash = location.hash.replace(/^#/, "") || "/";
    const [path, query] = hash.split("?");
    const params = new URLSearchParams(query || "");
    const parts = path.split("/").filter(Boolean);
    clearInterval(timerHandle);
    if (!parts.length) home();
    else if (parts[0] === "questions") questionsPage(params);
    else if (parts[0] === "q") questionPage(parts[1]);
    else if (parts[0] === "exams") examsPage();
    else if (parts[0] === "exam") examPage(parts[1]);
    else if (parts[0] === "interpretation") interpretationPage();
    else if (parts[0] === "di") diPage(parts[1]);
    else home();
    window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", route);
  route();
})();
