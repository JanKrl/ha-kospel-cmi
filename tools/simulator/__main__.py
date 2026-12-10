"""CLI entrypoint for running the local Kospel HTTP device simulator."""

from __future__ import annotations

import argparse
import logging

from aiohttp import web

from .server import DeviceType, create_app


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a local Kospel HTTP device simulator (either ekco_m3 or ppe4)."
    )
    parser.add_argument(
        "--device",
        choices=["ekco_m3", "ppe4"],
        default="ekco_m3",
        help="Device model to simulate (default: ekco_m3).",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Bind port (default: 8080).",
    )
    parser.add_argument(
        "--state",
        default=None,
        help="Optional path to custom YAML register fixture.",
    )
    parser.add_argument(
        "--device-id",
        type=int,
        default=65,
        help="C.MI device ID for ekco_m3 mode (default: 65).",
    )
    parser.add_argument(
        "--serial",
        default=None,
        help="Optional serial number override.",
    )
    parser.add_argument(
        "--no-reactions",
        action="store_true",
        help="Disable firmware-like register reactions on write.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Start the simulator HTTP server."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = _parse_args(argv)
    device_type: DeviceType = args.device
    app = create_app(
        device_type=device_type,
        state_file=args.state,
        device_id=args.device_id,
        serial_number=args.serial,
        enable_reactions=not args.no_reactions,
    )
    web.run_app(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
