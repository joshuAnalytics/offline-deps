"""
CLI entry point for databricks-offline-deploy.
"""

import argparse
import sys
from pathlib import Path

from .config import load_config
from .deploy import deploy_offline


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Deploy a Databricks App bundle using wheels from a UC volume (offline mode)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Config: set env vars (DATABRICKS_OFFLINE_CATALOG, DATABRICKS_OFFLINE_SCHEMA, etc.)
or create databricks-offline.yml in project root with:
  catalog: workspace
  schema: my_schema
  libraries-path: libraries
  local-package: my_app
  requirements-path: requirements.txt
  python-version: cp311
  restore-cmd: "uv export --no-hashes -o requirements.txt"  (optional)
        """,
    )
    parser.add_argument(
        "--target",
        default="dev",
        help="Bundle target to deploy (default: dev)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Project root (default: cwd); looks for databricks-offline.yml here",
    )
    parser.add_argument(
        "--catalog",
        default=None,
        help="Unity Catalog name (overrides env/config)",
    )
    parser.add_argument(
        "--schema",
        default=None,
        help="Schema name (overrides env/config)",
    )
    parser.add_argument(
        "--libraries-path",
        default=None,
        help="Path to wheels inside the volume (overrides env/config)",
    )
    parser.add_argument(
        "--local-package",
        default=None,
        help="Local package name for -e . (overrides env/config)",
    )
    parser.add_argument(
        "--requirements",
        default=None,
        help="Path to requirements.txt (overrides env/config)",
    )
    parser.add_argument(
        "--restore-cmd",
        default=None,
        help="Command to restore requirements after deploy (e.g. uv export ...)",
    )
    parser.add_argument(
        "--no-restore-backup",
        action="store_true",
        help="Do not backup/restore requirements; use --restore-cmd only",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Less output",
    )
    args = parser.parse_args()

    project_root = args.config or Path.cwd()
    config = load_config(
        project_root=project_root,
        catalog=args.catalog,
        schema=args.schema,
        libraries_path=args.libraries_path,
        local_package_name=args.local_package,
        requirements_path=args.requirements,
        restore_cmd=args.restore_cmd,
    )

    if not config.schema or not config.local_package_name:
        print(
            "Error: schema and local-package must be set (env, config file, or --schema / --local-package)",
            file=sys.stderr,
        )
        sys.exit(1)

    exit_code = deploy_offline(
        target=args.target,
        config=config,
        project_root=project_root,
        restore_from_backup=not args.no_restore_backup,
        restore_cmd=args.restore_cmd,
        verbose=not args.quiet,
    )
    sys.exit(exit_code)
