"""Offline consistency checks for the documented projections of the codebase."""
import ast
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from PIL import Image

root = Path(__file__).resolve().parents[1]
diagrams = root / "docs" / "uml"


def inventory():
    classes = {}
    routes = set()
    for path in (root / "app").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for obj in tree.body:
            if isinstance(obj, ast.ClassDef):
                ops = {}
                for node in obj.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        args = node.args
                        names = [a.arg for a in args.args + args.kwonlyargs if a.arg not in ("self", "cls")]
                        if args.kwarg:
                            names.append("**" + args.kwarg.arg)
                        ops[node.name] = ",".join(names)
                classes[obj.name] = path, obj.lineno, ops, [ast.unparse(b) for b in obj.bases]
            elif path.name == "main.py" and isinstance(obj, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in obj.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr in {"get", "post", "delete"}:
                        routes.add(dec.func.attr.upper() + " " + dec.args[0].value)
    for folder in ["desktop", "src"]:
        for path in (root / folder).iterdir():
            if path.suffix not in {".ts", ".vue", ".cjs"}:
                continue
            text = path.read_text(encoding="utf-8").split("</script>")[0]
            for match in re.finditer(r"^(?:export )?class (\w+)[^{\n]*\{(?:(?=\})|\n(.*?)^)\}", text, re.M | re.S):
                ops = {}
                for m in re.finditer(r"^  (?:private )?(?:readonly )?(?:async )?(\w+)(?: = (?:async )?)?\(([^)]*)\)", match[2] or "", re.M):
                    ops[m[1]] = None
                classes[match[1]] = path, text.count("\n", 0, match.start()) + 1, ops, []
    return classes, routes


def verify():
    classes, routes = inventory()
    links = set()
    methods = set()
    http = set()
    names = set()
    sources = sorted(diagrams.glob("*.puml"))
    assert sources
    for path in sources:
        s = path.read_text(encoding="utf8")
        with Image.open(path.with_suffix(".png")) as pic:
            w, h = pic.size
            pic.verify()
        svg = ET.parse(path.with_suffix(".svg")).getroot()
        assert svg.tag.endswith("svg") and "Syntax Error" not in "".join(svg.itertext())
        assert max(w, h) >= 1500, (path, w, h)
        print(path.stem, w, "x", h)
        if "类图 ·" in s:
            for decl in re.finditer(r"^(?:abstract )?(?:class|interface) (\w+)", s, re.M):
                name = decl[1]
                file, line, ops, bases = classes[name]
                names.add(name)
                ref = f"' {file.relative_to(root).as_posix()}#L{line}"
                assert s[:decl.start()].rstrip().endswith(ref), (name, ref)
                body = s[decl.end():].split("\n}", 1)[0] if "{" in s[decl.end():].splitlines()[0] else ""
                for op, params in re.findall(r"[+-](\w+)\((.*?)\)", body):
                    assert op in ops, (file, name, op)
                    if ops[op] is not None:
                        assert ops[op] == params.replace(" ", ""), (name, op, params, ops[op])
                    methods.add((name, op))
            for base, sub in re.findall(r"^(\w+) <\|-- (\w+)", s, re.M):
                assert base in classes[sub][3], (base, sub)
                links.add((base, sub))
            for impl, proto in re.findall(r"^(\w+) \.\.\|> (\w+)", s, re.M):
                for key, args in classes[proto][2].items():
                    assert classes[impl][2].get(key) == args, (impl, key, args)
                links.add((proto, impl))
        if "顺序图 ·" in s:
            for name in re.findall(r'participant "[^"]+ : (\w+)"', s):
                assert name in classes or name == "Session", name
            for msg in re.findall(r"\b(?:GET|POST|DELETE) /api/[\w/{}-]+", s):
                # One message uses the concrete action "register" for /account/{action}.
                assert any(re.fullmatch(re.sub(r"\{\w+\}", r"[^/]+", route), msg)
                           for route in routes), (path.name, msg)
                http.add(msg)
    assert set(classes) == names, sorted(set(classes) ^ names)
    print(len(sources), "diagrams,", len(names), "distinct class/interface declarations,",
          len(methods), "distinct operations,", len(links), "inheritance/realization links,",
          len(http), "sequence HTTP endpoints checked against", len(routes), "routes")


if __name__ == "__main__":
    verify()
