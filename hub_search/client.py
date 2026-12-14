"""Galaxy API client with pagination support."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import requests

from .auth import get_access_token
from .config import GalaxyServer

logger = logging.getLogger(__name__)

COLLECTIONS_INDEX_PATH = "v3/plugin/ansible/content/{repo}/collections/index/"
PAGE_SIZE = 100


@dataclass
class CollectionInfo:
    namespace: str
    name: str
    version: str
    description: str
    tags: list[str]
    contents: list[dict[str, str]]
    dependencies: dict[str, str]
    download_count: int
    repository: str
    server_name: str

    @property
    def fqcn(self) -> str:
        return f"{self.namespace}.{self.name}"


class HubClient:
    def __init__(self, server: GalaxyServer, session: Optional[requests.Session] = None):
        self.server = server
        self.session = session or requests.Session()
        self._repo_name = self._extract_repo_name()

    def _extract_repo_name(self) -> str:
        """Extract the repo name (published/validated) from the server URL."""
        parts = self.server.url.rstrip("/").split("/")
        return parts[-1] if parts else "published"

    def _get_headers(self) -> dict[str, str]:
        if not self.server.token:
            return {}
        if "console.redhat.com" in self.server.url:
            access_token = get_access_token(
                self.server.token.strip(), self.server.auth_url
            )
            return {"Authorization": f"Bearer {access_token}"}
        return {"Authorization": f"Token {self.server.token.strip()}"}

    def _api_url(self, path: str) -> str:
        """Build full API URL from a relative path."""
        base = self.server.url.rstrip("/") + "/"
        return urljoin(base, path)

    def _get(self, url: str) -> dict[str, Any]:
        """Make an authenticated GET request."""
        if not url.startswith("http"):
            parsed = urlparse(self.server.url)
            url = f"{parsed.scheme}://{parsed.netloc}{url}"

        resp = self.session.get(url, headers=self._get_headers(), timeout=30)
        resp.raise_for_status()
        return resp.json()

    def get_collection_count(self) -> int:
        path = COLLECTIONS_INDEX_PATH.format(repo=self._repo_name)
        url = self._api_url(path) + "?limit=1"
        data = self._get(url)
        return data["meta"]["count"]

    def iter_collections(self) -> Iterator[dict[str, Any]]:
        """Paginate through all collections in this server's repo."""
        path = COLLECTIONS_INDEX_PATH.format(repo=self._repo_name)
        url = self._api_url(path) + f"?limit={PAGE_SIZE}&offset=0"

        while url:
            data = self._get(url)
            yield from data.get("data", [])
            url = data.get("links", {}).get("next")

    def get_collection_version(self, namespace: str, name: str, version: str) -> dict[str, Any]:
        path = COLLECTIONS_INDEX_PATH.format(repo=self._repo_name)
        url = self._api_url(f"{path}{namespace}/{name}/versions/{version}/")
        return self._get(url)

    def get_docs_blob(self, namespace: str, name: str, version: str) -> dict[str, Any]:
        path = COLLECTIONS_INDEX_PATH.format(repo=self._repo_name)
        url = self._api_url(f"{path}{namespace}/{name}/versions/{version}/docs-blob/")
        try:
            return self._get(url)
        except requests.HTTPError:
            return {}

    def fetch_full_collection_info(self, collection: dict[str, Any]) -> CollectionInfo:
        """Fetch full metadata for a single collection entry."""
        namespace = collection["namespace"]
        name = collection["name"]
        version = collection["highest_version"]["version"]

        version_data = self.get_collection_version(namespace, name, version)
        metadata = version_data.get("metadata", {})

        return CollectionInfo(
            namespace=namespace,
            name=name,
            version=version,
            description=metadata.get("description", "") or "",
            tags=metadata.get("tags", []) or [],
            contents=metadata.get("contents", []) or [],
            dependencies=metadata.get("dependencies", {}) or {},
            download_count=collection.get("download_count", 0),
            repository=self._repo_name,
            server_name=self.server.name,
        )
