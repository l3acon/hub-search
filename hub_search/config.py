"""Parse ansible.cfg galaxy server configuration."""

import configparser
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union


@dataclass
class GalaxyServer:
    name: str
    url: str
    token: Optional[str] = None
    auth_url: Optional[str] = None


@dataclass
class Config:
    servers: list[GalaxyServer] = field(default_factory=list)
    db_path: Path = field(default_factory=lambda: Path("~/.cache/hub-search/index.db").expanduser())

    @property
    def redhat_servers(self) -> list[GalaxyServer]:
        return [s for s in self.servers if "console.redhat.com" in s.url]


def load_config(
    ansible_cfg: Union[str, Path] = "/etc/ansible/ansible.cfg",
    db_path: Optional[Union[str, Path]] = None,
) -> Config:
    parser = configparser.ConfigParser()
    parser.read(str(ansible_cfg))

    server_list_raw = parser.get("galaxy", "server_list", fallback="")
    server_names = [s.strip() for s in server_list_raw.split(",") if s.strip()]

    servers = []
    for name in server_names:
        section = f"galaxy_server.{name}"
        if not parser.has_section(section):
            continue
        servers.append(
            GalaxyServer(
                name=name,
                url=parser.get(section, "url", fallback="").rstrip("/"),
                token=parser.get(section, "token", fallback=None),
                auth_url=parser.get(section, "auth_url", fallback=None),
            )
        )

    config = Config(servers=servers)
    if db_path:
        config.db_path = Path(db_path).expanduser()

    return config
