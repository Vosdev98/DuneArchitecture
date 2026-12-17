#!/usr/bin/env python3
"""Architecture checker for Python, Swift and C++ projects. Standard library only.

  dune.py check [files...]   check the whole project, or just these files
  dune.py check --hook       check the file named in a PostToolUse event on stdin
  dune.py check --stop       check the whole project from a Stop event on stdin
  dune.py new <name>         create a feature from the project's template
  dune.py sync               regenerate the Swift feature list and registry

Exit codes: 0 clean, 2 violations found (Claude Code feeds stderr back to the agent).
"""

from __future__ import annotations

import ast
import io
import json
import re
import sys
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = json.loads((Path(__file__).parent / "dune-rules.json").read_text(encoding="utf-8"))
TEMPLATE = ROOT / ".claude" / "skills" / "new-feature" / "template"
SWIFT_REGISTRY = ROOT / "Sources" / "App" / "FeatureRegistry.generated.swift"
SWIFT_MANIFEST = ROOT / "Package.swift"

PYTHON = {".py"}
SWIFT = {".swift"}
CPP = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".mm"}
SKIP_DIRS = {"node_modules", "__pycache__", "build", "dist", "venv", "env", "DerivedData"}
MAX_REPORTED = 40


@dataclass(frozen=True, order=True)
class Violation:
    path: str
    line: int
    rule: str
    detail: str


@dataclass(frozen=True)
class Place:
    """Where a file or import target sits: zone is core, feature or outside."""

    zone: str
    feature: str | None
    rest: tuple[str, ...]

    @property
    def is_client(self) -> bool:
        return self.zone == "core" and self.rest[:1] == ("client",)

    @property
    def is_private(self) -> bool:
        return self.zone == "core" and any(
            part == "internal" or (part.startswith("_") and not part.startswith("__"))
            for part in self.rest
        )


def classify(parts: tuple[str, ...]) -> Place:
    if parts and parts[0].lower() in {"src", "sources"}:
        parts = parts[1:]
    head = parts[0].lower() if parts else ""
    if head == "core":
        return Place("core", None, tuple(part.lower() for part in parts[1:]))
    if head == "features":
        feature = parts[1] if len(parts) > 1 else None
        return Place("feature", feature, tuple(part.lower() for part in parts[2:]))
    return Place("outside", None, parts)


def is_test(rel: Path) -> bool:
    stem = rel.stem.lower()
    return (
        stem.startswith("test_")
        or stem.endswith(("_test", "tests"))
        or stem == "conftest"
        or "tests" in (part.lower() for part in rel.parts[:-1])
    )


def import_violation(source: Place, target: Place, shown: str) -> tuple[str, str] | None:
    if target.zone == "feature" and target.feature:
        if source.zone == "core":
            return "core-imports-feature", f"core/ imports {shown}"
        if source.zone == "feature" and target.feature != source.feature:
            return "feature-isolation", f"feature '{source.feature}' imports {shown}"
        entry = target.rest[0].split(".")[0] if target.rest else ""
        if source.zone == "outside" and entry != "entrypoint":
            return "entrypoint-only", f"imports {shown}"
    if target.is_private and source.zone != "core":
        return "core-internal", f"imports {shown}"
    return None


class PythonChecker(ast.NodeVisitor):
    TIMERS = {"time.sleep", "threading.Timer"}
    STATE_MODULES = {"sqlite3", "shelve", "dbm"}
    STATE_CALLS = {"json.dump", "pickle.dump", "marshal.dump"}
    MUTABLE_CALLS = {"list", "dict", "set", "collections.defaultdict", "collections.deque"}
    MUTABLE_NODES = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)

    def __init__(self, rel: Path, place: Place, source: str) -> None:
        self.rel = rel
        self.place = place
        self.source = source
        self.test = is_test(rel)
        self.names: dict[str, str] = {}
        self.methods: set[ast.AST] = set()
        self.found: list[tuple[int, str, str]] = []

    def add(self, node: ast.AST | int, rule: str, detail: str) -> None:
        line = node if isinstance(node, int) else getattr(node, "lineno", 1)
        self.found.append((line, rule, detail))

    def run(self) -> list[tuple[int, str, str]]:
        try:
            tree = ast.parse(self.source)
        except SyntaxError as error:
            return [(error.lineno or 1, "syntax", error.msg)]
        self.check_comments()
        if self.place.zone == "feature":
            self.check_module_state(tree)
            self.check_docstrings(tree)
        self.visit(tree)
        return self.found

    def full_name(self, node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return self.names.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            owner = self.full_name(node.value)
            return f"{owner}.{node.attr}" if owner else None
        return None

    def check_comments(self) -> None:
        if self.place.zone == "outside":
            return
        for token in tokenize.generate_tokens(io.StringIO(self.source).readline):
            if token.type != tokenize.COMMENT:
                continue
            text = token.string.lstrip("#").strip()
            line = token.start[0]
            if line <= 2 and (token.string.startswith("#!") or "coding" in text):
                continue
            rule = comment_rule(text, line, self.place)
            if rule:
                self.add(line, rule, f"# {text[:60]}")

    def check_docstrings(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if ast.get_docstring(node, clean=False) is not None:
                    name = getattr(node, "name", "module")
                    self.add(node.body[0], "comment", f"docstring on {name}")

    def check_module_state(self, tree: ast.Module) -> None:
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets, value, constant = node.targets, node.value, False
            elif isinstance(node, ast.AnnAssign) and node.value:
                targets, value = [node.target], node.value
                constant = "Final" in ast.unparse(node.annotation)
            else:
                continue
            mutable = isinstance(value, self.MUTABLE_NODES) or (
                isinstance(value, ast.Call) and self.full_name(value.func) in self.MUTABLE_CALLS
            )
            for target in targets:
                if not (mutable and isinstance(target, ast.Name)) or constant:
                    continue
                if not target.id.isupper() and not target.id.startswith("__"):
                    self.add(node, "global-state", f"module-level mutable '{target.id}'")

    def check_target(self, node: ast.AST, dotted: str) -> None:
        problem = import_violation(self.place, classify(tuple(dotted.split("."))), dotted)
        if problem:
            self.add(node, *problem)
        module = dotted.split(".")[0]
        if module in self.STATE_MODULES and self.place.zone != "outside":
            if not self.place.is_client and not self.test:
                self.add(node, "state-writer", f"imports {module}")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name.split(".")[0]
            self.names[bound] = alias.name if alias.asname else bound
            self.check_target(node, alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = node.module or ""
        if node.level:
            package = self.rel.with_suffix("").parts[: -node.level]
            base = ".".join((*package, *([base] if base else [])))
        for alias in node.names:
            self.names[alias.asname or alias.name] = f"{base}.{alias.name}"
        head = classify(tuple(base.split(".")))
        if head.zone in {"feature", "core"}:
            for alias in node.names:
                self.check_target(node, f"{base}.{alias.name}")
        else:
            self.check_target(node, base)

    def visit_Call(self, node: ast.Call) -> None:
        name = self.full_name(node.func) or ""
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        if self.place.zone == "feature" and name in self.TIMERS:
            self.add(node, "timer", f"{name}()")
        if name in {"importlib.import_module", "__import__"} and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                self.check_target(node, first.value)
        managed = self.place.zone != "outside" and not self.place.is_client and not self.test
        if managed:
            writes = name in self.STATE_CALLS or attr in {"write_text", "write_bytes"}
            if name in {"open", "io.open"} or attr == "open":
                writes = writes or self.opens_for_write(node, method=name not in {"open", "io.open"})
            if writes:
                self.add(node, "state-writer", f"{name or attr}() writes to disk")
        self.generic_visit(node)

    @staticmethod
    def opens_for_write(node: ast.Call, *, method: bool) -> bool:
        position = 0 if method else 1
        mode = node.args[position] if len(node.args) > position else None
        for keyword in node.keywords:
            if keyword.arg == "mode":
                mode = keyword.value
        if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
            return bool(re.fullmatch(r"[rwaxbt+]+", mode.value)) and bool(set(mode.value) & set("wax+"))
        return False

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.methods.update(
            item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        )
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.place.zone != "outside" and not self.test:
            positional = [*node.args.posonlyargs, *node.args.args]
            static = any(self.full_name(item) == "staticmethod" for item in node.decorator_list)
            if node in self.methods and not static:
                positional = positional[1:]
            extra = [item for item in (node.args.vararg, node.args.kwarg) if item]
            for arg in [*positional, *node.args.kwonlyargs, *extra]:
                if arg.annotation is None:
                    self.add(arg, "any-type", f"parameter '{arg.arg}' of {node.name}() has no type")
            if node.returns is None and node.name != "__init__":
                self.add(node, "any-type", f"{node.name}() has no return type")
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Global(self, node: ast.Global) -> None:
        if self.place.zone == "feature":
            self.add(node, "global-state", f"global {', '.join(node.names)}")

    def visit_Name(self, node: ast.Name) -> None:
        self.check_any(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.check_any(node)
        self.generic_visit(node)

    def check_any(self, node: ast.Name | ast.Attribute) -> None:
        if self.place.zone != "outside" and not self.test and self.full_name(node) == "typing.Any":
            self.add(node, "any-type", "typing.Any")

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        caught = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
        broad = any(
            item is None or self.full_name(item) in {"Exception", "BaseException"} for item in caught
        )
        reraises = any(isinstance(item, ast.Raise) for item in ast.walk(node))
        if self.place.zone != "outside" and broad and not reraises:
            self.add(node, "swallowed-error", "catches every exception without re-raising")
        self.generic_visit(node)


SUPPRESSIONS = re.compile(
    r"^(noqa|type:\s*ignore|pyright:|pylint:|ruff:|mypy:|fmt:|swiftlint:|NOLINT|clang-format)",
    re.IGNORECASE,
)


def comment_rule(text: str, line: int, place: Place) -> str | None:
    if line <= 10 and re.search(r"SPDX-|Copyright|swift-tools-version", text):
        return None
    if SUPPRESSIONS.match(text):
        return "suppression" if place.zone == "feature" else None
    return "comment"


def split_comments(source: str, *, swift: bool) -> tuple[str, list[tuple[int, str]]]:
    """Blank out comments and string contents, keeping line numbers intact."""
    out: list[str] = []
    comments: list[tuple[int, str]] = []
    index, size = 0, len(source)

    def blank(start: int, end: int) -> None:
        out.append("".join(char if char == "\n" else " " for char in source[start:end]))

    def skip_to(marker: str, start: int) -> int:
        end = source.find(marker, start)
        return size if end < 0 else end + len(marker)

    while index < size:
        start = index
        if source.startswith("//", index):
            newline = source.find("\n", index)
            index = size if newline < 0 else newline
            comments.append((source.count("\n", 0, start) + 1, source[start:index]))
            blank(start, index)
        elif source.startswith("/*", index):
            depth, index = 1, index + 2
            while index < size and depth:
                if swift and source.startswith("/*", index):
                    depth, index = depth + 1, index + 2
                elif source.startswith("*/", index):
                    depth, index = depth - 1, index + 2
                else:
                    index += 1
            comments.append((source.count("\n", 0, start) + 1, source[start:index]))
            blank(start, index)
        elif not swift and (raw := re.compile(r'(?:u8|[uUL])?R"([^\s()\\]{0,16})\(').match(source, index)):
            index = skip_to(f'){raw[1]}"', raw.end())
            blank(start, index)
        elif swift and (raw := re.compile(r'(#+)("""|")').match(source, index)):
            index = skip_to(raw[2] + raw[1], raw.end())
            blank(start, index)
        elif swift and source.startswith('"""', index):
            index = skip_to('"""', index + 3)
            blank(start, index)
        elif source[index] == '"' or (
            not swift and source[index] == "'" and not (index and source[index - 1].isalnum())
        ):
            quote = source[index]
            index += 1
            while index < size and source[index] not in (quote, "\n"):
                index += 2 if source[index] == "\\" else 1
            index = min(index + 1, size)
            blank(start, index)
        else:
            out.append(source[index])
            index += 1
    return "".join(out), comments


SWIFT_PATTERNS = [
    ("timer", r"\basyncAfter\b|\bTimer\.scheduledTimer\b|\b(?:Task|Thread)\.sleep\b", {"feature"}),
    ("unsafe-unwrap", r"[\w)\]]!(?!=)", {"feature", "core"}),
    ("any-type", r"\bAny(?:Object)?\b", {"feature", "core"}),
    ("state-writer", r"\bUserDefaults\b|\.write\(to:|\bNSPersistentContainer\b", {"feature", "core"}),
    ("global-state", r"^(?:(?:public|internal|private|fileprivate)\s+)?var\s+\w+[^{]*$", {"feature"}),
    ("swallowed-error", r"\bcatch\s*\{\s*\}", {"feature", "core"}),
]
CPP_PATTERNS = [
    ("timer", r"\bsleep_(?:for|until)\b|\bu?sleep\s*\(|\bSleep\s*\(|\bnanosleep\b", {"feature"}),
    ("raw-memory", r"\bnew\s+(?:\(|[A-Za-z_:])|(?<!=)(?<!= )\bdelete\b(?:\s*\[\s*\])?\s+\w|\b(?:m|c|re)alloc\s*\(", {"feature", "core"}),
    ("any-type", r"\bvoid\s*\*|\bstd::any\b", {"feature"}),
    ("state-writer", r"\bstd::(?:o|w?of)?fstream\b|\bstd::ofstream\b|\bfopen\s*\(", {"feature", "core"}),
    ("swallowed-error", r"\bcatch\s*\(\s*\.\.\.\s*\)\s*\{\s*\}", {"feature", "core"}),
]
OS_HEADERS = re.compile(
    r"^(windows|winsock2?|shlobj|unistd|pthread|dlfcn|fcntl|termios|signal|spawn)\.h$"
    r"|^(sys|mach|linux|objc|netinet|arpa|X11|Cocoa|AppKit|Foundation|CoreFoundation|IOKit)/",
    re.IGNORECASE,
)


def check_text(rel: Path, place: Place, source: str) -> list[tuple[int, str, str]]:
    swift = rel.suffix in SWIFT
    code, comments = split_comments(source, swift=swift)
    original = source.splitlines()
    found: list[tuple[int, str, str]] = []

    if place.zone != "outside":
        for line, text in comments:
            documented = text.startswith(("///", "/**")) and place.zone == "core"
            body = text.strip("/*! \n\t")
            rule = None if documented else comment_rule(body, line, place)
            if rule:
                found.append((line, rule, f"// {body.splitlines()[0][:60] if body else ''}"))

    patterns = SWIFT_PATTERNS if swift else CPP_PATTERNS
    for number, text in enumerate(code.splitlines(), 1):
        found.extend((number, rule, detail) for rule, detail in imports_on(rel, place, text, original[number - 1]))
        for rule, pattern, zones in patterns:
            if place.zone not in zones or (rule == "state-writer" and (place.is_client or is_test(rel))):
                continue
            match = re.search(pattern, text)
            if match:
                found.append((number, rule, match[0].strip()[:60]))
    return found


def imports_on(rel: Path, place: Place, code: str, original: str) -> Iterator[tuple[str, str]]:
    if rel.suffix in SWIFT:
        match = re.match(r"\s*(?:@\w+\s+)*import\s+(?:\w+\s+)?(\w+)", code)
        if match and (ROOT / "Sources" / "Features" / match[1]).is_dir():
            target = Place("feature", match[1], ("entrypoint",))
            problem = import_violation(place, target, match[1])
            if problem:
                yield problem
        return
    if not re.match(r"\s*#\s*(?:include|import)\b", code):
        return
    match = re.search(r'[<"]([^>"]+)[>"]', original)
    if not match:
        return
    header = match[1].replace("\\", "/")
    if place.zone == "feature" and OS_HEADERS.search(header):
        yield "os-header", f"includes <{header}>"
    parts = tuple(header.split("/"))
    if classify(parts).zone == "outside":
        resolved = (ROOT / rel.parent / header).resolve()
        if not resolved.is_relative_to(ROOT):
            return
        parts = resolved.relative_to(ROOT).parts
    target = classify(parts)
    if target.zone == "core" and target.rest[:1] in {("client",), ("host",)} and place.zone != "core":
        yield "core-internal", f"includes {header}"
        return
    problem = import_violation(place, target, header)
    if problem:
        yield problem


def check_file(path: Path) -> list[Violation]:
    if path.suffix not in PYTHON | SWIFT | CPP or not path.is_file():
        return []
    rel = path.resolve().relative_to(ROOT)
    place = classify(rel.parts)
    if set(rel.parts) & SKIP_DIRS or rel.parts[0] in {"scripts", "tests", "Tests"}:
        return []
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix in PYTHON:
        found = PythonChecker(rel, place, source).run()
    else:
        found = check_text(rel, place, source)
    lines = source.splitlines()
    if place.zone != "outside" and len(lines) > RULES["maxLines"]:
        found.append((1, "file-too-big", f"{len(lines)} lines, limit {RULES['maxLines']}"))
    for rule in RULES["custom"]:
        if place.zone in rule.get("in", ["feature", "core"]):
            for number, line in enumerate(lines, 1):
                if re.search(rule["pattern"], line):
                    found.append((number, rule["id"], line.strip()[:60]))
    return [Violation(rel.as_posix(), line, rule, detail) for line, rule, detail in found]


def features_dir() -> Path:
    for candidate in ("Sources/Features", "src/features", "features"):
        if (ROOT / candidate).is_dir():
            return ROOT / candidate
    return ROOT / "features"


def feature_folders() -> list[Path]:
    base = features_dir()
    if not base.is_dir():
        return []
    return sorted(
        item for item in base.iterdir()
        if item.is_dir() and not item.name.startswith((".", "__")) and item.name not in SKIP_DIRS
    )


def check_shape() -> list[Violation]:
    found: list[Violation] = []
    base = features_dir()
    allowed = {"__init__.py", "CMakeLists.txt"}
    if base.is_dir():
        for item in sorted(base.iterdir()):
            if item.is_file() and item.name not in allowed and not item.name.startswith("."):
                found.append(Violation(item.relative_to(ROOT).as_posix(), 1, "feature-shape", "loose file"))
    for folder in feature_folders():
        if not any(item.stem.lower() == "entrypoint" for item in folder.iterdir()):
            name = folder.relative_to(ROOT).as_posix()
            found.append(Violation(name, 1, "feature-shape", "no entrypoint file"))
    for path, expected in swift_generated().items():
        if read_or_empty(path) != expected:
            name = path.relative_to(ROOT).as_posix()
            found.append(Violation(name, 1, "registry-stale", "does not match Sources/Features"))
    return found


def read_or_empty(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def write_lf(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.write(text)


def swift_generated() -> dict[Path, str]:
    """What the registry and the feature list in Package.swift should say right now."""
    if not SWIFT_MANIFEST.is_file():
        return {}
    names = [folder.name for folder in feature_folders()]
    imports = "".join(f"import {name}\n" for name in names)
    entries = "".join(f"    {name}.entrypoint,\n" for name in names)
    quoted = ", ".join(f'"{name}"' for name in names)
    manifest = re.sub(
        r"(let featureNames: \[String\] = )\[[^\]]*\]", rf"\g<1>[{quoted}]", read_or_empty(SWIFT_MANIFEST)
    )
    registry = f"import Core\n{imports}\nlet allFeatures: [any Feature] = [\n{entries}]\n"
    return {SWIFT_REGISTRY: registry, SWIFT_MANIFEST: manifest}


def sync() -> None:
    for path, text in swift_generated().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        write_lf(path, text)


def project_files() -> Iterator[Path]:
    stack = [ROOT]
    while stack:
        for item in stack.pop().iterdir():
            if item.is_dir():
                if not item.name.startswith(".") and item.name not in SKIP_DIRS:
                    stack.append(item)
            else:
                yield item


def check_all() -> list[Violation]:
    found = check_shape()
    for path in project_files():
        found.extend(check_file(path))
    return found


def report(found: list[Violation]) -> int:
    if not found:
        return 0
    unique = sorted(set(found))
    fixes = RULES["fixes"] | {rule["id"]: rule["fix"] for rule in RULES["custom"]}
    print(f"Architecture check failed: {len(unique)} violation(s).", file=sys.stderr)
    for item in unique[:MAX_REPORTED]:
        print(f"  {item.path}:{item.line} [{item.rule}] {item.detail}", file=sys.stderr)
    if len(unique) > MAX_REPORTED:
        print(f"  ...and {len(unique) - MAX_REPORTED} more", file=sys.stderr)
    print("How to fix:", file=sys.stderr)
    for rule in sorted({item.rule for item in unique[:MAX_REPORTED]}):
        print(f"  [{rule}] {fixes.get(rule, '')}", file=sys.stderr)
    return 2


def read_event() -> dict[str, object]:
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return event if isinstance(event, dict) else {}


def check_hook() -> int:
    tool_input = read_event().get("tool_input")
    edited = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(edited, str):
        return 0
    path = (ROOT / edited).resolve()
    return report(check_file(path)) if path.is_relative_to(ROOT) else 0


def check_stop() -> int:
    already_retried = read_event().get("stop_hook_active") is True
    result = report(check_all())
    return 1 if result and already_retried else result


def new_feature(raw: str) -> int:
    words = re.findall(r"[a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw).lower())
    if not words or not words[0][0].isalpha():
        print("Give the feature a name that starts with a letter, e.g. billing.", file=sys.stderr)
        return 1
    tokens = {
        "__snake__": "_".join(words),
        "__kebab__": "-".join(words),
        "__pascal__": "".join(word.capitalize() for word in words),
        "__title__": " ".join(words).capitalize(),
    }

    def fill(text: str) -> str:
        for token, value in tokens.items():
            text = text.replace(token, value)
        return text

    planned = {
        ROOT / fill(source.relative_to(TEMPLATE).as_posix().removesuffix(".tmpl")): source
        for source in sorted(TEMPLATE.rglob("*.tmpl"))
    }
    if not planned:
        print(f"No template files in {TEMPLATE}", file=sys.stderr)
        return 1
    existing = [path for path in planned if path.exists()]
    if existing:
        print(f"Already exists: {existing[0].relative_to(ROOT).as_posix()}", file=sys.stderr)
        return 1
    for target, source in planned.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        write_lf(target, fill(source.read_text(encoding="utf-8")))
        print(f"created {target.relative_to(ROOT).as_posix()}")
    sync()
    return 0


def main(args: list[str]) -> int:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    command, rest = (args[0], args[1:]) if args else ("", [])
    if command == "check" and rest == ["--hook"]:
        return check_hook()
    if command == "check" and rest == ["--stop"]:
        return check_stop()
    if command == "check" and rest:
        return report([item for name in rest for item in check_file(Path(name).resolve())])
    if command == "check":
        result = report(check_all())
        if not result:
            print("Architecture check passed.")
        return result
    if command == "new" and len(rest) == 1:
        return new_feature(rest[0])
    if command == "sync":
        sync()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
