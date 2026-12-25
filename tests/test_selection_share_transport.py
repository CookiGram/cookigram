"""Run the selection consumer transport contract in the existing public CI."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_selection_share_transport():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required for the consumer JavaScript test")
    test_file = Path(__file__).with_name("selection-share-transport.test.mjs")
    subprocess.run([node, "--test", str(test_file)], check=True, timeout=30)
