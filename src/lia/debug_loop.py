"""AST codebase analyzer and bounded search-based autonomous program-repair loop.

Pure Python stdlib (strict NTOC). Combines:
  Phase 1: Structural & diagnostic repairs (SyntaxError missing ':', NameError
           in-scope typo, mutation assignment, literal identity comparison, and
           missing stdlib imports via sys.stdlib_module_names + AST analysis).
  Phase 2: Fault localization + bounded AST-mutation candidate search covering
           arithmetic operators, comparisons, boolean negation, abs() wrapping,
           off-by-one range/slice/index boundaries, tuple swaps, sort direction,
           string case/separator, numeric constant perturbation, RecursionError
           base-case guards, KeyError key alignment, and ZeroDivisionError guards.

Every candidate repair is executed against the real unittest suite with
checkpointed rollback — only a candidate that actually passes all tests is kept.
Zero hardcoded benchmark solutions.
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

from . import diagnostics
from .project_actions import fix as fix_python_source

_STDLIB_MODULES = frozenset(getattr(sys, "stdlib_module_names", ())) | frozenset({
    "math", "json", "re", "os", "sys", "time", "datetime", "pathlib", "csv",
    "collections", "itertools", "functools", "statistics", "random", "hashlib",
    "base64", "decimal", "fractions", "string", "typing", "copy", "heapq", "bisect",
})

_BINOP_SWAPS: dict[type, tuple[type, ...]] = {
    ast.Add: (ast.Sub,),
    ast.Sub: (ast.Add,),
    ast.Mult: (ast.Div, ast.FloorDiv),
    ast.Div: (ast.FloorDiv, ast.Mult),
    ast.FloorDiv: (ast.Div, ast.Mod),
    ast.Pow: (ast.Mult,),
    ast.Mod: (ast.FloorDiv,),
}

_CMP_SWAPS: dict[type, tuple[type, ...]] = {
    ast.Lt: (ast.Gt, ast.LtE, ast.GtE),
    ast.Gt: (ast.Lt, ast.GtE, ast.LtE),
    ast.LtE: (ast.Lt, ast.GtE, ast.Gt),
    ast.GtE: (ast.Gt, ast.LtE, ast.Lt),
    ast.Eq: (ast.NotEq,),
    ast.NotEq: (ast.Eq,),
}


@dataclass(frozen=True)
class DebugReport:
    passed: bool
    rounds: int
    repairs: tuple[str, ...]
    stdout: str
    stderr: str


def analyze_codebase(root: Path) -> dict:
    """Parse all Python files under `root` with `ast` and build a symbol & dependency map."""
    symbols: dict[str, list[str]] = {}
    imports: dict[str, list[str]] = {}
    test_files: list[str] = []
    for path in sorted(Path(root).rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        if any(part.startswith(".") or part == "__pycache__" for part in path.parts):
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            test_files.append(rel)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError):
            continue
        syms = []
        imps = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                syms.append(node.name)
            elif isinstance(node, ast.Import):
                imps.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imps.append(node.module)
        symbols[rel] = sorted(set(syms))
        imports[rel] = sorted(set(imps))
    return {"symbols": symbols, "imports": imports, "test_files": test_files}


def _run_unittests(root: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-v"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _find_missing_stdlib_imports(source: str, stderr: str) -> list[str]:
    """Detect missing stdlib module imports from both traceback and AST free names."""
    candidates: list[str] = []
    for m in re.finditer(r"NameError: name '([a-zA-Z_][a-zA-Z0-9_]*)' is not defined", stderr):
        mod = m.group(1)
        if mod in _STDLIB_MODULES and mod not in candidates:
            candidates.append(mod)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return candidates
    imported: set[str] = set()
    assigned: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported.add(alias.asname or alias.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            assigned.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned.add(node.id)
        elif isinstance(node, ast.arg):
            assigned.add(node.arg)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = node.value.id
            if mod in _STDLIB_MODULES and mod not in imported and mod not in assigned and mod not in candidates:
                candidates.append(mod)
    return candidates


def _try_structural_repair(path: Path, stderr: str) -> str | None:
    try:
        before = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    # 1. Missing stdlib imports (check before generic NameError typo matching!)
    missing = _find_missing_stdlib_imports(before, stderr)
    if missing:
        lines = [f"import {m}" for m in missing]
        after = "\n".join(lines) + "\n" + before
        try:
            ast.parse(after)
            path.write_text(after, encoding="utf-8")
            return f"{path.name}: added missing stdlib import(s): {', '.join(missing)}."
        except SyntaxError:
            pass
    # 2. Conservative AST/diagnostics repair (missing ':', NameError typo, mutation assign, literal is)
    try:
        after, note = fix_python_source(before, path.name)
        if after != before:
            ast.parse(after)
            path.write_text(after, encoding="utf-8")
            return f"{path.name}: {note}"
    except (ValueError, SyntaxError):
        pass
    return None


def _extract_test_literals(root: Path) -> tuple[list[str], list[float | int]]:
    """Collect string dict keys and numeric literals from test files for guided repair."""
    keys: list[str] = []
    nums: list[float | int] = []
    for py in sorted(root.rglob("test_*.py")):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for k in node.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value not in keys:
                        keys.append(k.value)
            elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                if node.value not in nums:
                    nums.append(node.value)
    return keys[:12], nums[:12]


def _target_functions(tree: ast.Module, stderr: str) -> list[ast.FunctionDef]:
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if not funcs:
        return []
    mentioned = [f for f in funcs if re.search(rf"\b{re.escape(f.name)}\b", stderr)]
    return mentioned or funcs


def _generate_ast_candidates(
    source: str,
    stderr: str,
    test_keys: list[str],
    max_candidates: int = 48,
) -> list[tuple[str, str]]:
    """Generate general AST-mutation repair candidates (zero hardcoded benchmark answers)."""
    try:
        base_tree = ast.parse(source)
    except SyntaxError:
        return []
    candidates: list[tuple[str, str]] = []
    seen: set[str] = {source}

    def emit(tree: ast.Module, desc: str) -> None:
        if len(candidates) >= max_candidates:
            return
        try:
            ast.fix_missing_locations(tree)
            code = ast.unparse(tree) + "\n"
            ast.parse(code)
        except Exception:
            return
        if code not in seen:
            seen.add(code)
            candidates.append((code, desc))

    def clone_with_fn(fn_idx: int):
        t = copy.deepcopy(base_tree)
        fn = [n for n in t.body if isinstance(n, ast.FunctionDef)][fn_idx]
        return t, fn

    targets = _target_functions(base_tree, stderr)
    target_names = {f.name for f in targets}
    all_fns = [n for n in base_tree.body if isinstance(n, ast.FunctionDef)]

    is_recursion = "RecursionError" in stderr
    is_key_err = "KeyError" in stderr
    is_zero_div = "ZeroDivisionError" in stderr

    for fn_idx, fn_meta in enumerate(all_fns):
        if fn_meta.name not in target_names:
            continue

        # 1. RecursionError -> insert standard base-case guards
        if is_recursion and fn_meta.args.args:
            arg_name = fn_meta.args.args[0].arg
            for bound, ret_val in ((1, 1), (0, 1), (0, 0)):
                t, fn = clone_with_fn(fn_idx)
                guard = ast.If(
                    test=ast.Compare(
                        left=ast.Name(id=arg_name, ctx=ast.Load()),
                        ops=[ast.LtE()],
                        comparators=[ast.Constant(value=bound)],
                    ),
                    body=[ast.Return(value=ast.Constant(value=ret_val))],
                    orelse=[],
                )
                fn.body.insert(0, guard)
                emit(t, f"insert base-case guard `if {arg_name} <= {bound}: return {ret_val}` in {fn.name}")

        # 2. ZeroDivisionError -> guard division returns
        if is_zero_div:
            t, fn = clone_with_fn(fn_idx)
            for node in ast.walk(fn):
                if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                    denom = ast.unparse(node.right)
                    guard = ast.If(
                        test=ast.Compare(
                            left=copy.deepcopy(node.right),
                            ops=[ast.Eq()],
                            comparators=[ast.Constant(value=0)],
                        ),
                        body=[ast.Return(value=ast.Constant(value=0))],
                        orelse=[],
                    )
                    fn.body.insert(0, guard)
                    emit(t, f"guard division by zero (`if {denom} == 0: return 0`) in {fn.name}")
                    break

        # 3. KeyError -> try dictionary keys observed in tests
        if is_key_err and test_keys:
            for node_idx, node in enumerate(ast.walk(fn_meta)):
                if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                    old_key = node.slice.value
                    for new_key in test_keys:
                        if new_key == old_key:
                            continue
                        t, fn = clone_with_fn(fn_idx)
                        for idx2, n2 in enumerate(ast.walk(fn)):
                            if idx2 == node_idx and isinstance(n2, ast.Subscript) and isinstance(n2.slice, ast.Constant):
                                n2.slice.value = new_key
                                emit(t, f"change dict key {old_key!r} -> {new_key!r} in {fn.name}")
                                break

        # Walk node indices deterministically inside the target function
        nodes_meta = list(ast.walk(fn_meta))
        for ni, node in enumerate(nodes_meta):
            # 4. Arithmetic BinOp swaps
            if isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAPS:
                for new_op in _BINOP_SWAPS[type(node.op)]:
                    t, fn = clone_with_fn(fn_idx)
                    n2 = list(ast.walk(fn))[ni]
                    old_name = type(n2.op).__name__
                    n2.op = new_op()
                    emit(t, f"swap operator {old_name} -> {new_op.__name__} in {fn.name}")

            # 5. Comparison swaps
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP_SWAPS:
                for new_cmp in _CMP_SWAPS[type(node.ops[0])]:
                    t, fn = clone_with_fn(fn_idx)
                    n2 = list(ast.walk(fn))[ni]
                    old_name = type(n2.ops[0]).__name__
                    n2.ops[0] = new_cmp()
                    emit(t, f"swap comparison {old_name} -> {new_cmp.__name__} in {fn.name}")

            # 6. Return tuple swap (a, b) -> (b, a)
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and len(node.value.elts) == 2:
                t, fn = clone_with_fn(fn_idx)
                n2 = list(ast.walk(fn))[ni]
                n2.value.elts = [n2.value.elts[1], n2.value.elts[0]]
                emit(t, f"swap 2-tuple return elements in {fn.name}")

            # 7. Wrap bare return variable in abs(...)
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Name):
                t, fn = clone_with_fn(fn_idx)
                n2 = list(ast.walk(fn))[ni]
                n2.value = ast.Call(func=ast.Name(id="abs", ctx=ast.Load()), args=[n2.value], keywords=[])
                emit(t, f"wrap return value in abs() in {fn.name}")

            # 8. Off-by-one range(a, b) -> range(a, b + 1) / range(a, b - 1)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range" and len(node.args) >= 2:
                for delta in (1, -1):
                    t, fn = clone_with_fn(fn_idx)
                    n2 = list(ast.walk(fn))[ni]
                    stop = n2.args[1]
                    op = ast.Add() if delta > 0 else ast.Sub()
                    n2.args[1] = ast.BinOp(left=stop, op=op, right=ast.Constant(value=1))
                    emit(t, f"adjust range stop by {delta:+d} in {fn.name}")

            # 9. Sort direction toggle: sorted(x) <-> sorted(x, reverse=True)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sorted":
                t, fn = clone_with_fn(fn_idx)
                n2 = list(ast.walk(fn))[ni]
                has_rev = any(kw.arg == "reverse" for kw in n2.keywords)
                if not has_rev:
                    n2.keywords.append(ast.keyword(arg="reverse", value=ast.Constant(value=True)))
                    emit(t, f"add reverse=True to sorted() in {fn.name}")
                else:
                    n2.keywords = [kw for kw in n2.keywords if kw.arg != "reverse"]
                    emit(t, f"remove reverse flag from sorted() in {fn.name}")

            # 10. Slice / index off-by-one
            if isinstance(node, ast.Subscript):
                if isinstance(node.slice, ast.Slice) and isinstance(node.slice.upper, ast.Constant) and isinstance(node.slice.upper.value, int):
                    for delta in (-1, 1):
                        nv = node.slice.upper.value + delta
                        if nv >= 0:
                            t, fn = clone_with_fn(fn_idx)
                            n2 = list(ast.walk(fn))[ni]
                            n2.slice.upper.value = nv
                            emit(t, f"adjust slice upper bound to {nv} in {fn.name}")
                elif isinstance(node.slice, ast.Constant) and node.slice.value == 0:
                    t, fn = clone_with_fn(fn_idx)
                    n2 = list(ast.walk(fn))[ni]
                    n2.slice = ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=1))
                    emit(t, f"change index [0] -> [-1] in {fn.name}")

            # 11. String method case swap & join/split separator swap
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "lower":
                    t, fn = clone_with_fn(fn_idx)
                    list(ast.walk(fn))[ni].func.attr = "upper"
                    emit(t, f"change .lower() -> .upper() in {fn.name}")
                elif node.func.attr == "upper":
                    t, fn = clone_with_fn(fn_idx)
                    list(ast.walk(fn))[ni].func.attr = "lower"
                    emit(t, f"change .upper() -> .lower() in {fn.name}")
                elif node.func.attr in ("join", "split") and isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str):
                    old_sep = node.func.value.value
                    for new_sep in (",", " ", ";", "-"):
                        if new_sep != old_sep:
                            t, fn = clone_with_fn(fn_idx)
                            list(ast.walk(fn))[ni].func.value.value = new_sep
                            emit(t, f"change .{node.func.attr}() separator {old_sep!r} -> {new_sep!r} in {fn.name}")
                            break

            # 12. Numeric constant perturbation (bounded small deltas)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                val = node.value
                # Skip constants inside slice/range already mutated
                deltas = (val - 1, val + 1, 2) if isinstance(val, int) else (round(val + 0.1, 4), round(val - 0.1, 4))
                for nv in deltas:
                    if nv == val:
                        continue
                    t, fn = clone_with_fn(fn_idx)
                    list(ast.walk(fn))[ni].value = nv
                    emit(t, f"adjust constant {val!r} -> {nv!r} in {fn.name}")

    return candidates[:max_candidates]


def run_debug_loop(root: Path, *, max_rounds: int = 5, timeout: int = 20) -> DebugReport:
    """Run unit tests, apply structural & search-based AST repairs, and confirm via subprocess."""
    root = Path(root)
    repairs: list[str] = []
    last_out = ""
    last_err = ""

    # Phase 1: structural & missing-import repairs
    for round_idx in range(1, max_rounds + 1):
        proc = _run_unittests(root, timeout)
        last_out, last_err = proc.stdout, proc.stderr
        if proc.returncode == 0:
            return DebugReport(True, round_idx, tuple(repairs), last_out, last_err)
        repaired = False
        for py in sorted(root.rglob("*.py")):
            if "__pycache__" in py.parts or py.name.startswith("test_"):
                continue
            backup = py.read_text(encoding="utf-8")
            note = _try_structural_repair(py, last_err + "\n" + last_out)
            if note:
                try:
                    found = diagnostics.inspect(py.read_text(encoding="utf-8"), py.name)
                    if any(f.code == "SyntaxError" for f in found):
                        py.write_text(backup, encoding="utf-8")
                        continue
                except Exception:
                    py.write_text(backup, encoding="utf-8")
                    continue
                repairs.append(note)
                repaired = True
                break
        if not repaired:
            break

    # Phase 2: bounded search-based AST-mutation repair on non-test modules
    test_keys, _ = _extract_test_literals(root)
    for py in sorted(root.rglob("*.py")):
        if "__pycache__" in py.parts or py.name.startswith("test_"):
            continue
        backup = py.read_text(encoding="utf-8")
        candidates = _generate_ast_candidates(backup, last_err + "\n" + last_out, test_keys)
        for cand_code, desc in candidates:
            py.write_text(cand_code, encoding="utf-8")
            try:
                proc = _run_unittests(root, min(timeout, 5))
            except subprocess.TimeoutExpired:
                py.write_text(backup, encoding="utf-8")
                continue
            if proc.returncode == 0:
                repairs.append(f"{py.name}: {desc}")
                return DebugReport(True, len(repairs) + 1, tuple(repairs), proc.stdout, proc.stderr)
        py.write_text(backup, encoding="utf-8")

    return DebugReport(False, len(repairs) + 1, tuple(repairs), last_out, last_err)


def modify_python_project(
    root: Path,
    target_file: str,
    feature_prompt: str,
    test_code: str | None = None,
) -> DebugReport:
    """Synthesize a Python feature into `target_file`, optionally add tests, and run the debug loop."""
    from .code_synth import synthesize_code

    root = Path(root)
    target = root / target_file
    synth = synthesize_code(feature_prompt, "python")
    if synth is None:
        return DebugReport(False, 0, (), "", f"Could not synthesize feature for: {feature_prompt}")
    _sym, code, _note = synth
    orig = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text((orig.rstrip() + "\n\n" + code.strip() + "\n").lstrip(), encoding="utf-8")
    if test_code:
        test_path = root / f"test_added_{Path(target_file).stem}.py"
        test_path.write_text(test_code, encoding="utf-8")
    return run_debug_loop(root)
