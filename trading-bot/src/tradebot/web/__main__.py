"""Start a local read-only dashboard; public data requires explicit opt-in."""

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys

from tradebot.config import ConfigurationError, load_settings
from tradebot.feeds.indodax import IndodaxClient
from tradebot.feeds.polling import SnapshotPoller
from tradebot.web.public import PublicDashboardService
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


def _feed(value: str) -> str:
    if value != "indodax":
        raise argparse.ArgumentTypeError("Feed publik yang tersedia hanya indodax.")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dashboard lokal read-only. Feed publik opsional; tidak ada akun atau order.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path, help="Konfigurasi paper/snapshot lokal, tanpa API eksternal")
    source.add_argument("--public-feed", type=_feed, metavar="indodax", help="Opt-in data publik BTC/IDR 1 jam, tanpa akun")
    parser.add_argument("--snapshot", type=Path, help="JSON MarketSnapshot lokal opsional; bukan koneksi feed live")
    parser.add_argument("--port", type=_port, default=8765)
    args = parser.parse_args(argv)
    if args.public_feed and args.snapshot is not None:
        parser.error("Snapshot lokal tidak dapat digabung dengan feed publik.")
    poller = None
    try:
        if args.public_feed:
            poller = SnapshotPoller(IndodaxClient().fetch)
            service = PublicDashboardService(poller)
        else:
            settings = load_settings(args.config)
            service = DashboardService(settings, args.snapshot)
        server = create_server(service, port=args.port)
    except ConfigurationError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print("Server lokal tidak bisa dimulai. Periksa konfigurasi dan port.", file=sys.stderr)
        return 2
    worker_stopped = True
    try:
        if poller is not None:
            poller.start()
        print(f"Tradebot lokal: http://127.0.0.1:{server.server_port}", flush=True)
        print("Data publik Indodax BTC/IDR, 1 jam. Tanpa akun, order atau biaya model." if poller is not None
              else "Hanya analisis. Tidak ada order atau koneksi API eksternal.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    finally:
        try:
            server.server_close()
        finally:
            if poller is not None:
                worker_stopped = poller.stop()
                if not worker_stopped:
                    print("Pengambilan data belum selesai berhenti.", file=sys.stderr)
    return 0 if worker_stopped else 2


if __name__ == "__main__":
    raise SystemExit(main())
