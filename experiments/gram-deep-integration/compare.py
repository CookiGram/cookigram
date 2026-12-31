"""Compare typed native Gram output against exact pinned public Core.

Read only diagnostic JSON produced by qualify.py; no external calls, no
nutrition or shopping DB import, no inference of method/capacity/safety.
Use pinned public Core builder modules only via an explicitly installed
PYTHONPATH. This is not a Core integration or inverse importer.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

from pilot import (
    CORE,
    RANGE,
    REV,
    VERSION,
    canonical,
    read_manifest,
    source_bytes,
    verify,
)

UNITS = {
    "g": ("mass g", 1),
    "kg": ("mass g", 1000),
    "mg": ("mass g", 0.001),
    "ml": ("volume ml", 1),
    "cl": ("volume ml", 10),
    "dl": ("volume ml", 100),
    "l": ("volume ml", 1000),
    "c. à soupe": ("spoon tsp", 3),
    "c. à café": ("spoon tsp", 1),
    "pièces": ("count", 1),
    "pièce": ("count", 1),
    "pcs": ("count", 1),
    "": ("count", 1),
    "gousses": ("gousse", 1),
    "gousse": ("gousse", 1),
    "feuilles": ("feuille", 1),
    "feuille": ("feuille", 1),
    "brins": ("brin", 1),
    "brin": ("brin", 1),
    "pincées": ("pincée", 1),
    "pincée": ("pincée", 1),
}
TIME_FACTOR = {"h": 3600, "min": 60, "m": 60, "s": 1, "sec": 1}


def norm(value: Any) -> str:
    return (
        unicodedata.normalize("NFC", str(value or ""))
        .casefold()
        .replace("’", "'")
        .strip()
    )


def named_qty(q: Any) -> float | None:
    if isinstance(q, dict):
        q = q.get("value")
    if isinstance(q, (int, float)) and not isinstance(q, bool) and math.isfinite(q):
        return float(q)
    return None


def number_equal(a: Any, b: Any) -> bool:
    return (
        a is not None
        and b is not None
        and math.isclose(a, b, abs_tol=1e-8, rel_tol=1e-8)
    )


def compare_amount(core_value: float | None, core_unit: str, dest: dict) -> dict:
    v = named_qty(dest.get("qty"))
    c_unit, g_unit = norm(core_unit), norm(dest.get("unit"))
    if core_value is None or v is None:
        return {
            "result": "non-comparable-unquantified",
            "core": core_value,
            "core_unit": core_unit,
            "native_nominal": v,
            "native_unit": dest.get("unit"),
        }
    c_dim, cf = UNITS.get(c_unit, (c_unit, 1))
    g_dim, gf = UNITS.get(g_unit, (g_unit, 1))
    if c_dim != g_dim:
        result = "non-comparable-unit"
    elif number_equal(core_value * cf, v * gf):
        result = "nominal-equal"
    else:
        result = "nominal-different"
    return {
        "result": result,
        "core": core_value,
        "core_unit": core_unit,
        "native_nominal": v,
        "native_unit": dest.get("unit"),
    }


def tokens_in(step: dict) -> list[dict]:
    return [t for t in step.get("content", []) if isinstance(t, dict)]


def units_in(section: dict) -> list[dict]:
    return [s for s in section["steps"] if s.get("type") == "step"]


def duration_declared(text: str) -> float | None:
    values = re.findall(r"(\d+(?:[.,]\d+)?)\s*(h|min|m|sec|s)\b", text)
    return (
        sum(float(v.replace(",", ".")) * TIME_FACTOR[u] / 60 for v, u in values)
        if values
        else None
    )


def read_compiled(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("generator") != "@gram-lang/kitchen@1.7.2":
        raise ValueError(f"unrecognized compiler output: {path.name}")
    return result


def compare(repo: Path, pilot: Path, work: Path) -> dict:
    # Core is independently supplied from the pinned public builder artifact.
    from generator.gram import parse_recipe
    from generator.nutrition.parsing import parse_quantity, parse_value_token

    verify(repo, pilot)
    manifest = read_manifest(pilot)
    run = json.loads((work / "qualify.json").read_text())
    summary = collections.Counter()
    results = []
    for receipt in manifest["recipes"]:
        path = repo / receipt["source_path"]
        original = source_bytes(repo, receipt["source_path"])
        if path.read_bytes() != original:
            raise ValueError("working source differs from pinned Git, refuse")
        recipe = parse_recipe(path, root=repo)
        variants = {x.id: x for x in recipe.variants} or {"default": recipe}
        assert set(variants) == {m["variant_id"] for m in receipt["methods"]}
        for method in receipt["methods"]:
            file = Path(method["native_file"]).name
            result = {
                "recipe_id": receipt["recipe_id"],
                "variant_id": method["variant_id"],
                "file": file,
                "parse_errors": run["native"][file]["errors"],
                "native_strict_pass": run["native"][file]["strict_pass"],
                "declared_prep": method["prep_time"],
                "declared_total": method["total_time"],
                "source_scaling": receipt["scaling_source"],
                "core_scaling": {
                    "enabled": recipe.scalable,
                    "min": recipe.min_portions,
                    "max": recipe.max_portions,
                    "step": recipe.portion_step,
                },
                "appliances_preserved_in_receipt": method["appliances"],
                "issues": [],
                "examples": [],
                "activation_eligible": False,
            }
            counters = collections.Counter()
            core_steps = variants[method["variant_id"]].steps
            expected_ids = [s["step_id"] for s in method["section_mapping"]]
            assert [s.id for s in core_steps] == expected_ids, (file, "macro ID/order")
            for s, mapping in zip(core_steps, method["section_mapping"], strict=True):
                assert s.action == mapping["action"], (file, s.id, "action")
                expected_substeps = [
                    u for u in mapping["units"] if u["kind"] == "substep"
                ]
                assert len(s.substeps) == len(expected_substeps), (
                    file,
                    s.id,
                    "substep count",
                )
                assert [
                    (u["parallel_id"], u["label"])
                    for u in mapping["units"]
                    if u["kind"] == "parallel"
                ] == [(o.id, o.label) for o in s.parallel], (file, s.id, "parallel")
                counters["core_macros_ids_verified"] += 1
                counters["core_substeps_mapped"] += len(expected_substeps)
                counters["parallel_ids_preserved_receipt"] += len(s.parallel)
            result["core_method_id_order_verified"] = True
            if result["parse_errors"]:
                result["refused_diagnostics"] = run["native"][file]["diagnostics"]
                result["issues"].append(
                    "native parse refused: preserve incompatible source"
                )
                result["counts"] = dict(counters)
                results.append(result)
                summary.update(counters)
                continue
            gram = read_compiled(
                work / "compiled" / Path(file).with_suffix(".json").name
            )
            sections = gram["sections"]
            assert len(sections) == len(core_steps), (file, "native macro sections")
            names = gram["registry"]["ingredients"]
            wares = gram["registry"]["cookware"]
            for field in (
                "title",
                "source",
                "author",
                "portions",
                "cookigram_recipe_id",
                "cookigram_variant_id",
                "cookigram_source_blob",
                "prep_time",
                "total_time",
            ):
                expected = method["metadata_flat"].get(field)
                got = gram["meta"].get(field)
                if field == "portions":
                    got = int(got)
                if expected == got:
                    counters["flat_meta_equal"] += 1
                else:
                    result["issues"].append(f"metadata different: {field}")
                    counters["flat_meta_different"] += 1
            if "cookigram_method_context" in method["metadata_flat"]:
                assert (
                    gram["meta"].get("cookigram_method_context")
                    == method["variant_context_as_recorded"]
                )
                counters["variant_context_exact"] += 1
            for index, (core_step, mapping, section) in enumerate(
                zip(core_steps, method["section_mapping"], sections, strict=True)
            ):
                assert section.get("title") == mapping["action"], (
                    file,
                    core_step.id,
                    "native section name",
                )
                paragraphs = units_in(section)
                assert len(paragraphs) == len(mapping["units"]), (
                    file,
                    core_step.id,
                    "paragraph count",
                )
                counters["native_macros_aligned"] += 1
                counters["native_paragraphs_aligned"] += len(paragraphs)
                ing_index = 0
                timer_index = 0
                temp_index = 0
                equip = []
                for paragraph_index, (unit, paragraph) in enumerate(
                    zip(mapping["units"], paragraphs, strict=True)
                ):
                    ts = tokens_in(paragraph)
                    ing = [
                        t
                        for t in ts
                        if t.get("id") in names and t.get("id") not in wares
                    ]
                    eq = [
                        t
                        for t in ts
                        if t.get("id") in wares and t.get("id") not in names
                    ]
                    timers = [t for t in ts if t.get("type") == "timer"]
                    temps = [t for t in ts if t.get("type") == "temperature"]
                    expected_names = [norm(i["name"]) for i in unit["ingredients"]]
                    actual_names = [norm(names[t["id"]]["name"]) for t in ing]
                    assert expected_names == actual_names, (
                        file,
                        core_step.id,
                        paragraph_index,
                        "ingredient occurrence",
                        expected_names,
                        actual_names,
                    )
                    counters["ingredient_occurrences_aligned"] += len(ing)
                    equip.extend(wares[t["id"]]["name"] for t in eq)
                    for item, dest in zip(unit["ingredients"], ing, strict=True):
                        orig = core_step.ingredients[ing_index]
                        ing_index += 1
                        assert item["quantity"] == orig.quantity and norm(
                            item["name"]
                        ) == norm(orig.name)
                        qty = parse_quantity(orig.quantity)
                        cmp = compare_amount(qty.value, qty.unit, dest)
                        counters["amount_" + cmp["result"]] += 1
                        if cmp["result"] != "nominal-equal":
                            result["examples"].append(
                                {
                                    "kind": "amount-" + cmp["result"],
                                    "step": core_step.id,
                                    "ingredient": orig.name,
                                    "source_quantity": orig.quantity,
                                    **cmp,
                                }
                            )
                        range_match = RANGE.match(orig.quantity)
                        if range_match:
                            r = dest.get("qty", {})
                            bounds = r.get("range", {}) if isinstance(r, dict) else {}
                            correct = number_equal(
                                parse_value_token(range_match["lo"]), bounds.get("min")
                            ) and number_equal(
                                parse_value_token(range_match["hi"]), bounds.get("max")
                            )
                            counters[
                                "ingredient_range_endpoints_equal"
                                if correct
                                else "ingredient_range_unrepresented"
                            ] += 1
                            if not correct:
                                result["issues"].append(
                                    "ingredient range not represented: " + orig.name
                                )
                        if "+" in orig.quantity:
                            parts = dest.get("parts", [])
                            result["examples"].append(
                                {
                                    "kind": "explicit-compound",
                                    "ingredient": orig.name,
                                    "source": orig.quantity,
                                    "native_parts": parts,
                                    **cmp,
                                }
                            )
                            counters[
                                "compound_parts_visible"
                                if parts
                                else "compound_parts_missing"
                            ] += 1
                        related = [
                            t
                            for t in method["transforms"]
                            if t["step_id"] == core_step.id
                            and t["paragraph_index"] == paragraph_index
                            and t["kind"] == "ingredient-note/range"
                            and orig.name.strip() in t["before"]
                        ]
                        if len(related) == 1 and related[0].get("note") is not None:
                            expected_note = related[0]["note"]
                            assert dest.get("preparation") == expected_note, (
                                file,
                                orig.name,
                                "prep note",
                            )
                            counters["lifted_notes_exact"] += 1
                            if related[0]["explicit_optional"]:
                                assert "optional" in dest.get("modifiers", []), (
                                    file,
                                    orig.name,
                                    "optional",
                                )
                                counters["explicit_optional_typed"] += 1
                    assert len(timers) == len(unit["timers"]), (
                        file,
                        core_step.id,
                        paragraph_index,
                        "timer count",
                    )
                    for raw, t in zip(unit["timers"], timers, strict=True):
                        source = core_step.timers[timer_index]
                        timer_index += 1
                        sec = named_qty(t.get("minutes"))
                        sec = sec * 60 if sec is not None else None
                        result_key = (
                            "equal"
                            if number_equal(source["seconds"], sec)
                            else "different-or-untyped"
                        )
                        counters["explicit_timer_" + result_key] += 1
                        m = RANGE.match(raw)
                        if m:
                            bounds = t.get("quantity", {}).get("range", {})
                            exact = number_equal(
                                parse_value_token(m["lo"]), bounds.get("min")
                            ) and number_equal(
                                parse_value_token(m["hi"]), bounds.get("max")
                            )
                            counters[
                                "timer_range_endpoints_equal"
                                if exact
                                else "timer_range_unrepresented"
                            ] += 1
                            task = next(
                                (
                                    x
                                    for x in gram["tasks"]["tasks"]
                                    if x.get("section") == index
                                    and x.get("step") == paragraph_index
                                    and x.get("kind") == "step"
                                ),
                                {},
                            )
                            result["examples"].append(
                                {
                                    "kind": "timer-range",
                                    "step": core_step.id,
                                    "source": raw,
                                    "core_seconds": source["seconds"],
                                    "native_minutes": t.get("minutes"),
                                    "native_range": bounds,
                                    "native_schedule_nominal_minutes": task.get(
                                        "duration", {}
                                    ).get("nominal"),
                                    "endpoint_match": exact,
                                }
                            )
                        elif result_key != "equal":
                            result["examples"].append(
                                {
                                    "kind": "timer-diff",
                                    "step": core_step.id,
                                    "source": raw,
                                    "core_seconds": source["seconds"],
                                    "native_seconds": sec,
                                }
                            )
                    assert len(temps) == len(unit["temperature"]), (
                        file,
                        core_step.id,
                        paragraph_index,
                        "temperature count",
                    )
                    for raw, t in zip(unit["temperature"], temps, strict=True):
                        assert raw == core_step.temperatures[temp_index]
                        temp_index += 1
                        m = re.match(
                            r"^(\d+(?:[.,]\d+)?)\s*(?:°\s*)?([CF])(?:\s+(.*))?$", raw
                        )
                        if m:
                            number = float(m[1].replace(",", "."))
                            celsius = number if m[2] == "C" else (number - 32) * 5 / 9
                            equal = number_equal(celsius, t.get("celsius"))
                            if m[3]:
                                equal = equal and t.get("note") == m[3]
                            counters[
                                "temperature_numeric_equal"
                                if equal
                                else "temperature_numeric_different"
                            ] += 1
                        else:
                            counters[
                                "temperature_literal_preserved"
                                if t.get("text") == raw
                                else "temperature_literal_different"
                            ] += 1
                            result["examples"].append(
                                {
                                    "kind": "temperature-literal-no-control-equivalence",
                                    "source": raw,
                                    "native_text": t.get("text"),
                                }
                            )
                assert (
                    ing_index == len(core_step.ingredients)
                    and timer_index == len(core_step.timers)
                    and temp_index == len(core_step.temperatures)
                ), (file, core_step.id, "macro counts")
                assert [norm(x) for x in core_step.equipment] == [
                    norm(x) for x in equip
                ], (file, core_step.id, "equipment order")
                counters["equipment_occurrences_aligned"] += len(equip)
            total = duration_declared(str(method["total_time"]))
            native_total = gram["metrics"]["totalTime"]
            result["schedule"] = {
                "declared_total_minutes": total,
                "native_metrics_total_minutes": native_total,
                "native_scheduler_total_minutes": gram["schedule"]["totalTime"],
                "native_active_minutes": gram["metrics"].get("activeTime"),
                "native_preparation_minutes": gram["metrics"].get("preparationTime"),
                "difference_metric_minus_declared_minutes": native_total - total
                if total is not None
                else None,
                "qualification": "different inferred model; not measured cooking duration",
            }
            if total is not None and not number_equal(total, native_total):
                counters["declared_vs_native_total_different"] += 1
            counters["compiled_metadata_and_structure_verified"] += 1
            result["counts"] = dict(counters)
            results.append(result)
            summary.update(counters)
    scales = {}
    for filename, runs in run["scales"].items():
        if "skipped" in runs:
            scales[filename] = runs
            continue
        scales[filename] = {}
        for label, info in runs.items():
            compiled = read_compiled(
                work / info["args"][-1] / Path(filename).with_suffix(".json").name
            )
            reg = compiled["registry"]["ingredients"]
            items = [
                {
                    "name": reg[t["id"]]["name"],
                    "qty": t.get("qty"),
                    "unit": t.get("unit"),
                }
                for section in compiled["sections"]
                for step in units_in(section)
                for t in tokens_in(step)
                if t.get("id") in reg
            ]
            timers = [
                {
                    "raw": t.get("raw"),
                    "minutes": t.get("minutes"),
                    "range": t.get("quantity", {}).get("range"),
                }
                for section in compiled["sections"]
                for step in units_in(section)
                for t in tokens_in(step)
                if t.get("type") == "timer"
            ]
            scales[filename][label] = {
                "portions": compiled["meta"]["portions"],
                "exit": info["exit"],
                "items": items,
                "timers": timers,
            }
    chicken = scales["poulet-lentilles-moutarde.gram"]
    for target, expected in [("2", 150), ("8", 600)]:
        row = chicken[target]
        value = next(x for x in row["items"] if x["name"] == "lentilles vertes")
        assert (
            int(row["portions"]) == int(target)
            and number_equal(named_qty(value["qty"]), expected)
            and norm(value["unit"]) == "g"
        )
    assert chicken["2"]["timers"] == chicken["8"]["timers"]
    assert int(chicken["10-outside"]["portions"]) == 10
    assert (
        int(
            scales["roti-de-porc-sauce-echalote--thermomix-varoma.gram"]["8-disabled"][
                "portions"
            ]
        )
        == 8
    )
    return {
        "source_revision": REV,
        "core_revision": CORE,
        "upstream": VERSION,
        "diagnostic_only": True,
        "activation_eligible": False,
        "counts": dict(summary),
        "methods": results,
        "scale_witness": scales,
        "limitations": [
            "nominal quantity equality is not authoring or nutritional equivalence",
            "no ingredient DB, mass/yield/nutrition, safety, variant selector or Cook Mode state qualified",
            "active/passive and default per-paragraph/mise-en-place timing differ",
            "tested scale does not qualify equipment capacity; out-of-bound acceptance proves missing gate",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--pilot-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    result = compare(
        args.repo.resolve(), args.pilot_dir.resolve(), args.work_dir.resolve()
    )
    (args.work_dir / "semantic-comparison.json").write_text(
        canonical(result), encoding="utf-8"
    )
    print(canonical(result["counts"]), end="")
    print(
        "methods",
        len(result["methods"]),
        "scaled lentils 150/600g, timers unchanged; native accepted 10 outside and 8 disabled",
    )
    for x in result["methods"]:
        print(
            x["file"],
            "refused"
            if x["parse_errors"]
            else f"{x['counts'].get('amount_nominal-equal', 0)} nominal equal / {x['counts'].get('amount_nominal-different', 0)} different / "
            f"{sum(v for k, v in x['counts'].items() if k.startswith('amount_non-comparable'))} incomparable; total {x['schedule']['native_metrics_total_minutes']:.2f} vs {x['schedule']['declared_total_minutes']}",
        )


if __name__ == "__main__":
    main()
