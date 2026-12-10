# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "certifi==2026.10.19",
#   "packaging==23.1",
#   "urllib3==2.0.5",
# ]
# ///
"""Mirror Ruff releases and refresh the documented Ruff version."""

import os
import re
import tomllib
from pathlib import Path

import certifi
import urllib3
from packaging.requirements import Requirement
from packaging.version import Version


def main() -> None:
    """Prepare one Ruff release for the shared pre-commit mirror workflow."""
    current = get_current_ruff_version()
    dispatched_version = os.environ.get("MIRROR_VERSION")
    if dispatched_version:
        version = Version(dispatched_version)
        if version <= current:
            return
    else:
        pending = sorted(v for v in get_all_versions() if v > current)
        if not pending:
            return
        if len(pending) > 1:
            raise RuntimeError(
                f"Found {len(pending)} new versions. Dispatch one at a time, "
                f"starting with version={pending[0]}."
            )
        version = pending[0]

    process_version(version)
    if get_current_ruff_version() != version:
        raise RuntimeError(f"Failed to pin Ruff {version}")

    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            print(f"version={version}", file=f)


def get_all_versions() -> set[Version]:
    http = urllib3.PoolManager(ca_certs=certifi.where())
    response = http.request("GET", "https://pypi.org/pypi/ruff/json")
    if response.status != 200:
        raise RuntimeError("Failed to fetch Ruff versions from PyPI")

    return {
        Version(release)
        for release, files in response.json()["releases"].items()
        if files
    }


def get_current_ruff_version() -> Version:
    """Extract the Ruff version pinned in the project dependencies."""
    with open(Path(__file__).parent / "pyproject.toml", "rb") as f:
        pyproject = tomllib.load(f)

    requirements = [Requirement(d) for d in pyproject["project"]["dependencies"]]
    requirement = next((r for r in requirements if r.name == "ruff"), None)
    assert requirement is not None, "pyproject.toml does not have ruff requirement"

    specifiers = list(requirement.specifier)
    assert len(specifiers) == 1 and specifiers[0].operator == "==", (
        f"ruff's specifier should be exact matching, but `{requirement}`"
    )

    return Version(specifiers[0].version)


def process_version(version: Version) -> None:
    def replace_pyproject_toml(content: str) -> str:
        return re.sub(r'"ruff==.*"', f'"ruff=={version}"', content)

    def replace_readme_md(content: str) -> str:
        content = re.sub(r"rev: v\d+\.\d+\.\d+", f"rev: v{version}", content)
        content = re.sub(r'rev = "v\d+\.\d+\.\d+"', f'rev = "v{version}"', content)
        return re.sub(r"/ruff/\d+\.\d+\.\d+\.svg", f"/ruff/{version}.svg", content)

    paths = {
        "pyproject.toml": replace_pyproject_toml,
        "README.md": replace_readme_md,
    }

    for path, replacer in paths.items():
        with open(path) as f:
            content = replacer(f.read())
        with open(path, mode="w") as f:
            f.write(content)


if __name__ == "__main__":
    main()
