"""Static empty-state contract for the integrated Ma sélection/Courses surface."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parents[1]
SURFACE = ROOT / "static" / "selection"


class EmptyState(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.depth = 0
        self.elements = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-selection-empty" in attrs:
            self.active = True
        if not self.active:
            return
        self.elements.append((tag, attrs))
        if tag not in {"img", "br", "input", "hr", "link", "meta"}:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.active and tag not in {"img", "br", "input", "hr", "link", "meta"}:
            self.depth -= 1
            if self.depth == 0:
                self.active = False

    def handle_data(self, data):
        if self.active and data.strip():
            self.text.append(data.strip())

    def tags(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]


class SelectionEmptyStateTests(unittest.TestCase):
    def setUp(self):
        self.html = (SURFACE / "index.html").read_text(encoding="utf-8")
        self.css = (SURFACE / "style.css").read_text(encoding="utf-8")
        self.js = (SURFACE / "selection-app.js").read_text(encoding="utf-8")
        self.empty = EmptyState()
        self.empty.feed(self.html)

    def test_only_initial_visibility_changes_original_fridge(self):
        tag, attrs = self.empty.elements[0]
        self.assertEqual(tag, "p")
        self.assertIn("hidden", attrs)
        image, = self.empty.tags("img")
        self.assertEqual(image, {
            "src": "../assets/illustrations/empty-fridge.webp",
            "alt": "Réfrigérateur vide",
            "loading": "lazy",
        })
        self.assertEqual(self.empty.text, [])
        for tag in ("a", "button", "svg", "text", "input"):
            self.assertFalse(self.empty.tags(tag))

    def test_empty_marker_is_existing_selection_state_not_availability(self):
        self.assertIn("empty.hidden = items.length > 0;", self.js)
        self.assertIn("shoppingSection.hidden = getRecipeSelection().length === 0;", self.js)
        self.assertIn("data-selection-shopping hidden", self.html)
        self.assertRegex(self.css, r"\.selection-empty-state\[hidden\],\s*"
                                  r"\.selection-page:has\(\[data-selection-shopping\]:not\(\[hidden\]\)\) "
                                  r"\[data-selection-empty\]\s*\{\s*display:\s*none;")
        # A stale empty marker after a cross-tab change cannot activate the
        # pointer if the actual shopping section is visible.
        target = ('body:has(.selection-page [data-selection-empty]:not([hidden]) ~ '
                  '[data-selection-shopping][hidden]) .product-nav > .product-nav-link[href="../"]')
        nav = re.search(re.escape(target) + r"\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(nav)
        self.assertIn("position: relative;", nav.group(1))
        pointer = re.search(re.escape(target) + r"::after\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(pointer)
        self.assertIn("pointer-events: none;", pointer.group(1))
        self.assertIn("left: 50%;", pointer.group(1))
        self.assertIn("31 9", pointer.group(1))
        focus = re.search(re.escape(target) + r":focus-visible\s*\{([^}]+)\}", self.css)
        self.assertIsNotNone(focus)
        self.assertIn("outline: 3px solid var(--ink);", focus.group(1))
        self.assertIn("outline-offset: 3px;", focus.group(1))

    def test_original_image_dimensions_and_margins_and_no_motion_added(self):
        self.assertIn(".selection-empty-state{display:grid;place-items:center;margin:32px 0}", self.css)
        self.assertIn(".selection-empty-state img{display:block;width:min(100%,520px);height:auto}", self.css)
        self.assertIn("/* Keep the original fridge and layout.", self.css)
        end = self.css.split("/* Keep the original fridge and layout.", 1)[1]
        self.assertNotRegex(end, r"(?:animation|transition):")


if __name__ == "__main__":
    unittest.main()
