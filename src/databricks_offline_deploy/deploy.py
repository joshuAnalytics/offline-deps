"""
Orchestrate convert -> bundle deploy -> restore for offline deployment.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .config import OfflineDeployConfig
from .convert import convert_requirements_to_offline


def deploy_offline(
    target: str,
    config: OfflineDeployConfig,
    project_root: Optional[Path] = None,
    restore_from_backup: bool = True,
    restore_cmd: Optional[str] = None,
    bundle_deploy_cmd: Optional[str] = None,
    verbose: bool = True,
) -> int:
    """
    Convert requirements to volume paths, run bundle deploy, then restore requirements.

    If restore_from_backup is True (default), requirements.txt is backed up before
    conversion and restored from backup after deploy. Otherwise restore_cmd is run
    (e.g. "uv export --no-hashes -o requirements.txt").

    Returns exit code: 0 on success, non-zero on failure.
    """
    root = project_root or Path.cwd()
    req_path = Path(config.requirements_path)
    if not req_path.is_absolute():
        req_path = root / req_path
    req_path = req_path.resolve()

    if not req_path.is_file():
        print(f"Requirements file not found: {req_path}", file=sys.stderr)
        return 1

    backup_path: Optional[Path] = None
    if restore_from_backup:
        fd, backup_path_str = tempfile.mkstemp(suffix=".requirements.txt")
        backup_path = Path(backup_path_str)
        try:
            shutil.copy2(req_path, backup_path)
        finally:
            os.close(fd)

    try:
        convert_requirements_to_offline(
            input_file=str(req_path),
            output_file=str(req_path),
            volume_base_path=config.volume_base_path(),
            local_package_name=config.local_package_name,
            python_version=config.python_version,
            verbose=verbose,
        )

        cmd = bundle_deploy_cmd or f"databricks bundle deploy --target {target}"
        if verbose:
            print(f"\nRunning: {cmd}\n")
        result = subprocess.run(cmd, shell=True)
        if result.returncode != 0:
            if verbose:
                print("Bundle deploy failed.", file=sys.stderr)
            _restore(req_path, backup_path, restore_cmd or config.restore_cmd, verbose)
            return result.returncode

        _restore(req_path, backup_path, restore_cmd or config.restore_cmd, verbose)
        return 0
    except Exception as e:
        if verbose:
            print(f"Error: {e}", file=sys.stderr)
        _restore(req_path, backup_path, restore_cmd or config.restore_cmd, verbose)
        raise


def _restore(
    req_path: Path,
    backup_path: Optional[Path],
    restore_cmd: Optional[str],
    verbose: bool,
) -> None:
    """Restore requirements.txt from backup or by running restore_cmd."""
    if backup_path is not None and backup_path.is_file():
        shutil.copy2(backup_path, req_path)
        backup_path.unlink(missing_ok=True)
        if verbose:
            print(f"Restored requirements from backup: {req_path}")
        return
    if restore_cmd:
        if verbose:
            print(f"Running restore command: {restore_cmd}")
        subprocess.run(restore_cmd, shell=True, cwd=req_path.parent)
