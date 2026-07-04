
from mcp.server.fastmcp import FastMCP

from proxmox_mcp.config import config
from proxmox_mcp.client import ProxmoxClient
from proxmox_mcp.cluster import fetch_cluster_snapshot

mcp = FastMCP("proxmox")

_VM_ACTIONS = {"start", "stop", "shutdown", "reset", "suspend", "resume"}
_CT_ACTIONS = {"start", "stop", "shutdown", "reboot", "suspend", "resume"}
_NODE_ACTIONS = {"reboot", "shutdown"}


def _client() -> ProxmoxClient:
    if not config.proxmox_api_url:
        raise RuntimeError("PROXMOX_API_URL is not configured")
    return ProxmoxClient(config.proxmox_api_url, config.proxmox_token, config.proxmox_verify_ssl)


# ── READ ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def proxmox_status() -> str:
    """Return the current state of the Proxmox cluster: nodes, VMs, containers, and storage."""
    snapshot = fetch_cluster_snapshot()
    nodes = snapshot["nodes"]
    vms = snapshot["vms"]
    containers = snapshot["lxcs"]
    storages = snapshot["storages"]

    lines = ["## Proxmox Cluster Status"]

    lines.append(f"\n### Nodes ({len(nodes)})")
    for n in nodes:
        status = "online" if n["status"] == "online" else "OFFLINE"
        lines.append(
            f"- {n['name']}: {status} | CPU {n['cpu_percent']:.1f}% | RAM {n['mem_percent']:.1f}%"
        )

    running_vms = [v for v in vms if v.get("status") == "running"]
    stopped_vms = [v for v in vms if v.get("status") != "running"]
    lines.append(f"\n### VMs: {len(running_vms)} running, {len(stopped_vms)} stopped")
    for v in stopped_vms:
        lines.append(f"  - STOPPED: {v['name']} (vmid {v['vmid']}) on {v['node']}")

    running_ct = [c for c in containers if c.get("status") == "running"]
    stopped_ct = [c for c in containers if c.get("status") != "running"]
    lines.append(f"\n### Containers: {len(running_ct)} running, {len(stopped_ct)} stopped")
    for c in stopped_ct:
        lines.append(f"  - STOPPED: {c['name']} (vmid {c['vmid']}) on {c['node']}")

    lines.append(f"\n### Storage ({len(storages)} pools)")
    for s in storages:
        pct = s["percent"]
        warn = " [WARNING: >=85%]" if pct >= 85 else ""
        lines.append(f"- {s['name']} ({s['node']}): {pct:.1f}%{warn}")

    return "\n".join(lines)


@mcp.tool()
def proxmox_find(name: str) -> str:
    """
    Find a VM or container by name (partial matches are supported).
    Returns the vmid, node, and type — useful before running admin actions.
    """
    client = _client()
    raw = client.get("/cluster/resources")
    resources: list = raw if isinstance(raw, list) else []
    needle = name.lower()
    matches = [
        r for r in resources
        if r["type"] in ("qemu", "lxc") and needle in str(r.get("name", "")).lower()
    ]
    if not matches:
        return f"No VM or container found with name '{name}'."
    lines = [f"Matches for '{name}':"]
    for r in matches:
        lines.append(
            f"- {r.get('name', '(unnamed)')} | vmid {r['vmid']} | node {r['node']} "
            f"| type {r['type']} | status {r.get('status', '?')}"
        )
    return "\n".join(lines)


@mcp.tool()
def proxmox_task_status(node: str, upid: str) -> str:
    """Check the status of a running or completed Proxmox task by its UPID."""
    client = _client()
    log_data = client.get(f"/nodes/{node}/tasks/{upid}/log")
    entries = log_data if isinstance(log_data, list) else []
    lines = [f"Task {upid}:"]
    for e in entries[-20:]:
        lines.append(f"  {e.get('t', '')}  {e.get('n', '')}  {e.get('d', '')}")
    try:
        status_data = client.get(f"/nodes/{node}/tasks/{upid}/status")
        if isinstance(status_data, dict):
            lines.insert(1, f"Status: {status_data.get('status', '?')} | exitstatus: {status_data.get('exitstatus', '?')}")
    except RuntimeError:
        pass
    return "\n".join(lines)


# ── VM ACTIONS ────────────────────────────────────────────────────────────────

@mcp.tool()
def proxmox_vm_action(node: str, vmid: int, action: str) -> str:
    """
    Run a lifecycle action on a VM.
    action: start | stop | shutdown | reset | suspend | resume
    """
    if action not in _VM_ACTIONS:
        return f"Unknown action '{action}'. Allowed: {', '.join(sorted(_VM_ACTIONS))}"
    client = _client()
    result = client.post(f"/nodes/{node}/qemu/{vmid}/status/{action}")
    upid = result if isinstance(result, str) else result.get("data", result) if isinstance(result, dict) else str(result)
    return f"VM {vmid} on {node}: '{action}' started. Task: {upid}"


@mcp.tool()
def proxmox_delete_vm(node: str, vmid: int) -> str:
    """
    Permanently delete a VM (the VM must be stopped first).
    Returns the task UPID — use proxmox_task_status to check whether it finished.
    """
    client = _client()
    result = client.delete(f"/nodes/{node}/qemu/{vmid}")
    upid = result if isinstance(result, str) else result.get("data", result) if isinstance(result, dict) else str(result)
    return f"VM {vmid} on {node}: deletion started. Task: {upid}"


# ── CONTAINER ACTIONS ─────────────────────────────────────────────────────────

@mcp.tool()
def proxmox_container_action(node: str, vmid: int, action: str) -> str:
    """
    Run a lifecycle action on a container.
    action: start | stop | shutdown | reboot | suspend | resume
    """
    if action not in _CT_ACTIONS:
        return f"Unknown action '{action}'. Allowed: {', '.join(sorted(_CT_ACTIONS))}"
    client = _client()
    result = client.post(f"/nodes/{node}/lxc/{vmid}/status/{action}")
    upid = result if isinstance(result, str) else result.get("data", result) if isinstance(result, dict) else str(result)
    return f"Container {vmid} on {node}: '{action}' started. Task: {upid}"


@mcp.tool()
def proxmox_delete_container(node: str, vmid: int) -> str:
    """
    Permanently delete a container (the container must be stopped first).
    Returns the task UPID — use proxmox_task_status to check whether it finished.
    """
    client = _client()
    result = client.delete(f"/nodes/{node}/lxc/{vmid}")
    upid = result if isinstance(result, str) else result.get("data", result) if isinstance(result, dict) else str(result)
    return f"Container {vmid} on {node}: deletion started. Task: {upid}"


# ── NODE ACTIONS ──────────────────────────────────────────────────────────────

@mcp.tool()
def proxmox_node_action(node: str, action: str) -> str:
    """
    Run an action on a Proxmox node.
    action: reboot | shutdown
    """
    if action not in _NODE_ACTIONS:
        return f"Unknown action '{action}'. Allowed: {', '.join(sorted(_NODE_ACTIONS))}"
    client = _client()
    result = client.post(f"/nodes/{node}/status", {"command": action})
    return f"Node {node}: '{action}' triggered. Result: {result}"


if __name__ == "__main__":
    mcp.run()
