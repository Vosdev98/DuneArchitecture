# dune-architecture

A Claude Code plugin with one skill. Type `/dune-architecture` in a new project and it sets up isolated features,
import boundaries that fail on violation, and checks that run after every edit. It does nothing until you ask.

Inspired by Lauren Tan's talk
[All Code Is Slop (Except Mine)](https://www.ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine). It is not the
Dune framework itself. [rules.md](skills/dune-architecture/references/rules.md) says which rules come from
the talk.

## Test

```sh
python tests/test_checkers.py
sh tests/e2e.sh
```

Set `DUNE_NODE` to a Node executable and `DUNE_PARSER` to an installed `typescript@6` folder to include the JavaScript tests.
Set `DUNE_PYTHON` to run the Python checker under another interpreter, such as the oldest supported one, 3.9.
`tests/e2e.sh` builds a throwaway project in every stack whose tools are installed, following the skill's own steps,
and says which stacks it skipped. Pass stack names to run only those.
