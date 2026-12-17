---
name: dune-architecture
description: Set up a project with a Dune-style, agent-friendly architecture (isolated core/ and features/ folders, enforced import boundaries, checks after every edit). Use only when the user types /dune-architecture or asks for Dune architecture by name. Never apply it to a project on your own initiative.
disable-model-invocation: true
argument-hint: "[python|node|react|next|electron|swift|cpp] [project-name]"
---

# Dune architecture

Set up the current project so the laziest thing an agent can do is also the right thing. Structure and checks carry the
rules; prose carries as little as possible. `references/rules.md` lists every rule and where it came from.

Request: $ARGUMENTS

## 1. Work out what you are setting up

Look at the project folder before asking anything.

| Found | Stack |
|---|---|
| `electron` in package.json | `electron` |
| `next` in package.json | `next` |
| `react` in package.json | `react` |
| any other package.json | `node` |
| `pyproject.toml`, `requirements.txt` or `.py` files | `python` |
| `Package.swift` or `.xcodeproj` | `swift` |
| `CMakeLists.txt` or C++ sources | `cpp` |

An explicit argument wins. In an empty folder with no argument, ask which stack, and in the same question ask for one
sentence on what the app does. For a repo with more than one stack, set up each in its own subfolder.

**If the project already has code**, stop and show the plan first: what gets added, which existing files would change,
and which code would move. Only code inside `core/` and `features/` is checked, so old code can move over one feature
at a time. Wait for a yes.

## 2. Install

Read `references/<stack>.md` first (`react`, `next`, `electron` and `node` share `references/javascript.md`). It says
whether to run an official project generator before this step and what to install after it.

```sh
sh "${CLAUDE_SKILL_DIR}/scripts/install.sh" <stack> "<project folder>" <project-name>
```

The installer never overwrites. For each `MERGE` line it prints, combine `<file>.dune-new` into the existing file,
keeping the project's own settings and adding ours, then delete the `.dune-new` file. In `.claude/settings.json`, append
to the existing hook lists instead of replacing them.

Write one or two sentences in place of `{{SUMMARY}}` in CLAUDE.md. Keep that file under 80 lines.

## 3. Fit it to this product

- Change the contract in `core/feature.*` if the default does not suit the product, such as exposing a router for a web
  API. Change the feature template in `.claude/skills/new-feature/template/` to match, so new features start correct.
- Delete any folder the product will never use.
- Do not add sample features, extra layers or options nobody asked for.

## 4. Prove it works

Do all of this before reporting. `<dune>` is the check command shown in the project's CLAUDE.md.

1. `<dune> new sample`, then run the app, its tests, the type check and `<dune> check`. All must pass.
2. Add a banned import or a timer to the sample feature. `<dune> check` must exit 2 and name the file and line.
3. Pipe `{"tool_input":{"file_path":"<that file>"}}` into the PostToolUse command from `.claude/settings.json`. It must
   exit 2 as well.
4. Delete the sample feature. For Swift, run `<dune> sync` afterwards.

If a tool is missing on this computer, say which step could not run. Never install a language or toolchain without asking.

## 5. Report

Keep it short: the stack, anything merged into existing files, what step 4 showed, and anything not verified. Tell the
user that `/new-feature <name>` starts a feature and `/proof` shows a change working. They should start a new
session in this project before building, so the new hooks are sure to be loaded.

Do not run `git init`, commit or push unless asked.
