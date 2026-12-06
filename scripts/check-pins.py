#!/usr/bin/env python3
"""Check immutable references used by public validation and publication.

The checker intentionally validates provenance metadata only.  Recipe parsing
belongs to ``cookigram-contract`` and the private Core, so this script does
not duplicate either parser.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml


SHA_RE = re.compile(r"^[0-9a-f]{40}$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
CONTRACT_REPO = "https://github.com/PierreCsn/cookigram-contract.git"
CORE_REPO = "git@github.com:CookiGram/cookigram-core.git"
WORKFLOWS = (Path(".github/workflows/ci.yml"), Path(".github/workflows/pages.yml"))
BUILDER_CONFIG = Path(".builder.json")


@dataclass
class Finding:
    code: str
    status: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class Report:
    status: str
    exit_code: int
    pins: dict[str, str | None]
    findings: list[Finding]

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["findings"] = [asdict(item) for item in self.findings]
        return result


Runner = Callable[..., subprocess.CompletedProcess[str]]


def _run(*args: str, cwd: Path | None = None, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=check)


def _read_pin(root: Path, name: str, findings: list[Finding]) -> str | None:
    path = root / ".core-version"
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        findings.append(Finding("missing-core-pin", "error", f"Impossible de lire {path}: {exc}"))
        return None
    if not SHA_RE.fullmatch(value):
        findings.append(Finding("invalid-core-sha", "error", f"{path} ne contient pas un SHA Git de 40 caractères."))
        return None
    return value


def _workflow_data(root: Path, findings: list[Finding]) -> dict[Path, dict[str, Any]]:
    data: dict[Path, dict[str, Any]] = {}
    for relative in WORKFLOWS:
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
            document = yaml.compose(text)
            visited: set[int] = set()

            def reject_duplicate_keys(node: Any) -> None:
                if id(node) in visited:
                    return
                visited.add(id(node))
                if isinstance(node, yaml.MappingNode):
                    keys: set[tuple[str, str]] = set()
                    for key_node, value_node in node.value:
                        identity = (key_node.tag, key_node.value) if isinstance(key_node, yaml.ScalarNode) else (key_node.tag, repr(key_node))
                        if identity in keys:
                            raise ValueError(f"clé YAML dupliquée: {identity[1]}")
                        keys.add(identity)
                        reject_duplicate_keys(key_node)
                        reject_duplicate_keys(value_node)
                elif isinstance(node, yaml.SequenceNode):
                    for child in node.value:
                        reject_duplicate_keys(child)

            if document is not None:
                reject_duplicate_keys(document)
            loaded = yaml.safe_load(text)
        except (OSError, yaml.YAMLError, ValueError) as exc:
            findings.append(Finding("invalid-workflow", "error", f"{relative}: {exc}"))
            continue
        if not isinstance(loaded, dict):
            findings.append(Finding("invalid-workflow", "error", f"{relative} ne contient pas un mapping YAML."))
            continue
        data[relative] = loaded
    return data


ACTION_PIN_RE = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
ACTION_TAG_RE = re.compile(r"^[\w.-]+/[\w.-]+@v\d")


def _uses_legacy_tag(uses: object) -> bool:
    return isinstance(uses, str) and ACTION_TAG_RE.match(uses) is not None and ACTION_PIN_RE.match(uses) is None


def _check_reproducibility(root: Path, data: dict[Path, dict[str, Any]], findings: list[Finding]) -> None:
    """Garde-fous de reproductibilité (#434).

    Les actions GitHub doivent être épinglées par SHA de commit (le tag
    reste en commentaire pour la lisibilité), les dépendances pip par
    version exacte, et ``provenance.json`` doit dériver de
    ``SOURCE_DATE_EPOCH`` — jamais de l'horloge murale.
    """
    for relative in WORKFLOWS:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except OSError:
            continue
        workflow = data.get(relative, {})
        for job_name, job in (workflow.get("jobs", {}) or {}).items():
            if not isinstance(job, dict):
                continue
            for step in job.get("steps", []) or []:
                if not isinstance(step, dict):
                    continue
                uses = step.get("uses")
                if _uses_legacy_tag(uses):
                    findings.append(
                        Finding(
                            "unpinned-action",
                            "error",
                            f"{relative} : l'action `{uses}` doit être épinglée par SHA (#434).",
                            {"job": job_name, "uses": uses},
                        )
                    )
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r"pip install --upgrade pip(\s|$|\"|')", stripped) and "==" not in stripped:
                findings.append(
                    Finding(
                        "unpinned-pip-upgrade",
                        "error",
                        f"{relative}:{lineno} : `pip install --upgrade pip` doit être pinné (`pip==...`) (#434).",
                    )
                )
            if "pip install" in stripped and ("Pillow" in stripped or "pytest" in stripped or "PyYAML" in stripped or "Jinja2" in stripped):
                if re.search(r"(>=|<=|~=|>|<)", stripped):
                    findings.append(
                        Finding(
                            "floating-pip-range",
                            "error",
                            f"{relative}:{lineno} : dépendance pip flottante — pinner par version exacte (#434).",
                        )
                    )
        # Seule la CI écrit provenance.json (les étapes « write
        # qualification provenance ») ; Pages ne fait que la vérifier.
        writes_provenance = "write qualification provenance" in text
        if "datetime.datetime.now" in text and writes_provenance:
            findings.append(
                Finding(
                    "nondeterministic-provenance",
                    "error",
                    f"{relative} : provenance.json dérive de l'horloge murale — utiliser SOURCE_DATE_EPOCH (#434).",
                )
            )
        if writes_provenance and ("write-provenance.py" not in text or "SOURCE_DATE_EPOCH" not in text):
            findings.append(
                Finding(
                    "provenance-epoch-missing",
                    "error",
                    f"{relative} : provenance.json doit passer par scripts/write-provenance.py avec SOURCE_DATE_EPOCH (#434).",
                )
            )


def _verified_builder_job_finding(
    job_name: str,
    job: object,
    config: object,
    core_pin: str | None,
) -> Finding | None:
    """Require the bounded, pinned-builder sequence used by both CI gates.

    This deliberately recognizes the repository's named steps and exact data
    links instead of attempting to interpret arbitrary shell code.
    """
    code = "public-builder-not-verified-in-ci"
    details = {"job": job_name}

    def fail() -> Finding:
        return Finding(code, "error", f"{job_name} ne vérifie pas entièrement le builder public épinglé.", details)

    def active_lines(run: object, *, allow_conditionals: bool = False) -> list[str] | None:
        if not isinstance(run, str):
            return None
        lines = [line.strip() for line in run.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        forbidden = ("exit ", "return ", "false ")
        if any(line.startswith(forbidden) or "|| true" in line for line in lines):
            return None
        if not allow_conditionals and any(line.startswith(("if ", "then", "fi")) for line in lines):
            return None
        return lines

    if not isinstance(job, dict) or not isinstance(config, dict):
        return fail()
    job_env = job.get("env")
    if not isinstance(job_env, dict):
        return fail()
    expected_job_if = (
        "${{ github.event_name != 'pull_request' }}"
        if job_name == "qualified-pages-artifact"
        else "${{ github.event_name == 'pull_request' }}"
    )
    if job.get("if") != expected_job_if or (
        "continue-on-error" in job and job["continue-on-error"] is not False
    ):
        return fail()
    steps = job.get("steps")
    if not isinstance(steps, list):
        return fail()
    names = (
        "Read pinned public builder",
        "Verify pins",
        "Download and verify pinned builder",
        "Extract and verify Core + Contract bundle",
        "Install pinned builder",
        "Build qualified static site once",
        "Verify generated site and write qualification provenance",
    )
    indexed: dict[str, tuple[int, dict[str, Any]]] = {}
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        name = step.get("name")
        if name in names:
            if name in indexed:
                return fail()
            indexed[name] = (index, step)
    if any(name not in indexed for name in names):
        return fail()
    if [indexed[name][0] for name in names] != sorted(indexed[name][0] for name in names):
        return fail()
    for _, step in indexed.values():
        if "if" in step or (
            "continue-on-error" in step and step["continue-on-error"] is not False
        ):
            return fail()

    reader = indexed[names[0]][1]
    if reader.get("shell") != "bash" or reader.get("id") != "builder" or sum(
        1 for step in steps if isinstance(step, dict) and step.get("id") == "builder"
    ) != 1:
        return fail()
    read_run = reader.get("run", "")
    if not isinstance(read_run, str):
        return fail()
    python_blocks = list(re.finditer(r"python - <<'PY' >> \"\$GITHUB_OUTPUT\"\n(.*?)\nPY(?=\n|$)", read_run, re.S))
    if len(python_blocks) != 1:
        return fail()
    required_fields = (
        "release", "artifact", "sha256", "core_sha", "contract_version",
        "contract_source_sha", "contract_artifact", "contract_sha256",
    )
    fields_literal = "(" + ", ".join(f'"{field}"' for field in required_fields) + ")"
    expected_reader = f'''import json
from pathlib import Path
data = json.loads(Path(".builder.json").read_text(encoding="utf-8"))
for key in {fields_literal}:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(f"Invalid .builder.json field: {{key}}")
    print(f"{{key}}={{value}}")
'''
    try:
        actual_ast = ast.dump(ast.parse(python_blocks[0].group(1)), include_attributes=False)
        expected_ast = ast.dump(ast.parse(expected_reader), include_attributes=False)
    except SyntaxError:
        return fail()
    if actual_ast != expected_ast:
        return fail()
    reader_block = python_blocks[0]
    active_reader_preamble = active_lines(read_run[:reader_block.start()])
    active_reader_opener = read_run[reader_block.start():].splitlines()[0]
    active_reader_suffix = active_lines(read_run[reader_block.end():])
    core_pin_check = 'test "$(tr -d \'[:space:]\' < .core-version)" = "$(python -c \'import json; print(json.load(open(".builder.json"))["core_sha"])\')"'
    if (
        active_reader_preamble != ["set -euo pipefail"]
        or active_reader_opener != "python - <<'PY' >> \"$GITHUB_OUTPUT\""
        or active_reader_suffix != [core_pin_check]
    ):
        return fail()

    builder_version = config.get("contract_version")
    if (
        not isinstance(config.get("release"), str)
        or not config.get("release")
        or not isinstance(config.get("artifact"), str)
        or not config.get("artifact")
        or not isinstance(config.get("sha256"), str)
        or re.fullmatch(r"[0-9a-f]{64}", config["sha256"]) is None
        or not isinstance(core_pin, str)
        or config.get("core_sha") != core_pin
        or not isinstance(config.get("contract_source_sha"), str)
        or SHA_RE.fullmatch(config["contract_source_sha"]) is None
        or not isinstance(config.get("contract_artifact"), str)
        or not config.get("contract_artifact")
        or not isinstance(config.get("contract_sha256"), str)
        or re.fullmatch(r"[0-9a-f]{64}", config["contract_sha256"]) is None
        or not isinstance(builder_version, str)
        or not VERSION_RE.fullmatch(builder_version)
        or job_env.get("CONTRACT_VERSION") != builder_version
        or job_env.get("CONTENT_SHA") != "${{ github.sha }}"
    ):
        return fail()

    verify_pins = indexed["Verify pins"][1]
    if verify_pins.get("run") != "python scripts/check-pins.py --json":
        return fail()

    download = indexed["Download and verify pinned builder"][1]
    outputs = {
        "BUILDER_RELEASE": "${{ steps.builder.outputs.release }}",
        "BUILDER_ARTIFACT": "${{ steps.builder.outputs.artifact }}",
        "BUILDER_SHA256": "${{ steps.builder.outputs.sha256 }}",
    }
    if download.get("env") != outputs:
        return fail()
    active_download = active_lines(download.get("run"))
    required_download_lines = [
        "set -euo pipefail",
        'builder_path="$RUNNER_TEMP/$BUILDER_ARTIFACT"',
        'builder_url="https://github.com/${GITHUB_REPOSITORY}/releases/download/${BUILDER_RELEASE}/${BUILDER_ARTIFACT}"',
        'echo "Builder source: $builder_url"',
        'echo "Expected SHA256: $BUILDER_SHA256"',
        'curl --fail --location --retry 3 --output "$builder_path" "$builder_url"',
        'printf \'%s  %s\\n\' "$BUILDER_SHA256" "$builder_path" | sha256sum --check --status',
        'echo "SHA256 verification: PASS"',
    ]
    if active_download != required_download_lines:
        return fail()

    bundle = indexed["Extract and verify Core + Contract bundle"][1]
    if bundle.get("env") != {"BUILDER_ARTIFACT": "${{ steps.builder.outputs.artifact }}"}:
        return fail()
    active_bundle = active_lines(bundle.get("run"))
    required_bundle_lines = [
        "set -euo pipefail",
        'mkdir -p "$RUNNER_TEMP/builder"',
        'tar -xzf "$RUNNER_TEMP/$BUILDER_ARTIFACT" -C "$RUNNER_TEMP/builder"',
        '(cd "$RUNNER_TEMP/builder" && sha256sum --check SHA256SUMS)',
        'python scripts/check-pins.py --check-manifest "$RUNNER_TEMP/builder/manifest.json" --core-sha "${{ steps.builder.outputs.core_sha }}" --contract-source-sha "${{ steps.builder.outputs.contract_source_sha }}"',
    ]
    if active_bundle != required_bundle_lines:
        return fail()

    install = indexed["Install pinned builder"][1]
    if install.get("env") != {"BUILDER_ARTIFACT": "${{ steps.builder.outputs.artifact }}"}:
        return fail()
    active_install = active_lines(install.get("run"))
    install_deps = 'pip install "Jinja2==3.1.6" "PyYAML==6.0.2" "Pillow==11.3.0"'
    wheel_install = 'pip install --no-index --no-deps "$RUNNER_TEMP/builder"/cookigram_core-*.whl "$RUNNER_TEMP/builder"/cookigram_contract-*.whl'
    if active_install != ['python -m pip install --upgrade "pip==25.3"', install_deps, wheel_install]:
        return fail()

    build = indexed["Build qualified static site once"][1]
    expected_build_env = {
        "COOKIGRAM_CORE_SHA": "${{ steps.builder.outputs.core_sha }}",
        "COOKIGRAM_CONTRACT_SHA": "${{ steps.builder.outputs.contract_source_sha }}",
        "COOKIGRAM_CONTRACT_ARTIFACT": "${{ steps.builder.outputs.contract_artifact }}",
        "COOKIGRAM_CONTRACT_SHA256": "${{ steps.builder.outputs.contract_sha256 }}",
    }
    build_env = build.get("env", {})
    if not isinstance(build_env, dict) or any(build_env.get(key) != value for key, value in expected_build_env.items()) or build.get("run") != "python -m generator.build --content-dir . --output _site":
        return fail()
    provenance = indexed["Verify generated site and write qualification provenance"][1]
    provenance_env = provenance.get("env", {})
    if (
        not isinstance(provenance_env, dict)
        or provenance_env.get("BUILDER_RELEASE") != "${{ steps.builder.outputs.release }}"
        or provenance_env.get("BUILDER_ARTIFACT") != "${{ steps.builder.outputs.artifact }}"
        or provenance_env.get("BUILDER_SHA256") != "${{ steps.builder.outputs.sha256 }}"
        or provenance_env.get("BUILDER_CORE_SHA") != "${{ steps.builder.outputs.core_sha }}"
        or provenance_env.get("COOKIGRAM_CONTRACT_SHA") != "${{ steps.builder.outputs.contract_source_sha }}"
        or provenance_env.get("COOKIGRAM_CONTRACT_ARTIFACT") != "${{ steps.builder.outputs.contract_artifact }}"
        or provenance_env.get("COOKIGRAM_CONTRACT_SHA256") != "${{ steps.builder.outputs.contract_sha256 }}"
        or provenance_env.get("PAGES_ARTIFACT") != "cookigram-pages-${{ github.sha }}"
        or provenance_env.get("QUALIFYING_RUN_ID") != "${{ github.run_id }}"
    ):
        return fail()
    provenance_lines = active_lines(provenance.get("run"), allow_conditionals=True)
    expected_date_guard = [
        'if [[ -z "${SOURCE_DATE_EPOCH:-}" ]]; then',
        'SOURCE_DATE_EPOCH="$(git log -1 --format=%ct "$CONTENT_SHA")"',
        "export SOURCE_DATE_EPOCH",
        "fi",
    ]
    if provenance_lines != [
        "set -euo pipefail",
        "python scripts/check-generated-surfaces.py --site-dir _site",
        *expected_date_guard,
        "python scripts/write-provenance.py --site-dir _site",
    ]:
        return fail()
    conditional_lines = [line for line in (provenance_lines or []) if line.startswith(("if ", "elif ", "else", "then", "fi"))]
    if conditional_lines != [expected_date_guard[0], expected_date_guard[3]]:
        return fail()
    return None


def _check_workflows(root: Path, data: dict[Path, dict[str, Any]], findings: list[Finding]) -> tuple[str | None, str | None]:
    try:
        core_pin = (root / ".core-version").read_text(encoding="utf-8").strip()
    except OSError:
        core_pin = None
    ci = data.get(WORKFLOWS[0], {})
    pages = data.get(WORKFLOWS[1], {})
    ci_env = ci.get("jobs", {}).get("recipe-check", {}).get("env", {})
    qualified_env = ci.get("jobs", {}).get("qualified-pages-artifact", {}).get("env", {})
    qualified_version = qualified_env.get("CONTRACT_VERSION") if isinstance(qualified_env, dict) else None
    try:  # CI dérive ces valeurs de .builder.json (#659)
        builder_cfg = json.loads((root / BUILDER_CONFIG).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        builder_cfg = {}
    version = ci_env.get("CONTRACT_VERSION") or builder_cfg.get("contract_version")
    contract_sha = ci_env.get("CONTRACT_SHA") or builder_cfg.get("contract_source_sha")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        findings.append(Finding("invalid-contract-version", "error", "CI.CONTRACT_VERSION doit être une version semver simple."))
        version = None
    if not isinstance(contract_sha, str) or not SHA_RE.fullmatch(contract_sha):
        findings.append(Finding("invalid-contract-sha", "error", "CI.CONTRACT_SHA doit être un SHA Git de 40 caractères."))
        contract_sha = None

    for relative, workflow in data.items():
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except OSError:
            text = ""
        core_job = workflow.get("jobs", {}).get("build", {})

        def _is_core_checkout(step: object) -> bool:
            if not isinstance(step, dict):
                return False
            uses = step.get("uses")
            if not (uses == "actions/checkout@v4" or (isinstance(uses, str) and uses.startswith("actions/checkout@"))):
                return False
            with_cfg = step.get("with")
            return isinstance(with_cfg, dict) and with_cfg.get("repository") == "CookiGram/cookigram-core"

        checkout = next((step for step in core_job.get("steps", []) if _is_core_checkout(step)), None)
        if relative.name == "ci.yml":
            jobs = workflow.get("jobs", {})
            if "private-integration" in jobs:
                findings.append(Finding("private-integration-present", "error", "ci.yml ne doit pas réintroduire l'intégration Core privée."))
            if "CORE_SSH_KEY" in text or "CookiGram/cookigram-core" in text:
                findings.append(Finding("private-core-dependency-in-ci", "error", "ci.yml ne doit pas dépendre du dépôt ou secret Core privé."))
            for job_name in ("qualified-pages-artifact", "qualified-pages-pr-check"):
                finding = _verified_builder_job_finding(job_name, jobs.get(job_name), builder_cfg, core_pin)
                if finding is not None:
                    findings.append(finding)
        elif relative.name == "pages.yml" and (root / BUILDER_CONFIG).is_file():
            if isinstance(checkout, dict):
                findings.append(Finding("private-core-checkout-in-pages", "error", "pages.yml checkout encore le Core privé."))
            qualified_artifact = "actions/download-artifact@" in text and "run-id:" in text and "cookigram-pages-" in text
            public_builder = ".builder.json" in text and "sha256sum" in text and "releases/download" in text
            if not qualified_artifact and not public_builder:
                findings.append(Finding("public-builder-not-verified", "error", "pages.yml ne consomme pas un builder public piné et vérifié."))
        else:
            if not isinstance(checkout, dict) or checkout.get("with", {}).get("ref") != "${{ steps.core-ref.outputs.sha }}":
                findings.append(Finding("core-pin-not-used", "error", f"{relative} ne checkout pas Core avec la sortie du pin local."))
            if "core-version" not in text:
                findings.append(Finding("core-pin-not-read", "error", f"{relative} ne lit pas .core-version."))
    _check_reproducibility(root, data, findings)

    if pages and "CONTRACT_VERSION:" in str(pages):
        findings.append(Finding("duplicate-contract-pin", "error", "La version du contrat est définie hors du job public CI."))
    builder = root / BUILDER_CONFIG
    builder_contract_version: str | None = None
    if builder.is_file():
        try:
            config = json.loads(builder.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            findings.append(Finding("invalid-builder-config", "error", f"{BUILDER_CONFIG}: {exc}"))
        else:
            for key in ("release", "artifact", "sha256", "core_sha"):
                value = config.get(key)
                if not isinstance(value, str) or not value.strip():
                    findings.append(Finding("invalid-builder-config", "error", f"{BUILDER_CONFIG} ne contient pas `{key}`."))
            if isinstance(config.get("sha256"), str) and not re.fullmatch(r"[0-9a-f]{64}", config["sha256"]):
                findings.append(Finding("invalid-builder-sha256", "error", f"{BUILDER_CONFIG}.sha256 doit être un SHA256 hexadécimal."))
            if isinstance(config.get("core_sha"), str) and config.get("core_sha") != core_pin:
                findings.append(Finding("builder-core-mismatch", "error", "Le builder public ne correspond pas à .core-version.", {"builder": config.get("core_sha"), "core_pin": core_pin}))
            for key in ("contract_version", "contract_source_sha", "contract_artifact", "contract_sha256"):
                if key in config and (not isinstance(config[key], str) or not config[key].strip()):
                    findings.append(Finding("invalid-builder-config", "error", f"{BUILDER_CONFIG} contient une valeur Contract vide pour `{key}`."))
            if isinstance(config.get("contract_sha256"), str) and not re.fullmatch(r"[0-9a-f]{64}", config["contract_sha256"]):
                findings.append(Finding("invalid-builder-contract-sha256", "error", f"{BUILDER_CONFIG}.contract_sha256 doit être un SHA256 hexadécimal."))
            if isinstance(config.get("contract_version"), str) and config["contract_version"].strip():
                builder_contract_version = config["contract_version"]
    if isinstance(qualified_version, str) and VERSION_RE.fullmatch(qualified_version):
        if builder_contract_version is not None and builder_contract_version != qualified_version:
            findings.append(Finding("qualified-contract-mismatch", "error", f"La version qualifiée du contrat ({qualified_version}) ne correspond pas à {BUILDER_CONFIG} contract_version ({builder_contract_version}).", {"qualified": qualified_version, "builder": builder_contract_version}))
    elif isinstance(qualified_version, str):
        findings.append(Finding("qualified-contract-mismatch", "error", "qualified-pages-artifact.CONTRACT_VERSION doit être une version semver simple."))
    else:
        findings.append(Finding("qualified-contract-unpinned", "info", "Aucune CONTRACT_VERSION qualifiée définie par le job qualified-pages-artifact."))
    return version, contract_sha


def verify_bundle_manifest(data: Any, *, core_sha: str, contract_source_sha: str) -> list[Finding]:
    """Soudure D1 (#404) : le pin Contract du builder et le contrat embarqué.

    `contract_version` reste une étiquette informative et n'est jamais comparée
    comme preuve ; seule l'égalité du SHA source fait foi. La bascule coordonnée
    de l'étiquette 1.0.0 → 1.1.0 est une suite différée (doctrine, avec Core #298).
    """
    findings: list[Finding] = []
    if not isinstance(data, dict):
        return [Finding("manifest-not-mapping", "error", "Le manifest du bundle ne contient pas un mapping JSON.")]
    core = data.get("core")
    if not isinstance(core, dict) or core.get("source_sha") != core_sha:
        actual = core.get("source_sha") if isinstance(core, dict) else None
        findings.append(Finding("manifest-core-mismatch", "error", "Le Core embarqué ne correspond pas au pin du builder.", {"expected": core_sha, "actual": actual}))
    contract = data.get("contract")
    if not isinstance(contract, dict) or contract.get("identity") != "cookigram-contract":
        findings.append(Finding("manifest-contract-identity-mismatch", "error", "Le manifest n'embarque pas le contrat cookigram-contract."))
    else:
        source_sha = contract.get("source_sha")
        if not isinstance(source_sha, str) or not SHA_RE.fullmatch(source_sha):
            findings.append(Finding("manifest-invalid-contract-sha", "error", "Le manifest n'expose pas un contract_source_sha hexadécimal de 40 caractères."))
        elif source_sha != contract_source_sha:
            findings.append(Finding("manifest-contract-sha-mismatch", "error", "Le contrat embarqué ne correspond pas au pin Contract du builder.", {"expected": contract_source_sha, "actual": source_sha}))
        wheel_sha = contract.get("sha256")
        if not isinstance(wheel_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", wheel_sha):
            findings.append(Finding("manifest-invalid-contract-sha256", "error", "Le manifest n'expose pas un contract_sha256 hexadécimal de 64 caractères."))
    return findings


def _git_sha(root: Path, args: tuple[str, ...], findings: list[Finding], code: str) -> str | None:
    result = _run("git", *args, cwd=root)
    value = result.stdout.strip()
    if result.returncode or not SHA_RE.fullmatch(value):
        findings.append(Finding(code, "error", result.stderr.strip() or "Git n'a pas renvoyé un SHA valide."))
        return None
    return value


def _remote_sha(repo: str, ref: str, runner: Runner, findings: list[Finding], code: str, expected: str | None = None) -> str | None:
    result = runner("git", "ls-remote", repo, ref) if ref else runner("git", "ls-remote", repo)
    if result.returncode:
        findings.append(Finding(code, "error", result.stderr.strip() or f"Référence distante introuvable: {ref}"))
        return None
    values = result.stdout.split()
    value = values[0] if values and ref else next(
        (item for item in values[::2] if item == expected),
        next((item for item in values[::2] if SHA_RE.fullmatch(item)), ""),
    )
    if not SHA_RE.fullmatch(value):
        findings.append(Finding(code, "error", f"Réponse distante invalide pour {ref or repo}."))
        return None
    return value


def _remote_tag_sha(repo: str, version: str, runner: Runner, findings: list[Finding]) -> str | None:
    direct_ref = f"refs/tags/v{version}"
    peeled_ref = f"{direct_ref}^{{}}"
    try:
        result = runner("git", "ls-remote", repo, direct_ref, peeled_ref)
    except (OSError, subprocess.SubprocessError) as exc:
        findings.append(Finding("contract-remote-unavailable", "error", f"Impossible d'interroger le tag Contract : {exc}"))
        return None
    if result.returncode:
        findings.append(Finding("contract-remote-unavailable", "error", result.stderr.strip() or "Référence distante Contract introuvable."))
        return None

    refs: dict[str, str] = {}
    allowed_refs = {direct_ref, peeled_ref}
    lines = result.stdout.splitlines()
    if not lines:
        findings.append(Finding("contract-tag-missing", "error", f"Le tag Contract v{version} est absent."))
        return None
    for line in lines:
        fields = line.split("\t")
        if len(fields) != 2 or not SHA_RE.fullmatch(fields[0]) or fields[1] not in allowed_refs:
            findings.append(Finding("contract-tag-malformed", "error", "Réponse ls-remote malformée pour le tag Contract."))
            return None
        sha, ref = fields
        if ref in refs:
            findings.append(Finding("contract-tag-ambiguous", "error", f"Référence Contract répétée : {ref}."))
            return None
        refs[ref] = sha

    if peeled_ref in refs and direct_ref not in refs:
        findings.append(Finding("contract-tag-malformed", "error", "La référence peeled Contract existe sans la référence directe."))
        return None

    actual = refs.get(peeled_ref, refs.get(direct_ref))
    if actual is None:
        findings.append(Finding("contract-tag-missing", "error", f"Le tag Contract v{version} est absent."))
    return actual


def check(root: Path, *, runner: Runner = _run, remote: bool = True) -> Report:
    findings: list[Finding] = []
    core_sha = _read_pin(root, "CORE_SHA", findings)
    workflows = _workflow_data(root, findings)
    contract_version, contract_sha = _check_workflows(root, workflows, findings)

    expected_content = os.environ.get("CONTENT_SHA", "").strip() or _git_sha(root, ("rev-parse", "HEAD"), findings, "missing-content-sha")
    if expected_content and not SHA_RE.fullmatch(expected_content):
        findings.append(Finding("invalid-content-sha", "error", "CONTENT_SHA doit être un SHA Git de 40 caractères."))
    actual_content = _git_sha(root, ("rev-parse", "HEAD"), findings, "missing-content-sha")
    if expected_content and actual_content and expected_content != actual_content:
        findings.append(Finding("content-sha-mismatch", "error", "CONTENT_SHA ne correspond pas au commit de contenu checkouté.", {"expected": expected_content, "actual": actual_content}))

    core_path = root / "core"
    if core_path.is_dir() and core_sha:
        actual_core = _git_sha(core_path, ("rev-parse", "HEAD"), findings, "missing-core-checkout")
        if actual_core and actual_core != core_sha:
            findings.append(Finding("core-sha-mismatch", "error", "Le Core checkouté ne correspond pas à .core-version.", {"expected": core_sha, "actual": actual_core}))
    elif os.environ.get("CORE_SSH_KEY", ""):
        _remote_sha(CORE_REPO, core_sha or "", runner, findings, "core-remote-unavailable")
    else:
        findings.append(Finding("core-remote-skipped", "info", "Core privé non vérifié : CORE_SSH_KEY absent (fork/PR publique)."))

    if remote and contract_version and contract_sha:
        actual_contract = _remote_tag_sha(CONTRACT_REPO, contract_version, runner, findings)
        if actual_contract and actual_contract != contract_sha:
            findings.append(Finding("contract-sha-mismatch", "error", "Le tag du contrat public ne correspond pas à CONTRACT_SHA.", {"expected": contract_sha, "actual": actual_contract}))

    errors = [item for item in findings if item.status == "error"]
    return Report("fail" if errors else "pass", 1 if errors else 0, {"CORE_SHA": core_sha, "CONTENT_SHA": expected_content, "CONTRACT_VERSION": contract_version, "CONTRACT_SHA": contract_sha}, findings)


def _markdown(report: Report) -> str:
    lines = [f"# Pin check: **{report.status}**", "", "| Pin | Valeur |", "| --- | --- |"]
    lines.extend(f"| `{key}` | `{value or 'inconnu'}` |" for key, value in report.pins.items())
    lines.extend(["", "## Contrôles", ""])
    for finding in report.findings:
        lines.append(f"- `{finding.status}` `{finding.code}` — {finding.message}")
    if not report.findings:
        lines.append("- `ok` Toutes les références sont cohérentes.")
    return "\n".join(lines) + "\n"


def _main_manifest(manifest_path: Path, core_sha: str, contract_source_sha: str) -> int:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Manifest illisible : {manifest_path}: {exc}")
        return 1
    findings = verify_bundle_manifest(data, core_sha=core_sha, contract_source_sha=contract_source_sha)
    for finding in findings:
        print(f"[{finding.status}] {finding.code}: {finding.message}")
    if any(item.status == "error" for item in findings):
        print("Bundle manifest: FAIL")
        return 1
    print("Bundle manifest: PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="rapport JSON")
    output.add_argument("--markdown", action="store_true", help="rapport Markdown")
    parser.add_argument("--no-remote", action="store_true", help="ne pas interroger les références publiques distantes")
    parser.add_argument("--check-manifest", type=Path, default=None, help="vérifier manifest.json du bundle builder contre les pins (soudure D1)")
    parser.add_argument("--core-sha", default="", help="pin Core attendu pour --check-manifest")
    parser.add_argument("--contract-source-sha", default="", help="pin Contract attendu pour --check-manifest")
    args = parser.parse_args(argv)
    if args.check_manifest is not None:
        return _main_manifest(args.check_manifest, args.core_sha, args.contract_source_sha)
    try:
        report = check(args.root.resolve(), remote=not args.no_remote)
    except OSError as exc:
        print(f"Erreur pendant le contrôle des pins : {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    elif args.markdown:
        print(_markdown(report), end="")
    else:
        print(f"Pin check: {report.status}")
        for finding in report.findings:
            print(f"[{finding.status}] {finding.code}: {finding.message}")
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
