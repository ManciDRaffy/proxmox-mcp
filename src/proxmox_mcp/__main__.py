"""Entry point: run the Proxmox FastMCP server over stdio.

Usage:
    python -m proxmox_mcp
"""

from proxmox_mcp.server import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
