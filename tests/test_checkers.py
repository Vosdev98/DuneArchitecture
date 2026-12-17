"""Runs both checkers against small good and bad projects. Standard library only.

  python tests/test_checkers.py

The JavaScript half needs Node plus a TypeScript 6 parser. Point DUNE_NODE at a node executable
and DUNE_PARSER at a typescript@6 package folder, or it is skipped with a message.
Point DUNE_PYTHON at another interpreter, such as Python 3.9, to run dune.py under it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "skills" / "dune-architecture" / "templates" / "tools"
NODE = os.environ.get("DUNE_NODE") or shutil.which("node")
PARSER = os.environ.get("DUNE_PARSER")
PYTHON = os.environ.get("DUNE_PYTHON") or sys.executable

PATHLIB_39 = """
import pathlib, runpy, sys
def write_text(self, data, encoding=None, errors=None):
    with self.open("w", encoding=encoding, errors=errors) as file:
        return file.write(data)
pathlib.Path.write_text = write_text
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class CheckerCase(unittest.TestCase):
    tool = "dune.py"

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="dune test "))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "scripts").mkdir()
        for name in (self.tool, "dune-rules.json"):
            shutil.copy(TOOLS / name, self.root / "scripts" / name)

    def command(self) -> list[str]:
        return [PYTHON, str(self.root / "scripts" / self.tool)]

    def run_tool(self, *args: str, event: dict[str, object] | None = None) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "ELECTRON_RUN_AS_NODE": "1"}
        return subprocess.run(
            [*self.command(), *args],
            input=json.dumps(event or {}), capture_output=True, text=True, encoding="utf-8", env=env,
        )

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def rules(self, files: dict[str, str]) -> set[str]:
        self.write(files)
        result = self.run_tool("check")
        self.assertIn(result.returncode, (0, 2), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return {
            line.split("[", 1)[1].split("]", 1)[0]
            for line in result.stderr.splitlines()
            if line.startswith("  [")
        }


class PythonRules(CheckerCase):
    def feature(self, body: str, **extra: str) -> set[str]:
        files = {"features/billing/entrypoint.py": body, "features/auth/entrypoint.py": "x = 1\n"}
        return self.rules(files | {name.replace("__", "/") + ".py": text for name, text in extra.items()})

    def test_clean(self) -> None:
        body = (
            "from core.client import store\nfrom . import helpers\n\nNAMES = ['a']\n\n\n"
            "def run(count: int) -> int:\n    text = '# not a comment'\n    return count + len(text) + store.SIZE\n"
        )
        files = {
            "features/billing/entrypoint.py": body,
            "features/billing/helpers.py": "VALUE = 1\n",
            "core/client/store.py": "from pathlib import Path\n\nSIZE = 1\n\n\ndef save(path: Path) -> None:\n    path.write_text('x')\n",
            "core/registry.py": "import importlib\n\nimport features\n\n\ndef load(name: str) -> object:\n    return importlib.import_module(f'{features.__name__}.{name}.entrypoint')\n",
            "main.py": "# notes are fine out here\nfrom features.billing.entrypoint import run\n\nrun(1)\n",
        }
        self.assertEqual(self.rules(files), set())

    def test_imports(self) -> None:
        self.assertEqual(self.feature("from features.auth import x\n"), {"feature-isolation"})
        self.assertEqual(self.feature("from ..auth.entrypoint import x\n"), {"feature-isolation"})
        self.assertEqual(self.feature("from .. import auth\n"), {"feature-isolation"})
        self.assertEqual(self.feature("import core.host.internal.win\n"), {"core-internal"})
        self.assertEqual(self.feature("x = 1\n", core__a="from features.billing import entrypoint\n"), {"core-imports-feature"})

    def test_core_dynamic_import_by_name(self) -> None:
        body = "import importlib\n\nimportlib.import_module('features.auth.entrypoint')\n"
        self.assertEqual(self.rules({"core/a.py": body}), {"core-imports-feature"})

    def test_outside_uses_entrypoint_only(self) -> None:
        files = {"features/a/entrypoint.py": "x = 1\n", "main.py": "from features.a.secret import y\n"}
        self.assertEqual(self.rules(files), {"entrypoint-only"})

    def test_banned(self) -> None:
        cases = {
            "timer": "from time import sleep as nap\n\nnap(1)\n",
            "global-state": "cache = {}\n",
            "any-type": "def run(x):\n    return x\n",
            "swallowed-error": "try:\n    x = 1\nexcept Exception:\n    x = 2\n",
            "comment": "x = 1  # because\n",
            "suppression": "import os  # noqa: F401\n",
            "state-writer": "from pathlib import Path\n\nwith open('a.txt', 'w') as f:\n    pass\n",
            "syntax": "def broken(:\n",
            "file-too-big": "x = 1\n" * 401,
        }
        for rule, body in cases.items():
            with self.subTest(rule):
                self.assertEqual(self.feature(body), {rule})
        self.assertEqual(self.feature('"""Docs."""\n'), {"comment"})
        self.assertEqual(self.feature("from typing import Any\n\nx: Any = 1\n"), {"any-type"})

    def test_allowed(self) -> None:
        for body in (
            "# SPDX-License-Identifier: MIT\nx = 1\n",
            "try:\n    x = 1\nexcept Exception:\n    raise\n",
            "with open('a.txt') as f:\n    text = f.read()\n",
            "class A:\n    def run(self) -> None: ...\n\n    @staticmethod\n    def go(x: int) -> int:\n        return x\n",
        ):
            with self.subTest(body):
                self.assertEqual(self.feature(body), set())

    def test_shape(self) -> None:
        self.assertEqual(self.rules({"features/loose.py": "x = 1\n"}), {"feature-shape"})
        self.assertEqual(self.rules({"features/a/view.py": "x = 1\n"}), {"feature-shape"})

    def test_custom_rule(self) -> None:
        path = self.root / "scripts" / "dune-rules.json"
        rules = json.loads(path.read_text(encoding="utf-8"))
        rules["custom"] = [{"id": "no-print", "pattern": r"\bprint\(", "fix": "Return the text."}]
        path.write_text(json.dumps(rules), encoding="utf-8")
        self.assertEqual(self.feature("print('x')\n"), {"no-print"})

    def test_hook(self) -> None:
        self.write({"features/a/view.py": "import time\n\ntime.sleep(1)\n", "README.md": "hi"})
        event = {"tool_input": {"file_path": str(self.root / "features" / "a" / "view.py")}}
        bad = self.run_tool("check", "--hook", event=event)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("features/a/view.py:3 [timer]", bad.stderr)
        self.assertNotIn("feature-shape", bad.stderr)
        for other in (str(self.root / "README.md"), str(Path.home() / "x.py"), str(self.root / "gone.py")):
            self.assertEqual(self.run_tool("check", "--hook", event={"tool_input": {"file_path": other}}).returncode, 0)

    def test_stop_does_not_loop(self) -> None:
        self.write({"features/loose.py": "x = 1\n"})
        self.assertEqual(self.run_tool("check", "--stop", event={"stop_hook_active": False}).returncode, 2)
        self.assertEqual(self.run_tool("check", "--stop", event={"stop_hook_active": True}).returncode, 1)

    def test_new_feature(self) -> None:
        template = ".claude/skills/new-feature/template/"
        self.write({template + "features/__snake__/entrypoint.py.tmpl": "NAME = '__title__'\n"})
        made = self.run_tool("new", "PayRoll exports")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertEqual((self.root / "features/pay_roll_exports/entrypoint.py").read_text(), "NAME = 'Pay roll exports'\n")
        self.assertEqual(self.run_tool("new", "PayRoll exports").returncode, 1)
        self.assertEqual(self.run_tool("new", "../../evil").returncode, 0)
        self.assertTrue((self.root / "features/evil").is_dir())


class SwiftRules(CheckerCase):
    def feature(self, body: str) -> set[str]:
        self.write({"Package.swift": "", "Sources/Features/Auth/Entrypoint.swift": "let a = 1\n"})
        self.write({"Sources/Features/Billing/Entrypoint.swift": body})
        self.run_tool("sync")
        return self.rules({})

    def test_clean(self) -> None:
        body = (
            'import Core\nimport SwiftUI\n\npublic let entrypoint = Billing()\n\nstruct Billing {\n'
            '    var title: String { "// not a comment! \\(1)" }\n    let ok = 1 != 2 && !false\n}\n'
        )
        self.assertEqual(self.feature(body), set())

    def test_banned(self) -> None:
        cases = {
            "feature-isolation": "import Auth\n",
            "timer": "func a() { DispatchQueue.main.asyncAfter(deadline: .now()) {} }\n",
            "unsafe-unwrap": "func a(b: Int?) -> Int { b! }\n",
            "state-writer": "let d = UserDefaults.standard\n",
            "any-type": "func a(b: Any) {}\n",
            "global-state": "var cache = 1\n",
            "comment": "let a = 1 /* outer /* nested */ still */\n",
            "suppression": "// swiftlint:disable all\nlet a = 1\n",
        }
        for rule, body in cases.items():
            with self.subTest(rule):
                self.assertEqual(self.feature(body), {rule})

    def test_core_client_owns_state(self) -> None:
        body = "/// Public contract.\nlet d = UserDefaults.standard\n"
        self.assertEqual(self.rules({"Sources/Core/Client/Store.swift": body}), set())
        self.assertEqual(self.rules({"Sources/Core/Host/Store.swift": body}), {"state-writer"})

    def test_new_and_sync_with_python_3_9_pathlib(self) -> None:
        template = ".claude/skills/new-feature/template/Sources/Features/__pascal__/Entrypoint.swift.tmpl"
        self.write({"Package.swift": "let featureNames: [String] = []\n", template: "let a = 1\n"})
        script = str(self.root / "scripts" / "dune.py")
        made = subprocess.run([PYTHON, "-c", PATHLIB_39, script, "new", "billing"], capture_output=True, text=True)
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn('["Billing"]', (self.root / "Package.swift").read_text(encoding="utf-8"))
        self.assertEqual(self.rules({}), set())

    def test_registry(self) -> None:
        self.write({"Package.swift": "", "Sources/Features/Auth/Entrypoint.swift": "let a = 1\n"})
        self.assertEqual(self.rules({}), {"registry-stale"})
        self.run_tool("sync")
        self.assertEqual(self.rules({}), set())


class CppRules(CheckerCase):
    def feature(self, body: str) -> set[str]:
        return self.rules({"features/billing/entrypoint.cpp": body, "features/auth/entrypoint.cpp": "int a();\n"})

    def test_clean(self) -> None:
        body = (
            '#include "core/feature.h"\n#include "view.h"\n#include <memory>\n\n'
            "struct A { A(const A&) = delete; int big = 1'000'000; char slash = '/'; };\n"
            'const char* text = "// not a comment";\nconst char* raw = R"x(/* nor this " )x";\nint renewed = 1;\n'
        )
        self.assertEqual(self.feature(body), set())

    def test_banned(self) -> None:
        cases = {
            "feature-isolation": '#include "features/auth/view.h"\n',
            "core-internal": '#include "core/host/internal/win.h"\n',
            "os-header": "#include <windows.h>\n",
            "raw-memory": "auto* a = new Widget();\n",
            "timer": "void a() { std::this_thread::sleep_for(b); }\n",
            "any-type": "void a(void* data);\n",
            "state-writer": "std::ofstream out;\n",
            "comment": "int a; // why\n",
        }
        for rule, body in cases.items():
            with self.subTest(rule):
                self.assertEqual(self.feature(body), {rule})
        self.assertEqual(self.feature('#include "../auth/view.h"\n'), {"feature-isolation"})
        self.assertEqual(self.feature("void a(int* b) { delete b; }\n"), {"raw-memory"})
        self.assertEqual(self.feature('#include "core/host/clock.h"\n'), {"core-internal"})


@unittest.skipUnless(NODE and PARSER, "set DUNE_NODE and DUNE_PARSER to run the JavaScript tests")
class JavaScriptRules(CheckerCase):
    tool = "dune.mjs"

    def setUp(self) -> None:
        super().setUp()
        self.write({"package.json": "{}"})
        shutil.copytree(PARSER, self.root / "node_modules" / "dune-parser", ignore=shutil.ignore_patterns("*.d.ts"))

    def command(self) -> list[str]:
        return [str(NODE), str(self.root / "scripts" / self.tool)]

    def feature(self, body: str, path: str = "src/features/billing/entrypoint.tsx") -> set[str]:
        return self.rules({path: body, "src/features/auth/entrypoint.tsx": "export const a = 1;\n"})

    def test_clean(self) -> None:
        body = (
            "import { useState } from 'react';\nimport { read } from '../../core/client/store';\nimport { row } from './row';\n"
            "const pattern = /\\/\\/ not a comment/;\nexport default function Billing() {\n  const [n] = useState(0);\n"
            "  const url = `https://x.y/${n}`;\n  return <a href=\"https://x.y\">// text, /* not */ a comment {url} {row} {read} {String(pattern)}</a>;\n}\n"
        )
        files = {
            "src/core/hooks/useInterval.ts": "/** Public hook. */\nimport { useEffect } from 'react';\nexport const useInterval = (f: () => void) => useEffect(() => { const t = setInterval(f, 5); return () => clearInterval(t); }, [f]);\n",
            "src/core/client/store.ts": "export const read = () => localStorage.getItem('a');\n",
            "src/main.ts": "// free out here\nimport billing from './features/billing/entrypoint';\nbilling();\n",
            "src/features/billing/row.ts": "export const row = 'localStorage';\n",
        }
        self.assertEqual(self.rules(files | {"src/features/billing/entrypoint.tsx": body}), set())

    def test_imports(self) -> None:
        for spec in ("../auth/entrypoint", "@/features/auth/entrypoint", "#features/auth/entrypoint.ts"):
            for body in (f"import {{ a }} from '{spec}';\n", f"import type {{ a }} from '{spec}';\n", f"export * from '{spec}';\n",
                         f"const a = import('{spec}');\n", f"type A = import('{spec}').A;\n"):
                with self.subTest(body):
                    self.assertEqual(self.feature(body), {"feature-isolation"})
        self.assertEqual(self.rules({"src/core/a.ts": "import '../features/billing/entrypoint';\n"}) & {"core-imports-feature"}, {"core-imports-feature"})

    def test_banned(self) -> None:
        cases = {
            "effect": "import { useEffect as run } from 'react';\nrun(() => {});\n",
            "timer": "setTimeout(() => {}, 0);\n",
            "any-type": "export const a: any = 1;\n",
            "state-writer": "localStorage.setItem('a', 'b');\n",
            "global-state": "const cache = new Map<string, string>();\n",
            "swallowed-error": "try { a(); } catch {}\n",
            "comment": "export const a = <p>{/* hi */}</p>;\n",
            "suppression": "// eslint-disable-next-line\nexport const a = 1;\n",
            "core-internal": "import '../../core/host/internal/win';\n",
            "syntax": "export const = ;\n",
        }
        for rule, body in cases.items():
            with self.subTest(rule):
                self.assertEqual(self.feature(body), {rule})
        self.assertEqual(self.feature("import * as R from 'react';\nR.useEffect(() => {});\n"), {"effect"})
        self.assertEqual(self.feature("import React from 'react';\nReact.useLayoutEffect(() => {});\n"), {"effect"})
        self.assertEqual(self.feature("window.requestAnimationFrame(() => {});\n"), {"timer"})
        self.assertEqual(self.feature("export const a = (1 as unknown as string);\n"), {"any-type"})
        self.assertEqual(self.feature("let count = 0;\nexport const a = () => count++;\n"), {"global-state"})

    def test_electron(self) -> None:
        good = {
            "electron-main/index.ts": "import { app } from 'electron';\nimport type { Api } from '../shared/api';\nexport const a: Api = app;\n",
            "electron-renderer/features/billing/entrypoint.tsx": "import { read } from '../../client/store';\nexport default read;\n",
            "electron-renderer/client/store.ts": "export const read = () => localStorage.getItem('a');\n",
            "shared/api.ts": "export type Api = unknown;\n",
        }
        self.assertEqual(self.rules(good), set())
        for body in ("import type { a } from '../electron-main/index';\n", "import fs from 'node:fs';\n", "import { ipcRenderer } from 'electron';\n"):
            with self.subTest(body):
                self.assertEqual(self.rules({"electron-renderer/main.tsx": body}), {"process-boundary"})
        (self.root / "electron-renderer/main.tsx").unlink()
        self.assertEqual(self.rules({"shared/api.ts": "import '../electron-main/index';\n"}), {"process-boundary"})

    def test_hook_and_stop(self) -> None:
        self.write({"src/features/a/view.tsx": "setTimeout(() => {}, 0);\n"})
        event = {"tool_input": {"file_path": str(self.root / "src" / "features" / "a" / "view.tsx")}}
        bad = self.run_tool("check", "--hook", event=event)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("src/features/a/view.tsx:1 [timer]", bad.stderr)
        self.assertEqual(self.run_tool("check", "--stop").returncode, 2)
        self.assertEqual(self.run_tool("check", "--stop", event={"stop_hook_active": True}).returncode, 1)


if __name__ == "__main__":
    unittest.main()
