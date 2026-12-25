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

    def test_text_is_screen_reader_only_and_cta_has_accessible_name(self):
        self.assertEqual(len(self.fragment.tags("a")), 1, "Empty state needs one link to Recettes")
        tag, attrs = self.fragment.elements[0]
        self.assertEqual(tag, "section")
        self.assertIn("hidden", attrs)
        heading, = self.fragment.tags("h2")
        description, = self.fragment.tags("p")
        self.assertEqual(attrs.get("aria-labelledby"), heading.get("id"))
        self.assertEqual(attrs.get("aria-describedby"), description.get("id"))
        for text in (heading, description):
            self.assertIn("sr-only", text.get("class", "").split())
            self.assertNotIn("hidden", text)
            self.assertNotEqual(text.get("aria-hidden"), "true")
        link, = self.fragment.tags("a")
        self.assertEqual(link.get("href"), "../")
        self.assertEqual(link.get("aria-label"), "Choisir des recettes")
        self.assertNotIn("target", link)
        self.assertNotIn("tabindex", link)
        self.assertNotIn("role", link)
        self.assertIn("planner-empty-cta", link.get("class", "").split())
        self.assertEqual(self.fragment.text, [
            "Aucune recette à planifier",
            "Ajoutez des recettes à Ma sélection, puis revenez les répartir dans votre semaine.",
        ])
        self.assertEqual(self.html.count('class="btn planner-empty-cta"'), 1)
        self.assertFalse(self.fragment.tags("button"))
        sr_only = (SURFACE / "style.css").read_text(encoding="utf-8")
        self.assertRegex(sr_only, r"\.sr-only\{[^}]*position:absolute[^}]*clip:rect\(0,0,0,0\)")

    def test_link_preserves_root_and_subpath_deployments(self):
        self.assertEqual(len(self.fragment.tags("a")), 1, "Empty state needs one link to Recettes")
        link, = self.fragment.tags("a")
        for route, expected in [
            ("https://example.test/meal-planner/", "https://example.test/"),
            ("https://example.test/cookigram/meal-planner/", "https://example.test/cookigram/"),
        ]:
            self.assertEqual(urljoin(route, link["href"]), expected)

    def test_empty_calendar_arrow_and_book_are_decorative(self):
        svgs = self.fragment.tags("svg")
        self.assertEqual([svg.get("class") for svg in svgs], [
            "planner-empty-arrow", "planner-empty-book", "planner-empty-calendar",
        ])
        for svg in svgs:
            self.assertEqual(svg.get("aria-hidden"), "true")
            self.assertEqual(svg.get("focusable"), "false")
            self.assertNotIn("tabindex", svg)
        self.assertFalse(self.fragment.tags("img"))
        self.assertFalse(self.fragment.tags("text"))
        self.assertFalse(self.fragment.tags("title"))
        self.assertNotIn("empty-fridge", self.html)
        # Keep the actual arrow and book link together in document flow.
        guide = re.search(
            r'<div class="planner-empty-guide">\s*<svg[^>]*planner-empty-arrow.+?</svg>'
            r'\s*<a[^>]*planner-empty-cta.+?<svg[^>]*planner-empty-book.+?</svg>\s*</a>\s*</div>',
            self.html, re.S,
        )
        self.assertIsNotNone(guide)

    def test_arrow_and_calendar_use_responsive_static_layout(self):
        visual = re.search(r"\.planner-empty-visual\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(visual)
        self.assertRegex(visual.group(1), r"width:\s*min\(100%,\s*520px\);")
        guide = re.search(r"\.planner-empty-guide\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(guide)
        self.assertRegex(guide.group(1), r"display:\s*flex;")
        self.assertRegex(guide.group(1), r"justify-self:\s*end;")
        self.assertNotIn("position:", guide.group(1))
        calendar = re.search(r"\.planner-empty-calendar\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(calendar)
        self.assertRegex(calendar.group(1), r"width:\s*100%;")
        self.assertRegex(calendar.group(1), r"height:\s*auto;")
        # No movement is introduced, including with reduced-motion preference.
        end_state = self.css.split("/* Empty planner:", 1)[1]
        self.assertNotRegex(end_state, r"(?:animation|transition|transform):")

    def test_hidden_state_touch_target_and_keyboard_focus_are_styled(self):
        hidden = re.search(r"\.planner-empty-state\[hidden\]\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(hidden)
        self.assertRegex(hidden.group(1), r"display:\s*none\s*;")
        button = re.search(r"\.planner-empty-state \.planner-empty-cta\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(button)
        for property in ("min-height", "min-width"):
            self.assertRegex(button.group(1), rf"{property}:\s*44px\s*;")
        focus = re.search(r"\.planner-empty-state \.planner-empty-cta:focus-visible\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(focus)
        self.assertRegex(focus.group(1), r"outline:\s*3px\s+solid\s+var\(--ink\)\s*;")


if __name__ == "__main__":
    unittest.main()
