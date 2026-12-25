"""Arena-approved multi-file mock coding, repair and independently checked evidence."""

from __future__ import annotations

import ast
import json
import platform
import sys
from pathlib import Path

from agent_core.approval import Approval, request_approval
from agent_core.coding_pipeline import run_tool, sandbox_path
from agent_core.collaboration import MockArchitect, decision_as_dict, run_arena
from agent_core.contract_workflow import digest, tool_version
from agent_core.evidence_integrity import verify_evidence
from agent_core.failure_classification import classify_attempt, classify_evidence
from agent_core.multi_contract import MultiFileContract, multi_contract_from_goal


def generate_files(contract: MultiFileContract, attempt: int) -> dict[str, str]:
    """Trusted templates: first service import is wrong, second is repaired."""
    if attempt < 1:
        raise ValueError("Attempt must be positive")
    core = (
        f"def {contract.core_function}(a: int, b: int) -> int:\n"
        f"    return a {contract.operation} b\n"
    )
    imported_name = (
        f"{contract.core_function}_broken" if attempt == 1 else contract.core_function
    )
    service = (
        f"from {Path(contract.core_module).stem} import {imported_name}\n\n\n"
        f"def {contract.service_function}(a: int, b: int) -> int:\n"
        f"    return {imported_name}(a, b)\n"
    )
    tests = (
        f"from {Path(contract.service_module).stem} import "
        f"{contract.service_function}\n\n\n"
        "def test_service_integration():\n"
    )
    tests += "".join(
        f"    assert {contract.service_function}({a}, {b}) == {expected}\n"
        for a, b, expected in contract.cases
    )
    return {
        contract.core_module: core,
        contract.service_module: service,
        contract.test_module: tests,
    }


class MultiFileReviewer:
    """Independently compare module interfaces, calls and canonical tests."""

    def review(
        self, contract: MultiFileContract, files: dict[str, str]
    ) -> tuple[bool, str]:
        if set(files) != set(contract.artifacts):
            return False, "Artifact set mismatch"
        try:
            core = ast.parse(files[contract.core_module])
            service = ast.parse(files[contract.service_module])
            tests = ast.parse(files[contract.test_module])
            expected_tests = ast.parse(
                generate_files(contract, 2)[contract.test_module]
            )
        except SyntaxError as exc:
            return False, f"Syntax error: {exc}"
        if ast.dump(tests) != ast.dump(expected_tests):
            return False, "Integration tests differ from contract acceptance cases"
        if len(core.body) != 1 or not isinstance(core.body[0], ast.FunctionDef):
            return False, "Core module structure mismatch"
        fn = core.body[0]
        if fn.name != contract.core_function or not _signature_ok(fn):
            return False, "Core function signature mismatch"
        if len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return):
            return False, "Core implementation mismatch"
        expr = fn.body[0].value
        operator = ast.Add if contract.operation == "+" else ast.Mult
        if not (
            isinstance(expr, ast.BinOp)
            and isinstance(expr.op, operator)
            and isinstance(expr.left, ast.Name)
            and expr.left.id == "a"
            and isinstance(expr.right, ast.Name)
            and expr.right.id == "b"
        ):
            return False, "Core operation differs from contract"
        if len(service.body) != 2:
            return False, "Service module structure mismatch"
        imported, service_fn = service.body
        if not (
            isinstance(imported, ast.ImportFrom)
            and imported.module == Path(contract.core_module).stem
            and len(imported.names) == 1
            and imported.names[0].name == contract.core_function
            and imported.names[0].asname is None
        ):
            return False, "Cross-file import does not match core interface"
        if (
            not isinstance(service_fn, ast.FunctionDef)
            or not _signature_ok(service_fn)
            or service_fn.name != contract.service_function
        ):
            return False, "Service signature mismatch"
        if len(service_fn.body) != 1 or not isinstance(service_fn.body[0], ast.Return):
            return False, "Service body mismatch"
        call = service_fn.body[0].value
        if not (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == contract.core_function
            and len(call.args) == 2
            and not call.keywords
            and all(
                isinstance(arg, ast.Name) and arg.id == name
                for arg, name in zip(call.args, ("a", "b"), strict=False)
            )
        ):
            return False, "Service call differs from contract"
        return True, "PASS: cross-file interface, semantics and tests match"


def _signature_ok(fn: ast.FunctionDef) -> bool:
    return (
        not fn.decorator_list
        and not fn.args.posonlyargs
        and not fn.args.kwonlyargs
        and not fn.args.vararg
        and not fn.args.kwarg
        and not fn.args.defaults
        and not fn.args.kw_defaults
        and [arg.arg for arg in fn.args.args] == ["a", "b"]
        and all(
            isinstance(arg.annotation, ast.Name) and arg.annotation.id == "int"
            for arg in fn.args.args
        )
        and isinstance(fn.returns, ast.Name)
        and fn.returns.id == "int"
    )


def run_multi_workflow(
    goal: str,
    root: Path,
    *,
    approve: bool = False,
    reject: bool = False,
    interactive: bool = False,
    max_attempts: int = 2,
) -> dict:
    if approve and reject:
        raise ValueError("Conflicting approval flags")
    if not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts must be 1..3")
    contract = multi_contract_from_goal(goal)
    root = sandbox_path(Path(root))
    decision = run_arena(
        goal,
        (
            MockArchitect("Architect A", "concise"),
            MockArchitect("Architect B", "verification"),
        ),
    )
    approval = request_approval(approve=approve, reject=reject, interactive=interactive)
    if approval != Approval.APPROVED:
        return {
            "status": "REJECTED",
            "coding_calls": 0,
            "evidence_pass": False,
            "root": None,
            "attempts": [],
            "contract": contract.payload(),
        }
    if decision.winner.goal != contract.goal:
        raise ValueError("Winner goal and contract differ")
    if decision.winner.title != "Verification-first implementation":
        raise ValueError("Unsupported winner")
    root.mkdir(parents=True, exist_ok=False)
    reviewer = MultiFileReviewer()
    attempts: list[dict] = []
    complete = False
    for attempt in range(1, max_attempts + 1):
        files = generate_files(contract, attempt)
        for name, source in files.items():
            (root / name).write_text(source, encoding="utf-8", newline="\n")
        review_pass, review_message = reviewer.review(contract, files)
        tool_results: dict[str, dict] = {}
        for label, module, args in (
            ("ruff", "ruff", ("check", "--no-cache", *contract.artifacts)),
            (
                "pytest",
                "pytest",
                ("-q", "-p", "no:cacheprovider", contract.test_module),
            ),
        ):
            try:
                result = run_tool(root, module, *args)
                tool_results[label] = {
                    "pass": result.returncode == 0,
                    "exit_code": result.returncode,
                    "stdout": result.stdout[-12000:],
                    "stderr": result.stderr[-12000:],
                }
            except Exception as exc:
                tool_results[label] = {
                    "pass": False,
                    "exit_code": None,
                    "stdout": "",
                    "stderr": f"{type(exc).__name__}: {exc}",
                }
        passed = review_pass and all(x["pass"] for x in tool_results.values())
        classification = classify_attempt(
            review_pass=review_pass,
            review_message=review_message,
            ruff_pass=tool_results["ruff"]["pass"],
            pytest_pass=tool_results["pytest"]["pass"],
        )
        attempts.append(
            {
                "failure_classification": classification,
                "attempt": attempt,
                "review_pass": review_pass,
                "review_message": review_message,
                "ruff": tool_results["ruff"],
                "pytest": tool_results["pytest"],
                "passed": passed,
            }
        )
        if passed:
            complete = True
            break
    artifacts = {name: digest(root / name) for name in contract.artifacts}
    manifest = {
        "schema_version": 2,
        "goal": goal,
        "task_contract": contract.payload(),
        "task_contract_sha256": contract.digest(),
        "arena": decision_as_dict(decision),
        "approval": approval.value,
        "handoff": {
            "winner_author": decision.winner.author,
            "winner_title": decision.winner.title,
            "contract_sha256": contract.digest(),
            "coding_calls": len(attempts),
        },
        "repair": {"max_attempts": max_attempts, "attempts": attempts},
        "evidence": {
            "gate": "PASS" if complete else "BLOCKED",
            "artifact_sha256": artifacts,
            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "ruff": tool_version("ruff"),
                "pytest": tool_version("pytest"),
            },
            "commands": [
                f"python -I -m ruff check --no-cache {' '.join(contract.artifacts)}",
                f"python -I -m pytest -q -p no:cacheprovider {contract.test_module}",
            ],
        },
        "status": "COMPLETE" if complete else "BLOCKED",
    }
    manifest_path = root / "contract-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (root / "contract-manifest.sha256").write_text(
        digest(manifest_path) + "\n", encoding="utf-8", newline="\n"
    )
    integrity = verify_evidence(root) if complete else None
    verified = complete and integrity is not None and integrity.passed
    evidence_classification = (
        classify_evidence(integrity.findings)
        if integrity is not None
        else "NOT_VERIFIED"
    )
    return {
        "evidence_classification": evidence_classification,
        "status": "COMPLETE" if verified else "BLOCKED",
        "coding_calls": len(attempts),
        "evidence_pass": verified,
        "root": str(root),
        "attempts": attempts,
        "contract": contract.payload(),
    }
