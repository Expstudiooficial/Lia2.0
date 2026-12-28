"""Static output prediction for straight-line Python over small literal values."""

import ast
import operator

FUNCS = {
    "len": len,
    "sum": sum,
    "sorted": sorted,
    "max": max,
    "min": min,
    "abs": abs,
    "all": all,
    "any": any,
    "str": str,
}
ARITH = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}


def predict(source, turn):
    if len(source) > 2600:
        return
    bindings = {}
    printed = []

    def value(node):
        result = interpret(node)
        if type(result) is int and result.bit_length() > 1024:
            raise ValueError
        if type(result) in (str, list, tuple) and len(str(result)) > 2200:
            raise ValueError
        return result

    def interpret(node):
        turn.charge()
        if isinstance(node, ast.Constant) and type(node.value) in (
            str,
            int,
            bool,
            type(None),
        ):
            return node.value
        if isinstance(node, ast.Name):
            return bindings[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            n = value(node.operand)
            if type(n) is int:
                return -n if isinstance(node.op, ast.USub) else n
        if isinstance(node, (ast.List, ast.Tuple)):
            if len(node.elts) > 128:
                raise ValueError
            # Keep the object graph flat to preclude exponential expansion.
            items = []
            for item in node.elts:
                el = value(item)
                if isinstance(el, (tuple, list)):
                    raise ValueError
                items.append(el)
            if sum(len(str(i)) for i in items) > 2048:
                raise ValueError
            return tuple(items) if isinstance(node, ast.Tuple) else items
        if isinstance(node, ast.Slice):
            return slice(
                *(
                    value(n) if n is not None else None
                    for n in (node.lower, node.upper, node.step)
                )
            )
        if isinstance(node, ast.Subscript):
            seq, index = value(node.value), value(node.slice)
            if type(seq) in (list, str, tuple) and type(index) in (int, slice):
                return seq[index]
        if isinstance(node, ast.BinOp) and type(node.op) in ARITH:
            left, right = value(node.left), value(node.right)
            if type(left) in (int, float) and type(right) in (int, float):
                return ARITH[type(node.op)](left, right)
            if type(left) == type(right) == str and isinstance(node.op, ast.Add):
                return left + right
            raise ValueError
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCS
            and len(node.args) == 1
            and not node.keywords
        ):
            arg = value(node.args[0])
            if node.func.id == "sorted" and len(arg) > 128:
                raise ValueError
            # Pure single-argument operations over already-resolved built-in data.
            return FUNCS[node.func.id](arg)
        raise ValueError

    try:
        tree = ast.parse(source)
        if sum(1 for _ in ast.walk(tree)) > 360:
            return
        for line in tree.body:
            if (
                isinstance(line, ast.Assign)
                and len(line.targets) == 1
                and isinstance(line.targets[0], ast.Name)
            ):
                key = line.targets[0].id
                if key in FUNCS or key == "print":
                    return
                bindings[key] = value(line.value)
            elif isinstance(line, ast.Expr) and isinstance(line.value, ast.Call):
                call = line.value
                if (
                    not isinstance(call.func, ast.Name)
                    or call.func.id != "print"
                    or call.keywords
                    or len(call.args) > 10
                ):
                    return
                printed.append(" ".join(str(value(arg)) for arg in call.args))
                if sum(map(len, printed)) > 2400:
                    return
            else:
                return
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        ArithmeticError,
        RecursionError,
        SyntaxError,
    ):
        return
    if printed:
        text = "\n".join(printed)
        if "```" not in text and not any(
            ord(ch) < 32 and ch not in "\t\n" for ch in text
        ):
            turn.event(
                "verify", "Resolved constant values without executing the program"
            )
            return text
