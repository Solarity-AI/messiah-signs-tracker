// SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
// SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
// All signs page: search, filters, sorting and a count, with the filter state kept in the address.
// Every sign is already in the HTML (it reads fine without this script); this only hides, shows and reorders rows.
(() => {
  const form = document.querySelector(".filters");
  const list = document.querySelector(".results");
  if (!form || !list) return;
  const rows = [...list.children];
  const shown = document.querySelector("[data-shown]");
  const none = document.querySelector(".none");
  const more = form.querySelector(".more");
  const active = form.querySelector("[data-active]");
  const reset = document.querySelector('button[type="reset"][form="filters"]');
  const KEYS = { tradition: "t", status: "s", category: "c", check: "v" };
  const STATUS_ORDER = ["documented", "partial", "trend", "disputed", "not_observed", "after_other_signs", "not_testable"];
  const fold = (x) => x.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replace(/\s+/g, " ").trim();
  const sorters = {
    "": (a, b) => a.dataset.n - b.dataset.n,
    title: (a, b) => a.dataset.title.localeCompare(b.dataset.title) || a.dataset.n - b.dataset.n,
    status: (a, b) => STATUS_ORDER.indexOf(a.dataset.s) - STATUS_ORDER.indexOf(b.dataset.s) || a.dataset.n - b.dataset.n,
    quotes: (a, b) => b.dataset.q - a.dataset.q || a.dataset.n - b.dataset.n,
  };

  // Read the address into the form; ignore values that are not an option (an old or hand-typed link).
  const params = new URLSearchParams(location.search);
  for (const el of form.elements) {
    if (!el.name || !params.has(el.name)) continue;
    const v = params.get(el.name);
    if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === v)) continue;
    el.value = v;
  }

  function apply() {
    const q = fold(form.q.value).split(" ").filter(Boolean);
    let n = 0;
    for (const row of rows) {
      const ok =
        Object.entries(KEYS).every(([name, key]) => !form[name].value || row.dataset[key] === form[name].value) &&
        q.every((w) => row.dataset.text.includes(w));
      row.hidden = !ok;
      if (ok) n++;
    }
    const sort = sorters[form.sort.value] || sorters[""];
    list.append(...[...rows].sort(sort));
    shown.textContent = n;
    none.hidden = n > 0;
    const on = Object.keys(KEYS).filter((name) => form[name].value).length;
    active.textContent = on ? `(${on} on)` : "";
    reset.hidden = !(on || q.length || form.sort.value);

    const next = new URLSearchParams();
    for (const el of form.elements) if (el.name && el.value.trim()) next.set(el.name, el.value.trim());
    const qs = next.toString();
    history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
  }

  form.addEventListener("input", apply);
  form.addEventListener("submit", (ev) => ev.preventDefault());
  form.addEventListener("reset", () => setTimeout(apply));
  // On a phone the filters start folded unless the address already sets one, so the first results show on screen 1.
  if (matchMedia("(max-width: 760px)").matches && !Object.keys(KEYS).some((name) => form[name].value)) more.open = false;
  form.hidden = false;
  apply();
})();
