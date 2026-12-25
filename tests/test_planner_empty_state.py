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

    def test_empty_state_explains_selection_and_has_one_native_cta(self):
        self.assertEqual(len(self.fragment.tags("a")), 1, "Empty state needs one link to Recettes")
        tag, attrs = self.fragment.elements[0]
        self.assertEqual(tag, "section")
        self.assertIn("hidden", attrs)
        heading, = self.fragment.tags("h2")
        self.assertEqual(attrs.get("aria-labelledby"), heading.get("id"))
        link, = self.fragment.tags("a")
        self.assertEqual(link.get("href"), "../")
        self.assertNotIn("target", link)
        self.assertNotIn("tabindex", link)
        self.assertNotIn("role", link)
        self.assertIn("planner-empty-cta", link.get("class", "").split())
        self.assertEqual(self.fragment.text, [
            "Aucune recette à planifier",
            "Ajoutez des recettes à Ma sélection, puis revenez les répartir dans votre semaine.",
            "Choisir des recettes",
        ])
        self.assertEqual(self.html.count('class="btn planner-empty-cta"'), 1)

    def test_link_preserves_root_and_subpath_deployments(self):
        self.assertEqual(len(self.fragment.tags("a")), 1, "Empty state needs one link to Recettes")
        link, = self.fragment.tags("a")
        for route, expected in [
            ("https://example.test/meal-planner/", "https://example.test/"),
            ("https://example.test/cookigram/meal-planner/", "https://example.test/cookigram/"),
        ]:
            self.assertEqual(urljoin(route, link["href"]), expected)

    def test_decorative_image_follows_link_and_has_empty_alt(self):
        image, = self.fragment.tags("img")
        self.assertEqual(image.get("src"), "../assets/illustrations/empty-fridge.webp")
        self.assertEqual(image.get("alt"), "")
        tags = [tag for tag, _ in self.fragment.elements]
        self.assertLess(tags.index("a"), tags.index("img"))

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
