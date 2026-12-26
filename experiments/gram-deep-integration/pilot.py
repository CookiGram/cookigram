"""Deterministic, non-activatable native Gram authoring pilot.

Reads only the exact public Git revision. Does not call Gram, alter recipes/,
or claim an inverse import. Original bytes are recoverable from the pinned
Git object; no full raw-source duplication is published in the receipts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Any

import yaml

REV = "35573b48e14bb79eecb74c3002720a0fcf7107b2"
CORE = "f86c6a197cb1450dcd26f971e67475ff33b476ce"
VERSION = "1.7.2"
HELP_PATH = "pilot/step-enrichment/v0/pilot-541.yaml"
SAMPLES = {
    "poulet-lentilles-moutarde": "daily family recipe, 2–8, French timer/quantity ranges, indicative water, per-piece note",
    "roti-de-porc-sauce-echalote": "single declared Thermomix method, stable IDs, Varoma and core-temperature qualifier",
    "poulet-basquaise": "Thermomix/cocotte replacements, fixed steps, meal role, quantity with count and weight",
    "sauce-mayonnaise": "two methods with replacements/insertion and equipment override, scaling step 2",
    "risotto-champignons-thermomix": "TM31/Varoma vs other models, alternatives, explicitly disabled scaling",
    "air-fryer-ailes-poulet-croustillantes": "simple equipment and timed recipe, historical min/max scaling",
    "sheet-pan-poulet-citron-haricots-verts": "oven, two portions of same oil total, range counts, preparation notes",
    "pulled-pork-fume-au-chene": "BBQ, fuel metadata, two exact mixed-unit sums and no invented duration",
    "croquettes-de-poissons": "Thermomix/poêle, enabled scaling without explicit bounds",
    "overnight-oats-pomme-cannelle-chia": "long resting time, optional garnish, 1–4 and per-bocal note",
    "salade-de-lentilles": "declared parallel operation and stable parallel ID; no inference of scheduling",
    "sauce-bolognaise-rapide": "exact opt-in #541 help receipt tied to source digest and step ID",
}

ACTION = re.compile(r"^\[([^]]+)\]\s*(.*)$")
BULLET = re.compile(r"^[-*]\s+(.+)$")
PARALLEL = re.compile(
    r"^\|\|\s*(?:(?P<id>[a-z0-9][a-z0-9-]*)\s*\|\s*)?(?P<label>[^:]+):\s*(?P<body>.+)$"
)
ING = re.compile(r"@(?P<name>[^@{}#~^\n]+)\{(?P<quantity>[^{}\n]*)\}")
EQ = re.compile(r"#(?P<name>[^#{}@~^\n]+)\{(?P<quantity>[^{}\n]*)\}")
TIMER = re.compile(r"~(?P<mark>_[\w-]*|[\w-]+)?\{(?P<duration>[^{}\n]*)\}")
TEMP = re.compile(r"\^\{(?P<value>[^{}\n]*)\}")
NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+[¼½¾⅓⅔⅛⅜⅝⅞]|\d+(?:[.,]\d+)?|[¼½¾⅓⅔⅛⅜⅝⅞])"
RANGE = re.compile(rf"^(?P<lo>{NUM})\s+[àa]\s+(?P<hi>{NUM})(?=\s|$)")
PREP = re.compile(r",\s+(?=[^\W\d_])", re.UNICODE)
OPTIONAL = re.compile(r"\bfacultati(?:f|fs|ve|ves)\b", re.IGNORECASE)
NUM_START = re.compile(rf"^{NUM}(?=\s|$|[-–])")
TEMP_TARGET = re.compile(
    r"^(?P<amount>\d+(?:[.,]\d+)?\s*(?:°\s*)?[CF])\s+(?P<note>à cœur)$"
)


def sha(data: bytes | str) -> str:
    return hashlib.sha256(
        data.encode("utf-8") if isinstance(data, str) else data
    ).hexdigest()


def git_blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repo), *args])


def source_bytes(repo: Path, path: str) -> bytes:
    raw = git(repo, "show", f"{REV}:{path}")
    if git(repo, "rev-parse", f"{REV}:{path}").decode().strip() != git_blob(raw):
        raise ValueError(f"Git blob mismatch: {path}")
    return raw


def canonical(obj: Any) -> str:
    # Date values are represented by strings in receipts; exact lexical YAML
    # remains available by source hash/blob. Never round-trip YAML through JSON.
    return (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, default=str)
        + "\n"
    )


def slug(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", normalized.casefold()).strip("-") or "step"


def split_source(raw: bytes) -> tuple[dict, str, str, int]:
    text = raw.decode("utf-8")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError("frontmatter missing")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("frontmatter not closed")
    frontmatter = "".join(lines[1:end])
    metadata = yaml.safe_load(frontmatter)
    if not isinstance(metadata, dict) or not isinstance(metadata.get("title"), str):
        raise TypeError("invalid title/metadata")
    if type(metadata.get("portions")) is not int or metadata["portions"] < 1:
        raise ValueError("invalid portions")
    return metadata, frontmatter, "".join(lines[end + 1 :]), end + 2


def parse_blocks(
    body: str, origin: str, first_line: int = 1
) -> tuple[list[dict], list[dict]]:
    steps: list[dict] = []
    skipped: list[dict] = []
    current = None
    for line_no, raw in enumerate(body.splitlines(), first_line):
        line = raw.strip()
        where = {"origin": origin, "line": line_no}
        match = ACTION.match(line)
        if match:
            name, inline = match.groups()
            if "|" in name:
                step_id, action = [x.strip() for x in name.split("|", 1)]
            else:
                action, step_id = name.strip(), slug(name.strip())
            if not action or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", step_id):
                raise ValueError(f"bad step id: {where}")
            current = {"id": step_id, "action": action, "origin": where, "units": []}
            steps.append(current)
            if inline:
                current["units"].append({"kind": "inline", "raw": inline, **where})
            continue
        if not line:
            continue
        if current is None or line.startswith("#"):
            skipped.append(
                {**where, "source_line_sha256": sha(raw), "kind": "heading-or-prelude"}
            )
            continue
        parallel = PARALLEL.match(line)
        bullet = BULLET.match(line)
        if parallel:
            label = parallel["label"].strip()
            current["units"].append(
                {
                    "kind": "parallel",
                    "raw": parallel["body"],
                    "parallel_id": parallel["id"] or slug(label),
                    "label": label,
                    **where,
                }
            )
        elif bullet:
            current["units"].append(
                {"kind": "substep", "raw": bullet[1].strip(), **where}
            )
        else:
            current["units"].append({"kind": "body", "raw": line, **where})
    ids = [step["id"] for step in steps]
    if not ids or len(ids) != len(set(ids)) or any(not step["units"] for step in steps):
        raise ValueError(f"empty or duplicate action: {origin}")
    return steps, skipped


def materialize(
    base: list[dict], metadata: dict
) -> list[tuple[str, bool, dict, list[dict], list[dict]]]:
    declarations = metadata.get("variants") or []
    if not declarations:
        return [("default", True, {}, base, [])]
    ids = [x["id"] for x in declarations]
    if len(set(ids)) != len(ids) or any(
        not re.fullmatch(r"[a-z0-9][a-z0-9-]*", x) for x in ids
    ):
        raise ValueError("invalid variant id")
    defaults = [x["id"] for x in declarations if x.get("default")]
    if len(defaults) > 1:
        raise ValueError("multiple defaults")
    default = defaults[0] if defaults else ids[0]
    methods = []
    base_ids = {step["id"] for step in base}
    for declaration in declarations:
        vid = declaration["id"]
        patch = declaration.get("steps") or {}
        if set(patch) - {"remove", "replace", "before", "after"}:
            raise ValueError(f"unknown variant step patch: {vid}")
        referenced = set(patch.get("remove", []))
        for key in ("replace", "before", "after"):
            referenced.update((patch.get(key) or {}).keys())
        if not referenced <= base_ids:
            raise ValueError(f"variant references unknown macro: {vid}")
        skipped = []

        def fragments(
            kind: str,
            step_id: str,
            *,
            patch: dict = patch,
            vid: str = vid,
            skipped: list[dict] = skipped,
        ) -> list[dict]:
            values = (patch.get(kind) or {}).get(step_id, [])
            if isinstance(values, str):
                values = [values]
            result = []
            for n, value in enumerate(values):
                parsed, ignored = parse_blocks(
                    str(value), f"variants.{vid}.steps.{kind}.{step_id}[{n}]", 1
                )
                result.extend(parsed)
                skipped.extend(ignored)
            if kind == "replace" and values and len(result) != 1:
                raise ValueError("replacement must resolve exactly one macro")
            return result

        resolved = []
        for step in base:
            sid = step["id"]
            resolved.extend(fragments("before", sid))
            if sid not in patch.get("remove", []):
                replacement = fragments("replace", sid)
                resolved.extend(replacement or [step])
            resolved.extend(fragments("after", sid))
        if len({s["id"] for s in resolved}) != len(resolved):
            raise ValueError(f"duplicate resolved ID: {vid}")
        methods.append((vid, vid == default, declaration, resolved, skipped))
    return methods


def normalise_range(raw: str) -> str:
    m = RANGE.match(raw)
    if not m:
        return raw
    return m["lo"] + "-" + m["hi"] + raw[m.end() :]


def native_unit(text: str) -> tuple[str, list[dict]]:
    """Only explicit lexical equivalents. Unknowns stay in source notation."""
    changes: list[dict] = []

    def transform(m: re.Match[str]) -> str:
        name, raw = m["name"].strip(), m["quantity"].strip()
        amount, note = raw, None
        split = PREP.search(raw)
        if split:
            prefix, suffix = raw[: split.start()].strip(), raw[split.end() :].strip()
            # A count+mass pair, e.g. "4 pièces, 800 g", is not a preparation
            # note; do not make a parser error disappear by lifting that pair.
            if (
                NUM_START.match(prefix)
                and "+" not in prefix
                and ";" not in prefix
                and not re.search(r",(?!\d)", prefix)
                and suffix
                and not any(c in suffix for c in "(){}@#~^|<>")
            ):
                amount, note = prefix, suffix
        ranged = normalise_range(amount)
        optional = bool(note and OPTIONAL.search(note))
        after = "@" + ("?" if optional else "") + name + "{" + ranged + "}"
        if note is not None:
            after += "(" + note + ")"
        # Preserve whitespace/raw tokens verbatim unless a recognized rule applies.
        if note is None and ranged == amount:
            return m[0]
        changes.append(
            {
                "kind": "ingredient-note/range",
                "before": m[0],
                "after": after,
                "amount_before": amount,
                "amount_after": ranged,
                "note": note,
                "explicit_optional": optional,
            }
        )
        return after

    result = ING.sub(transform, text)

    def convert_timer(m: re.Match[str]) -> str:
        raw = m["duration"]
        converted = normalise_range(raw)
        # Exact two bounds sharing one explicit time unit. Do not repair
        # two separate timers joined by prose, nor infer passive track/role.
        if converted == raw or not re.fullmatch(
            rf"{NUM}-{NUM}\s*(?:h|min|m|sec|s)", converted
        ):
            return m[0]
        after = "~" + (m["mark"] or "") + "{" + converted + "}"
        changes.append(
            {
                "kind": "explicit-timer-range",
                "before": m[0],
                "after": after,
                "note": "endpoints preserved; compiled nominal and schedule may differ from Core countdown",
            }
        )
        return after

    result = TIMER.sub(convert_timer, result)

    def convert_temp(m: re.Match[str]) -> str:
        raw = m["value"]
        match = TEMP_TARGET.fullmatch(raw.strip())
        if not match:
            return m[0]
        after = "^{" + match["amount"] + "}(" + match["note"] + ")"
        changes.append(
            {
                "kind": "explicit-temperature-qualifier",
                "before": m[0],
                "after": after,
                "note": "qualifier retained visibly; no temperature or appliance setting changed",
            }
        )
        return after

    result = TEMP.sub(convert_temp, result)
    return result, changes


def help_receipt(
    repo: Path, recipe_slug: str, source_hash: str, methods: list[tuple]
) -> dict | None:
    raw = source_bytes(repo, HELP_PATH)
    meta = yaml.safe_load(raw)
    records = [r for r in meta.get("recipes", []) if r.get("recipe_id") == recipe_slug]
    if not records:
        return None
    if len(records) != 1:
        raise ValueError("ambiguous help record")
    record = records[0]
    views = {m[0]: [s["id"] for s in m[3]] for m in methods}
    refs = []
    matched = record.get("source_recipe_sha256") == source_hash
    for item in record.get("enrichments", []):
        ref = item["step_ref"].split(":", 2)
        valid = (
            ref[0] == "macro"
            and item["variant_id"] in views
            and item.get("instruction") is None
        )
        target = ref[-1]
        ids = views.get(item["variant_id"], [])
        if len(ref) == 3:
            valid = (
                valid
                and ref[1].isdigit()
                and 0 <= int(ref[1]) - 1 < len(ids)
                and ids[int(ref[1]) - 1] == target
            )
        else:
            valid = valid and target in ids
        refs.append(
            {
                "variant_id": item["variant_id"],
                "step_ref": item["step_ref"],
                "mapped_id": target,
                "exact_id_match": bool(valid),
                "help_fields": [k for k in ("why", "how") if item.get(k)],
                "review_status": item.get("review_status"),
            }
        )
    return {
        "source_path": HELP_PATH,
        "blob": git_blob(raw),
        "sha256": sha(raw),
        "source_recipe_sha_matches": matched,
        "refs": refs,
        "transferred_to_native_instructions": False,
        "native_activation": False,
        "status": "receipt-only; original product opt-in and source hash required",
    }


def project_recipe(repo: Path, name: str) -> tuple[dict, dict[str, str]]:
    path = f"recipes/{name}.gram"
    raw = source_bytes(repo, path)
    metadata, frontmatter, body, first = split_source(raw)
    base, skipped = parse_blocks(body, path, first)
    methods = materialize(base, metadata)
    receipt: dict[str, Any] = {
        "recipe_id": name,
        "source_path": path,
        "source_revision": REV,
        "source_blob": git_blob(raw),
        "source_sha256": sha(raw),
        "frontmatter_sha256": sha(frontmatter),
        "body_sha256": sha(body),
        "metadata_keys": sorted(metadata),
        "original_bytes": len(raw),
        "source_author": metadata.get("author"),
        "source_as_recorded": metadata.get("source"),
        "scaling_source": metadata.get("scaling"),
        "appliances_source": metadata.get("appliances"),
        "source_appliances": metadata.get("source_appliances"),
        "required_equipment": metadata.get("required_equipment"),
        "fuel_requirements": metadata.get("fuel_requirements"),
        "context_fields_preserved_by_original_ref": [
            k
            for k in (
                "nutrition_profile",
                "meal",
                "flavors",
                "conservation",
                "image",
                "image_credit",
                "image_generation",
                "date_published",
                "date_modified",
                "spiciness",
            )
            if k in metadata
        ],
        "ignored_prelude_receipts": skipped,
        "blocked_activation": True,
        "methods": [],
        "help_receipt": help_receipt(repo, name, sha(raw), methods),
    }
    texts: dict[str, str] = {}
    for vid, default, declared, steps, variant_skipped in methods:
        filename = f"{name}.gram" if vid == "default" else f"{name}--{vid}.gram"
        # Native recognized flat metadata and explicit informational source
        # identity. Nothing in these extra keys imposes CookiGram scale bounds.
        flat = {
            key: metadata[key]
            for key in ("title", "description", "author", "source", "tags", "portions")
            if key in metadata
        }
        flat["language"] = "fr"
        flat["cookigram_recipe_id"] = name
        flat["cookigram_variant_id"] = vid
        flat["cookigram_source_blob"] = git_blob(raw)
        flat["prep_time"] = declared.get("prep_time", metadata.get("prep_time", ""))
        flat["total_time"] = declared.get("total_time", metadata.get("total_time", ""))
        if vid != "default":
            flat["cookigram_method"] = declared.get("name", vid)
            flat["cookigram_method_context"] = declared.get("description", "")
        if any(isinstance(v, dict) for v in flat.values()):
            raise ValueError("nested metadata accidentally projected")
        lines = [
            "---",
            *(
                f"{k}: {json.dumps(v, ensure_ascii=False, default=str)}"
                for k, v in flat.items()
            ),
            "---",
            "",
        ]
        by_section = []
        transforms = []
        for section_index, step in enumerate(steps):
            action = step["action"]
            if "\n" in action or "->&" in action or "~{" in action:
                raise ValueError(
                    "macro header has native semantic marker; manual review required"
                )
            lines.extend([f"## {action}", ""])
            units = []
            for n, unit in enumerate(step["units"]):
                projected, changes = native_unit(unit["raw"])
                if unit["kind"] == "parallel":
                    # Preserve the exact operation label/body, not its execution
                    # dependency. Native paragraph is NOT a parallel Cook Mode job.
                    projected = "[" + unit["label"] + "] " + projected
                lines.extend([projected, ""])
                unit_receipt = {k: v for k, v in unit.items() if k != "raw"}
                unit_receipt.update(
                    {
                        "section_index": section_index,
                        "paragraph_index": n,
                        "source_unit_sha256": sha(unit["raw"]),
                        "native_unit_sha256": sha(projected),
                        "transformation_count": len(changes),
                        "ingredients": [
                            {
                                "name": t["name"].strip(),
                                "quantity": t["quantity"].strip(),
                            }
                            for t in ING.finditer(unit["raw"])
                        ],
                        "timers": [
                            t["duration"].strip() for t in TIMER.finditer(unit["raw"])
                        ],
                        "temperature": [
                            t["value"].strip() for t in TEMP.finditer(unit["raw"])
                        ],
                        "equipment": [
                            t["name"].strip() for t in EQ.finditer(unit["raw"])
                        ],
                    }
                )
                units.append(unit_receipt)
                for change in changes:
                    transforms.append(
                        {
                            "step_id": step["id"],
                            "paragraph_index": n,
                            "origin": unit["origin"],
                            "line": unit["line"],
                            **change,
                        }
                    )
            by_section.append(
                {
                    "section_index": section_index,
                    "step_id": step["id"],
                    "action": action,
                    "origin": step["origin"],
                    "units": units,
                }
            )
        text = "\n".join(lines)
        texts[filename] = text
        blockers = [
            "authoring-projection-only",
            "native-sections-do-not-preserve-interactive-checklist-state",
            "declared-appliance/physical-capacity-policy-not-native",
            "native-scaling-not-bounded-by-catalogue-policy",
            "schedule-and-timing-not-equivalent-without-qualification",
            "source-provenance-by-immutable-reference",
        ]
        if metadata.get("variants"):
            blockers.append("native-file-per-method-not-canonical-variant-selector")
        if declared.get("equipment") or declared.get("ingredients"):
            blockers.append(
                "variant-aggregate-equipment/ingredient-overlay-retained-not-reimplemented"
            )
        if any(u["kind"] == "parallel" for s in by_section for u in s["units"]):
            blockers.append(
                "parallel-operation-in-native-paragraph-has-no-proven-concurrency"
            )
        if receipt["help_receipt"]:
            blockers.append(
                "existing-aid-reference-preserved-but-not-bound-to-native-ui"
            )
        receipt["methods"].append(
            {
                "variant_id": vid,
                "variant_name": declared.get("name"),
                "variant_context_as_recorded": declared.get("description"),
                "default": default,
                "native_file": f"native/{filename}",
                "native_sha256": sha(text),
                "native_bytes": len(text.encode("utf-8")),
                "native_lines": len(text.splitlines()),
                "metadata_flat": flat,
                "prep_time": flat["prep_time"],
                "total_time": flat["total_time"],
                "appliances": declared.get("appliances", metadata.get("appliances")),
                "variant_equipment_overlay": declared.get("equipment"),
                "variant_ingredients_overlay": declared.get("ingredients"),
                "variant_step_patch_sha256": sha(
                    canonical(declared.get("steps") or {})
                ),
                "variant_skipped_receipts": variant_skipped,
                "section_mapping": by_section,
                "transforms": transforms,
                "blockers": blockers,
                "activation_eligible": False,
            }
        )
    return receipt, texts


def produce(repo: Path) -> tuple[dict, dict[str, str]]:
    manifest = {
        "schema": "cookigram.gram-native-pilot.v1",
        "source_content_sha": REV,
        "source_core_sha": CORE,
        "upstream_gram": VERSION,
        "mode": "native-authoring-experiment-not-production",
        "activation_eligible": False,
        "roundtrip": "recover original from immutable Git blob and verify projected hashes; NOT inverse compilation",
        "recipes": [],
    }
    native = {}
    for name, reason in SAMPLES.items():
        receipt, texts = project_recipe(repo, name)
        receipt["sample_reason"] = reason
        manifest["recipes"].append(receipt)
        if set(native) & set(texts):
            raise ValueError("native filename collision")
        native.update(texts)
    return manifest, native


def write_manifest(directory: Path, full: dict) -> None:
    receipts = directory / "receipts"
    receipts.mkdir(exist_ok=False)
    index = {k: v for k, v in full.items() if k != "recipes"}
    index["recipes"] = []
    for record in full["recipes"]:
        name = record["recipe_id"]
        relative = f"receipts/{name}.json"
        data = canonical(record).encode("utf-8")
        (directory / relative).write_bytes(data)
        index["recipes"].append(
            {
                "recipe_id": name,
                "source_path": record["source_path"],
                "source_sha256": record["source_sha256"],
                "receipt_path": relative,
                "receipt_sha256": sha(data),
                "native_methods": len(record["methods"]),
            }
        )
    (directory / "manifest.json").write_text(canonical(index), encoding="utf-8")


def read_manifest(directory: Path) -> dict:
    index = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    full = {k: v for k, v in index.items() if k != "recipes"}
    full["recipes"] = []
    expected_paths = set()
    for item in index["recipes"]:
        name = item["recipe_id"]
        if name not in SAMPLES or item["receipt_path"] != f"receipts/{name}.json":
            raise ValueError("unexpected receipt path")
        path = directory / item["receipt_path"]
        expected_paths.add(path.name)
        data = path.read_bytes()
        if sha(data) != item["receipt_sha256"]:
            raise ValueError("receipt digest mismatch")
        record = json.loads(data)
        if (
            record["recipe_id"] != name
            or record["source_path"] != item["source_path"]
            or record["source_sha256"] != item["source_sha256"]
            or len(record["methods"]) != item["native_methods"]
        ):
            raise ValueError("receipt index mismatch")
        full["recipes"].append(record)
    if {p.name for p in (directory / "receipts").glob("*.json")} != expected_paths:
        raise ValueError("receipt inventory mismatch")
    return full


def verify(repo: Path, directory: Path) -> dict:
    expected, texts = produce(repo)
    observed = read_manifest(directory)
    if canonical(expected) != canonical(observed):
        raise ValueError("receipt changed or source/mapping drift; refuse")
    files = {f.name for f in (directory / "native").glob("*.gram")}
    if files != set(texts):
        raise ValueError("native inventory changed; refuse")
    for filename, text in texts.items():
        if (directory / "native" / filename).read_bytes() != text.encode("utf-8"):
            raise ValueError(f"native bytes differ: {filename}")
    # Original recovery is the byte-exact Git object, independently checked
    # against every receipt. The native output is never a reconstruction source.
    for record in observed["recipes"]:
        original = source_bytes(repo, record["source_path"])
        if (
            sha(original) != record["source_sha256"]
            or git_blob(original) != record["source_blob"]
        ):
            raise ValueError("original recovery failed")
    return {
        "originals_recovered_byte_exact": len(SAMPLES),
        "native_methods_verified": len(texts),
        "roundtrip_from_compiled_output": False,
        "activation_eligible": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["project", "verify"])
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[2]
    )
    parser.add_argument(
        "--directory", type=Path, default=Path(__file__).resolve().parent
    )
    args = parser.parse_args()
    if args.command == "project":
        if any(
            (args.directory / name).exists()
            for name in ("manifest.json", "native", "receipts")
        ):
            raise SystemExit("output exists; use fresh directory or verify")
        manifest, texts = produce(args.repo)
        (args.directory / "native").mkdir(parents=True, exist_ok=False)
        for filename, text in texts.items():
            (args.directory / "native" / filename).write_bytes(text.encode("utf-8"))
        write_manifest(args.directory, manifest)
    print(canonical(verify(args.repo, args.directory)), end="")


if __name__ == "__main__":
    main()
