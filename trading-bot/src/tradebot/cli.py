"""Validate development fixtures for the Claude-powered trading application."""

import argparse
import json
from pathlib import Path
import sys
from collections.abc import Sequence

from tradebot.config import ConfigurationError, load_settings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Claude API trading application: validate development settings only. Does not call Claude, connect market data, or trade.")
    parser.add_argument("--config", required=True, type=Path, help="Path to development paper YAML; not a live connection")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
    except ConfigurationError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({
        "configuration_valid": True,
        "trading_enabled": False,
        "mode": settings.mode,
        "venue": settings.venue,
        "symbols": list(settings.symbols),
        "timeframe": settings.timeframe,
    }, sort_keys=True))
    return 0
