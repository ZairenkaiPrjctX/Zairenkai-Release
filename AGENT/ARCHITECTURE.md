# Architecture: Zairenkai-Release

## Overview

`unified-release.yml` resolves the `dev` heads of the configured Zairenkai repositories to
immutable commits, verifies each checkout in a GitHub Actions matrix, and builds one integrated
Android APK and one installable root module. Stable builds run on the schedule/source updates;
maintainers can dispatch the same pipeline for a beta build. Successful products are published as
separate stable or prerelease GitHub Releases in this repository. Release manifests bind the
channel, every source commit and artifact SHA-256.

## Components

| Path | Responsibility |
|---|---|
| `build/repositories.json` | Authoritative source list, ref, and explicit exclusions. |
| `scripts/resolve_sources.py` | Resolve configured refs to commit SHAs and write the source manifest. |
| `scripts/verify_checkout.py` | Reject a matrix checkout that differs from its resolved SHA. |
| `scripts/has_source_changes.py` | Compare source SHAs against both latest complete product manifests. |
| `scripts/select_versions.py` | Allocate increasing app and module versions from existing releases. |
| `scripts/prepare_build.py` | Apply exact source SHAs and generated versions to ephemeral App/Modules checkouts. |
| `scripts/create_build_manifest.py` | Record source, builder, product and artifact provenance. |
| `.github/workflows/unified-release.yml` | Coordinate checks, integrated build, signing, validation and publication. |

## Data flow and trust boundaries

Source resolution uses the authenticated GitHub API token supplied by Actions, with explicit
rate-limit handling. The configured source repositories are public. The matrix
checks out exact commits and verifies each SHA before building. The builder then pins App and
Modules locks to those same commits. Signing keys are read only in the protected `release` environment and removed
from runner temporary storage before artifact upload. Build/test jobs have read-only repository
permissions. Only the final publish job receives `contents: write` and publishes immutable App
and module releases. Beta builds mark the App and module as prereleases. The App supplies its own
native AI implementation, so the central matrix has no Intelligence Engine source and publishes
no GGUF or model assets.

The module release is published before the App release. Both include `update.json`, so the latest
stable App release also serves as the central stable module update feed expected by root managers.
The App's Beta channel can read both App and module prereleases. Public client access
requires this repository and its releases to be public; repository visibility is an administrator
setting and is not changed by this workflow.

## Generated artifacts

The workflow builds `zairenkai-<version>.apk` and `zairenkai-v<version>.zip`, with individual
checksums, `SHA256SUMS`, update metadata and a shared `build-manifest.json`. The manifest records
the complete configured source matrix, including the builder commit, and SHA-256/size for both
products. Build and signature verification finish before the manifest and release checksum files
are generated, so the published digests describe the final artifacts. Build staging is ephemeral
and only release assets are retained.
