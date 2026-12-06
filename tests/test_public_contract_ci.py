from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_ci_uses_the_immutable_public_contract() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "safe_load" not in workflow
    assert "Contrôle YAML de secours" not in workflow
    assert "CONTRACT_VERSION: " not in workflow.split("qualified-pages-artifact")[0].split("steps:")[0]
    assert "data['contract_source_sha']" in workflow
    assert "cookigram-contract.git@${CONTRACT_SHA}" in workflow
    assert "python -m cookigram_contract validate ." in workflow
    assert '"refs/tags/v${CONTRACT_VERSION}"' in workflow
    assert '"refs/tags/v${CONTRACT_VERSION}^{}"' in workflow
    assert "[0-9a-f]{40}" in workflow
    assert "ambiguous duplicate Contract tag reference" in workflow
    assert "cut -f1" not in workflow


def test_public_contract_docs_describe_the_pinned_contract() -> None:
    docs = (ROOT / "docs/PUBLIC-CONTRACT.md").read_text(encoding="utf-8")

    assert "CONTRACT_VERSION=1.2.0" in docs
    assert "`v1.2.0`" in docs
    assert "bf7e88cf9347df94cea114ec7c7111f100849b47" in docs
    assert "références directe et peeled" in docs
    assert "CORE_SSH_KEY" in docs
    assert "cookigram_contract validate" in docs
