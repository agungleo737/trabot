import json
from pathlib import Path
import subprocess
import sys


def test_offline_demo_persists_and_replays_real_artifacts(tmp_path):
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, str(root / "examples" / "offline_demo.py"), "--output-root", str(tmp_path)],
        cwd=root, text=True, capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["replay_matches"] is True
    assert report["history_rows"] == 3
    assert report["equity"] == "1001"
    assert report["total_pnl"] == "1"
    assert report["available_cash"] == "899"
    assert report["reserved_cash"] == "0"
    assert report["trading_enabled"] is False
    assert Path(report["database"]).is_file()
    assert Path(report["history"]).is_file()
    assert Path(report["manifest"]).is_file()
