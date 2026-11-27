"""Start the local dashboard without market or model API calls."""

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys

from tradebot.config import ConfigurationError, load_settings
from tradebot.web.server import create_server
from tradebot.web.service import DashboardService


def _port(value: str) -> int:
    try:
        number = int(value)
        if not 0 <= number <= 65535:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError("Port harus angka 0 sampai 65535.") from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dashboard lokal. Tanpa koneksi API atau pengiriman order.")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--snapshot", type=Path, help="JSON MarketSnapshot lokal opsional; bukan koneksi feed live")
    parser.add_argument("--port", type=_port, default=8765)
    args = parser.parse_args(argv)
    try:
        settings = load_settings(args.config)
        server = create_server(DashboardService(settings, args.snapshot), port=args.port)
    except ConfigurationError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print("Server lokal tidak bisa dimulai. Periksa konfigurasi dan port.", file=sys.stderr)
        return 2
    print(f"Tradebot lokal: http://127.0.0.1:{server.server_port}", flush=True)
    print("Hanya analisis. Tidak ada order atau koneksi API eksternal.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
