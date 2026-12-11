# Copyright 2026 Booz Allen Hamilton Inc.
# SPDX-License-Identifier: Apache-2.0
"""The TCP port the foundry AWS MCP servers listen on.

`FOUNDRY_AWS_UTILITIES_PORT` sets it for all three servers, like the package's other
`FOUNDRY_AWS_UTILITIES_*` settings; unset, it is 8000, the port they have always used.
"""

import os

DEFAULT_PORT = 8000
PORT_ENV_VAR = "FOUNDRY_AWS_UTILITIES_PORT"
MAX_PORT = 65535


def server_port() -> int:
    """The port from `FOUNDRY_AWS_UTILITIES_PORT`, or `DEFAULT_PORT` when it is unset or blank.

    Raises:
        ValueError: If the variable is not a whole number from 1 to 65535.
    """
    raw = os.getenv(PORT_ENV_VAR, "").strip()
    if not raw:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError:
        raise ValueError(f"{PORT_ENV_VAR} must be a port number, got {raw!r}") from None
    return validated(port, PORT_ENV_VAR)


def validated(port: int, name: str = "port") -> int:
    """`port` when it is a port number from 1 to 65535; `name` says which setting it came from.

    Raises:
        ValueError: If `port` is outside that range.
    """
    if not 1 <= port <= MAX_PORT:
        raise ValueError(f"{name} must be from 1 to {MAX_PORT}, got {port}")
    return port
