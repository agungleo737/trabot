import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def invoke(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "tradebot", *args], cwd=ROOT, env=env,
        text=True, capture_output=True, timeout=15,
    )


def test_cli_validates_without_starting_trading():
    result = invoke("--config", "configs/paper.yaml")
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["mode"] == "paper"
    assert output["symbols"] == ["SIM/USDT"]
    assert output["configuration_valid"] is True
    assert output["trading_enabled"] is False
    assert result.stderr == ""


@pytest.mark.parametrize("text", [
    "api_key: PRIVATE_SENTINEL\nsymbols: [SIM/USDT]",
    "symbols: [PRIVATE_SENTINEL",
    "mode: live\nsymbols: [SIM/USDT]",
])
def test_invalid_cli_config_is_safe_and_nonzero(tmp_path, text):
    path = tmp_path / "bad.yaml"
    path.write_text(text, encoding="utf-8")
    result = invoke("--config", str(path))
    assert result.returncode == 2
    assert "PRIVATE_SENTINEL" not in result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


def test_cli_requires_explicit_config():
    result = invoke()
    assert result.returncode == 2
