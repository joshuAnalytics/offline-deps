"""
Convert requirements.txt from PyPI references to Databricks volume wheel paths.
"""

import json
import re
import urllib.request
import urllib.error
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class ConversionResult:
    """Result of converting requirements to offline paths."""

    converted_count: int
    skipped_count: int
    output_path: str


def query_pypi_wheel_info(
    package_name: str,
    version: str,
    python_version: str = "cp311",
) -> Optional[str]:
    """
    Query PyPI JSON API for the wheel filename for the given package and version.

    Prefers platform-specific manylinux wheels for the given python_version,
    then falls back to pure Python (py3-none-any) wheels.
    """
    normalized_name = package_name.lower().replace("_", "-")
    url = f"https://pypi.org/pypi/{normalized_name}/{version}/json"

    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.loads(response.read().decode())
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
        print(f"  Failed to query PyPI for {package_name}=={version}: {e}")
        return None

    pure_python_wheel: Optional[str] = None
    platform_specific_wheel: Optional[str] = None

    for file_info in data.get("urls", []):
        filename = file_info.get("filename", "")
        if not filename.endswith(".whl"):
            continue
        if "py3-none-any" in filename or "py2.py3-none-any" in filename:
            pure_python_wheel = filename
        elif python_version in filename and (
            "manylinux" in filename or "linux" in filename
        ):
            platform_specific_wheel = filename

    result = platform_specific_wheel or pure_python_wheel
    if not result:
        print(f"  No suitable wheel found for {package_name}=={version}")
    return result


def parse_requirement_line(line: str) -> Tuple[Optional[str], Optional[str], str]:
    """
    Parse a requirement line into (package_name, version, conditions).

    Returns (None, None, original_line) for comments, empty lines, or unparseable lines.
    Returns ('-e', '.', line) for editable install (-e .).
    """
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None, None, line

    if stripped == "-e .":
        return "-e", ".", line

    match = re.match(r"^([a-zA-Z0-9\-_\.]+)==([^\s;]+)\s*(.*)$", stripped)
    if match:
        return match.group(1), match.group(2), match.group(3).strip()

    print(f"  Could not parse requirement line: {line.strip()}")
    return None, None, line


def convert_requirements_to_offline(
    input_file: str,
    output_file: str,
    volume_base_path: str,
    local_package_name: str,
    python_version: str = "cp311",
    verbose: bool = True,
) -> ConversionResult:
    """
    Convert a requirements file from PyPI refs to volume-based wheel paths.

    -e . (editable install) is omitted from output; the local package is deployed with the bundle.
    """
    if verbose:
        print(f"\nConverting: {input_file} -> {output_file}")
        print(f"Volume base: {volume_base_path}\n")

    with open(input_file) as f:
        lines = f.readlines()

    converted_lines: list[str] = []
    converted_count = 0
    skipped_count = 0

    for line in lines:
        package_name, version, conditions = parse_requirement_line(line)

        if package_name is None:
            converted_lines.append(line)
            continue

        if package_name == "-e":
            if verbose:
                print(f"Skipping -e . (local package {local_package_name} deployed with bundle)")
            converted_count += 1
            continue

        if verbose:
            print(f"Processing {package_name}=={version}...")
        wheel_filename = query_pypi_wheel_info(package_name, version, python_version)

        if wheel_filename:
            wheel_path = f"{volume_base_path}/{wheel_filename}"
            if conditions:
                clean_conditions = conditions.lstrip(";").strip()
                converted_lines.append(f"{wheel_path} ; {clean_conditions}\n")
            else:
                converted_lines.append(f"{wheel_path}\n")
            converted_count += 1
            if verbose:
                print(f"  -> {wheel_filename}")
        else:
            converted_lines.append(line)
            skipped_count += 1

    with open(output_file, "w") as f:
        f.writelines(converted_lines)

    if verbose:
        print(f"\nConverted: {converted_count}, skipped: {skipped_count}, output: {output_file}")
        if skipped_count > 0:
            print("WARNING: Some packages could not be converted; they may need manual wheels.")

    return ConversionResult(
        converted_count=converted_count,
        skipped_count=skipped_count,
        output_path=output_file,
    )
