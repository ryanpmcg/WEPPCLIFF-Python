# Security & Privacy Policy

## Local-Only Execution & Privacy

- **WEPPCLIFF Core runs 100% locally and offline.** It collects **zero telemetry**, analytics, crash reports, or usage metrics, and makes no outbound network requests during data processing.
- Optional third-party data fetching (in `weppcliff-pro fetch`) only connects to explicitly requested public meteorological endpoints (e.g., IEM/NOAA ASOS, NASA POWER, Open-Meteo) when invoked by the user.

## Supported Versions

| Version | Status | Security & Bug Fixes |
|---|---|---|
| `2.1.x` | Active (Current) | Supported |
| `2.0.x` | Superseded by `2.1.x` | Security and bug fixes target `2.1.x` |
| `1.7` (R) | Archival | Unsupported |

## Reporting a Vulnerability

If you discover a security vulnerability in WEPPCLIFF or its packaging/dependencies, please report it privately rather than opening a public GitHub issue:

- **Email:** `ryanpmcgehee@gmail.com`
- **Subject:** `[SECURITY] WEPPCLIFF vulnerability report`
- **Include:** Affected version, reproduction steps, and impact assessment.

We aim to acknowledge reports within 3 business days and provide a remediation timeline or patch release promptly.

## Dependency Security

- Production dependencies are pinned in `requirements.lock` and audited via `pip-audit` in CI (`.github/workflows/ci.yml`).
- Air-gapped deployments can verify package integrity using offline wheelhouse bundles built with `Installer/build_offline_bundle.{ps1,sh}`.
