import './planner-app.js';

// Decoration is optional: an old shell or an unavailable cached module must
// never prevent the real Planner from starting.
if (document.querySelector('[data-planner-empty-calendar]')) {
  import('./planner-empty-calendar.js')
    .then(({ initialiseEmptyCalendar }) => initialiseEmptyCalendar())
    .catch(() => { /* Keep the undated calendar fallback. */ });
}
