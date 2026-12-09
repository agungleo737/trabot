"""Hard lifetime boundary for public-network work, including DNS/body stalls."""

import json
import os
import subprocess
import sys
from collections.abc import Sequence

from tradebot.data.validation import MarketSnapshot
from tradebot.feeds.indodax import FeedError


MAX_OUTPUT_BYTES = 2_000_000


def fetch_isolated(*, command: Sequence[str] | None = None, timeout_seconds: float = 20) -> MarketSnapshot:
    """Reap the child before returning; the deadline is below poller stop's 35s."""
    if isinstance(timeout_seconds, bool) or not 0 < timeout_seconds <= 20:
        raise FeedError("source_unavailable")
    args = list(command) if command is not None else [sys.executable, "-I", "-B", "-m", "tradebot.feeds._indodax_worker"]
    allowed_env = ("SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "USERPROFILE", "HOME", "LOCALAPPDATA", "APPDATA",
                   "TEMP", "TMP", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")
    env = {name: os.environ[name] for name in allowed_env if name in os.environ}
    child = None
    try:
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            payload, _ = child.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)
            raise FeedError("source_unavailable") from None
        if len(payload) > MAX_OUTPUT_BYTES:
            raise FeedError("response_too_large")
        if child.returncode != 0:
            try:
                reason = json.loads(payload).get("error")
            except (ValueError, AttributeError, UnicodeError):
                reason = "source_unavailable"
            raise FeedError(reason if isinstance(reason, str) else "source_unavailable")
        return MarketSnapshot.model_validate_json(payload)
    except FeedError:
        raise
    except Exception:
        raise FeedError("source_unavailable") from None
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=2)
            if child.stdout is not None:
                child.stdout.close()
