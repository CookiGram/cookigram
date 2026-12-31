"""Golden pilot checks; no Gram installation or Core dependency required."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pilot import REV, materialize, native_unit, parse_blocks, sha, source_bytes, verify

PILOT = Path(__file__).resolve().parent
REPO = PILOT.parents[1]


class PilotTests(unittest.TestCase):
    def test_exact_native_timer_range_not_prose_or_two_timers(self):
        projected, changes = native_unit("Cuire ~{20 à 25 min}, puis ~{7 à 10 min}.")
        self.assertEqual(projected, "Cuire ~{20-25 min}, puis ~{7-10 min}.")
        self.assertEqual(len(changes), 2)
        source = "Fouetter ~{4 min} à ~{5 min}, attendre selon le goût."
        self.assertEqual(native_unit(source), (source, []))

    def test_quantity_notes_optional_and_decimal(self):
        projected, changes = native_unit(
            "Verser @eau{1,2 l, quantité indicative} et @carottes{2 pièces, facultatives}."
        )
        self.assertEqual(
            projected,
            "Verser @eau{1,2 l}(quantité indicative) et @?carottes{2 pièces}(facultatives).",
        )
        self.assertEqual(changes[0]["amount_after"], "1,2 l")
        self.assertTrue(changes[1]["explicit_optional"])

    def test_count_plus_mass_and_compound_are_not_hidden(self):
        for text in [
            "Disposer @cuisses de poulet{4 pièces, 800 g, coupées en hauts de cuisse et pilons}.",
            "Assaisonner avec @sucre{1 c. à soupe + 1 3/4 c. à café}.",
            "Rectifier @sel{selon le goût}.",
        ]:
            self.assertEqual(native_unit(text), (text, []))

    def test_temperature_qualifier_preserved_without_varoma_mapping(self):
        projected, changes = native_unit("Vérifier ^{71 C à cœur} ; cuisson ^{Varoma}.")
        self.assertEqual(projected, "Vérifier ^{71 C}(à cœur) ; cuisson ^{Varoma}.")
        self.assertEqual(len(changes), 1)

    def test_variant_and_parallel_ids_and_order(self):
        base, _ = parse_blocks(
            "[initial | Préparer]\n- Mélanger.\n[final | Cuire]\n|| sauce | Mélanger sauce : Remuer.\n- Cuire.",
            "fixture",
        )
        methods = materialize(
            base,
            {
                "variants": [
                    {"id": "method-a", "default": True},
                    {
                        "id": "method-b",
                        "steps": {
                            "replace": {"initial": "[alt | Autre début]\n- Préparer."},
                            "after": {"final": "[serve | Service]\n- Servir."},
                        },
                    },
                ]
            },
        )
        self.assertEqual([x[0] for x in methods], ["method-a", "method-b"])
        self.assertEqual([x["id"] for x in methods[1][3]], ["alt", "final", "serve"])
        self.assertEqual(methods[0][3][1]["units"][0]["parallel_id"], "sauce")
        self.assertEqual(methods[0][3][1]["units"][0]["kind"], "parallel")
        with self.assertRaises(ValueError):
            materialize(
                base,
                {"variants": [{"id": "method-c", "steps": {"remove": ["unknown"]}}]},
            )

    def test_exact_12_originals_14_projections(self):
        result = verify(REPO, PILOT)
        self.assertEqual(result["originals_recovered_byte_exact"], 12)
        self.assertEqual(result["native_methods_verified"], 14)
        self.assertFalse(result["roundtrip_from_compiled_output"])
        self.assertFalse(result["activation_eligible"])
        manifest = json.loads((PILOT / "manifest.json").read_text())
        self.assertEqual(manifest["source_content_sha"], REV)
        for record in manifest["recipes"]:
            self.assertEqual(
                sha(source_bytes(REPO, record["source_path"])), record["source_sha256"]
            )

    def test_tampered_native_receipt_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            shutil.copyfile(PILOT / "manifest.json", path / "manifest.json")
            shutil.copytree(PILOT / "receipts", path / "receipts")
            shutil.copytree(PILOT / "native", path / "native")
            f = next((path / "native").glob("*.gram"))
            before = f.read_bytes()
            f.write_bytes(before + b"\n")
            with self.assertRaises(ValueError):
                verify(REPO, path)
            f.write_bytes(before)
            f = next((path / "receipts").glob("*.json"))
            f.write_bytes(f.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                verify(REPO, path)


if __name__ == "__main__":
    unittest.main()
