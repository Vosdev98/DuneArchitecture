# Rules and where they came from

"Talk" means Lauren Tan, *All Code Is Slop (Except Mine)*, AI Engineer Code Summit 2026:
https://www.ai.engineer/talks/O_zcc6Xl12g-all-code-is-slop-except-mine

Dune is the Grok Bot team's own framework for its Electron app. No public release could be found in December 2026, so this
skill borrows the ideas and adds some.
Do not tell the user that an "Added" rule comes from Dune.

| Rule id | What fails | Source |
|---|---|---|
| `process-boundary` | Electron main, preload and renderer importing each other, types included | Talk |
| `effect` | `useEffect` and its variants outside `core/` | Talk |
| `comment` | Comments in `core/` and `features/` | Talk (it bans 99%) |
| `core-imports-feature` | `core/` importing a feature | Added |
| `feature-isolation` | One feature importing another | Added |
| `entrypoint-only` | App code reaching past a feature's entrypoint | Added |
| `core-internal` | Outside code importing `core/**/internal/` or `_names` | Added |
| `feature-shape`, `registry-stale` | Loose files in `features/`, no entrypoint, stale Swift registry | Added |
| `state-writer` | Saved data written anywhere but `core/client` | Added |
| `global-state` | Module-level mutable state in a feature | Added |
| `timer` | `setTimeout`, `sleep` and similar in a feature | Added; the talk shows timers as a habit that spread |
| `any-type` | `any`, `Any`, `void*`, missing Python annotations | Added |
| `swallowed-error`, `unsafe-unwrap`, `raw-memory`, `os-header` | Language-specific traps | Added |
| `suppression` | Turning a check off from inside a feature | Added |
| `file-too-big` | More than 400 lines | Added |

## Comments that are allowed

License headers, instructions a tool reads, and public API docs in `core/`. Files outside `core/` and `features/` are not
checked for comments.

## Ideas from the talk that shape the rest

- Fix things in this order: codebase design and static checks, then verification, then written rules, then human review.
- A correction that comes up twice becomes a check or a better API, not another line in a rules file.
- The lint message is where guidance belongs, because the agent reads it at the moment it breaks the rule.
- Clean up every old example after adding a rule. Agents copy what they find.
- Verification looks at the running app, not only at tests. `/proof` is this skill's version of that.

## Adding a rule to a project

Add to `custom` in the project's `scripts/dune-rules.json`. `pattern` is a regular expression tested on each line. `in`
takes `feature`, `core` and `outside`, and defaults to the first two.
