"""Enforce public addresses at connection time, including redirect targets."""
from __future__ import annotations

import socket
import aiohttp

from searchcore.urls import is_private_ip, is_private_or_local_host


class PublicTCPConnector(aiohttp.TCPConnector):
    async def _resolve_host(self, host: str, port: int, traces=None):
        if is_private_or_local_host(host):
            raise aiohttp.ClientConnectionError("Local/private crawler target blocked")
        addresses = await super()._resolve_host(host, port, traces=traces)
        if not addresses or any(is_private_ip(item['host']) for item in addresses):
            raise aiohttp.ClientConnectionError("DNS resolved to a non-public address")
        return addresses
