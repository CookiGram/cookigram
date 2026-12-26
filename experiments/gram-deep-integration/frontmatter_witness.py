"""Negative witness: the exact CLI 1.7.2 silently flattens nested metadata.

Only throwaway copies of one verified native sample are altered; no file in
the catalogue, sidecar or production output changes. This intentionally calls
the raw CLI, not the policy admission wrapper, to show upstream behavior.
"""

import argparse
import json
from pathlib import Path

from pilot import REV, VERSION, canonical, sha, verify
from qualify import BUILD_FLAGS, checked, run

NATIVE = "native/poulet-lentilles-moutarde.gram"


def witness(repo: Path, pilot: Path, cli: Path, work: Path) -> dict:
    verify(repo, pilot)
    if work.is_relative_to(repo):
        raise ValueError("use new directory outside catalogue")
    work.mkdir(parents=True, exist_ok=False)
    source = pilot / NATIVE
    original = source.read_bytes()
    marker = b"\n---\n\n##"
    assert original.count(marker) == 1
    nested_block = (
        "\ncookigram_constraints:\n"
        "  enabled: true\n"
        "  base: 5\n"
        "  min: 2\n"
        "  max: 8\n"
        "  step: 1\n"
        "  version: 1"
    )
    collision_block = (
        nested_block + "\n  title: SYNTHETIC COLLISION\n  portions: 99\n  language: en"
    )
    cases = {"normal": "", "nested": nested_block, "collision": collision_block}
    results = {}
    for case, block in cases.items():
        target = work / case
        target.mkdir()
        data = original.replace(marker, block.encode("utf-8") + marker)
        path = target / source.name
        path.write_bytes(data)
        version = run(cli, target, ["--version"], "version")
        assert (
            version["exit"] == 0
            and (target / "version.stdout").read_text().strip() == VERSION
        )
        check = run(
            cli,
            target,
            ["check", path.name, "--skip-db", "--strict", "--format", "json"],
            "strict",
        )
        report = checked(target, "strict")[path.name]
        (target / "compiled").mkdir()
        build = run(
            cli,
            target,
            ["build", path.name, *BUILD_FLAGS, "--output", "compiled"],
            "build",
        )
        files = list((target / "compiled").glob("*.json"))
        assert len(files) == 1
        compiled = json.loads(files[0].read_text())
        metadata = compiled["meta"]
        selected = {
            k: metadata[k]
            for k in (
                "title",
                "portions",
                "language",
                "cookigram_constraints",
                "enabled",
                "base",
                "min",
                "max",
                "step",
                "version",
            )
            if k in metadata
        }
        results[case] = {
            "input_sha256": sha(data),
            "strict_check_exit": check["exit"],
            "diagnostics": report,
            "build_exit": build["exit"],
            "compiled_title": compiled["title"],
            "metadata_keys": list(metadata),
            "selected_metadata": selected,
            "compiled_sha256": sha(files[0].read_bytes()),
        }
    assert source.read_bytes() == original
    assert all(
        r["strict_check_exit"] == r["build_exit"] == 0
        and r["diagnostics"]["strict_pass"]
        for r in results.values()
    )
    normal = results["normal"]["selected_metadata"]
    nested = results["nested"]["selected_metadata"]
    collision = results["collision"]["selected_metadata"]
    assert normal["portions"] == "5" and normal["language"] == "fr"
    assert all(nested[k] == normal[k] for k in ("title", "portions", "language"))
    assert (
        nested["cookigram_constraints"] == ""
        and nested["enabled"] == "true"
        and nested["base"] == "5"
        and nested["min"] == "2"
        and nested["max"] == "8"
        and nested["step"] == "1"
        and nested["version"] == "1"
    )
    assert (
        collision["title"] == "SYNTHETIC COLLISION"
        and collision["portions"] == "99"
        and collision["language"] == "en"
    )
    return {
        "schema": "cookigram.gram-frontmatter-negative-witness.v1",
        "source_revision": REV,
        "upstream_version": VERSION,
        "upstream_doc_commit": "b00cb812fced7059bdb57f46c25e78673c30a4ce",
        "upstream_doc_paths": [
            "packages/docs/src/content/docs/docs/reference/syntax/document-structure.mdx:19",
            "packages/docs/src/content/docs/docs/reference/api/warnings.mdx:298",
        ],
        "docs_behavior": "Nested/indented lines are documented as unread frontmatter (whole block), not supported.",
        "measured_behavior": "Indented key/value map silently flattened. Collision overwrites real title, portions and language. Strict and build passed without warnings.",
        "source_preserved_sha256": sha(original),
        "native_source_unchanged": True,
        "cases": results,
        "activation_eligible": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--pilot-dir", type=Path, required=True)
    parser.add_argument("--gram-cli", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    result = witness(
        args.repo.resolve(),
        args.pilot_dir.resolve(),
        args.gram_cli.absolute(),
        args.work_dir.resolve(),
    )
    (args.work_dir / "frontmatter-evidence.json").write_text(
        canonical(result), encoding="utf-8"
    )
    print(result["measured_behavior"])


if __name__ == "__main__":
    main()
