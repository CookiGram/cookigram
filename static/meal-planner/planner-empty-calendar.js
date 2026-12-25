// Presentation only. This decorative calendar is not the Planner week,
// never contains meal placements, and never reads or writes selection/state.
const COLUMN_CENTRES = [106, 151, 195, 240, 285, 329, 374];
const GRID_TOP = 164;
const GRID_HEIGHT = 145;
const SVG_NS = "http://www.w3.org/2000/svg";

export function calendarMonthLayout(now = new Date()) {
  // Date-only operations are deliberately local. Noon avoids an offset
  // transition at midnight, and no UTC ISO date parsing is involved.
  const first = new Date(now);
  first.setHours(12, 0, 0, 0);
  first.setDate(1);
  const last = new Date(first);
  last.setMonth(first.getMonth() + 1, 0);
  const leading = (first.getDay() + 6) % 7; // Monday = zero.
  const count = last.getDate();
  const weeks = Math.ceil((leading + count) / 7);
  const rowHeight = GRID_HEIGHT / weeks;
  const month = new Intl.DateTimeFormat("fr-FR", { month: "long" })
    .format(first).toLocaleUpperCase("fr-FR");
  const dates = Array.from({ length: count }, (_, i) => {
    const cell = leading + i;
    const column = cell % 7;
    const row = Math.floor(cell / 7);
    return { day: i + 1, column, row, x: COLUMN_CENTRES[column],
      y: GRID_TOP + (row + .69) * rowHeight };
  });
  const rows = Array.from({ length: weeks - 1 }, (_, i) =>
    `M85 ${GRID_TOP + (i + 1) * rowHeight}h310`).join("");
  return { month, year: first.getFullYear(), leading, count, weeks, dates, rows };
}

export function renderEmptyCalendar(svg, now = new Date()) {
  if (!svg) return false;
  const month = svg.querySelector("[data-calendar-month]");
  const rows = svg.querySelector("[data-calendar-rows]");
  const dates = svg.querySelector("[data-calendar-dates]");
  if (!month || !rows || !dates) return false;
  const layout = calendarMonthLayout(now);
  const fragment = svg.ownerDocument.createDocumentFragment();
  for (const date of layout.dates) {
    const text = svg.ownerDocument.createElementNS(SVG_NS, "text");
    text.setAttribute("x", date.x);
    text.setAttribute("y", date.y);
    text.textContent = String(date.day);
    fragment.appendChild(text);
  }
  month.textContent = layout.month;
  rows.setAttribute("d", layout.rows);
  dates.replaceChildren(fragment);
  return true;
}

export function initialiseEmptyCalendar() {
  const svg = document.querySelector("[data-planner-empty-calendar]");
  if (!svg) return;
  let wake;
  const refresh = () => {
    window.clearTimeout(wake);
    const now = new Date();
    if (!renderEmptyCalendar(svg, now)) return;
    // A long-open or suspended PWA must not retain last month's decoration.
    // Wake at the next local midnight; cap at 24h even on a DST fall-back day.
    const next = new Date(now);
    next.setDate(next.getDate() + 1);
    next.setHours(0, 0, 0, 100);
    wake = window.setTimeout(refresh, Math.max(1000, Math.min(86400000, next - now)));
  };
  refresh();
  window.addEventListener("pageshow", refresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
}
