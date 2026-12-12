"""Layer 6: CycloneDX 1.6 Software Bill of Materials (SBOM) & Secret Scanner."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flowmind.archaeology import SKIP_DIRS

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key-header", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-pat", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("anthropic-api-key", re.compile(r"\bsk-ant-[A-Za-z0-9\-_]{20,}\b")),
    ("openai-api-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9\-_]{20,}\b")),
    ("stripe-live-key", re.compile(r"\bsk_live_[0-9a-zA-Z]{16,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[0-9a-zA-Z\-]{10,}\b")),
    ("bearer-token-literal", re.compile(r"(?i)Authorization\s*[:=]\s*['\"]?Bearer\s+[A-Za-z0-9\-._~+/]{20,}=*")),
    ("generic-api-secret", re.compile(r"(?i)(?:api_key|secret_key|password|passwd|auth_token|webhook_secret|client_secret)\s*[:=]\s*['\"][A-Za-z0-9_\-./+=]{12,}['\"]")),
)


def scan_secrets(repo_path: str | Path) -> list[dict[str, Any]]:
    """Scan repository source files for hardcoded secrets or private keys (ASVS V13/V14)."""
    root = Path(repo_path).resolve()
    findings: list[dict[str, Any]] = []
    exts = {".py", ".ts", ".js", ".mjs", ".cjs", ".json", ".yml", ".yaml", ".env", ".toml"}
    for fp in sorted(root.rglob("*")):
        if not fp.is_file() or fp.suffix.lower() not in exts:
            continue
        if any(part in SKIP_DIRS for part in fp.parts) or fp.name.endswith(".html"):
            continue
        try:
            text = fp.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = str(fp.relative_to(root))
        for idx, line in enumerate(text.splitlines(), start=1):
            for rule, pat in SECRET_PATTERNS:
                if pat.search(line):
                    findings.append({"file": rel, "line": idx, "rule": rule})
    return findings


def _parse_python_deps(root: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    pyproject = root / "pyproject.toml"
    if not pyproject.exists():
        return components
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    deps = list(data.get("project", {}).get("dependencies", []))
    for opt in data.get("project", {}).get("optional-dependencies", {}).values():
        deps.extend(opt)
    for dep in deps:
        name = re.split(r"[<>=!~\[]", dep, maxsplit=1)[0].strip()
        if not name:
            continue
        components.append(
            {
                "type": "library",
                "name": name,
                "version": dep.replace(name, "").strip() or "unspecified",
                "purl": f"pkg:pypi/{name}",
                "scope": "required",
            }
        )
    return components


def _parse_npm_deps(root: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    for pkg_json in sorted(root.rglob("package.json")):
        if any(part in SKIP_DIRS for part in pkg_json.parts):
            continue
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
        except Exception:
            continue
        for section, scope in (("dependencies", "required"), ("devDependencies", "optional")):
            for name, ver in data.get(section, {}).items():
                components.append(
                    {
                        "type": "library",
                        "name": name,
                        "version": str(ver),
                        "purl": f"pkg:npm/{name}@{str(ver).lstrip('^~')}",
                        "scope": scope,
                    }
                )
    return components


def generate_cyclonedx_sbom(repo_path: str | Path) -> dict[str, Any]:
    """Generate a CycloneDX 1.6 JSON Software Bill of Materials (SBOM)."""
    root = Path(repo_path).resolve()
    components = _parse_python_deps(root) + _parse_npm_deps(root)
    digest = hashlib.sha256(json.dumps(components, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "component": {
                "type": "application",
                "name": root.name,
                "hashes": [{"alg": "SHA-256", "content": digest}],
            },
        },
        "components": components,
    }


def write_cyclonedx_sbom(repo_path: str | Path, output_path: str | Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(generate_cyclonedx_sbom(repo_path), indent=2), encoding="utf-8")
    return out
