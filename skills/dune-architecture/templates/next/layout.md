- `src/app/<route>/page.tsx` is one line that re-exports a feature's entrypoint. No logic lives in `app/`.
- `src/features/<name>/entrypoint.tsx` default-exports the page. Its components, types and tests sit beside it.
- `src/core/Shell.tsx` wraps every page in the root layout and links to each folder in `src/features/`.
- `src/core/client/` owns saved state, the database and server calls, exposed as named functions and hooks.
- `src/core/host/` owns environment and platform APIs. `useEffect` is allowed only inside `src/core/`.
- `src/core/**/internal/` is private to `core/`.
- Next.js keeps its own notes for agents in @AGENTS.md, and `next dev` rewrites that file. Read them before using a
  Next.js API.
