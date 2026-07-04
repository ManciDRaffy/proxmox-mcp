import time
from datetime import datetime

from proxmox_mcp.config import config
from proxmox_mcp.client import ProxmoxClient

_cache_at: float | None = None
_cache_snapshot: dict | None = None


def invalidate_cluster_snapshot_cache() -> None:
    """Clear the cache (for tests or a forced refresh)."""
    global _cache_at, _cache_snapshot
    _cache_at = None
    _cache_snapshot = None


def _client() -> ProxmoxClient:
    if not config.proxmox_api_url:
        raise RuntimeError("PROXMOX_API_URL is not configured")
    return ProxmoxClient(config.proxmox_api_url, config.proxmox_token, config.proxmox_verify_ssl)


def _pct(used: float | int, total: float | int) -> float:
    if not total:
        return 0.0
    return round(used / total * 100, 1)


def _node_row(r: dict) -> dict:
    mem = r.get("mem", 0) or 0
    maxmem = r.get("maxmem", 0) or 0
    return {
        "name": r["node"],
        "status": r.get("status", "unknown"),
        "cpu_percent": round((r.get("cpu", 0) or 0) * 100, 1),
        "mem_used_bytes": mem,
        "mem_total_bytes": maxmem,
        "mem_percent": _pct(mem, maxmem),
    }


def _lxc_row(r: dict) -> dict:
    row: dict = {
        "vmid": r["vmid"],
        "name": r.get("name") or str(r["vmid"]),
        "node": r["node"],
        "status": r.get("status", "unknown"),
        "cpu_percent": round((r.get("cpu") or 0) * 100, 1),
    }
    mem = r.get("mem")
    maxmem = r.get("maxmem")
    row["mem_percent"] = _pct(mem or 0, maxmem or 0)
    return row


def _vm_row(r: dict) -> dict:
    return {
        "vmid": r["vmid"],
        "name": r.get("name") or str(r["vmid"]),
        "node": r["node"],
        "status": r.get("status", "unknown"),
    }


def _storage_row(r: dict) -> dict:
    maxdisk = r.get("maxdisk", 0) or 0
    disk = r.get("disk", 0) or 0
    percent = _pct(disk, maxdisk) if maxdisk > 0 else 0.0
    return {
        "name": r["storage"],
        "node": r["node"],
        "used_bytes": disk,
        "total_bytes": maxdisk,
        "percent": percent,
        "warn": percent >= 85,
    }


def _load_cluster_resources() -> list:
    client = _client()
    try:
        raw = client.get("/cluster/resources")
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(str(e)) from e
    return raw if isinstance(raw, list) else []


def _build_cluster_snapshot(resources: list) -> dict:

    nodes = sorted(
        [_node_row(r) for r in resources if r.get("type") == "node"],
        key=lambda n: n["name"],
    )
    lxcs = [_lxc_row(r) for r in resources if r.get("type") == "lxc"]
    vms = [_vm_row(r) for r in resources if r.get("type") == "qemu"]
    storages = sorted(
        [
            _storage_row(r)
            for r in resources
            if r.get("type") == "storage" and (r.get("maxdisk", 0) or 0) > 0
        ],
        key=lambda s: (s["node"], s["name"]),
    )

    nodes_online = sum(1 for n in nodes if n["status"] == "online")
    lxc_running = sum(1 for lxc in lxcs if lxc["status"] == "running")
    vm_running = sum(1 for vm in vms if vm["status"] == "running")
    storage_warn = sum(1 for s in storages if s["warn"])
    has_issues = (
        any(n["status"] != "online" for n in nodes)
        or any(lxc["status"] != "running" for lxc in lxcs)
        or any(vm["status"] != "running" for vm in vms)
        or storage_warn > 0
    )

    return {
        "configured": True,
        "fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "summary": {
            "nodes_online": nodes_online,
            "nodes_total": len(nodes),
            "lxc_running": lxc_running,
            "lxc_total": len(lxcs),
            "vm_running": vm_running,
            "vm_total": len(vms),
            "storage_total": len(storages),
            "storage_warn": storage_warn,
            "has_issues": has_issues,
        },
        "nodes": nodes,
        "lxcs": lxcs,
        "vms": vms,
        "storages": storages,
    }


def fetch_cluster_snapshot() -> dict:
    """Load /cluster/resources and return a structured dict for API/UI use."""
    global _cache_at, _cache_snapshot

    ttl = config.proxmox_cluster_cache_seconds
    now = time.monotonic()
    if (
        ttl > 0
        and _cache_snapshot is not None
        and _cache_at is not None
        and (now - _cache_at) < ttl
    ):
        return _cache_snapshot

    snapshot = _build_cluster_snapshot(_load_cluster_resources())
    if ttl > 0:
        _cache_at = now
        _cache_snapshot = snapshot
    return snapshot
