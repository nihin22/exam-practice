// Compares a student's query result with the reference result and explains the difference
// without revealing the expected rows. Pure functions, so they can be tested in tests/index.html.
(function () {
  const TOL = 0.006; // amounts may be rounded to cents

  function normCell(v, abs) {
    if (v === null || v === undefined) return "∅";
    if (typeof v === "number" || (typeof v === "string" && v.trim() !== "" && !isNaN(Number(v)) && /^-?[\d.]+(e-?\d+)?$/i.test(v.trim()))) {
      let n = Number(v);
      if (abs) n = Math.abs(n);
      return Math.round(n * 100) / 100;
    }
    return String(v).trim();
  }

  function sameCell(a, b) {
    if (typeof a === "number" && typeof b === "number") return Math.abs(a - b) <= TOL + 1e-9 * Math.abs(b);
    return a === b;
  }

  function rowKey(row) {
    return JSON.stringify(row.map((c) => (typeof c === "number" ? Math.round(c * 50) / 50 : c)));
  }

  // Matches columns by content, so students may choose their own column order and names.
  function matchColumns(stu, exp) {
    const n = exp.cols;
    if (stu.cols < n) return null;
    const used = new Set();
    const map = [];
    for (let e = 0; e < n; e++) {
      let found = -1;
      for (let s = 0; s < stu.cols; s++) {
        if (used.has(s)) continue;
        const a = stu.rows.map((r) => r[s]).slice().sort(cmp);
        const b = exp.rows.map((r) => r[e]).slice().sort(cmp);
        if (a.length === b.length && a.every((x, i) => sameCell(x, b[i]))) { found = s; break; }
      }
      if (found < 0) return null;
      used.add(found);
      map.push(found);
    }
    return map;
  }

  function cmp(a, b) {
    if (typeof a === "number" && typeof b === "number") return a - b;
    return String(a) < String(b) ? -1 : String(a) > String(b) ? 1 : 0;
  }

  function normalise(result, abs) {
    return { cols: result.columns.length, names: result.columns, rows: result.values.map((r) => r.map((c) => normCell(c, abs))) };
  }

  function multisetDiff(stuRows, expRows) {
    const counts = new Map();
    for (const r of expRows) counts.set(rowKey(r), (counts.get(rowKey(r)) || 0) + 1);
    let extra = 0;
    const extraRows = [];
    for (const r of stuRows) {
      const k = rowKey(r);
      if (counts.get(k)) counts.set(k, counts.get(k) - 1);
      else { extra++; if (extraRows.length < 3) extraRows.push(r); }
    }
    let missing = 0;
    for (const v of counts.values()) missing += v;
    return { extra, missing, extraRows };
  }

  function checkOrder(stuRows, expRows, order, colMap) {
    if (!order) return true;
    if (order.keys) {
      const proj = (rows, map) => rows.map((r) => order.keys.map(([c]) => r[map ? map[c] : c]));
      const a = proj(stuRows, colMap), b = proj(expRows, null);
      return a.length === b.length && a.every((row, i) => row.every((v, j) => sameCell(v, b[i][j])));
    }
    if (order.groups) {
      let last = -1;
      for (const r of stuRows) {
        const g = order.groups[JSON.stringify(r)];
        if (g === undefined) return false;
        if (g < last) return false;
        last = g;
      }
      return true;
    }
    return true;
  }

  // Returns {status: "correct" | "wrong", messages: [...], hints: [...]}
  function compare(question, stuResult, expResult) {
    const messages = [], hints = [];
    if (!stuResult) return { status: "wrong", messages: ["Your query returned no result table. A SELECT statement is needed."], hints };
    const stu = normalise(stuResult, question.abs);
    const exp = normalise(expResult, question.abs);
    if (stu.rows.length !== exp.rows.length) {
      messages.push(`Your result has ${stu.rows.length.toLocaleString("en")} row${stu.rows.length === 1 ? "" : "s"}; the question needs ${exp.rows.length.toLocaleString("en")}.`);
      if (stu.rows.length > exp.rows.length) hints.push("Too many rows usually means a missing or too wide filter (WHERE/HAVING), a missing DISTINCT, or a join that duplicates rows.");
      else hints.push("Too few rows usually means a filter that is too strict, for example > instead of >=, a wrong year, or an inner join that drops rows.");
    }
    if (stu.cols !== exp.cols) {
      messages.push(`Your result has ${stu.cols} column${stu.cols === 1 ? "" : "s"}; the question asks for ${exp.cols}.`);
    }
    const map = stu.rows.length === exp.rows.length ? matchColumns(stu, exp) : null;
    if (!map) {
      if (stu.cols >= exp.cols && stu.rows.length === exp.rows.length) {
        const diff = multisetDiff(stu.rows.map((r) => r.slice(0, exp.cols)), exp.rows);
        messages.push(`${diff.missing} row${diff.missing === 1 ? " is" : "s are"} different from the expected result.`);
        hints.push("Check the calculations and which columns you return, for example a total versus a count, or a rounded value.");
      }
      return { status: "wrong", messages, hints };
    }
    const projected = stu.rows.map((r) => map.map((i) => r[i]));
    const diff = multisetDiff(projected, exp.rows);
    if (diff.missing) {
      messages.push(`${diff.missing} expected row${diff.missing === 1 ? " is" : "s are"} missing, and ${diff.extra} row${diff.extra === 1 ? "" : "s"} should not be there.`);
      return { status: "wrong", messages, hints };
    }
    if (stu.cols > exp.cols) messages.push(`Your values are right, but you return ${stu.cols - exp.cols} extra column${stu.cols - exp.cols === 1 ? "" : "s"}.`);
    if (!checkOrder(projected, exp.rows, question.order, null)) {
      messages.push("All rows are correct, but they are not sorted as the question asks.");
      hints.push("Check ORDER BY: the column(s), and ASC versus DESC.");
      return { status: "wrong", messages, hints };
    }
    (question.labels || []).forEach((label) => {
      if (!stu.names.some((n) => n.toLowerCase() === label.toLowerCase())) hints.push(`The case asks for a column labelled ${label} (use AS ${label}).`);
    });
    if (stu.cols > exp.cols) return { status: "wrong", messages, hints };
    return { status: "correct", messages: ["Your result matches the expected result."], hints };
  }

  // For questions with one answer value: checks a typed answer or a 1×1 query result.
  function checkValue(question, value) {
    const exp = question.answer;
    if (value === null || value === undefined || String(value).trim() === "") return { status: "wrong", messages: ["Enter an answer first."] };
    if (typeof exp === "number") {
      const raw = String(value).replace(/[$€\s,]/g, "").replace(/%$/, "");
      let n = Number(raw);
      if (isNaN(n)) return { status: "wrong", messages: ["Enter a number."] };
      if (question.kind === "percent" && /%$/.test(String(value).trim())) n = n / 100;
      const tol = Math.max(question.tol || 0, 1e-9 * Math.abs(exp));
      const ok = Math.abs(n - exp) <= tol + 1e-9 || (question.abs && Math.abs(Math.abs(n) - Math.abs(exp)) <= tol + 1e-9);
      return ok ? { status: "correct", messages: ["That is the right answer."] } : { status: "wrong", messages: ["Check your filter and calculation."] };
    }
    const a = String(value).trim().toLowerCase(), b = String(exp).trim().toLowerCase();
    return a === b ? { status: "correct", messages: ["That is the right answer."] } : { status: "wrong", messages: ["That is not the expected answer."] };
  }

  window.Checker = { compare, checkValue };
})();
