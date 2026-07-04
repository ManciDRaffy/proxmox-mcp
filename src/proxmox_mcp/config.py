"""Standalone configuration for the Proxmox MCP server.

All settings are read from environment variables; there are no hardcoded
defaults for the connection endpoint or credentials. This keeps the server
portable and free of any host-specific literals.

Environment variables:
    PROXMOX_API_URL               Base URL of the Proxmox VE API
                                  (e.g. https://proxmox.example.com:8006).
                                  Required at runtime.
    PROXMOX_TOKEN                 API token in the form
                                  "USER@REALM!TOKENID=UUID".
    PROXMOX_VERIFY_SSL            "false" disables TLS certificate
                                  verification; anything else keeps it on
                                  (default: enabled).
    PROXMOX_CLUSTER_CACHE_SECONDS Cache TTL for cluster snapshots, in
                                  seconds (default: 30). Set to 0 to disable
                                  caching.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    # python-dotenv is optional; environment variables can be set directly.
    pass


@dataclass
class Config:
    proxmox_api_url: str = field(
        default_factory=lambda: os.getenv("PROXMOX_API_URL", "")
    )
    proxmox_token: str = field(
        default_factory=lambda: os.getenv("PROXMOX_TOKEN", "")
    )
    proxmox_verify_ssl: bool = field(
        default_factory=lambda: os.getenv("PROXMOX_VERIFY_SSL", "true").lower()
        != "false"
    )
    proxmox_cluster_cache_seconds: int = field(
        default_factory=lambda: int(os.getenv("PROXMOX_CLUSTER_CACHE_SECONDS", "30"))
    )


config = Config()
