# {{PROJECT}}

{{SUMMARY}}

## Where code goes

{{LAYOUT}}

## Five rules

`{{DUNE}} check` enforces these after every edit and again before you finish.

1. **The easy path is the right path.** Start every feature with `/new-feature <name>`. Copy the shape it gives you.
2. **Bad imports fail.** `core/` never imports a feature. Features never import each other. Code outside a feature imports only its entrypoint.
3. **One writer for saved data.** Only `core/client` writes files, databases or browser storage. Everything else calls a named function there.
4. **A feature is a folder.** `core/` finds it by its entrypoint file. There is no central list to edit.
5. **No comments, no workarounds.** Name things so the code explains itself. Fix causes, not symptoms.

## When a check fails

Read the fix it prints and change the design, not the spelling. Never loosen `scripts/dune-rules.json`,
`scripts/dune.*` or `.claude/settings.json` to get past a failure. If a rule is wrong for this project, say so and ask.

## When you are corrected

If the same correction comes up twice, make it a check instead of a note here. Add an entry to `custom` in
`scripts/dune-rules.json`, then clean up every existing violation so nobody copies the old pattern:

```json
{ "id": "no-moment", "pattern": "from ['\"]moment['\"]", "in": ["feature", "core"], "fix": "Use core/host/clock." }
```

## Commands

| Do this | With |
|---|---|
| Run the app | `{{RUN}}` |
| Test | `{{TEST}}` |
| Type check or lint | `{{TYPECHECK}}` |
| Architecture check | `{{DUNE}} check` |
| New feature | `/new-feature <name>` |
| Show a change works | `/proof` |
