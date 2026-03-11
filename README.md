# Databricks App Offline Deploy

Deploy Databricks Apps to locked-down workspaces that cannot access PyPI by loading Python dependencies from a Unity Catalog volume.

## How it works

1. **Convert** `requirements.txt` from PyPI package refs to `/Volumes/{catalog}/{schema}/{libraries}/...` wheel paths (queries PyPI for exact wheel filenames).
2. **Deploy** the bundle with `databricks bundle deploy --target <target>` (the converted requirements are uploaded).
3. **Restore** the original `requirements.txt` (from an in-memory backup or a custom command like `uv export ...`).

The app bundle itself is unchanged; only the requirements file content differs when deploying to an offline workspace.

## Installation

From the project root (e.g. after cloning):

```bash
uv pip install -e .
# or
pip install -e .
```

For a consuming app, add as a dev dependency:

```toml
[project.optional-dependencies]
dev = ["databricks-app-offline-deploy"]
```

## Usage

### CLI

From your Databricks App project root:

```bash
databricks-offline-deploy --target dev
```

Required: `schema` and `local-package` must be set (see config below). All other options have defaults.

```bash
databricks-offline-deploy --target prod --schema my_schema --local-package my_app
```

### Config

**Environment variables** (optional):

- `DATABRICKS_OFFLINE_CATALOG` (default: `workspace`)
- `DATABRICKS_OFFLINE_SCHEMA` (required)
- `DATABRICKS_OFFLINE_LIBRARIES_PATH` (default: `libraries`)
- `DATABRICKS_OFFLINE_LOCAL_PACKAGE` (required)
- `DATABRICKS_OFFLINE_REQUIREMENTS_PATH` (default: `requirements.txt` in project root)
- `DATABRICKS_OFFLINE_PYTHON_VERSION` (default: `cp311`)
- `DATABRICKS_OFFLINE_RESTORE_CMD` (optional, e.g. `uv export --no-hashes -o requirements.txt`)

**Config file** (optional): create `databricks-offline.yml` in the project root:

```yaml
catalog: workspace
schema: my_schema
libraries-path: libraries
local-package: my_app
requirements-path: requirements.txt
python-version: cp311
# restore-cmd: "uv export --no-hashes -o requirements.txt"
```

Precedence: CLI args > env > config file > defaults.

### Python API

```python
from pathlib import Path
from databricks_offline_deploy import deploy_offline, load_config

config = load_config(
    project_root=Path("."),
    schema="my_schema",
    local_package_name="my_app",
)
exit_code = deploy_offline(target="dev", config=config)
```

Or only convert (e.g. for CI that deploys separately):

```python
from databricks_offline_deploy import convert_requirements_to_offline

result = convert_requirements_to_offline(
    input_file="requirements.txt",
    output_file="requirements.txt",
    volume_base_path="/Volumes/workspace/my_schema/libraries",
    local_package_name="my_app",
)
```

## Unity Catalog setup

1. Create the volume and upload wheels (once per workspace/catalog):

   ```sql
   CREATE VOLUME IF NOT EXISTS workspace.my_schema.libraries;
   ```

   Upload wheel files to `/Volumes/workspace/my_schema/libraries/` (e.g. via CLI or Catalog Explorer).

2. Grant the app’s service principal access. After deploying the app, get the principal ID:

   ```bash
   databricks apps get <app-name>
   ```

   Then run (as a privileged admin):

   ```sql
   GRANT USE CATALOG ON CATALOG workspace TO `<service_principal_client_id>`;
   GRANT USE SCHEMA ON SCHEMA workspace.my_schema TO `<service_principal_client_id>`;
   GRANT READ_VOLUME ON VOLUME workspace.my_schema.libraries TO `<service_principal_client_id>`;
   ```

   Alternatively, add the volume as an app resource in your bundle so the platform can grant access automatically.

## Preparing wheels

From a machine with internet access, using the project’s `requirements.txt`:

```bash
pip download -r requirements.txt \
  --platform manylinux2014_x86_64 \
  --platform manylinux_2_17_x86_64 \
  --python-version 3.11 \
  --only-binary=:all: \
  --dest wheels
pip download -r requirements.txt --platform any --dest wheels
```

Then upload the contents of `wheels/` to the UC volume path used in config.

