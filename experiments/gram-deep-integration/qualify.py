"""Run the pinned upstream Gram CLI out-of-process, offline-only commands.

No AI, no database, no fixes, no write in recipes or native inputs. Reports
are local work products until explicitly reviewed. Needs public Core oracle
only for the *separate* semantic comparison, never a linked Gram dependency.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from pilot import (
    CORE,
    REV,
    VERSION,
    canonical,
    read_manifest,
    sha,
    source_bytes,
    verify,
)

BUILD_FLAGS = [
    "--skip-db",
    "--no-mass-standardization",
    "--no-yield-calculation",
    "--no-nutrition-estimation",
]


def run(cli: Path, work: Path, args: list[str], name: str) -> dict:
    home = work / "home"
    cache = work / "cache"
    home.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "XDG_CACHE_HOME": str(cache),
        "CI": "1",
        "GRAM_NO_UPDATE_CHECK": "1",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
    }
    start = time.monotonic()
    proc = subprocess.run(
        [str(cli), *args],
        cwd=work,
        env=env,
        capture_output=True,
        timeout=180,
        check=False,
    )
    elapsed = round(time.monotonic() - start, 3)
    (work / f"{name}.stdout").write_bytes(proc.stdout)
    (work / f"{name}.stderr").write_bytes(proc.stderr)
    return {
        "args": args,
        "exit": proc.returncode,
        "wall_seconds": elapsed,
        "stdout_sha256": sha(proc.stdout),
        "stderr_sha256": sha(proc.stderr),
    }


def checked(work: Path, name: str) -> dict:
    report = json.loads((work / f"{name}.stdout").read_text(encoding="utf-8"))
    if report.get("version") != 1:
        raise ValueError("unexpected upstream diagnostic report format")
    by_file = {Path(row["file"]).name: [] for row in report["files"]}
    for item in report["diagnostics"]:
        # Drop local URI and source excerpts from the compact public result.
        message = item["message"].splitlines()[0]
        record = {
            "severity": item["severity"],
            "code": item["code"],
            "line": item.get("line"),
            "message": message,
        }
        by_file[Path(item["file"]).name].append(record)
    result = {}
    for filename, rows in sorted(by_file.items()):
        errors = sum(x["severity"] == "error" for x in rows)
        warnings = sum(x["severity"] == "warning" for x in rows)
        result[filename] = {
            "errors": errors,
            "warnings": warnings,
            "strict_pass": not (errors or warnings),
            "diagnostics": rows,
        }
    return result


def launch() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--pilot-dir", type=Path, required=True)
    parser.add_argument("--gram-cli", type=Path, required=True)
    parser.add_argument(
        "--work-dir",
        type=Path,
        required=True,
        help="must be a new directory outside the catalogue",
    )
    args = parser.parse_args()
    repo, pilot, work = (
        args.repo.resolve(),
        args.pilot_dir.resolve(),
        args.work_dir.resolve(),
    )
    cli = args.gram_cli.absolute()
    if work.is_relative_to(repo):
        raise SystemExit("use isolated work directory outside catalogue")
    verify(repo, pilot)
    manifest = read_manifest(pilot)
    work.mkdir(parents=True, exist_ok=False)
    for folder in ["originals", "native", "accepted", "compiled", "scale-checks"]:
        (work / folder).mkdir()
    for rec in manifest["recipes"]:
        (work / "originals" / Path(rec["source_path"]).name).write_bytes(
            source_bytes(repo, rec["source_path"])
        )
        for method in rec["methods"]:
            name = Path(method["native_file"]).name
            shutil.copyfile(pilot / method["native_file"], work / "native" / name)
    ver = run(cli, work, ["--version"], "version")
    if ver["exit"] != 0 or (work / "version.stdout").read_text().strip() != VERSION:
        raise ValueError("upstream CLI is not pinned 1.7.2")
    raw_run = run(
        cli,
        work,
        ["check", "originals/*.gram", "--skip-db", "--format", "json"],
        "raw-check",
    )
    native_run = run(
        cli,
        work,
        ["check", "native/*.gram", "--skip-db", "--format", "json"],
        "native-check",
    )
    strict_run = run(
        cli,
        work,
        ["check", "native/*.gram", "--skip-db", "--strict", "--format", "json"],
        "native-strict-check",
    )
    raw, native, strict = (
        checked(work, x) for x in ("raw-check", "native-check", "native-strict-check")
    )
    for name, result in native.items():
        if not result["errors"]:
            shutil.copyfile(work / "native" / name, work / "accepted" / name)
    build_run = run(
        cli,
        work,
        ["build", "accepted/*.gram", *BUILD_FLAGS, "--output", "compiled"],
        "native-build",
    )
    expected = {
        Path(name).with_suffix(".json").name
        for name, v in native.items()
        if not v["errors"]
    }
    actual = {f.name for f in (work / "compiled").glob("*.json")}
    if actual != expected or build_run["exit"] != 0:
        raise ValueError(f"compiled set mismatch. Expected {expected}, got {actual}")
    for path in (work / "compiled").glob("*.json"):
        obj = json.loads(path.read_text())
        if obj.get("generator") != "@gram-lang/kitchen@1.7.2":
            raise ValueError("unexpected upstream generator")
    scale_runs = {}
    targets = {
        "poulet-lentilles-moutarde.gram": [
            ("2", "0.4"),
            ("8", "1.6"),
            ("10-outside", "2"),
        ],
        "roti-de-porc-sauce-echalote--thermomix-varoma.gram": [("8-disabled", "2")],
    }
    for filename, points in targets.items():
        if native[filename]["errors"]:
            scale_runs[filename] = {"skipped": "native parse error; never bypass"}
            continue
        scale_runs[filename] = {}
        for label, factor in points:
            folder = f"scale-checks/{Path(filename).stem}-{label}"
            (work / folder).mkdir()
            scale_runs[filename][label] = run(
                cli,
                work,
                [
                    "build",
                    f"accepted/{filename}",
                    *BUILD_FLAGS,
                    "--scale",
                    factor,
                    "--output",
                    folder,
                ],
                f"scale-{Path(filename).stem}-{label}",
            )
    repeat = {}
    first = "poulet-lentilles-moutarde.gram"
    if not native[first]["errors"]:
        (work / "repeat").mkdir()
        repeat["run"] = run(
            cli,
            work,
            ["build", f"accepted/{first}", *BUILD_FLAGS, "--output", "repeat"],
            "repeat",
        )
        fn = Path(first).with_suffix(".json").name
        repeat["same_bytes"] = (work / "repeat" / fn).read_bytes() == (
            work / "compiled" / fn
        ).read_bytes()
    result = {
        "source_revision": REV,
        "core_revision": CORE,
        "upstream": VERSION,
        "verification": verify(repo, pilot),
        "runs": {
            "version": ver,
            "raw": raw_run,
            "native": native_run,
            "strict": strict_run,
            "build": build_run,
        },
        "raw": raw,
        "native": native,
        "strict_report": strict,
        "native_builds": sorted(actual),
        "compiled_bytes": sum(
            f.stat().st_size for f in (work / "compiled").glob("*.json")
        ),
        "scales": scale_runs,
        "repeat": repeat,
        "activation_eligible": False,
    }
    (work / "qualify.json").write_text(canonical(result), encoding="utf-8")
    for label, data in [("raw", raw), ("native", native)]:
        print(
            label,
            {
                "files": len(data),
                "error_files": sum(v["errors"] > 0 for v in data.values()),
                "errors": sum(v["errors"] for v in data.values()),
                "warning_files": sum(v["warnings"] > 0 for v in data.values()),
                "warnings": sum(v["warnings"] for v in data.values()),
                "strict_pass": sum(v["strict_pass"] for v in data.values()),
            },
        )
        print(
            "codes",
            dict(
                collections.Counter(
                    d["code"] for v in data.values() for d in v["diagnostics"]
                )
            ),
        )
    print(
        "compiled",
        len(actual),
        "repeat",
        repeat.get("same_bytes"),
        "runtime",
        {k: v["wall_seconds"] for k, v in result["runs"].items()},
    )


if __name__ == "__main__":
    launch()
