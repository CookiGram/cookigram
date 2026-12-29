"""Stockage des artefacts Actions (#482).

La CI doit valider `_site` sur les PR sans conserver le build complet, réserver
l'artefact Pages aux runs qualifiés sur `main`, et nettoyer après déploiement.
"""

from pathlib import Path

import json
import os
import re
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"


def _load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _steps(workflow: dict, job: str) -> list:
    return workflow["jobs"][job]["steps"]


def test_site_build_and_verification_still_run_unconditionally() -> None:
    steps = _steps(_load("ci.yml"), "qualified-pages-artifact")
    by_name = {step.get("name"): step for step in steps if isinstance(step, dict)}
    for name in ("Build qualified static site once", "Verify generated site and write qualification provenance"):
        assert name in by_name, f"missing validation step: {name}"
        assert "if" not in by_name[name], f"{name} must run on PRs too (#482)"


def test_site_upload_reserved_to_qualified_main_runs() -> None:
    steps = _steps(_load("ci.yml"), "qualified-pages-artifact")
    uploads = [step for step in steps if isinstance(step, dict) and re.fullmatch(r"actions/upload-artifact@[0-9a-f]{40}", str(step.get("uses") or ""))]
    assert len(uploads) == 1, "upload-artifact doit être épinglé par SHA (#434)"
    upload = uploads[0]
    assert upload["with"]["path"] == "_site"
    assert upload["with"]["retention-days"] == 1
    condition = upload.get("if", "")
    assert "refs/heads/main" in condition
    assert "pull_request" in condition


def test_no_other_general_artifact_upload_in_ci() -> None:
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    assert text.count("actions/upload-artifact@") == 1


def test_pages_still_consumes_qualified_artifact_then_cleans_up() -> None:
    workflow = _load("pages.yml")
    steps = _steps(workflow, "build")
    by_name = {step.get("name"): step for step in steps if isinstance(step, dict)}

    download = by_name["Download exactly the qualified Pages artifact"]
    assert download["with"]["run-id"] == "${{ env.CI_RUN_ID }}"

    assert "Upload Pages Artifact" in by_name  # requis par le déploiement Pages

    cleanup = by_name["Delete consumed qualified artifact"]
    assert cleanup.get("continue-on-error") is True
    run = cleanup.get("run", "")
    assert "DELETE" in run and "actions/artifacts" in run
    assert "cookigram-pages-" in run


def test_pages_can_delete_consumed_artifacts() -> None:
    workflow = _load("pages.yml")
    assert workflow["permissions"]["actions"] == "write"


def test_sync_workflow_uploads_no_artifact() -> None:
    text = (WORKFLOWS / "sync-core-pin.yml").read_text(encoding="utf-8")
    assert "actions/upload-artifact@" not in text


def _qualifying_run(sha: str, **overrides) -> dict:
    run = {
        "id": 123,
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_branch": "main",
        "head_sha": sha,
        "status": "completed",
        "conclusion": "success",
    }
    return {**run, **overrides}


def _run_pages_step(step, tmp_path, sha, main_sha, run, *, event="push", api_status=0):
    # Exécuter le Bash du workflow, pas une réimplémentation du garde.
    # Toute commande gh passe par ce double local ; aucun accès réseau.
    fake_gh = r"""
gh() {
    if [[ "$#" -eq 4 && "$1" == api &&
          "$2" == "repos/$GITHUB_REPOSITORY/commits/main" &&
          "$3" == --jq && "$4" == .sha ]]; then
        printf '%s\n' "$FIXTURE_MAIN_SHA"
        return "$FIXTURE_MAIN_STATUS"
    elif [[ "$#" -eq 2 && "$1" == api &&
            "$2" == "repos/$GITHUB_REPOSITORY/actions/runs/123" ]]; then
        printf '%s\n' "$FIXTURE_CI_RUN"
    else
        echo "Unexpected gh invocation" >&2
        return 99
    fi
}
"""
    env = {
        "PATH": os.environ["PATH"],
        "GH_TOKEN": "fixture",
        "GITHUB_REPOSITORY": "fixture/catalogue",
        "RUNNER_TEMP": str(tmp_path),
        "CONTENT_SHA": sha,
        "EXPECTED_CONTENT_SHA": sha,
        "EXPECTED_CI_RUN_ID": "123",
        "EXPECTED_CI_EVENT": event,
        "FIXTURE_MAIN_SHA": main_sha,
        "FIXTURE_MAIN_STATUS": str(api_status),
        "FIXTURE_CI_RUN": json.dumps(run),
    }
    return subprocess.run(
        ["bash", "-c", fake_gh + step["run"]],
        env=env,
        capture_output=True,
        text=True,
    )


def test_pages_refuses_stale_automatic_ci_even_when_successful(tmp_path) -> None:
    steps = _steps(_load("pages.yml"), "build")
    guard = steps[0]
    assert guard["name"] == "Reject stale automatic CI run"
    assert guard["if"] == "github.event_name == 'workflow_run'"
    assert steps[1]["name"] == "Checkout CookiGram Recettes (Public)"
    qualify = next(step for step in steps if step.get("name") == "Verify qualifying CI provenance")
    old, current = "a" * 40, "b" * 40
    # Une CI A encore valide ne doit pas publier automatiquement après B.
    assert _run_pages_step(qualify, tmp_path, old, current, _qualifying_run(old)).returncode == 0
    assert _run_pages_step(guard, tmp_path, old, current, _qualifying_run(old)).returncode != 0
    assert _run_pages_step(guard, tmp_path, current, current, _qualifying_run(current)).returncode == 0
    # Échec API => refus, même si stdout semble correct.
    assert _run_pages_step(guard, tmp_path, current, current, _qualifying_run(current), api_status=1).returncode != 0
    # Le dispatch manuel contrôlé conserve sa sémantique : seuls les gardes
    # automatiques sont conditionnels, la qualification CI reste obligatoire.
    manual = _qualifying_run(old, event="workflow_dispatch")
    assert _run_pages_step(qualify, tmp_path, old, current, manual, event="workflow_dispatch").returncode == 0


def test_pages_keeps_exact_ci_gates_with_current_main(tmp_path) -> None:
    qualify = next(step for step in _steps(_load("pages.yml"), "build") if step.get("name") == "Verify qualifying CI provenance")
    assert "if" not in qualify
    current = "b" * 40
    # La nouvelle égalité au main ne remplace jamais la preuve CI.
    assert _run_pages_step(qualify, tmp_path, current, current, _qualifying_run(current)).returncode == 0
    for overrides in (
        {"conclusion": "failure"}, {"status": "in_progress"},
        {"head_branch": "feature"}, {"head_sha": "a" * 40},
        {"id": 124}, {"path": ".github/workflows/other.yml"},
    ):
        result = _run_pages_step(qualify, tmp_path, current, current, _qualifying_run(current, **overrides))
        assert result.returncode != 0, overrides
    pr = _qualifying_run(current, event="pull_request")
    assert _run_pages_step(qualify, tmp_path, current, current, pr, event="pull_request").returncode != 0


def test_pages_rechecks_automatic_main_immediately_before_deploy(tmp_path) -> None:
    steps = _steps(_load("pages.yml"), "build")
    index = next(i for i, step in enumerate(steps) if step.get("name") == "Reject stale automatic deployment")
    assert steps[index - 1]["name"] == "Upload Pages Artifact"
    assert steps[index + 1]["name"] == "Deploy to GitHub Pages"
    guard = steps[index]
    assert guard["if"] == "github.event_name == 'workflow_run'"
    assert not guard.get("continue-on-error")
    old, current = "a" * 40, "b" * 40
    # Le contenu A était encore courant au début, B arrive pendant les validations.
    assert _run_pages_step(steps[0], tmp_path, old, old, _qualifying_run(old)).returncode == 0
    assert _run_pages_step(guard, tmp_path, old, current, _qualifying_run(old)).returncode != 0
    assert _run_pages_step(guard, tmp_path, current, current, _qualifying_run(current)).returncode == 0
    assert _run_pages_step(guard, tmp_path, current, "", _qualifying_run(current)).returncode != 0
    assert _run_pages_step(guard, tmp_path, current, current, _qualifying_run(current), api_status=1).returncode != 0
