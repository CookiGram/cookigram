"""Experimental CookiGram-owned metadata gate around external Gram 1.7.2.

Never rewrite native sources/compiled JSON or interpret the scheduler as a
cooking duration. Run only on the immutable pilot, outside the catalogue.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

from compare import duration_declared, read_compiled, tokens_in, units_in
from pilot import (
    REV,
    VERSION,
    canonical,
    read_manifest,
    sha,
    source_bytes,
    split_source,
    verify,
)
from qualify import BUILD_FLAGS, checked, run

SCHEMA = "cookigram.recipe-constraints"
POLICY_VERSION = 1
TIMER_POLICY = "core-countdown-upper-bound-v1"
CONSTRAINTS_FILE = "recipe-constraints-v1.json"
TIME_FACTOR = {"h": 3600, "min": 60, "m": 60, "sec": 1, "s": 1}
NUMBER = r"\d+(?:[.,]\d+)?"
SOURCE_DURATION = re.compile(
    rf"^(?P<low>{NUMBER})(?:\s*(?:à|-|–)\s*(?P<high>{NUMBER}))?\s*(?P<unit>h|min|m|sec|s)$",
    re.IGNORECASE,
)


class Rejected(ValueError):
    """Fail closed at the named boundary, never coerce or silently clamp."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def positive_int(value: Any, label: str) -> int:
    if type(value) is not int or value < 1:
        raise Rejected("invalid-metadata", f"{label} must be a positive integer")
    return value


def bound(
    raw: dict, canonical_key: str, legacy_key: str
) -> tuple[int | None, str | None]:
    fields = [k for k in (canonical_key, legacy_key) if k in raw]
    values = [positive_int(raw[k], k) for k in fields]
    if len(set(values)) > 1:
        raise Rejected(
            "conflicting-bounds", f"{canonical_key} and {legacy_key} disagree"
        )
    return (values[0], "+".join(fields)) if values else (None, None)


def constraint_fields(base: int, raw: Any) -> dict:
    """Retain explicit source bounds; absence is not a capacity claim."""
    base = positive_int(base, "base")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise Rejected("invalid-metadata", "scaling must be a mapping")
    unknown = set(raw) - {
        "enabled",
        "min_portions",
        "max_portions",
        "min",
        "max",
        "step",
        "note",
        "reason",
    }
    if unknown:
        raise Rejected("unsupported-scaling-metadata", ", ".join(sorted(unknown)))
    enabled = raw.get("enabled", True)
    if type(enabled) is not bool:
        raise Rejected("invalid-metadata", "enabled must be a boolean")
    lo, lo_key = bound(raw, "min_portions", "min")
    hi, hi_key = bound(raw, "max_portions", "max")
    step = positive_int(raw.get("step", 1), "step")
    if (lo is not None and lo > base) or (hi is not None and hi < base):
        raise Rejected("invalid-metadata", "base outside declared bounds")
    if lo is not None and hi is not None and lo > hi:
        raise Rejected("invalid-metadata", "inverted bounds")
    if not enabled:
        if not isinstance(raw.get("reason"), str) or not raw["reason"].strip():
            raise Rejected("invalid-metadata", "disabled scaling needs source reason")
        mode = "base-only-disabled"
    elif lo is None or hi is None:
        mode = "base-only-missing-bounds"
    else:
        mode = "bounded"
    return {
        "enabled": enabled,
        "base": base,
        "min": lo,
        "max": hi,
        "step": step,
        "mode": mode,
        "bound_source": {
            "min": lo_key,
            "max": hi_key,
            "step": "step" if "step" in raw else "default-1",
            "enabled": "enabled" if "enabled" in raw else "default-true",
        },
        "step_anchor": "base",
    }


def derive(repo: Path, pilot: Path) -> dict:
    verify(repo, pilot)
    recipes = {}
    for rec in read_manifest(pilot)["recipes"]:
        meta, _, _, _ = split_source(source_bytes(repo, rec["source_path"]))
        if any(
            "scaling" in v or "portions" in v for v in meta.get("variants", []) or []
        ):
            raise Rejected("unsupported-variant-scaling", rec["recipe_id"])
        policy = constraint_fields(meta["portions"], meta.get("scaling"))
        policy.update(
            {
                "source_path": rec["source_path"],
                "source_sha256": rec["source_sha256"],
                "source_blob": rec["source_blob"],
                "methods": [
                    {
                        "variant_id": m["variant_id"],
                        "native_file": m["native_file"],
                        "native_sha256": m["native_sha256"],
                    }
                    for m in rec["methods"]
                ],
            }
        )
        recipes[rec["recipe_id"]] = policy
    return {
        "schema": SCHEMA,
        "version": POLICY_VERSION,
        "source_revision": REV,
        "recipes": recipes,
        "activation_eligible": False,
    }


def no_duplicate_keys(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejected("invalid-metadata", f"duplicate JSON key {key}")
        result[key] = value
    return result


def verified_constraints(repo: Path, pilot: Path) -> dict:
    expected = derive(repo, pilot)
    observed = json.loads(
        (pilot / CONSTRAINTS_FILE).read_text(encoding="utf-8"),
        object_pairs_hook=no_duplicate_keys,
    )
    if canonical(expected) != canonical(observed):
        raise Rejected(
            "policy-drift", "metadata does not match pinned source/receipt/version"
        )
    return observed


def admit(policy: dict, target: Any) -> Decimal:
    """Reject before any calls to Gram, including check/version for this request."""
    if type(target) is not int or target < 1:
        raise Rejected("invalid-portions", "target must be a positive integer")
    base = policy["base"]
    if policy["mode"] == "base-only-disabled" and target != base:
        raise Rejected("scaling-disabled", f"only base={base} is allowed")
    if policy["mode"] == "base-only-missing-bounds" and target != base:
        raise Rejected("missing-explicit-bounds", "unqualified scaling; base only")
    if policy["mode"] not in {
        "bounded",
        "base-only-disabled",
        "base-only-missing-bounds",
    }:
        raise Rejected("invalid-metadata", "unknown mode")
    if policy["mode"] == "bounded" and not policy["min"] <= target <= policy["max"]:
        raise Rejected(
            "outside-bounds",
            f"requested {target}; allowed {policy['min']}–{policy['max']}",
        )
    if (target - base) % policy["step"]:
        raise Rejected(
            "off-step",
            f"requested {target}; step {policy['step']} relative to base {base}",
        )
    return Decimal(target) / Decimal(base)


def select(
    policy: dict, recipe_id: str, variant_id: str, target: Any
) -> tuple[dict, dict, Decimal]:
    row = policy["recipes"].get(recipe_id)
    if row is None:
        raise Rejected("unknown-recipe", recipe_id)
    method = next((x for x in row["methods"] if x["variant_id"] == variant_id), None)
    if method is None:
        raise Rejected("unknown-method", variant_id)
    return row, method, admit(row, target)


def decimal(value: Any) -> Decimal:
    if type(value) not in {str, int, float}:
        raise Rejected("unsupported-timer", "not a numeric duration")
    try:
        n = Decimal(str(value).replace(",", "."))
    except ArithmeticError as e:
        raise Rejected("unsupported-timer", "invalid duration") from e
    if not n.is_finite() or n <= 0:
        raise Rejected("unsupported-timer", "duration must be finite and positive")
    return n


def seconds(value: Any, unit: str) -> int:
    factor = TIME_FACTOR.get(unit.casefold())
    if not factor:
        raise Rejected("unsupported-timer", f"unknown unit {unit}")
    result = decimal(value) * factor
    if result != result.to_integral_value():
        raise Rejected("unsupported-timer", "subsecond policy not established")
    return int(result)


def timer_view(source: str, native: dict, core_seconds: int) -> dict:
    """Separate consumer timer policy, no mutation of Gram or task metrics.

    This narrow grammar is intentional: unknown, compound, reversed and
    changed endpoints are explicit refusals, not guessed countdowns.
    """
    parsed = SOURCE_DURATION.fullmatch(source.strip())
    if not parsed:
        raise Rejected("unsupported-timer", f"unsupported source duration: {source}")
    lo = seconds(parsed["low"], parsed["unit"])
    hi = seconds(parsed["high"] or parsed["low"], parsed["unit"])
    if lo > hi:
        raise Rejected("unsupported-timer", "inverted source interval")
    quantity = native.get("quantity")
    unit = native.get("unit")
    if (
        native.get("type") != "timer"
        or not isinstance(quantity, dict)
        or not isinstance(unit, str)
    ):
        raise Rejected("timer-shape-mismatch", "missing typed timer")
    if parsed["high"] is None:
        if quantity.get("type") != "single":
            raise Rejected("timer-shape-mismatch", "expected single")
        native_lo = native_hi = seconds(quantity.get("value"), unit)
    else:
        if quantity.get("type") != "range" or not isinstance(
            quantity.get("range"), dict
        ):
            raise Rejected("timer-shape-mismatch", "expected preserved range")
        native_lo = seconds(quantity["range"].get("min"), unit)
        native_hi = seconds(quantity["range"].get("max"), unit)
    if (lo, hi) != (native_lo, native_hi):
        raise Rejected(
            "timer-endpoint-drift", f"source {lo}–{hi}; native {native_lo}–{native_hi}"
        )
    # Upstream converts integer seconds to binary floating minutes. Compare
    # their nominal with a tiny tolerance only here; source and typed range
    # endpoints above remain exact, and define the consumer countdown.
    nominal_decimal = decimal(native.get("minutes")) * 60
    rounded_nominal = nominal_decimal.to_integral_value()
    if abs(nominal_decimal - rounded_nominal) <= Decimal("0.00000001"):
        nominal_decimal = rounded_nominal
    if not lo <= nominal_decimal <= hi:
        raise Rejected("timer-nominal-mismatch", str(nominal_decimal))
    nominal = (
        int(nominal_decimal)
        if nominal_decimal == nominal_decimal.to_integral_value()
        else float(nominal_decimal)
    )
    if type(core_seconds) is not int or core_seconds != hi:
        raise Rejected("core-countdown-mismatch", f"Core={core_seconds}, upper={hi}")
    return {
        "version": TIMER_POLICY,
        "source_label": source,
        "min_seconds": lo,
        "max_seconds": hi,
        "countdown_seconds": hi,
        "native_nominal_seconds": nominal,
        "native_raw": native.get("raw"),
        "core_seconds": core_seconds,
        "range_preserved": parsed["high"] is not None,
    }


def views(compiled: dict, receipt: dict, core_steps: list) -> list:
    mapping = receipt["section_mapping"]
    sections = compiled["sections"]
    if len(mapping) != len(sections) or len(mapping) != len(core_steps):
        raise Rejected("timer-shape-mismatch", "section count")
    result = []
    for expected, section, core in zip(mapping, sections, core_steps, strict=True):
        if core.id != expected["step_id"] or section.get("title") != expected["action"]:
            raise Rejected("timer-shape-mismatch", "macro ID/order/title")
        paragraphs = units_in(section)
        if len(paragraphs) != len(expected["units"]):
            raise Rejected("timer-shape-mismatch", "paragraph count")
        ordinal = 0
        for index, (unit, para) in enumerate(
            zip(expected["units"], paragraphs, strict=True)
        ):
            tokens = [t for t in tokens_in(para) if t.get("type") == "timer"]
            if len(tokens) != len(unit["timers"]):
                raise Rejected("timer-shape-mismatch", "timer count")
            for local_index, (raw, token) in enumerate(
                zip(unit["timers"], tokens, strict=True)
            ):
                if ordinal >= len(core.timers):
                    raise Rejected("timer-shape-mismatch", "too many timers")
                row = timer_view(raw, token, core.timers[ordinal]["seconds"])
                ordinal += 1
                row.update(
                    {
                        "step_id": core.id,
                        "paragraph_index": index,
                        "timer_index": local_index,
                    }
                )
                result.append(row)
        if ordinal != len(core.timers):
            raise Rejected("timer-shape-mismatch", "lost Core timer")
    return result


def evaluate_request(
    constraints: dict,
    records: dict,
    repo: Path,
    pilot: Path,
    work: Path,
    gram: Path,
    recipe_id: str,
    variant_id: str,
    target: Any,
    runner=run,
) -> dict:
    """Actual entry point; invalid requests make zero calls to runner."""
    row = {
        "recipe": recipe_id,
        "method": variant_id,
        "target": target,
        "activation_eligible": False,
        "gram_calls": [],
    }
    try:
        policy, method, factor = select(constraints, recipe_id, variant_id, target)
        core_path = repo / policy["source_path"]
        original = source_bytes(repo, policy["source_path"])
        if (
            core_path.read_bytes() != original
            or sha(original) != policy["source_sha256"]
        ):
            raise Rejected("source-drift", "working recipe differs from pinned recipe")
        source = pilot / method["native_file"]
        if sha(source.read_bytes()) != method["native_sha256"]:
            raise Rejected("native-drift", "native content changed")
    except Rejected as e:
        return {**row, "status": "pre-cli-rejected", "code": e.code, "message": str(e)}
    # Exact preserved source, verified method and target before invoking CLI.
    work.mkdir(parents=True, exist_ok=False)
    local = work / source.name
    shutil.copyfile(source, local)
    if sha(local.read_bytes()) != method["native_sha256"]:
        raise Rejected("native-drift", "copied native bytes differ")
    info = runner(gram, work, ["--version"], "version")
    row["gram_calls"].append({"command": "version", "exit": info["exit"]})
    if info["exit"] or (work / "version.stdout").read_text().strip() != VERSION:
        return {**row, "status": "cli-refused", "code": "wrong-version"}
    info = runner(
        gram,
        work,
        ["check", local.name, "--skip-db", "--strict", "--format", "json"],
        "strict",
    )
    row["gram_calls"].append({"command": "strict-check", "exit": info["exit"]})
    diagnostic = checked(work, "strict")[local.name]
    if info["exit"] or not diagnostic["strict_pass"]:
        return {
            **row,
            "status": "cli-refused",
            "code": "native-check-refused",
            "diagnostics": diagnostic["diagnostics"],
        }
    output = work / "compiled"
    output.mkdir()
    info = runner(
        gram,
        work,
        [
            "build",
            local.name,
            *BUILD_FLAGS,
            "--scale",
            str(factor),
            "--output",
            "compiled",
        ],
        "build",
    )
    row["gram_calls"].append({"command": "build", "exit": info["exit"]})
    if info["exit"]:
        return {**row, "status": "cli-refused", "code": "native-build-refused"}
    data = read_compiled(output / local.with_suffix(".json").name)
    if Decimal(str(data["meta"]["portions"])) != Decimal(target):
        return {
            **row,
            "status": "output-rejected",
            "code": "compiled-portions-mismatch",
            "observed": data["meta"]["portions"],
        }
    if (
        data["meta"].get("cookigram_recipe_id") != recipe_id
        or data["meta"].get("cookigram_variant_id") != variant_id
        or data["meta"].get("cookigram_source_blob") != policy["source_blob"]
    ):
        return {**row, "status": "output-rejected", "code": "identity-mismatch"}
    # Independently supplied pinned public Core reference, not a local fork.
    from generator.gram import parse_recipe

    core = parse_recipe(core_path, root=repo)
    method_core = {x.id: x for x in core.variants} or {"default": core}
    method_receipt = next(
        m for m in records[recipe_id]["methods"] if m["variant_id"] == variant_id
    )
    try:
        timers = views(data, method_receipt, method_core[variant_id].steps)
    except Rejected as e:
        return {**row, "status": "output-rejected", "code": e.code, "message": str(e)}
    reg = data["registry"]["ingredients"]
    ingredients = [
        {"name": reg[t["id"]]["name"], "qty": t.get("qty"), "unit": t.get("unit")}
        for section in data["sections"]
        for paragraph in units_in(section)
        for t in tokens_in(paragraph)
        if t.get("id") in reg
    ]
    return {
        **row,
        "status": "diagnostic-built",
        "code": "policy-and-native-check-passed",
        "factor": str(factor),
        "compiled_portions": data["meta"]["portions"],
        "timers": timers,
        "ingredients": ingredients,
        "unmodified_native_metrics": data["metrics"],
        "unmodified_native_schedule_total": data["schedule"]["totalTime"],
        "source_declared_total": method_receipt["total_time"],
        "raw_compiled_sha256": sha(
            (output / local.with_suffix(".json").name).read_bytes()
        ),
    }


def qualify_policy(repo: Path, pilot: Path, work: Path, gram: Path) -> dict:
    policy = verified_constraints(repo, pilot)
    records = {row["recipe_id"]: row for row in read_manifest(pilot)["recipes"]}
    if work.is_relative_to(repo):
        raise Rejected("unsafe-output", "work directory must be outside catalogue")
    work.mkdir(parents=True, exist_ok=False)
    requests = [
        (slug, m["variant_id"], row["base"])
        for slug, row in policy["recipes"].items()
        for m in row["methods"]
    ]
    requests += [
        ("poulet-lentilles-moutarde", "default", target) for target in [2, 8, 10, 1]
    ] + [
        ("roti-de-porc-sauce-echalote", "thermomix-varoma", 8),
        ("sauce-mayonnaise", "thermomix", 3),
        ("sauce-mayonnaise", "mixeur-plongeant", 3),
        ("air-fryer-ailes-poulet-croustillantes", "default", 6),
        ("air-fryer-ailes-poulet-croustillantes", "default", 7),
        ("croquettes-de-poissons", "default", 5),
        ("overnight-oats-pomme-cannelle-chia", "default", 4),
        ("overnight-oats-pomme-cannelle-chia", "default", 5),
    ]
    start = time.monotonic()
    results = [
        evaluate_request(
            policy, records, repo, pilot, work / f"request-{index:02}", gram, *request
        )
        for index, request in enumerate(requests)
    ]
    result_index = {(r["recipe"], r["method"], r["target"]): r for r in results}
    assert len(result_index) == len(requests)
    counts = collections.Counter(row["status"] for row in results)
    assert counts == {
        "diagnostic-built": 16,
        "cli-refused": 2,
        "pre-cli-rejected": 8,
    }, counts
    assert all(
        not row["gram_calls"] for row in results if row["status"] == "pre-cli-rejected"
    )
    assert all(
        [c["command"] for c in row["gram_calls"]] == ["version", "strict-check"]
        for row in results
        if row["status"] == "cli-refused"
    )
    assert {row["recipe"] for row in results if row["status"] == "cli-refused"} == {
        "poulet-basquaise"
    }
    chicken = [
        result_index[("poulet-lentilles-moutarde", "default", p)] for p in (2, 5, 8)
    ]

    def lentils(row: dict) -> int:
        return next(
            x["qty"] for x in row["ingredients"] if x["name"] == "lentilles vertes"
        )

    assert [lentils(row) for row in chicken] == [150, 375, 600]
    assert chicken[0]["timers"] == chicken[1]["timers"] == chicken[2]["timers"]
    ranges = [t for t in chicken[0]["timers"] if t["range_preserved"]]
    assert [
        (t["min_seconds"], t["max_seconds"], t["countdown_seconds"]) for t in ranges
    ] == [(1200, 1500, 1500), (420, 600, 600)]
    base_results = [
        row
        for row in results
        if row["target"] == policy["recipes"][row["recipe"]]["base"]
        and row["status"] == "diagnostic-built"
    ]
    assert sum(len(row["timers"]) for row in base_results) == 33
    assert all(
        t["core_seconds"] == t["countdown_seconds"]
        for row in base_results
        for t in row["timers"]
    )
    # The earlier pilot diagnosed 12/12 overall timing differences.  Check
    # these same values after introducing our separate countdown view.
    original = json.loads((pilot / "evidence.json").read_text(encoding="utf-8"))
    baseline = {
        (row["recipe_id"], row["variant_id"]): row["schedule"]
        for row in original["methods"]
        if not row["parse_errors"]
    }
    duration_witness = []
    for row in base_results:
        previous = baseline[(row["recipe"], row["method"])]
        metric = row["unmodified_native_metrics"]["totalTime"]
        schedule = row["unmodified_native_schedule_total"]
        declared = duration_declared(row["source_declared_total"])
        assert metric == previous["native_metrics_total_minutes"]
        assert schedule == previous["native_scheduler_total_minutes"]
        assert declared == previous["declared_total_minutes"]
        duration_witness.append(
            {
                "recipe": row["recipe"],
                "method": row["method"],
                "declared": declared,
                "native_metrics": metric,
                "native_scheduler": schedule,
                "unchanged_from_original_experiment": True,
                "difference_remains": metric != declared,
            }
        )
    assert sum(x["difference_remains"] for x in duration_witness) == 12
    return {
        "schema": "cookigram.gram-policy-pilot.evidence.v1",
        "source_revision": REV,
        "policy_version": POLICY_VERSION,
        "timer_policy": TIMER_POLICY,
        "upstream": VERSION,
        "activation_eligible": False,
        "requests": results,
        "status_counts": counts,
        "base_methods_built": len(base_results),
        "duration_witness": duration_witness,
        "duration_differences_remain": 12,
        "base_timers_equal_core_countdown": 33,
        "range_endpoints_preserved": 2,
        "observed_wall_seconds": round(time.monotonic() - start, 3),
        "limitations": [
            "policy approves diagnostic input only, not recipe capacity or semantic equivalence",
            "no timer UI or state integration",
            "native metrics/schedule not rewritten",
            "no inferred bounds, compound quantities untouched, basquaise still refused",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["derive", "verify", "qualify"])
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--pilot-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--gram-cli", type=Path)
    args = parser.parse_args()
    repo, pilot = args.repo.resolve(), args.pilot_dir.resolve()
    if args.command == "derive":
        print(canonical(derive(repo, pilot)), end="")
    elif args.command == "verify":
        rows = verified_constraints(repo, pilot)["recipes"]
        print("verified", len(rows), "recipe constraints")
    else:
        if args.work_dir is None or args.gram_cli is None:
            parser.error("qualify requires --work-dir and --gram-cli")
        result = qualify_policy(
            repo, pilot, args.work_dir.resolve(), args.gram_cli.absolute()
        )
        (args.work_dir / "policy-evidence.json").write_text(
            canonical(result), encoding="utf-8"
        )
        print(
            result["status_counts"],
            result["base_timers_equal_core_countdown"],
            result["observed_wall_seconds"],
        )


if __name__ == "__main__":
    main()
