"""Static contract for the direct Planner's empty state."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
from urllib.parse import urljoin

ROOT = Path(__file__).parents[1]
SURFACE = ROOT / "static" / "meal-planner"


class EmptyFragment(HTMLParser):
    """Collect just the empty-state subtree, without depending on a browser."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__()
        self.active = False
        self.depth = 0
        self.elements = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id") == "planner-empty":
            self.active = True
        if not self.active:
            return
        self.elements.append((tag, attrs))
        if tag not in self.VOID:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.active and tag not in self.VOID:
            self.depth -= 1
            if self.depth == 0:
                self.active = False

    def handle_data(self, data):
        if self.active and data.strip():
            self.text.append(data.strip())

    def tags(self, name):
        return [attrs for tag, attrs in self.elements if tag == name]


class PlannerEmptyStateTests(unittest.TestCase):
    def setUp(self):
        self.html = (SURFACE / "index.html").read_text(encoding="utf-8")
        self.css = (SURFACE / "direct-planner.css").read_text(encoding="utf-8")
        self.fragment = EmptyFragment()
        self.fragment.feed(self.html)

    def test_explanation_screen_reader_only_and_no_duplicate_control(self):
        tag, attrs = self.fragment.elements[0]
        self.assertEqual(tag, "section")
        self.assertIn("hidden", attrs)
        heading, = self.fragment.tags("h2")
        description, = self.fragment.tags("p")
        self.assertTrue(heading.get("id"))
        self.assertTrue(description.get("id"))
        self.assertEqual(attrs.get("aria-labelledby"), heading.get("id"))
        self.assertEqual(attrs.get("aria-describedby"), description.get("id"))
        for item in (heading, description):
            self.assertIn("sr-only", item.get("class", "").split())
            self.assertNotIn("hidden", item)
            self.assertNotEqual(item.get("aria-hidden"), "true")
        self.assertEqual(self.fragment.text[:2], [
            "Aucune recette à planifier",
            "Ajoutez des recettes à Ma sélection, puis revenez les répartir dans votre semaine.",
        ])
        self.assertFalse(self.fragment.tags("a"))
        self.assertFalse(self.fragment.tags("button"))
        sr_only = (SURFACE / "style.css").read_text(encoding="utf-8")
        self.assertRegex(sr_only, r"\.sr-only\{[^}]*position:absolute[^}]*clip:rect\(0,0,0,0\)")

    def test_illustration_is_a_decorative_empty_paper_calendar(self):
        svg, = self.fragment.tags("svg")
        self.assertEqual(svg.get("class"), "planner-empty-calendar")
        self.assertEqual(svg.get("aria-hidden"), "true")
        self.assertEqual(svg.get("focusable"), "false")
        self.assertNotIn("tabindex", svg)
        self.assertFalse(self.fragment.tags("img"))
        self.assertFalse(self.fragment.tags("title"))
        self.assertNotIn("empty-fridge", self.html)
        # With an older shell or missing optional module, the picture must
        # not fabricate an out-of-date month or dates.
        self.assertIn("data-planner-empty-calendar", svg)
        self.assertEqual(self.fragment.text[2:], ["CALENDRIER", *"LMMJVSD"])
        labels = self.fragment.tags("text")
        self.assertEqual(len(labels), 8)
        self.assertIn("data-calendar-month", labels[0])
        self.assertEqual(sum("data-calendar-dates" in g for g in self.fragment.tags("g")), 1)
        self.assertEqual(sum("data-calendar-rows" in path for path in self.fragment.tags("path")), 1)

    def test_month_decoration_does_not_block_the_planner(self):
        app = (SURFACE / "app.js").read_text(encoding="utf-8")
        visual = (SURFACE / "planner-empty-calendar.js").read_text(encoding="utf-8")
        self.assertIn("import './planner-app.js';", app)
        self.assertIn("import('./planner-empty-calendar.js')", app)
        self.assertIn(".catch(", app)
        self.assertNotIn("localStorage", visual)
        self.assertNotIn("fetch(", visual)

    def test_arrow_points_at_true_navigation_only_while_empty(self):
        target = 'body:has(#planner-empty:not([hidden])) .product-nav > .product-nav-link[href="../"]'
        nav = re.search(re.escape(target) + r"\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(nav)
        self.assertRegex(nav.group(1), r"position:\s*relative;")
        pointer = re.search(re.escape(target) + r"::after\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(pointer)
        self.assertRegex(pointer.group(1), r'content:\s*"";')
        self.assertRegex(pointer.group(1), r"position:\s*absolute;")
        self.assertRegex(pointer.group(1), r"left:\s*50%;")
        self.assertRegex(pointer.group(1), r"pointer-events:\s*none;")
        self.assertIn("31 9", pointer.group(1))  # tip at x centre
        self.assertNotIn("planner-empty-cta", self.html)
        for route, expected in [
            ("https://example.test/meal-planner/", "https://example.test/"),
            ("https://example.test/cookigram/meal-planner/", "https://example.test/cookigram/"),
        ]:
            self.assertEqual(urljoin(route, "../"), expected)

    def test_calendar_retains_responsive_static_layout(self):
        visual = re.search(r"\.planner-empty-visual\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(visual)
        self.assertRegex(visual.group(1), r"width:\s*min\(100%,\s*520px\);")
        calendar = re.search(r"\.planner-empty-calendar\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(calendar)
        self.assertRegex(calendar.group(1), r"width:\s*100%;")
        self.assertRegex(calendar.group(1), r"height:\s*auto;")
        end_state = self.css.split("/* Empty planner:", 1)[1]
        self.assertNotRegex(end_state, r"(?:animation|transition):")

    def test_hidden_state_and_true_shortcut_keyboard_focus(self):
        hidden = re.search(r"\.planner-empty-state\[hidden\]\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(hidden)
        self.assertRegex(hidden.group(1), r"display:\s*none\s*;")
        target = 'body:has(#planner-empty:not([hidden])) .product-nav > .product-nav-link[href="../"]'
        focus = re.search(re.escape(target) + r":focus-visible\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(focus)
        self.assertRegex(focus.group(1), r"outline:\s*3px\s+solid\s+var\(--ink\)\s*;")


if __name__ == "__main__":
    unittest.main()
