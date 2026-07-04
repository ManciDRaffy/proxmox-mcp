import requests


class ProxmoxClient:
    def __init__(self, api_url: str, token: str, verify_ssl: bool = True):
        self._base = api_url.rstrip("/") + "/api2/json"
        self._headers = {"Authorization": f"PVEAPIToken={token}"}
        self._verify = verify_ssl

    def _handle(self, resp: requests.Response, url: str) -> dict | list:
        try:
            resp.raise_for_status()
            return resp.json().get("data") or {}
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"Proxmox HTTP error {e.response.status_code}: {url}")

    def get(self, path: str) -> dict | list:
        url = f"{self._base}/{path.lstrip('/')}"
        try:
            return self._handle(
                requests.get(url, headers=self._headers, verify=self._verify, timeout=10),
                url,
            )
        except requests.exceptions.Timeout:
            raise RuntimeError(f"Proxmox timeout: {url}")
        except requests.exceptions.ConnectionError:
            raise RuntimeError(f"Proxmox unreachable: {url}")

    def post(self, path: str, data: dict | None = None) -> dict | list:
        url = f"{self._base}/{path.lstrip('/')}"
        try:
            return self._handle(
                requests.post(url, headers=self._headers, json=data or {}, verify=self._verify, timeout=10),
                url,
            )
        except requests.exceptions.Timeout:
            raise RuntimeError(f"Proxmox timeout: {url}")
        except requests.exceptions.ConnectionError:
            raise RuntimeError(f"Proxmox unreachable: {url}")

    def delete(self, path: str) -> dict | list:
        url = f"{self._base}/{path.lstrip('/')}"
        try:
            return self._handle(
                requests.delete(url, headers=self._headers, verify=self._verify, timeout=10),
                url,
            )
        except requests.exceptions.Timeout:
            raise RuntimeError(f"Proxmox timeout: {url}")
        except requests.exceptions.ConnectionError:
            raise RuntimeError(f"Proxmox unreachable: {url}")
