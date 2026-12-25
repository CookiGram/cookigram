import assert from "node:assert/strict";
import test from "node:test";

import { summarizeDayNutrition } from "../static/meal-planner/planner-nutrition.js";

const catalog = new Map([
  ["main", { slug: "main", title: "Plat principal", nutrition: { calories: 420, is_reliable: true, coverage_pct: 100 } }],
  ["side", { slug: "side", title: "Accompagnement", nutrition: { calories: 180, is_reliable: true, coverage_pct: 100 } }],
]);

test("daily nutrition sums planned recipes per portion and keeps the detail", () => {
  const summary = summarizeDayNutrition(
    [
      { moment: "Midi", items: [{ slug: "main" }] },
      { moment: "Soir", items: [{ slug: "side" }] },
    ],
    item => catalog.get(item.slug),
  );

  assert.deepEqual(summary, {
    total: 600,
    entries: [
      { moment: "Midi", title: "Plat principal", calories: 420 },
      { moment: "Soir", title: "Accompagnement", calories: 180 },
    ],
  });
});

test("daily nutrition stays hidden when one planned recipe has no reliable value", () => {
  const summary = summarizeDayNutrition(
    [{ moment: "Midi", items: [{ slug: "main" }, { slug: "unknown" }] }],
    item => catalog.get(item.slug),
  );

  assert.equal(summary, null);
});

test("daily nutrition rejects empty and non-numeric calorie values", async t => {
  for (const calories of [null, "", "   ", true, false, [], [180], {}, -1, Infinity, -Infinity, NaN, "not numeric", "Infinity"]) {
    await t.test(`rejects ${String(calories)}`, () => {
      const summary = summarizeDayNutrition(
        [{ moment: "Midi", items: [{ slug: "main" }, { slug: "invalid" }] }],
        item => item.slug === "invalid"
          ? { title: "Valeur invalide", nutrition: { calories, is_reliable: true } }
          : catalog.get(item.slug),
      );

      assert.equal(summary, null, `calories=${String(calories)} must not produce a partial daily estimate`);
    });
  }
});

test("daily nutrition preserves numeric zero and numeric-string compatibility when explicitly reliable", () => {
  const summary = summarizeDayNutrition(
    [{ moment: "Midi", items: [{ slug: "zero" }, { slug: "string" }] }],
    item => item.slug === "zero"
      ? { title: "Zéro", nutrition: { calories: 0, is_reliable: true } }
      : { title: "Valeur historique", nutrition: { calories: "180", is_reliable: true } },
  );

  assert.deepEqual(summary, {
    total: 180,
    entries: [
      { moment: "Midi", title: "Zéro", calories: 0 },
      { moment: "Midi", title: "Valeur historique", calories: 180 },
    ],
  });
});

test("daily nutrition refuses numeric subtotals without an explicit true reliability flag or with contradictory metadata", () => {
  for (const nutrition of [
    { calories: 84 },
    { calories: "84" },
    { calories: 84, is_reliable: false },
    { calories: 84, is_reliable: "false" },
    { calories: 84, is_reliable: "true" },
    { calories: 84, is_reliable: 1 },
    { calories: 84, is_reliable: null },
    { calories: 84, is_reliable: true, confidence: "partial" },
    { calories: 84, is_reliable: true, coverage_pct: 81.8 },
    { calories: 84, is_reliable: true, coverage_pct: "100" },
    { calories: 84, is_reliable: true, coverage_pct: null },
    { calories: 84, is_reliable: true, coverage_pct: NaN },
    { calories: 84, is_reliable: true, coverage_pct: 101 },
  ]) {
    const summary = summarizeDayNutrition(
      [{ moment: "Midi", items: [{ slug: "main" }, { slug: "partial" }] }],
      item => item.slug === "partial"
        ? { title: "Valeur partielle ou non confirmée", nutrition }
        : catalog.get(item.slug),
    );
    assert.deepEqual(summary, {
      total: null,
      partial: true,
      entries: [{ moment: "Midi", title: "Valeur partielle ou non confirmée" }],
    });
  }
});

test("contradictory day identifies every blocking dish without including any numeric subtotal", () => {
  const slots = [{ moment: "Midi", items: [
    { slug: "main" },
    { slug: "partial" },
    { slug: "missing", title: "Titre conservé de la sélection" },
  ] }];
  const summary = summarizeDayNutrition(slots, item => item.slug === "partial"
    ? { title: "Partiel", nutrition: { calories: 84, is_reliable: false } }
    : catalog.get(item.slug));
  assert.deepEqual(summary, {
    total: null,
    partial: true,
    entries: [
      { moment: "Midi", title: "Partiel" },
      { moment: "Midi", title: "Titre conservé de la sélection" },
    ],
  });
  assert.equal(summarizeDayNutrition([], () => undefined), null);
});

test("actual Planner render trusts fetched nutrition only, preserves titles and storage", async () => {
  const RealDate = Date;
  const fixed = new RealDate(2026, 8, 20, 10, 0, 0);
  globalThis.Date = class extends RealDate {
    constructor(...args) {
      super(...(args.length ? args : [fixed.getTime()]));
    }
    static now() { return fixed.getTime(); }
  };
  const rows = [
    { slug: "good0", title: "Fiable journée mixte", day: 20, nutrition: { calories: 420, is_reliable: true } },
    { slug: "partial0", title: "Partiel <script>", day: 20, nutrition: { calories: 84, is_reliable: false } },
    { slug: "missing0", title: "Donnée absente", day: 20 },
    { slug: "good1", title: "Fiable A", day: 21, nutrition: { calories: 420, is_reliable: true, coverage_pct: 100 }, variants: [
      { id: "default", default: true, nutrition: { calories: 420, is_reliable: true, coverage_pct: 100 } },
      { id: "other", default: false, nutrition: { calories: 999, is_reliable: true, coverage_pct: 100 } },
    ] },
    { slug: "good2", title: "Fiable B", day: 21, nutrition: { calories: "180", is_reliable: true } },
    { slug: "zero", title: "Zéro réel", day: 21, nutrition: { calories: 0, is_reliable: true, coverage_pct: 100 } },
    { slug: "legacy", title: "Sans indicateur", day: 22, nutrition: { calories: 84 } },
    { slug: "stringfalse", title: "Indicateur texte faux", day: 23, nutrition: { calories: 84, is_reliable: "false" } },
    { slug: "stringtrue", title: "Indicateur texte vrai", day: 23, nutrition: { calories: 84, is_reliable: "true" } },
    { slug: "invalid", title: "Valeur absente", day: 24, nutrition: { calories: null, is_reliable: true } },
    { slug: "coverage", title: "Couverture contradictoire", day: 25, nutrition: { calories: 84, is_reliable: true, coverage_pct: 81.8 } },
  ];
  // A stale local snapshot may contain ostensibly reliable but unrelated
  // nutrition, including recipes no longer present in the fetched catalogue.
  const selectionRows = [
    ...rows,
    { slug: "missingCatalogMixed", title: "Titre local non catalogué <script>", day: 20 },
    { slug: "missingCatalogOnly", title: "Recette non cataloguée seule", day: 26 },
  ];
  const selection = selectionRows.map(({ slug, title }) => ({
    slug, title, nutrition: { calories: 777, is_reliable: true, coverage_pct: 100 },
  }));
  const planning = Object.fromEntries(selectionRows.map(({ slug, day }, order) =>
    [slug, { slug, date: `2026-09-${day}`, moment: "Midi", order }]));
  const seed = {
    "cookigram:recipe-selection": JSON.stringify(selection),
    "cookigram:meal-planning:v1": JSON.stringify(planning),
    "cookigram:meal-planning-week:v1": "2026-09-20",
  };
  const memory = new Map(Object.entries(seed));
  const writes = [];
  const storage = {
    getItem: key => memory.get(key) ?? null,
    setItem: (key, value) => { writes.push(key); memory.set(key, String(value)); },
  };
  const elements = new Map();
  const element = () => ({
    hidden: false, textContent: "", innerHTML: "", dataset: {},
    classList: { toggle() {}, add() {}, remove() {}, contains: () => false },
    addEventListener() {}, scrollIntoView() {},
  });
  const fetchCalls = [];
  globalThis.window = {
    location: { search: "", href: "https://fixture.invalid/cook/meal-planner/" },
    matchMedia: () => ({ matches: false }),
    setTimeout: () => 0, clearTimeout() {}, addEventListener() {},
    localStorage: storage,
  };
  globalThis.localStorage = storage;
  globalThis.document = {
    hidden: false,
    querySelector: selector => {
      if (!elements.has(selector)) elements.set(selector, element());
      return elements.get(selector);
    },
    querySelectorAll: () => [],
    addEventListener() {}, createElement: element, dispatchEvent: () => true,
  };
  globalThis.CSS = { escape: value => String(value) };
  let resolveFetch;
  globalThis.fetch = url => {
    fetchCalls.push(url);
    return new Promise(resolve => { resolveFetch = resolve; });
  };
  try {
    await import("../static/meal-planner/planner-app.js?nutrition-synthetic");
    const loading = elements.get("#planner-week").innerHTML;
    assert.doesNotMatch(loading, /planner-day-nutrition|777 kcal/);
    assert.match(loading, /Titre local non catalogué &lt;script&gt;/);
    assert.equal((loading.match(/data-planner-recipe="/g) || []).length, selection.length);
    assert.deepEqual(Object.fromEntries(memory), seed);
    assert.deepEqual(writes, []);
    resolveFetch({ json: async () => rows });
    await new Promise(resolve => setImmediate(resolve));
    const rendered = elements.get("#planner-week").innerHTML;
    const days = new Map([...rendered.matchAll(/<section class="planner-day[^"]*" aria-labelledby="day-([^"]+)">(.*?)<\/section>/gs)]
      .map(match => [match[1], match[2]]));
    const details = day => days.get(`2026-09-${day}`)?.match(/<details class="planner-day-nutrition">.*?<\/details>/s)?.[0] || "";
    const mixed = details(20);
    assert.match(mixed, /Énergie non calculée/);
    assert.match(mixed, /Partiel &lt;script&gt;/);
    assert.match(mixed, /Donnée absente/);
    assert.match(mixed, /Titre local non catalogué &lt;script&gt;/);
    assert.doesNotMatch(mixed, /<script>|84|420|777|kcal|kilocalories/);
    assert.match(details(21), /≈ 600 kcal/);
    assert.match(details(21), /420 kcal/);
    assert.match(details(21), /180 kcal/);
    assert.match(details(21), /Zéro réel<\/span><strong>0 kcal/);
    assert.match(details(21), /Estimation par portion \(méthode par défaut\)/);
    assert.doesNotMatch(details(21), /777|999/);
    for (const day of [22, 23, 25]) {
      assert.match(details(day), /Énergie non calculée/);
      assert.doesNotMatch(details(day), /84|kcal|kilocalories/);
    }
    assert.match(details(22), /Sans indicateur/);
    assert.match(details(23), /Indicateur texte faux/);
    assert.match(details(23), /Indicateur texte vrai/);
    assert.match(details(25), /Couverture contradictoire/);
    assert.equal(details(24), "");
    assert.equal(details(26), "");
    assert.match(days.get("2026-09-26"), /Recette non cataloguée seule/);
    assert.doesNotMatch(rendered, /777 kcal|999 kcal/);
    assert.equal((rendered.match(/data-planner-recipe="/g) || []).length, selection.length);
    assert.deepEqual(fetchCalls, ["../recipes.json"]);
    assert.deepEqual(Object.fromEntries(memory), seed);
    assert.deepEqual(writes, []);
  } finally {
    globalThis.Date = RealDate;
    delete globalThis.window;
    delete globalThis.document;
    delete globalThis.localStorage;
    delete globalThis.CSS;
    delete globalThis.fetch;
  }
});
