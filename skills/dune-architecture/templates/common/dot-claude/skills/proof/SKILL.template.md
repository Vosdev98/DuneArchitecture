---
name: proof
description: Show that a change works in the running app. Use before calling a feature or fix done.
---

1. In one sentence, write what the user should now be able to see or do.
2. Run `{{DUNE}} check`, `{{TYPECHECK}}` and `{{TEST}}`. Fix anything that fails.
3. Start the app with `{{RUN}}` and use the changed part the way a person would, including one wrong or empty input.
4. Capture evidence from that run in `.proof/`: a screenshot if it has a screen, otherwise the real command and its output.
5. Report the sentence from step 1, the evidence, and anything you could not check. A passing test is not evidence that the app works.
6. Stop anything you started.
