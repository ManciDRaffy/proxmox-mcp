"""Smoke tests that do not require a live Proxmox cluster.

They verify that the package imports, that the FastMCP server registers the
expected tool names, and that configuration is driven purely by environment
variables. All network access is mocked.
"""

from __future__ import annotations

import asyncio
import importlib
from unittest import mock

import pytest

EXPECTED_TOOLS = {
    "proxmox_status",
    "proxmox_find",
    "proxmox_task_status",
    "proxmox_vm_action",
    "proxmox_delete_vm",
    "proxmox_container_action",
    "proxmox_delete_container",
    "proxmox_node_action",
}


def test_package_importable():
    import proxmox_mcp

    assert proxmox_mcp.__version__ == "0.1.0"


def test_submodules_importable():
    # Every module should import cleanly without a live cluster or credentials.
    for name in ("config", "client", "cluster", "server", "__main__"):
        importlib.import_module(f"proxmox_mcp.{name}")


def test_main_entrypoint_exists():
    from proxmox_mcp.__main__ import main

    assert callable(main)


def test_server_object_exists():
    from proxmox_mcp.server import mcp

    # FastMCP instance carries the server name given at construction.
    assert mcp.name == "proxmox"


def _registered_tool_names(mcp) -> set[str]:
    """Introspect a FastMCP instance for its registered tool names.

    Uses the public async ``list_tools`` API, falling back to the internal
    tool manager if the API shape differs across mcp versions.
    """
    try:
        tools = asyncio.run(mcp.list_tools())
        return {t.name for t in tools}
    except Exception:
        manager = getattr(mcp, "_tool_manager", None)
        if manager is not None and hasattr(manager, "list_tools"):
            return {t.name for t in manager.list_tools()}
        raise


def test_expected_tools_registered():
    from proxmox_mcp.server import mcp

    names = _registered_tool_names(mcp)
    assert EXPECTED_TOOLS <= names, f"missing tools: {EXPECTED_TOOLS - names}"


def test_config_reads_env(monkeypatch):
    monkeypatch.setenv("PROXMOX_API_URL", "https://pve.test:8006")
    monkeypatch.setenv("PROXMOX_TOKEN", "root@pam!mcp=abc-123")
    monkeypatch.setenv("PROXMOX_VERIFY_SSL", "true")
    monkeypatch.setenv("PROXMOX_CLUSTER_CACHE_SECONDS", "45")

    from proxmox_mcp.config import Config

    cfg = Config()
    assert cfg.proxmox_api_url == "https://pve.test:8006"
    assert cfg.proxmox_token == "root@pam!mcp=abc-123"
    assert cfg.proxmox_verify_ssl is True
    assert cfg.proxmox_cluster_cache_seconds == 45


def test_config_verify_ssl_false(monkeypatch):
    monkeypatch.setenv("PROXMOX_VERIFY_SSL", "false")
    from proxmox_mcp.config import Config

    assert Config().proxmox_verify_ssl is False


def test_config_defaults(monkeypatch):
    monkeypatch.delenv("PROXMOX_API_URL", raising=False)
    monkeypatch.delenv("PROXMOX_TOKEN", raising=False)
    monkeypatch.delenv("PROXMOX_VERIFY_SSL", raising=False)
    monkeypatch.delenv("PROXMOX_CLUSTER_CACHE_SECONDS", raising=False)

    from proxmox_mcp.config import Config

    cfg = Config()
    assert cfg.proxmox_api_url == ""
    assert cfg.proxmox_token == ""
    assert cfg.proxmox_verify_ssl is True  # default enabled
    assert cfg.proxmox_cluster_cache_seconds == 30


def test_client_builds_auth_header_and_base_url():
    from proxmox_mcp.client import ProxmoxClient

    client = ProxmoxClient("https://pve.test:8006/", "root@pam!mcp=uuid", verify_ssl=False)
    assert client._base == "https://pve.test:8006/api2/json"
    assert client._headers["Authorization"] == "PVEAPIToken=root@pam!mcp=uuid"
    assert client._verify is False


def test_client_get_parses_data_field():
    from proxmox_mcp.client import ProxmoxClient

    fake_resp = mock.Mock()
    fake_resp.raise_for_status.return_value = None
    fake_resp.json.return_value = {"data": [{"type": "node", "node": "pve1"}]}

    client = ProxmoxClient("https://pve.test:8006", "tok")
    with mock.patch("proxmox_mcp.client.requests.get", return_value=fake_resp) as get:
        data = client.get("/cluster/resources")

    assert data == [{"type": "node", "node": "pve1"}]
    get.assert_called_once()


def test_cluster_snapshot_uses_mocked_client(monkeypatch):
    monkeypatch.setenv("PROXMOX_API_URL", "https://pve.test:8006")
    monkeypatch.setenv("PROXMOX_CLUSTER_CACHE_SECONDS", "0")  # disable cache

    import proxmox_mcp.cluster as cluster_mod
    importlib.reload(cluster_mod)

    resources = [
        {"type": "node", "node": "pve1", "status": "online", "cpu": 0.1,
         "mem": 512, "maxmem": 1024},
        {"type": "qemu", "vmid": 100, "name": "web", "node": "pve1", "status": "running"},
        {"type": "lxc", "vmid": 200, "name": "pihole", "node": "pve1",
         "status": "stopped", "cpu": 0.0, "mem": 0, "maxmem": 512},
        {"type": "storage", "storage": "local", "node": "pve1",
         "disk": 90, "maxdisk": 100},
    ]

    fake_client = mock.Mock()
    fake_client.get.return_value = resources
    monkeypatch.setattr(cluster_mod, "_client", lambda: fake_client)

    snap = cluster_mod.fetch_cluster_snapshot()
    assert snap["summary"]["nodes_total"] == 1
    assert snap["summary"]["vm_running"] == 1
    assert snap["summary"]["lxc_running"] == 0
    # storage at 90% must trip the warning threshold
    assert snap["storages"][0]["warn"] is True
