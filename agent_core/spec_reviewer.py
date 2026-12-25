"""Independent structural reviewer: compares code and tests with the contract."""

from __future__ import annotations

import ast

from agent_core.task_contract import TaskContract


class SpecificationReviewer:
    def review(
        self, contract: TaskContract, source: str, tests: str
    ) -> tuple[bool, str]:
        try:
            tree = ast.parse(source)
            test_tree = ast.parse(tests)
        except SyntaxError as exc:
            return False, f"Syntax error: {exc}"
        if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
            return False, "Module must contain exactly one function"
        fn = tree.body[0]
        if (
            fn.name != contract.function
            or fn.decorator_list
            or fn.args.posonlyargs
            or fn.args.kwonlyargs
            or fn.args.vararg
            or fn.args.kwarg
            or fn.args.defaults
            or fn.args.kw_defaults != []
        ):
            return False, "Function signature mismatch"
        if [arg.arg for arg in fn.args.args] != list(contract.parameters):
            return False, "Function parameters mismatch"
        if any(
            not isinstance(arg.annotation, ast.Name) or arg.annotation.id != "int"
            for arg in fn.args.args
        ):
            return False, "Parameter annotations mismatch"
        if (
            not isinstance(fn.returns, ast.Name)
            or fn.returns.id != contract.return_annotation
        ):
            return False, "Return annotation mismatch"
        if len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return):
            return False, "Function body must have a single return"
        expression = fn.body[0].value
        operator_type = (
            ast.Add
            if contract.operator == "+"
            else ast.Mult
            if contract.operator == "*"
            else None
        )
        if (
            operator_type is None
            or not isinstance(expression, ast.BinOp)
            or not isinstance(expression.op, operator_type)
        ):
            return False, "Operator does not match contract"
        if (
            not isinstance(expression.left, ast.Name)
            or expression.left.id != contract.parameters[0]
            or not isinstance(expression.right, ast.Name)
            or expression.right.id != contract.parameters[1]
        ):
            return False, "Operands do not match contract"
        # Verify tests are exactly the independently derived canonical suite.
        # AST comparison prevents trivial whitespace-only changes from failing.
        expected_tests = build_contract_tests(contract)
        if ast.dump(test_tree, include_attributes=False) != ast.dump(
            ast.parse(expected_tests), include_attributes=False
        ):
            return False, "Tests do not match contract acceptance cases"
        return True, "PASS: signature, semantics, and acceptance tests match contract"


def build_contract_tests(contract: TaskContract) -> str:
    lines = [
        "import importlib.util",
        "from pathlib import Path",
        "",
        "",
        "def test_contract_cases():",
        f"    path = Path(__file__).with_name({contract.module!r})",
        "    spec = importlib.util.spec_from_file_location('under_test', path)",
        "    assert spec is not None and spec.loader is not None",
        "    module = importlib.util.module_from_spec(spec)",
        "    spec.loader.exec_module(module)",
    ]
    for a, b, expected in contract.cases:
        lines.append(f"    assert module.{contract.function}({a}, {b}) == {expected}")
    return "\n".join(lines) + "\n"
