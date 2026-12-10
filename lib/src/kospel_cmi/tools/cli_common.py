"""Shared CLI argument parsing and HTTP client context for register scanner tools."""

import argparse
import sys
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import AsyncIterator

import aiohttp

from ..kospel.cmi import CmiClient, CmiClientProtocol


def add_backend_arguments(parser: argparse.ArgumentParser) -> None:
    """Add --url argument to the parser."""
    parser.add_argument(
        "--url",
        type=str,
        help="Heater base URL (e.g. http://192.168.1.1/api/dev/65)",
    )


def add_scan_arguments(parser: argparse.ArgumentParser) -> None:
    """Add start_register and count positional arguments to the parser."""
    parser.add_argument(
        "start_register",
        nargs="?",
        default="0b00",
        help="Starting register address (default: 0b00)",
    )
    parser.add_argument(
        "count",
        nargs="?",
        type=int,
        default=256,
        help="Number of registers to read (default: 256)",
    )


def _validate_backend_args(args: argparse.Namespace) -> bool:
    """Validate --url argument. Print error to stderr and return False on failure."""
    if not getattr(args, "url", None):
        print(
            "Error: Specify --url (e.g. http://192.168.1.1/api/dev/65).",
            file=sys.stderr,
        )
        return False
    return True


@asynccontextmanager
async def _http_client_context(
    args: argparse.Namespace,
) -> AsyncIterator[CmiClientProtocol]:
    """Async context manager yielding a CmiClient bound to a managed ClientSession."""
    async with aiohttp.ClientSession() as session:
        assert args.url is not None
        yield CmiClient(session, args.url)


def backend_context(
    args: argparse.Namespace,
) -> AbstractAsyncContextManager[CmiClientProtocol] | None:
    """Validate --url arg and return an async context manager yielding CmiClient.

    Returns None on validation failure (error printed to stderr).
    """
    if not _validate_backend_args(args):
        return None
    return _http_client_context(args)
