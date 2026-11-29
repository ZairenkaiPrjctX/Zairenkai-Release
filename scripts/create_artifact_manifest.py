#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create the module release manifest consumed by the App's pinned artifact verifier.

The App only consumes a published module ZIP when this manifest proves the exact source
commit, component commits, module version/code and archive digest. It is written from the
same resolved source matrix and staged ZIP that produce build-manifest.json, so the two
manifests cannot describe different releases.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

MODULES_REPO = "ZairenkaiPrjctX/Zairenkai-Modules"
RELEASE_REPO = "ZairenkaiPrjctX/Zairenkai-Release"
COMPONENT_SOURCES = {
    "zairenkai-core": "Zairenkai-Core",
    "zairenkai-fas": "Zairenkai-FAS",
    "zairenkai-tuning": "Zairenkai-Tuning",
}
VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
SHA1 = re.compile(r"^[0-9a-f]{40}$")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def module_identity(module_zip: Path, module_version: str) -> int:
    """Read version/versionCode from the ZIP that will actually be published."""
    if not module_zip.is_file() or module_zip.stat().st_size <= 0:
        raise ValueError(f"module artifact is missing or empty: {module_zip}")
    try:
        with zipfile.ZipFile(module_zip) as archive:
            raw = archive.read("module.prop").decode("utf-8")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as exc:
        raise ValueError(f"module artifact has no readable module.prop: {exc}") from exc
    props = {}
    for line in raw.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            props[key] = value
    if props.get("id") != "zairenkai" or props.get("version") != f"v{module_version}":
        raise ValueError(f"module.prop identity/version differs from {module_version}: {props}")
    code = props.get("versionCode", "")
    if not code.isdigit() or int(code) < 1:
        raise ValueError("module.prop versionCode is missing or invalid")
    return int(code)


def create(matrix_path: Path, output: Path, module_version: str, module_commit: str,
           module_zip: Path, release_tag: str | None = None) -> dict:
    if not VERSION.fullmatch(module_version):
        raise ValueError(f"invalid module version {module_version!r}")
    if not SHA1.fullmatch(module_commit):
        raise ValueError("Modules source commit must be a full SHA-1")
    release_tag = release_tag or f"module-v{module_version}"
    if release_tag != f"module-v{module_version}":
        raise ValueError(f"release tag {release_tag!r} does not match module version {module_version!r}")
    version_code = module_identity(module_zip, module_version)
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    sources = {}
    for row in matrix.get("repositories", []):
        name, sha, repository = row.get("name"), row.get("sha"), row.get("repository")
        if not isinstance(name, str) or not SHA1.fullmatch(str(sha)) or name in sources:
            raise ValueError(f"invalid/duplicate source matrix row: {row!r}")
        sources[name] = {"repository": repository, "sha": sha}
    if sources.get("Zairenkai-Modules", {}).get("sha") != module_commit:
        raise ValueError("Modules checkout does not match its source matrix entry")
    if sources.get("Zairenkai-Modules", {}).get("repository") != MODULES_REPO:
        raise ValueError("source matrix has the wrong Modules repository")
    components = []
    for name, source_name in sorted(COMPONENT_SOURCES.items()):
        row = sources.get(source_name)
        repository = f"{MODULES_REPO.split('/')[0]}/{source_name}"
        if row is None or row.get("repository") != repository:
            raise ValueError(f"source matrix lacks the pinned component {name}")
        components.append({"name": name, "repository": repository, "commit": row["sha"]})

    output.mkdir(parents=True, exist_ok=True)
    target = output / module_zip.name
    if target.name != f"zairenkai-v{module_version}.zip":
        raise ValueError(f"unexpected module artifact name {target.name!r}")
    if module_zip.resolve() != target.resolve():
        target.write_bytes(module_zip.read_bytes())
    sha = digest(target)
    manifest = {
        "schema_version": 1,
        "repository": MODULES_REPO,
        "release_repository": RELEASE_REPO,
        "release_tag": release_tag,
        "module_version": module_version,
        "module_version_code": version_code,
        "source_commit": module_commit,
        "components": components,
        "assets": [{"name": target.name, "sha256": sha, "size_bytes": target.stat().st_size}],
    }
    path = output / "artifact-manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / "artifact-manifest.json.sha256").write_text(f"{digest(path)}  artifact-manifest.json\n", encoding="ascii")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--module-version", required=True)
    parser.add_argument("--module-commit", required=True)
    parser.add_argument("--module-zip", type=Path, required=True)
    parser.add_argument("--release-tag", default=None)
    args = parser.parse_args()
    try:
        manifest = create(args.matrix, args.output, args.module_version, args.module_commit,
                          args.module_zip, args.release_tag)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"create_artifact_manifest: {exc}", file=sys.stderr)
        return 1
    print(f"artifact manifest verified: {manifest['release_tag']}, {len(manifest['components'])} components")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
