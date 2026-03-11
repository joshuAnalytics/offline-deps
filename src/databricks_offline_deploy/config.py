"""
Load offline-deploy config from environment variables and optional config file.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_ENV_PREFIX = "DATABRICKS_OFFLINE_"
CONFIG_FILENAME = "databricks-offline.yml"


@dataclass
class OfflineDeployConfig:
    """Configuration for offline deployment."""

    catalog: str
    schema: str
    libraries_path: str
    local_package_name: str
    requirements_path: str
    python_version: str
    restore_cmd: Optional[str] = None

    def volume_base_path(self) -> str:
        return f"/Volumes/{self.catalog}/{self.schema}/{self.libraries_path}"


def _env(key_suffix: str, default: Optional[str] = None) -> Optional[str]:
    key = f"{_ENV_PREFIX}{key_suffix}"
    val = os.environ.get(key)
    return val if val is not None else default


def _read_yaml_config(config_path: Path) -> dict:
    """Parse a simple key: value config file (one key per line)."""
    result: dict[str, str] = {}
    if not config_path.is_file():
        return result
    with open(config_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                k, v = line.split(":", 1)
                result[k.strip()] = v.strip()
    return result


def load_config(
    project_root: Optional[Path] = None,
    catalog: Optional[str] = None,
    schema: Optional[str] = None,
    libraries_path: Optional[str] = None,
    local_package_name: Optional[str] = None,
    requirements_path: Optional[str] = None,
    python_version: Optional[str] = None,
    restore_cmd: Optional[str] = None,
) -> OfflineDeployConfig:
    """
    Load config from env vars, optional databricks-offline.yml, and explicit overrides.

    Precedence: explicit args > env > config file > defaults.
    """
    root = project_root or Path.cwd()
    config_file = root / CONFIG_FILENAME
    file_cfg = _read_yaml_config(config_file)

    def resolve(key: str, explicit: Optional[str], default: str) -> str:
        env_key = key.upper().replace("-", "_")
        return (
            explicit
            or _env(env_key)
            or file_cfg.get(key)
            or default
        )

    return OfflineDeployConfig(
        catalog=resolve("catalog", catalog, "workspace"),
        schema=resolve("schema", schema, ""),
        libraries_path=resolve("libraries-path", libraries_path, "libraries"),
        local_package_name=resolve("local-package", local_package_name, ""),
        requirements_path=resolve(
            "requirements-path",
            requirements_path,
            str(root / "requirements.txt"),
        ),
        python_version=resolve("python-version", python_version, "cp311"),
        restore_cmd=restore_cmd or _env("RESTORE_CMD") or file_cfg.get("restore-cmd"),
    )
