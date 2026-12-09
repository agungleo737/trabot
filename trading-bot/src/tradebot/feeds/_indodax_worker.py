"""Internal one-shot public GET worker; no account or order interfaces."""

import json

from tradebot.feeds.indodax import FeedError, IndodaxClient, read_public_json


def main() -> int:
    try:
        # Explicit transport keeps this child in-process instead of spawning again.
        snapshot = IndodaxClient(get_json=read_public_json).fetch()
    except FeedError as exc:
        print(json.dumps({"error": exc.reason}))
        return 1
    print(snapshot.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
