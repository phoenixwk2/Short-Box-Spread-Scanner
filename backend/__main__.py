"""Run the local backend: `python -m backend` (add --demo for synthetic data, no broker needed). Loopback only."""
import argparse

import uvicorn

from . import config
from .app import create_app
from .benchmarks import DemoBenchmarks
from .providers import get_provider

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="serve synthetic quotes; no credentials, no network")
    args = ap.parse_args()
    app = create_app(provider_factory=(lambda: get_provider("demo")) if args.demo else None,
                     benchmarks=DemoBenchmarks() if args.demo else None)
    print(f"Scanner page and API: http://127.0.0.1:{config.port()}/  (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=config.port(), log_level="info")
