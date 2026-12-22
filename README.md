# dune-architecture

A Claude Code plugin with one skill. Type `/dune-architecture` in a new project and it sets up isolated features,
import boundaries that fail on violation, and checks that run after every edit. It does nothing until you ask.

Inspired by Lauren Tan's talk
[All Code Is Slop (Except Mine)](https://www.ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine). It is not the
Dune framework itself. [rules.md](skills/dune-architecture/references/rules.md) says which rules come from
the talk.

## Install

In Claude Code, run these one at a time, then restart it:

```text
/plugin marketplace add Vosdev98/DuneArchitecture
```

```text
/plugin install dune-architecture@dune-architecture
```

If the first command fails with an SSH error, use `https://github.com/Vosdev98/DuneArchitecture.git` instead.

You need Git, plus Node 22.18 or newer for JavaScript projects, or Python 3.9 or newer for Python (the app itself needs
3.12), Swift and C++. On Windows, install Git for Windows, which provides the `sh` the installer uses. Windows has not
been tested yet.

## Use

Open Claude Code in the project's own folder and run:

```text
/dune-architecture react my-app
```

The first word is the stack: `python`, `node`, `react`, `next`, `electron`, `swift` or `cpp`. If the project already has
code, Claude shows you a plan and waits for a yes. Start a new session afterwards so the checks are loaded, then use
`/new-feature <name>` to add a feature and `/proof` to show a change working.

## Test

```sh
python tests/test_checkers.py
sh tests/e2e.sh
```

Set `DUNE_NODE` to a Node executable and `DUNE_PARSER` to an installed `typescript@6` folder to include the JavaScript tests.
Set `DUNE_PYTHON` to run the Python checker under another interpreter, such as the oldest supported one, 3.9.
`tests/e2e.sh` builds a throwaway project in every stack whose tools are installed, following the skill's own steps,
and says which stacks it skipped. Pass stack names to run only those.

## License

[MIT](LICENSE)
