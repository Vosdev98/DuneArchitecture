---
name: new-feature
description: Create a product feature in this repo. Use before writing any new file under features/, whenever a feature, screen, page, tool or command is being added.
argument-hint: <name>
---

1. Run `{{DUNE}} new "$ARGUMENTS"`. It creates the folder, the entrypoint and a test. Never create these by hand.
2. Build the feature inside that folder. Types, UI, logic and tests stay together.
3. If it needs saved data, add a named function to `core/client`. If it needs the OS, add one to `core/host`.
4. Extend the generated test so it covers what the feature actually does.
5. Run `{{DUNE}} check`, then `/proof`.
