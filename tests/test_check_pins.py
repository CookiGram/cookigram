import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_pins", ROOT / "scripts/check-pins.py")
assert SPEC and SPEC.loader
check_pins = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check_pins
SPEC.loader.exec_module(check_pins)


def _repo(tmp_path: Path) -> Path:
    (tmp_path / ".github/workflows").mkdir(parents=True)
    for relative in (".core-version", ".builder.json", ".github/workflows/ci.yml", ".github/workflows/pages.yml"):
        destination = tmp_path / relative
        destination.write_text((ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Tests"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=tmp_path, check=True)
    return tmp_path


def test_fork_report_passes_without_private_core(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)

    report = check_pins.check(root, remote=False)

    assert report.exit_code == 0
    actual = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    assert report.pins["CONTENT_SHA"] == actual
    assert any(item.code == "core-remote-skipped" for item in report.findings)


def test_content_pin_mismatch_is_explicit(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.setenv("CONTENT_SHA", "0" * 40)

    report = check_pins.check(root, remote=False)

    assert report.exit_code == 1
    assert any(item.code == "content-sha-mismatch" for item in report.findings)


def test_contract_remote_sha_is_checked(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    calls = []
    expected = "bf7e88cf9347df94cea114ec7c7111f100849b47"

    def fake_runner(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, f"{expected}\trefs/tags/v1.2.0\n", "")

    report = check_pins.check(root, runner=fake_runner)

    assert report.exit_code == 0
    assert calls == [("git", "ls-remote", check_pins.CONTRACT_REPO, "refs/tags/v1.2.0", "refs/tags/v1.2.0^{}")]


def test_contract_remote_sha_mismatch_is_explicit(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)

    def fake_runner(*args, **kwargs):
        return subprocess.CompletedProcess(args, 0, "0" * 40 + "\trefs/tags/v1.2.0\n", "")

    report = check_pins.check(root, runner=fake_runner)

    assert report.exit_code == 1
    assert any(item.code == "contract-sha-mismatch" for item in report.findings)


def test_annotated_contract_tag_prefers_exact_peeled_commit() -> None:
    expected = "bf7e88cf9347df94cea114ec7c7111f100849b47"
    args = ("git", "ls-remote", check_pins.CONTRACT_REPO, "refs/tags/v1.2.0", "refs/tags/v1.2.0^{}")

    def fake_runner(*actual, **kwargs):
        assert actual == args
        return subprocess.CompletedProcess(actual, 0, f"{'1' * 40}\trefs/tags/v1.2.0\n{expected}\trefs/tags/v1.2.0^{{}}\n", "")

    findings = []
    assert check_pins._remote_tag_sha(check_pins.CONTRACT_REPO, "1.2.0", fake_runner, findings) == expected
    assert findings == []


def test_peeled_mismatch_fails_even_when_direct_matches(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    expected = "bf7e88cf9347df94cea114ec7c7111f100849b47"

    def fake_runner(*args, **kwargs):
        return subprocess.CompletedProcess(args, 0, f"{expected}\trefs/tags/v1.2.0\n{'2' * 40}\trefs/tags/v1.2.0^{{}}\n", "")

    report = check_pins.check(root, runner=fake_runner)
    assert report.exit_code == 1
    assert any(item.code == "contract-sha-mismatch" and item.details["actual"] == "2" * 40 for item in report.findings)


def test_contract_tag_remote_failures_are_closed() -> None:
    cases = (
        (subprocess.CompletedProcess([], 0, "", ""), "contract-tag-missing"),
        (subprocess.CompletedProcess([], 1, "", "network down"), "contract-remote-unavailable"),
        (subprocess.CompletedProcess([], 0, f"{'x' * 40}\trefs/tags/v1.2.0\n", ""), "contract-tag-malformed"),
        (subprocess.CompletedProcess([], 0, f"{'1' * 40}\trefs/tags/v1.2.0^{{}}\n", ""), "contract-tag-malformed"),
        (subprocess.CompletedProcess([], 0, f"{'1' * 40}\trefs/tags/v1.2.0\n{'2' * 40}\trefs/tags/v1.2.0\n", ""), "contract-tag-ambiguous"),
        (subprocess.CompletedProcess([], 0, f"{'1' * 40}\trefs/tags/v9.9.9\n", ""), "contract-tag-malformed"),
    )
    for result, expected_code in cases:
        def fake_runner(*args, _result=result, **kwargs):
            return subprocess.CompletedProcess(args, _result.returncode, _result.stdout, _result.stderr)

        findings = []
        assert check_pins._remote_tag_sha(check_pins.CONTRACT_REPO, "1.2.0", fake_runner, findings) is None
        assert any(item.code == expected_code and item.status == "error" for item in findings)

    findings = []

    def network_error(*args, **kwargs):
        raise OSError("network unavailable")

    assert check_pins._remote_tag_sha(check_pins.CONTRACT_REPO, "1.2.0", network_error, findings) is None
    assert any(item.code == "contract-remote-unavailable" and item.status == "error" for item in findings)


def test_invalid_core_pin_fails_before_remote_lookup(tmp_path) -> None:
    root = _repo(tmp_path)
    (root / ".core-version").write_text("not-a-sha\n", encoding="utf-8")

    report = check_pins.check(root, remote=False)

    assert report.exit_code == 1
    assert any(item.code == "invalid-core-sha" for item in report.findings)


def test_pages_provenance_uses_the_checked_out_content_sha() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8"))
    build = workflow["jobs"]["build"]
    triggers = workflow.get("on", workflow[True])
    expected_ref = "${{ github.event_name == 'workflow_dispatch' && inputs.content_sha || github.event.workflow_run.head_sha }}"

    assert build["env"]["CONTENT_SHA"] == expected_ref
    assert build["env"]["CI_RUN_ID"] == "${{ github.event_name == 'workflow_dispatch' && inputs.ci_run_id || github.event.workflow_run.id }}"
    assert set(triggers) == {"workflow_dispatch", "workflow_run"}
    assert set(triggers["workflow_dispatch"]["inputs"]) == {"content_sha", "ci_run_id"}
    assert triggers["workflow_run"]["workflows"] == ["CI"]
    assert triggers["workflow_run"]["types"] == ["completed"]
    assert triggers["workflow_run"]["branches"] == ["main"]
    assert "conclusion == 'success'" in build["if"]
    assert "head_branch == 'main'" in build["if"]
    assert "event != 'pull_request'" in build["if"]
    checkout = next(step for step in build["steps"] if step.get("name") == "Checkout CookiGram Recettes (Public)")
    assert checkout["with"]["ref"] == "${{ env.CONTENT_SHA }}"

    artifact = next(step for step in build["steps"] if step.get("name") == "Download exactly the qualified Pages artifact")
    assert artifact["with"]["run-id"] == "${{ env.CI_RUN_ID }}"
    provenance = next(step for step in build["steps"] if step.get("name") == "Verify qualified artifact provenance")
    assert 'provenance = json.loads(Path("_site/provenance.json")' in provenance["run"]
    assert '"qualifying_ci_run_id"' in provenance["run"]
    assert '"event": expected_event' in next(step for step in build["steps"] if step.get("name") == "Verify qualifying CI provenance")["run"]


def test_qualified_contract_version_matches_builder(tmp_path, monkeypatch) -> None:
    root = _repo(tmp_path)
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)

    nominal = check_pins.check(root, remote=False)

    assert not any(item.code == "qualified-contract-mismatch" for item in nominal.findings)

    builder_path = root / ".builder.json"
    config = json.loads(builder_path.read_text(encoding="utf-8"))
    config["contract_version"] = "9.9.9"
    builder_path.write_text(json.dumps(config), encoding="utf-8")

    drifted = check_pins.check(root, remote=False)

    assert drifted.exit_code == 1
    assert any(item.code == "qualified-contract-mismatch" and item.status == "error" for item in drifted.findings)


def test_sync_dispatches_pages_only_after_successful_main_ci() -> None:
    sync = yaml.safe_load((ROOT / ".github/workflows/sync-core-pin.yml").read_text(encoding="utf-8"))
    steps = sync["jobs"]["sync"]["steps"]
    names = [step.get("name") for step in steps]
    ci_index = names.index("Wait for converged main CI")
    pages_index = names.index("Dispatch Pages after validated main CI")
    assert pages_index == ci_index + 1
    assert "gh run watch \"$run_id\" --repo \"$GITHUB_REPOSITORY\" --exit-status" in steps[ci_index]["run"]

    dispatch = steps[pages_index]
    assert dispatch["if"] == "steps.builder.outputs.changed == 'true'"
    script = dispatch["run"]
    assert 'test "$(gh api "repos/$GITHUB_REPOSITORY/branches/main" --jq \'.commit.sha\')" = "$candidate"' in script
    assert "gh workflow run pages.yml" in script
    assert '--field content_sha="$candidate"' in script
    assert '--field ci_run_id="$run_id"' in script
    assert "steps.candidate.outputs.sha" in script
    assert "steps.main_ci.outputs.run_id" in script

    pages = yaml.safe_load((ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8"))
    build = pages["jobs"]["build"]
    provenance = next(step for step in build["steps"] if step.get("name") == "Verify qualifying CI provenance")
    assert 'assert expected_event in {"push", "workflow_dispatch"}' in provenance["run"]


def test_sync_detects_contract_only_rotation() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/sync-core-pin.yml").read_text(encoding="utf-8"))
    run = next(
        step["run"]
        for step in workflow["jobs"]["sync"]["steps"]
        if step.get("name") == "Resolve and verify public builder candidate"
    )
    decision = re.search(r"(?ms)^\s*changed=true\n(?P<body>\s*if \[\[.*?\n\s*fi)", run)
    assert decision is not None
    script = decision.group("body")

    def changed_with(*, source_sha: str, digest: str) -> str:
        result = subprocess.run(
            [
                "bash", "-e", "-c",
                "core_sha=pinned\npinned=pinned\ncurrent_builder=pinned\n"
                f"contract_source_sha={source_sha}\ncurrent_contract_source_sha=source-pinned\n"
                f"contract_sha256={digest}\ncurrent_contract_sha256=digest-pinned\n"
                f"changed=true\n{script}\nprintf '%s' \"$changed\"",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout

    # Keep Core fixed: either Contract identity or content rotation must enable convergence.
    assert changed_with(source_sha="source-pinned", digest="digest-pinned") == "false"
    assert changed_with(source_sha="source-rotated", digest="digest-pinned") == "true"
    assert changed_with(source_sha="source-pinned", digest="digest-rotated") == "true"


def _pinned_builder() -> dict:
    return json.loads((ROOT / ".builder.json").read_text(encoding="utf-8"))


def _pinned_manifest() -> dict:
    config = _pinned_builder()
    return {
        "core": {"source_sha": config["core_sha"]},
        "contract": {
            "identity": "cookigram-contract",
            "version": config["contract_version"],
            "source_sha": config["contract_source_sha"],
            "sha256": config["contract_sha256"],
        },
    }


def _ci_soudure_wired(workflow_text: str) -> bool:
    try:
        workflow = yaml.safe_load(workflow_text)
    except yaml.YAMLError:
        return False
    if not isinstance(workflow, dict):
        return False
    steps = workflow.get("jobs", {}).get("qualified-pages-artifact", {}).get("steps", [])
    extract = next(
        (
            step
            for step in steps
            if isinstance(step, dict) and step.get("name") == "Extract and verify Core + Contract bundle"
        ),
        None,
    )
    if extract is None:
        return False
    run = extract.get("run", "")
    return (
        "--check-manifest" in run
        and "--contract-source-sha" in run
        and "steps.builder.outputs.contract_source_sha" in run
    )


def test_manifest_soudure_nominale_passe_avec_pins_reels() -> None:
    config = _pinned_builder()

    findings = check_pins.verify_bundle_manifest(
        _pinned_manifest(),
        core_sha=config["core_sha"],
        contract_source_sha=config["contract_source_sha"],
    )

    assert [item for item in findings if item.status == "error"] == []


def test_manifest_soudure_contrat_divergent_invalide() -> None:
    config = _pinned_builder()
    manifest = _pinned_manifest()
    manifest["contract"]["source_sha"] = "f" * 40

    findings = check_pins.verify_bundle_manifest(
        manifest,
        core_sha=config["core_sha"],
        contract_source_sha=config["contract_source_sha"],
    )

    assert any(item.code == "manifest-contract-sha-mismatch" and item.status == "error" for item in findings)


def test_manifest_contrat_malforme_invalide() -> None:
    config = _pinned_builder()
    manifest = _pinned_manifest()
    manifest["contract"]["source_sha"] = "ad0a531"

    findings = check_pins.verify_bundle_manifest(
        manifest,
        core_sha=config["core_sha"],
        contract_source_sha=config["contract_source_sha"],
    )

    assert any(item.code == "manifest-invalid-contract-sha" and item.status == "error" for item in findings)


def test_manifest_core_divergent_invalide() -> None:
    config = _pinned_builder()
    manifest = _pinned_manifest()
    manifest["core"]["source_sha"] = "0" * 40

    findings = check_pins.verify_bundle_manifest(
        manifest,
        core_sha=config["core_sha"],
        contract_source_sha=config["contract_source_sha"],
    )

    assert any(item.code == "manifest-core-mismatch" and item.status == "error" for item in findings)


def test_ci_soudure_nominale() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert _ci_soudure_wired(text)


def _ci_report_for_workflow(tmp_path: Path, workflow: dict) -> check_pins.Report:
    root = _repo(tmp_path)
    ci_path = root / ".github/workflows/ci.yml"
    ci_path.write_text(yaml.safe_dump(workflow), encoding="utf-8")
    return check_pins.check(root, remote=False)


def _ci_workflow() -> dict:
    return yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))


def test_public_builder_verification_is_required_and_core_dependency_absent(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    report = _ci_report_for_workflow(tmp_path, _ci_workflow())
    assert report.exit_code == 0
    assert not any(item.code in {"private-integration-present", "private-core-dependency-in-ci"} for item in report.findings)


def test_public_builder_missing_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    workflow["jobs"].pop("qualified-pages-artifact")
    report = _ci_report_for_workflow(tmp_path, workflow)
    assert report.exit_code == 1
    assert any(item.code == "public-builder-not-verified-in-ci" for item in report.findings)


def test_public_builder_pin_missing_or_core_pin_divergent_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    root = _repo(tmp_path)
    builder_path = root / ".builder.json"
    config = json.loads(builder_path.read_text(encoding="utf-8"))
    config.pop("sha256")
    builder_path.write_text(json.dumps(config), encoding="utf-8")
    missing_pin_report = check_pins.check(root, remote=False)
    assert missing_pin_report.exit_code == 1
    assert any(item.code == "public-builder-not-verified-in-ci" for item in missing_pin_report.findings)

    config["sha256"] = _pinned_builder()["sha256"]
    config["core_sha"] = "0" * 40
    builder_path.write_text(json.dumps(config), encoding="utf-8")
    divergent_report = check_pins.check(root, remote=False)
    assert divergent_report.exit_code == 1
    assert any(item.code == "public-builder-not-verified-in-ci" for item in divergent_report.findings)


def test_public_builder_divergent_or_unverified_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    steps = workflow["jobs"]["qualified-pages-artifact"]["steps"]
    download = next(step for step in steps if step.get("name") == "Download and verify pinned builder")
    download["run"] = download["run"].replace('\"$BUILDER_SHA256\" \"$builder_path\"', '\"$UNTRUSTED_SHA256\" \"$builder_path\"')
    report = _ci_report_for_workflow(tmp_path, workflow)
    assert report.exit_code == 1
    assert any(item.code == "public-builder-not-verified-in-ci" for item in report.findings)


_QUALIFIED_BUILDER_JOBS = ("qualified-pages-artifact", "qualified-pages-pr-check")
_BUILDER_FAILURES = (
    "job-missing", "reader-id-missing", "reader-id-wrong", "reader-id-ambiguous",
    "builder-field-missing", "core-pin-binding-wrong", "contract-version-wrong",
    "contract-version-missing", "download-sha-output-wrong", "download-sha-output-missing",
    "external-checksum-removed", "external-checksum-untrusted", "external-checksum-dead",
    "sha256sums-removed", "manifest-removed", "manifest-core-sha-wrong",
    "wheel-install-removed", "wheel-install-unverified-source",
    "build-contract-sha-wrong", "provenance-contract-sha-wrong",
)
_PROTECTED_BUILDER_STEPS = (
    "Read pinned public builder",
    "Verify pins",
    "Download and verify pinned builder",
    "Extract and verify Core + Contract bundle",
    "Install pinned builder",
    "Build qualified static site once",
    "Verify generated site and write qualification provenance",
)


def _named_step(job: dict, name: str) -> dict:
    return next(step for step in job["steps"] if step.get("name") == name)


def _break_builder_job(workflow: dict, job_name: str, failure: str) -> None:
    job = workflow["jobs"].get(job_name)
    if failure == "job-missing":
        workflow["jobs"].pop(job_name)
        return
    assert job is not None
    reader = _named_step(job, "Read pinned public builder")
    download = _named_step(job, "Download and verify pinned builder")
    bundle = _named_step(job, "Extract and verify Core + Contract bundle")
    install = _named_step(job, "Install pinned builder")
    build = _named_step(job, "Build qualified static site once")
    provenance = _named_step(job, "Verify generated site and write qualification provenance")
    if failure == "reader-id-missing":
        reader.pop("id")
    elif failure == "reader-id-wrong":
        reader["id"] = "other"
    elif failure == "reader-id-ambiguous":
        _named_step(job, "Verify pins")["id"] = "builder"
    elif failure == "builder-field-missing":
        reader["run"] = reader["run"].replace('"sha256", ', "", 1)
    elif failure == "core-pin-binding-wrong":
        reader["run"] = reader["run"].replace('["core_sha"]', '["contract_source_sha"]', 1)
    elif failure == "contract-version-wrong":
        job["env"]["CONTRACT_VERSION"] = "9.9.9"
    elif failure == "contract-version-missing":
        job["env"].pop("CONTRACT_VERSION")
    elif failure == "download-sha-output-wrong":
        download["env"]["BUILDER_SHA256"] = "${{ steps.builder.outputs.artifact }}"
    elif failure == "download-sha-output-missing":
        download["env"].pop("BUILDER_SHA256")
    elif failure == "external-checksum-removed":
        download["run"] = "\n".join(line for line in download["run"].splitlines() if "sha256sum --check --status" not in line)
    elif failure == "external-checksum-untrusted":
        download["run"] = download["run"].replace('"$BUILDER_SHA256" "$builder_path"', '"$OTHER_SHA256" "$builder_path"')
    elif failure == "external-checksum-dead":
        download["run"] = download["run"].replace('printf \'%s  %s\\n\'', 'exit 0\nprintf \'%s  %s\\n\'', 1)
    elif failure == "sha256sums-removed":
        bundle["run"] = bundle["run"].replace('(cd "$RUNNER_TEMP/builder" && sha256sum --check SHA256SUMS)', "echo SHA256SUMS")
    elif failure == "manifest-removed":
        bundle["run"] = bundle["run"].replace("--check-manifest ", "")
    elif failure == "manifest-core-sha-wrong":
        bundle["run"] = bundle["run"].replace("steps.builder.outputs.core_sha", "steps.builder.outputs.contract_source_sha")
    elif failure == "wheel-install-removed":
        install["run"] = install["run"].replace('pip install --no-index --no-deps "$RUNNER_TEMP/builder"/cookigram_core-*.whl "$RUNNER_TEMP/builder"/cookigram_contract-*.whl', "echo install wheels")
    elif failure == "wheel-install-unverified-source":
        install["run"] = install["run"].replace("--no-index ", "")
    elif failure == "build-contract-sha-wrong":
        build["env"]["COOKIGRAM_CONTRACT_SHA"] = "${{ steps.builder.outputs.core_sha }}"
    elif failure == "provenance-contract-sha-wrong":
        provenance["env"]["COOKIGRAM_CONTRACT_SHA"] = "${{ steps.builder.outputs.core_sha }}"
    else:
        raise AssertionError(f"unknown failure: {failure}")


def _break_builder_gate(workflow: dict, job_name: str, failure: str) -> None:
    job = workflow["jobs"][job_name]
    if failure == "job-condition-wrong":
        job["if"] = "${{ always() }}"
    elif failure == "job-condition-dynamic":
        job["if"] = "${{ github.event_name != 'workflow_dispatch' }}"
    elif failure == "job-continue-on-error":
        job["continue-on-error"] = True
    elif failure == "job-continue-on-error-dynamic":
        job["continue-on-error"] = "${{ inputs.allow_failure }}"
    elif failure.startswith("step-condition:"):
        _named_step(job, failure.split(":", 1)[1])["if"] = "${{ always() }}"
    elif failure.startswith("step-continue-on-error:"):
        _named_step(job, failure.split(":", 1)[1])["continue-on-error"] = True
    elif failure.startswith("step-continue-on-error-dynamic:"):
        _named_step(job, failure.split(":", 1)[1])["continue-on-error"] = "${{ inputs.allow_failure }}"
    elif failure == "reader-extra-preamble":
        reader = _named_step(job, "Read pinned public builder")
        reader["run"] = reader["run"].replace("set -euo pipefail\n", "set -euo pipefail\necho before-reader\n", 1)
    elif failure == "reader-exit-preamble":
        reader = _named_step(job, "Read pinned public builder")
        reader["run"] = reader["run"].replace("set -euo pipefail\n", "set -euo pipefail\nexit 0\n", 1)
    elif failure == "reader-masked-pin-check":
        reader = _named_step(job, "Read pinned public builder")
        reader["run"] = reader["run"].replace("test \"$(tr -d", "true || test \"$(tr -d", 1)
    elif failure == "reader-extra-suffix":
        reader = _named_step(job, "Read pinned public builder")
        reader["run"] += "\necho after-reader\n"
    else:
        raise AssertionError(f"unknown gate failure: {failure}")


@pytest.mark.parametrize("job_name", _QUALIFIED_BUILDER_JOBS)
def test_each_qualified_job_builder_check_passes_independently(tmp_path, monkeypatch, job_name) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    report = _ci_report_for_workflow(tmp_path, _ci_workflow())
    assert report.exit_code == 0
    assert not any(item.code == "public-builder-not-verified-in-ci" and item.details.get("job") == job_name for item in report.findings)


@pytest.mark.parametrize("job_name", _QUALIFIED_BUILDER_JOBS)
@pytest.mark.parametrize("failure", _BUILDER_FAILURES)
def test_each_qualified_job_rejects_one_isolated_builder_failure(tmp_path, monkeypatch, job_name, failure) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    _break_builder_job(workflow, job_name, failure)
    report = _ci_report_for_workflow(tmp_path, workflow)
    assert report.exit_code == 1
    rejected_jobs = [item.details.get("job") for item in report.findings if item.code == "public-builder-not-verified-in-ci"]
    assert rejected_jobs == [job_name]


@pytest.mark.parametrize("job_name", _QUALIFIED_BUILDER_JOBS)
@pytest.mark.parametrize(
    "failure",
    (
        "job-condition-wrong",
        "job-condition-dynamic",
        "job-continue-on-error",
        "job-continue-on-error-dynamic",
        "reader-extra-preamble",
        "reader-exit-preamble",
        "reader-masked-pin-check",
        "reader-extra-suffix",
        *(f"step-condition:{name}" for name in _PROTECTED_BUILDER_STEPS),
        *(f"step-continue-on-error:{name}" for name in _PROTECTED_BUILDER_STEPS),
        *(f"step-continue-on-error-dynamic:{name}" for name in _PROTECTED_BUILDER_STEPS),
    ),
)
def test_each_qualified_job_rejects_skippable_or_nonblocking_builder_gates(tmp_path, monkeypatch, job_name, failure) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    _break_builder_gate(workflow, job_name, failure)
    report = _ci_report_for_workflow(tmp_path, workflow)
    rejected_jobs = [item.details.get("job") for item in report.findings if item.code == "public-builder-not-verified-in-ci"]
    assert rejected_jobs == [job_name]


@pytest.mark.parametrize("job_name", _QUALIFIED_BUILDER_JOBS)
@pytest.mark.parametrize("field", ("release", "artifact", "sha256", "core_sha", "contract_source_sha"))
def test_each_qualified_job_rejects_a_missing_builder_pin(tmp_path, monkeypatch, job_name, field) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    root = _repo(tmp_path)
    builder_path = root / ".builder.json"
    config = json.loads(builder_path.read_text(encoding="utf-8"))
    config.pop(field)
    builder_path.write_text(json.dumps(config), encoding="utf-8")
    report = check_pins.check(root, remote=False)
    assert report.exit_code == 1
    assert job_name in [item.details.get("job") for item in report.findings if item.code == "public-builder-not-verified-in-ci"]


@pytest.mark.parametrize("job_name", _QUALIFIED_BUILDER_JOBS)
def test_each_qualified_job_rejects_an_ambiguous_yaml_output_binding(tmp_path, monkeypatch, job_name) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    root = _repo(tmp_path)
    ci_path = root / ".github/workflows/ci.yml"
    text = ci_path.read_text(encoding="utf-8")
    start = text.index(f"  {job_name}:\n")
    section = text[start:]
    needle = "          BUILDER_SHA256: ${{ steps.builder.outputs.sha256 }}\n"
    position = section.index(needle)
    section = section[:position] + needle + needle + section[position + len(needle):]
    ci_path.write_text(text[:start] + section, encoding="utf-8")
    report = check_pins.check(root, remote=False)
    assert report.exit_code == 1
    assert any(item.code == "invalid-workflow" for item in report.findings)


def test_private_core_dependency_reintroduction_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    workflow["jobs"]["private-integration"] = {"steps": []}
    report = _ci_report_for_workflow(tmp_path, workflow)
    assert report.exit_code == 1
    assert any(item.code == "private-integration-present" for item in report.findings)


def test_private_core_secret_or_checkout_reintroduction_is_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CORE_SSH_KEY", raising=False)
    monkeypatch.delenv("CONTENT_SHA", raising=False)
    workflow = _ci_workflow()
    workflow["jobs"]["recipe-check"]["env"]["CORE_SSH_KEY"] = "${{ secrets.CORE_SSH_KEY }}"
    report = _ci_report_for_workflow(tmp_path, workflow)
    assert report.exit_code == 1
    assert any(item.code == "private-core-dependency-in-ci" for item in report.findings)


def test_ci_soudure_absente_invalide() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    steps = workflow["jobs"]["qualified-pages-artifact"]["steps"]
    extract = next(step for step in steps if step.get("name") == "Extract and verify Core + Contract bundle")
    extract["run"] = "python scripts/check-pins.py --json"

    assert not _ci_soudure_wired(yaml.safe_dump(workflow))
