#!/usr/bin/env python3
"""
Парсер Python-кода репозитория (по умолчанию — microsoft/TextWorld).

Код не выполняется: файлы разбираются модулем ast, поэтому это безопасно.

Примеры:
    python3 tw_parser.py                         # скачать TextWorld и вывести сводку
    python3 tw_parser.py --path ./TextWorld      # разобрать уже скачанную копию
    python3 tw_parser.py --json report.json      # сохранить полный разбор в JSON
    python3 tw_parser.py --find Game             # найти классы/функции по имени
    python3 tw_parser.py --module textworld/core.py   # подробно про один модуль
"""
import argparse
import ast
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

DEFAULT_REPO = "https://github.com/microsoft/TextWorld"


def clone(url: str, dest: Path) -> Path:
    target = dest / "repo"
    print(f"Клонирую {url} ...", file=sys.stderr)
    subprocess.run(["git", "clone", "--depth", "1", "-q", url, str(target)], check=True)
    return target


def first_line(doc):
    return doc.strip().splitlines()[0] if doc and doc.strip() else ""


def func_info(node):
    a = node.args
    args = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    if a.vararg:
        args.append("*" + a.vararg.arg)
    if a.kwarg:
        args.append("**" + a.kwarg.arg)
    return {
        "name": node.name,
        "line": node.lineno,
        "args": args,
        "async": isinstance(node, ast.AsyncFunctionDef),
        "decorators": [ast.unparse(d) for d in node.decorator_list],
        "returns": ast.unparse(node.returns) if node.returns else None,
        "doc": first_line(ast.get_docstring(node)),
    }


def parse_file(path: Path, root: Path):
    rel = path.relative_to(root).as_posix()
    source = path.read_text(encoding="utf-8", errors="replace")
    info = {"file": rel, "lines": source.count("\n") + 1,
            "doc": "", "imports": [], "classes": [], "functions": [], "error": None}
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError as e:
        info["error"] = f"SyntaxError: {e.msg} (строка {e.lineno})"
        return info

    info["doc"] = first_line(ast.get_docstring(tree))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            info["imports"] += [n.name for n in node.names]
        elif isinstance(node, ast.ImportFrom):
            info["imports"].append("." * node.level + (node.module or ""))

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            info["classes"].append({
                "name": node.name,
                "line": node.lineno,
                "bases": [ast.unparse(b) for b in node.bases],
                "doc": first_line(ast.get_docstring(node)),
                "methods": [func_info(n) for n in node.body
                            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))],
            })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"].append(func_info(node))
    info["imports"] = sorted(set(info["imports"]))
    return info


def parse_repo(root: Path):
    skip = {".git", "build", "dist", "__pycache__", ".venv", "venv"}
    files = [p for p in sorted(root.rglob("*.py")) if not skip & set(p.parts)]
    return [parse_file(p, root) for p in files]


def print_summary(mods):
    n_cls = sum(len(m["classes"]) for m in mods)
    n_fn = sum(len(m["functions"]) for m in mods)
    n_meth = sum(len(c["methods"]) for m in mods for c in m["classes"])
    n_lines = sum(m["lines"] for m in mods)
    print("=== Сводка ===")
    print(f"Файлов .py: {len(mods)}   строк: {n_lines}")
    print(f"Классов: {n_cls}   методов: {n_meth}   функций верхнего уровня: {n_fn}")

    errors = [m for m in mods if m["error"]]
    if errors:
        print(f"Не удалось разобрать: {len(errors)}")
        for m in errors:
            print(f"  {m['file']}: {m['error']}")

    pkgs = Counter(m["file"].split("/")[1] if m["file"].count("/") > 1 else "(корень textworld/)"
                   for m in mods if m["file"].startswith("textworld/"))
    if pkgs:
        print("\n=== Подпакеты textworld (файлов) ===")
        for name, cnt in pkgs.most_common():
            print(f"  {name:<30}{cnt}")

    print("\n=== Самые большие файлы ===")
    for m in sorted(mods, key=lambda m: -m["lines"])[:10]:
        print(f"  {m['lines']:>6}  {m['file']}")

    ext = Counter(i.split(".")[0] for m in mods for i in m["imports"]
                  if not i.startswith(".") and not i.startswith("textworld"))
    print("\n=== Самые используемые внешние импорты ===")
    for name, cnt in ext.most_common(15):
        print(f"  {name:<20}{cnt}")

    bases = Counter(b for m in mods for c in m["classes"] for b in c["bases"])
    print("\n=== Популярные базовые классы ===")
    for name, cnt in bases.most_common(10):
        print(f"  {name:<30}{cnt}")


def print_module(m):
    print(f"# {m['file']}  ({m['lines']} строк)")
    if m["doc"]:
        print(f"  {m['doc']}")
    if m["error"]:
        print(f"  ОШИБКА: {m['error']}")
    for c in m["classes"]:
        bases = f"({', '.join(c['bases'])})" if c["bases"] else ""
        print(f"\nclass {c['name']}{bases}  [стр. {c['line']}]  {c['doc']}")
        for f in c["methods"]:
            print(f"    def {f['name']}({', '.join(f['args'])})  {f['doc']}")
    if m["functions"]:
        print()
    for f in m["functions"]:
        print(f"def {f['name']}({', '.join(f['args'])})  [стр. {f['line']}]  {f['doc']}")


def find(mods, query):
    q = query.lower()
    for m in mods:
        for c in m["classes"]:
            if q in c["name"].lower():
                print(f"class  {c['name']:<35} {m['file']}:{c['line']}")
            for f in c["methods"]:
                if q in f["name"].lower():
                    print(f"method {c['name']}.{f['name']:<25} {m['file']}:{f['line']}")
        for f in m["functions"]:
            if q in f["name"].lower():
                print(f"func   {f['name']:<35} {m['file']}:{f['line']}")


def main():
    ap = argparse.ArgumentParser(description="Парсер кода репозитория TextWorld")
    ap.add_argument("--path", help="локальная копия репозитория (иначе будет склонирован)")
    ap.add_argument("--url", default=DEFAULT_REPO, help="URL git-репозитория")
    ap.add_argument("--json", metavar="FILE", help="сохранить полный разбор в JSON")
    ap.add_argument("--find", metavar="NAME", help="поиск классов/методов/функций по имени")
    ap.add_argument("--module", metavar="FILE", help="подробный вывод по одному файлу")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(args.path).resolve() if args.path else clone(args.url, Path(tmp))
        mods = parse_repo(root)

    if args.json:
        Path(args.json).write_text(json.dumps(mods, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON сохранён: {args.json}", file=sys.stderr)

    if args.module:
        hits = [m for m in mods if m["file"].endswith(args.module)]
        if not hits:
            sys.exit(f"Файл не найден: {args.module}")
        for m in hits:
            print_module(m)
    elif args.find:
        find(mods, args.find)
    else:
        print_summary(mods)


if __name__ == "__main__":
    main()
