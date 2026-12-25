"""Independent, read-only verifier for manifest and on-disk artifact integrity."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    findings: tuple[str, ...]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_contract_hash(contract: dict) -> str:
    encoded = json.dumps(
        contract, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _safe_file(root: Path, name: str) -> Path | None:
    if not isinstance(name, str) or not name or "\\" in name:
        return None
    relative = Path(name)
    if relative.is_absolute() or any(p in (".", "..") for p in relative.parts):
        return None
    path = root / relative
    if any(part.is_symlink() for part in (root, *path.parents, path)):
        return None
    if not path.is_file():
        return None
    if not path.resolve().is_relative_to(root.resolve()):
        return None
    return path


def verify_evidence(root: Path) -> VerificationResult:
    """Fail closed: missing files, bad hashes, unsafe paths, or blocked runs."""
    root = Path(root)
    findings: list[str] = []
    manifest_path = _safe_file(root, "contract-manifest.json")
    hash_path = _safe_file(root, "contract-manifest.sha256")
    if manifest_path is None or hash_path is None:
        return VerificationResult(False, ("Manifest or checksum file missing/unsafe",))
    try:
        saved_hash = hash_path.read_text(encoding="utf-8").strip()
        if _sha256(manifest_path) != saved_hash:
            findings.append("Manifest SHA-256 mismatch")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("Manifest is not an object")
        if manifest.get("status") != "COMPLETE":
            findings.append("Manifest status is not COMPLETE")
        evidence = manifest.get("evidence", {})
        if not isinstance(evidence, dict) or evidence.get("gate") != "PASS":
            findings.append("Evidence Gate is not PASS")
            evidence = {}
        contract = manifest.get("task_contract")
        if not isinstance(contract, dict):
            findings.append("Task Contract missing")
        else:
            actual_contract_hash = _canonical_contract_hash(contract)
            if actual_contract_hash != manifest.get("task_contract_sha256"):
                findings.append("Task Contract SHA-256 mismatch")
            handoff = manifest.get("handoff", {})
            if not isinstance(handoff, dict) or (
                handoff.get("contract_sha256") != actual_contract_hash
            ):
                findings.append("Handoff Contract SHA-256 mismatch")
        artifacts = evidence.get("artifact_sha256")
        if not isinstance(artifacts, dict) or not artifacts:
            findings.append("Artifact hash inventory missing")
        else:
            expected_names = None
            if isinstance(contract, dict) and contract.get("schema_version") == 2:
                expected_names = {
                    contract.get("core_module"),
                    contract.get("service_module"),
                    contract.get("test_module"),
                }
            elif isinstance(contract, dict) and contract.get("schema_version") == 1:
                task_id = contract.get("task_id")
                module = contract.get("module")
                if isinstance(task_id, str) and isinstance(module, str):
                    expected_names = {
                        module,
                        f"test_{task_id.replace('-', '_')}.py",
                    }
            if expected_names is None or set(artifacts) != expected_names:
                findings.append("Artifact inventory differs from Task Contract")
            for name, expected in artifacts.items():
                path = _safe_file(root, name)
                if path is None:
                    findings.append(f"Missing or unsafe artifact: {name}")
                elif not isinstance(expected, str) or _sha256(path) != expected:
                    findings.append(f"Tampered artifact: {name}")
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
        findings.append(f"Invalid evidence: {type(exc).__name__}: {exc}")
    return VerificationResult(not findings, tuple(findings) or ("All hashes match",))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent evidence integrity check")
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args(argv)
    result = verify_evidence(args.root)
    print("Evidence Integrity:", "PASS" if result.passed else "FAIL")
    for finding in result.findings:
        print(" -", finding)
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
