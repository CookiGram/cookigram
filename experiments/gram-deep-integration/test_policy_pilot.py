"""Golden tests of isolated metadata validation and exact countdown semantics."""

import copy
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from policy_pilot import (
    CONSTRAINTS_FILE,
    Rejected,
    admit,
    constraint_fields,
    derive,
    evaluate_request,
    no_duplicate_keys,
    select,
    timer_view,
    verified_constraints,
)

PILOT = Path(__file__).resolve().parent
REPO = PILOT.parents[1]
CHICKEN = "poulet-lentilles-moutarde"


def token(lo: int, hi: int | None = None, unit: str = "min") -> dict:
    q = {"type": "single", "value": lo}
    nominal = lo
    if hi is not None:
        nominal = (lo + hi) / 2
        q = {"type": "range", "value": nominal, "range": {"min": lo, "max": hi}}
    return {
        "type": "timer",
        "raw": f"{lo}-{hi} {unit}" if hi else f"{lo} {unit}",
        "quantity": q,
        "unit": unit,
        "minutes": nominal / 60 if unit == "s" else nominal,
    }


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = verified_constraints(REPO, PILOT)
        cls.recipes = cls.policy["recipes"]

    def reject(self, code, callback, *args):
        with self.assertRaises(Rejected) as cm:
            callback(*args)
        self.assertEqual(cm.exception.code, code)

    def test_poulet_exact_bounds(self):
        row = self.recipes[CHICKEN]
        self.assertEqual(
            [row[k] for k in ("enabled", "base", "min", "max", "step")],
            [True, 5, 2, 8, 1],
        )
        self.assertEqual(admit(row, 2), Decimal("0.4"))
        self.assertEqual(admit(row, 8), Decimal("1.6"))
        self.reject("outside-bounds", admit, row, 10)
        self.reject("outside-bounds", admit, row, 1)

    def test_invalid_target_types(self):
        for value in (True, False, 2.0, "2", None, 0, -1):
            with self.subTest(value=value):
                self.reject("invalid-portions", admit, self.recipes[CHICKEN], value)

    def test_disabled_all_base_only(self):
        rows = [r for r in self.recipes.values() if not r["enabled"]]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(admit(row, row["base"]), Decimal(1))
            self.reject("scaling-disabled", admit, row, 8 if row["base"] != 8 else 4)

    def test_unspecified_bounds_not_core_default(self):
        row = self.recipes["croquettes-de-poissons"]
        self.assertTrue(row["enabled"])
        self.assertEqual((row["min"], row["max"]), (None, None))
        self.assertEqual(admit(row, 4), Decimal(1))
        self.reject("missing-explicit-bounds", admit, row, 5)

    def test_explicit_legacy_bounds(self):
        row = self.recipes["air-fryer-ailes-poulet-croustillantes"]
        self.assertEqual((row["min"], row["max"]), (2, 6))
        self.assertEqual(row["bound_source"]["max"], "max")
        self.assertEqual(admit(row, 6), Decimal("1.5"))
        self.reject("outside-bounds", admit, row, 7)

    def test_step_is_anchored_to_base_and_shared_across_methods(self):
        row = self.recipes["sauce-mayonnaise"]
        self.assertEqual(
            [m["variant_id"] for m in row["methods"]], ["thermomix", "mixeur-plongeant"]
        )
        for method in row["methods"]:
            self.reject(
                "off-step",
                select,
                self.policy,
                "sauce-mayonnaise",
                method["variant_id"],
                3,
            )
            self.assertEqual(
                select(self.policy, "sauce-mayonnaise", method["variant_id"], 8)[2],
                Decimal(2),
            )
        synthetic = constraint_fields(
            5, {"min_portions": 2, "max_portions": 8, "step": 2}
        )
        self.assertEqual(admit(synthetic, 3), Decimal("0.6"))
        self.reject("off-step", admit, synthetic, 2)

    def test_conflicting_invalid_metadata(self):
        for raw in (
            {"enabled": "false"},
            {"max_portions": True},
            {"step": 0},
            {"min": 6},
            {"enabled": False},
        ):
            self.reject("invalid-metadata", constraint_fields, 4, raw)
        self.reject(
            "conflicting-bounds", constraint_fields, 4, {"max": 8, "max_portions": 12}
        )
        self.reject(
            "unsupported-scaling-metadata", constraint_fields, 4, {"maximum": 8}
        )
        self.reject(
            "invalid-metadata", no_duplicate_keys, [("version", 1), ("version", 2)]
        )

    def test_unknown_recipe_and_method(self):
        self.reject("unknown-recipe", select, self.policy, "unknown", "default", 4)
        self.reject("unknown-method", select, self.policy, CHICKEN, "unknown", 4)

    def test_invalid_request_never_invokes_cli_or_writes(self):
        runner = Mock(side_effect=AssertionError("must not invoke Gram"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "must-not-exist"
            rows = [
                evaluate_request(
                    self.policy,
                    {},
                    REPO,
                    PILOT,
                    path,
                    Path("not-a-cli"),
                    CHICKEN,
                    "default",
                    10,
                    runner=runner,
                ),
                evaluate_request(
                    self.policy,
                    {},
                    REPO,
                    PILOT,
                    path,
                    Path("not-a-cli"),
                    "roti-de-porc-sauce-echalote",
                    "thermomix-varoma",
                    8,
                    runner=runner,
                ),
                evaluate_request(
                    self.policy,
                    {},
                    REPO,
                    PILOT,
                    path,
                    Path("not-a-cli"),
                    "sauce-mayonnaise",
                    "mixeur-plongeant",
                    3,
                    runner=runner,
                ),
            ]
            self.assertEqual(
                [x["code"] for x in rows],
                ["outside-bounds", "scaling-disabled", "off-step"],
            )
            self.assertTrue(
                all(
                    x["status"] == "pre-cli-rejected" and not x["gram_calls"]
                    for x in rows
                )
            )
            self.assertFalse(path.exists())
        runner.assert_not_called()

    def test_policy_tamper_refused(self):
        original = derive(REPO, PILOT)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            forged = copy.deepcopy(original)
            forged["recipes"][CHICKEN]["max"] = 10
            (directory / CONSTRAINTS_FILE).write_text(json.dumps(forged))
            with patch("policy_pilot.derive", return_value=original):
                self.reject("policy-drift", verified_constraints, REPO, directory)
            forged = copy.deepcopy(original)
            forged["version"] = 2
            (directory / CONSTRAINTS_FILE).write_text(json.dumps(forged))
            with patch("policy_pilot.derive", return_value=original):
                self.reject("policy-drift", verified_constraints, REPO, directory)

    def test_timer_range_max_not_average_no_mutation(self):
        native = token(20, 25)
        before = copy.deepcopy(native)
        view = timer_view("20 à 25 min", native, 1500)
        self.assertEqual(
            (
                view["min_seconds"],
                view["max_seconds"],
                view["countdown_seconds"],
                view["native_nominal_seconds"],
            ),
            (1200, 1500, 1500, 1350),
        )
        self.assertTrue(view["range_preserved"])
        self.assertEqual(native, before)
        second = timer_view("7 à 10 min", token(7, 10), 600)
        self.assertEqual(
            (second["min_seconds"], second["max_seconds"], second["countdown_seconds"]),
            (420, 600, 600),
        )

    def test_timer_single_second_float_precision(self):
        native = token(4, unit="s")
        self.assertEqual(timer_view("4 s", native, 4)["countdown_seconds"], 4)
        native = token(5, unit="s")
        self.assertEqual(timer_view("5 s", native, 5)["native_nominal_seconds"], 5)

    def test_fractional_native_nominal_does_not_change_exact_countdown(self):
        view = timer_view("1 à 2 s", token(1, 2, "s"), 2)
        self.assertEqual(view["native_nominal_seconds"], 1.5)
        self.assertEqual(
            (view["min_seconds"], view["max_seconds"], view["countdown_seconds"]),
            (1, 2, 2),
        )

    def test_timer_refuses_endpoint_drift_wrong_type_and_core_disagreement(self):
        self.reject(
            "timer-endpoint-drift", timer_view, "20 à 25 min", token(20, 24), 1500
        )
        self.reject("timer-shape-mismatch", timer_view, "20 à 25 min", token(25), 1500)
        self.reject(
            "core-countdown-mismatch", timer_view, "20 à 25 min", token(20, 25), 1350
        )
        self.reject("unsupported-timer", timer_view, "25 à 20 min", token(20, 25), 1500)

    def test_unsupported_timer_compound_refused(self):
        self.reject("unsupported-timer", timer_view, "4 min 50 s", token(4), 290)
        self.reject("unsupported-timer", timer_view, "selon le goût", token(1), 60)
        self.reject("unsupported-timer", timer_view, "0 min", token(1), 0)


if __name__ == "__main__":
    unittest.main()
