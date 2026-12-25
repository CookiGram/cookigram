import assert from "node:assert/strict";
import test from "node:test";
import { calendarMonthLayout, renderEmptyCalendar } from "../static/meal-planner/planner-empty-calendar.js";

process.env.TZ = "Europe/Paris";

const RealDate = Date;
const SUNDAY = new RealDate(2026, 8, 20, 10, 0, 0);

const useMockDate = fixed => {
  class MockDate extends RealDate {
    constructor(...args) {
      super(...(args.length ? args : [fixed.getTime()]));
    }
    static now() {
      return fixed.getTime();
    }
  }
  globalThis.Date = MockDate;
};
const restoreDate = () => {
  globalThis.Date = RealDate;
};

const createStorage = (initial = {}) => {
  const store = new Map(Object.entries(initial));
  return {
    getItem: key => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: key => store.delete(key),
    clear: () => store.clear(),
  };
};

const setupDom = storage => {
  const elements = new Map();
  const element = () => ({
    hidden: false,
    textContent: "",
    innerHTML: "",
    dataset: {},
    classList: { toggle() {}, add() {}, remove() {}, contains: () => false },
    addEventListener: () => {},
    scrollIntoView: () => {},
  });
  const handlerMap = new Map();
  const button = selector => ({
    addEventListener: (type, fn) => handlerMap.set(selector, fn),
  });
  globalThis.window = {
    location: { search: "" },
    matchMedia: () => ({ matches: false }),
    setTimeout: () => 0,
    clearTimeout: () => {},
    addEventListener: (type, fn) => handlerMap.set(`window:${type}`, fn),
    localStorage: storage,
  };
  globalThis.localStorage = storage;
  globalThis.document = {
    hidden: false,
    querySelector: selector => {
      if (selector === "[data-export-calendar]" || selector === "[data-week-prev]" || selector === "[data-week-next]" || selector === "[data-week-today]") {
        if (!elements.has(selector)) elements.set(selector, button(selector));
        return elements.get(selector);
      }
      if (!elements.has(selector)) elements.set(selector, element());
      return elements.get(selector);
    },
    querySelectorAll: () => [],
    addEventListener: (type, fn) => handlerMap.set(`document:${type}`, fn),
    createElement: () => element(),
    dispatchEvent: () => true,
  };
  globalThis.CSS = { escape: value => String(value) };
  globalThis.fetch = async () => ({ json: async () => [] });
  return { elements, handlerMap };
};

const dayNames = html => [...html.matchAll(/<span class="planner-day-name">([^<]+)<\/span>/g)].map(match => match[1]);
const dayIds = html => [...html.matchAll(/id="day-([^"]+)"/g)].map(match => match[1]);

test("planner opens on a sliding today window even on a Sunday with a stale stored week", async () => {
  const storage = createStorage({ "cookigram:meal-planning-week:v1": "2026-09-14" });
  useMockDate(SUNDAY);
  const { elements, handlerMap } = setupDom(storage);
  try {
    await import("../static/meal-planner/planner-app.js");
    await new Promise(resolve => setImmediate(resolve));
    const html = elements.get("#planner-week").innerHTML;
    assert.deepEqual(dayNames(html), ["Dimanche", "Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi"]);
    assert.deepEqual(dayIds(html)[0], "2026-09-20");
    assert.deepEqual(dayIds(html)[6], "2026-09-26");
    assert.match(html, /id="day-2026-09-20"/);
    assert.doesNotMatch(html, /2026-09-14/);
    assert.equal((html.match(/planner-today/g) || []).length, 1);

    const clickToday = handlerMap.get("[data-week-today]");
    const clickNext = handlerMap.get("[data-week-next]");
    assert.equal(typeof clickNext, "function");
    clickNext();
    const moved = dayIds(elements.get("#planner-week").innerHTML);
    assert.deepEqual(moved[0], "2026-09-27");
    assert.equal(typeof clickToday, "function");
    clickToday();
    const back = dayIds(elements.get("#planner-week").innerHTML);
    assert.deepEqual(back[0], "2026-09-20");
    assert.deepEqual(back[6], "2026-09-26");
  } finally {
    restoreDate();
    delete globalThis.window;
    delete globalThis.document;
    delete globalThis.localStorage;
    delete globalThis.CSS;
    delete globalThis.fetch;
  }
});

test("planner shows the empty state only while Ma sélection is empty", async () => {
  const selectionKey = "cookigram:recipe-selection";
  const storage = createStorage();
  useMockDate(SUNDAY);
  const { elements, handlerMap } = setupDom(storage);
  try {
    await import("../static/meal-planner/planner-app.js?empty-state-test");
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(elements.get("#planner-empty").hidden, false);
    assert.equal(elements.get("#planner-content").hidden, true);

    // Re-render as after returning from the catalogue with a selected recipe.
    const selection = JSON.stringify([{ slug: "fixture-recipe", title: "Recette témoin" }]);
    storage.setItem(selectionKey, selection);
    const clickToday = handlerMap.get("[data-week-today]");
    clickToday();
    assert.equal(elements.get("#planner-empty").hidden, true);
    assert.equal(elements.get("#planner-content").hidden, false);
    assert.match(elements.get("#planner-selection").innerHTML, /Recette témoin/);
    assert.equal(storage.getItem(selectionKey), selection);

    // Re-render again with no selected recipes. The empty path is available.
    storage.setItem(selectionKey, "[]");
    clickToday();
    assert.equal(elements.get("#planner-empty").hidden, false);
    assert.equal(elements.get("#planner-content").hidden, true);
    assert.equal(storage.getItem(selectionKey), "[]");
  } finally {
    restoreDate();
    delete globalThis.window;
    delete globalThis.document;
    delete globalThis.localStorage;
    delete globalThis.CSS;
    delete globalThis.fetch;
  }
});

test("decorative calendar has local French dates and Monday-first rows in all 12 months", () => {
  const fixtures = [
    ["JANVIER", 31, 3, 5], ["FÉVRIER", 28, 6, 5], ["MARS", 31, 6, 6],
    ["AVRIL", 30, 2, 5], ["MAI", 31, 4, 5], ["JUIN", 30, 0, 5],
    ["JUILLET", 31, 2, 5], ["AOÛT", 31, 5, 6], ["SEPTEMBRE", 30, 1, 5],
    ["OCTOBRE", 31, 3, 5], ["NOVEMBRE", 30, 6, 6], ["DÉCEMBRE", 31, 1, 5],
  ];
  for (const [month, [label, count, leading, weeks]] of fixtures.entries()) {
    const actual = calendarMonthLayout(new RealDate(2026, month, 20, 12));
    assert.deepEqual([actual.month, actual.count, actual.leading, actual.weeks], [label, count, leading, weeks]);
    assert.deepEqual(actual.dates.map(date => date.day), Array.from({ length: count }, (_, i) => i + 1));
    for (const [i, date] of actual.dates.entries()) {
      assert.equal(date.column, (leading + i) % 7);
      assert.equal(date.row, Math.floor((leading + i) / 7));
      assert.ok(date.y > 164 && date.y < 309);
    }
    assert.equal((actual.rows.match(/M85 /g) || []).length, weeks - 1);
  }
  assert.equal(calendarMonthLayout(new RealDate(2027, 1, 15, 12)).weeks, 4);
  assert.equal(calendarMonthLayout(new RealDate(2024, 1, 15, 12)).count, 29);
  assert.equal(calendarMonthLayout(new RealDate(2000, 1, 15, 12)).count, 29);
  assert.equal(calendarMonthLayout(new RealDate(2100, 1, 15, 12)).count, 28);
});

test("decorative calendar uses local date rather than UTC at month/year boundary", () => {
  const savedTz = process.env.TZ;
  try {
    process.env.TZ = "Europe/Paris";
    const december = calendarMonthLayout(new RealDate("2026-12-31T22:59:59Z"));
    const january = calendarMonthLayout(new RealDate("2026-12-31T23:00:00Z"));
    assert.deepEqual([december.month, december.year], ["DÉCEMBRE", 2026]);
    assert.deepEqual([january.month, january.year, january.leading], ["JANVIER", 2027, 4]);
    process.env.TZ = "America/Los_Angeles";
    const localDecember = calendarMonthLayout(new RealDate("2027-01-01T04:30:00Z"));
    assert.deepEqual([localDecember.month, localDecember.year], ["DÉCEMBRE", 2026]);
  } finally { process.env.TZ = savedTz; }
});

test("calendar rendering replaces a previous month's dates without touching old shell", () => {
  assert.equal(renderEmptyCalendar(null), false);
  assert.equal(renderEmptyCalendar({ querySelector: () => null }), false);
  const month = { textContent: "CALENDRIER" };
  const lines = { d: "", setAttribute(name, value) { assert.equal(name, "d"); this.d = value; } };
  const dates = { children: [], replaceChildren(fragment) { this.children = fragment.children; } };
  const elements = new Map([
    ["[data-calendar-month]", month], ["[data-calendar-rows]", lines], ["[data-calendar-dates]", dates],
  ]);
  const svg = {
    querySelector: selector => elements.get(selector) || null,
    ownerDocument: {
      createDocumentFragment: () => ({children: [], appendChild(el) { this.children.push(el); }}),
      createElementNS: (ns, tag) => {
        assert.equal(ns, "http://www.w3.org/2000/svg"); assert.equal(tag, "text");
        return {attrs: {}, textContent: "", setAttribute(key, value) { this.attrs[key] = value; }};
      },
    },
  };
  assert.equal(renderEmptyCalendar(svg, new RealDate(2026, 11, 31, 23, 59)), true);
  assert.equal(month.textContent, "DÉCEMBRE");
  assert.equal(dates.children.length, 31);
  assert.equal(dates.children[0].attrs.x, 151);
  assert.equal(renderEmptyCalendar(svg, new RealDate(2027, 0, 1, 0, 1)), true);
  assert.equal(month.textContent, "JANVIER");
  assert.equal(dates.children[0].attrs.x, 285);
  assert.equal(renderEmptyCalendar(svg, new RealDate(2027, 1, 1, 12)), true);
  assert.equal(month.textContent, "FÉVRIER");
  assert.deepEqual(dates.children.map(el => el.textContent), Array.from({length: 28}, (_, i) => String(i + 1)));
  assert.equal((lines.d.match(/M85 /g) || []).length, 3);
});
