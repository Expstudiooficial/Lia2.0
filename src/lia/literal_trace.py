"""Static output prediction for straight-line Python over small literal values."""

import ast


def predict(source, turn):
    if len(source) > 2600:
        return
    bindings = {}
    printed = []

    def value(node):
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
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "len"
            and len(node.args) == 1
            and not node.keywords
        ):
            return len(value(node.args[0]))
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
                if key in {"len", "print"}:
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
        OverflowError,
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
