# Python

Needs Python 3.12 for the app. The checker uses only the standard library and prefers the project's own `.venv`.

1. Run the installer. There is no generator.
2. If the user is happy to install things, create `.venv` with Python 3.12 or newer and install `ruff` in it. The
   commands in CLAUDE.md say `python`. Unless the environment is active, run them with `.venv/bin/python`, or
   `.venv\Scripts\python.exe` on Windows.

The check covers imports, types, state, comments and timers. Ruff covers general lint. `import-linter` is not needed.

Change the contract in `core/feature.py` to fit the product:

| Product | `Feature` carries |
|---|---|
| Command-line tool | `run(args) -> int`, the default |
| Web API | a router that `main.py` mounts |
| Desktop app | a function that builds the feature's panel |
| Scheduled jobs | a schedule and a `run`; the scheduler lives in `core/host` |

Every feature folder needs `__init__.py`, or the registry cannot find it. The template includes one.
