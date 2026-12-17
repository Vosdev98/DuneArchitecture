# Node, React, Next.js and Electron

The checker is `scripts/dune.mjs`. It needs Node 22.18 or newer and one parser package. TypeScript 7 no longer offers the
parsing API it uses, so the parser is TypeScript 6 installed under its own name, beside whatever version the project uses:

```sh
npm install -D dune-parser@npm:typescript@6
```

## node

No generator. Install the templates, then run `npm install`. Node runs the TypeScript directly, so there is no build step.

## react (Vite)

1. `npm create vite@latest . -- --template react-ts`
2. Run the installer. Take our `src/main.tsx` and delete the generator's `src/App.tsx`, `src/App.css` and sample assets.
3. `npm install`, then `npm install -D vitest dune-parser@npm:typescript@6`

## next

1. `npx create-next-app@latest . --ts --app --src-dir --import-alias "@/*"`
2. Run the installer, then `npm install -D vitest @vitejs/plugin-react dune-parser@npm:typescript@6`
3. Add a `vitest.config.ts` with the React plugin and an `@` alias to `src`.

Routes stay in `src/app/` because Next.js finds them there, which already means no central list. Each `page.tsx` is one
line. Mark only the components that need it with `'use client'`, never the entrypoint.

## electron

No generator. Install the templates, then:

```sh
npm install react react-dom
npm install -D electron electron-vite vite @vitejs/plugin-react typescript vitest \
  @types/node @types/react @types/react-dom dune-parser@npm:typescript@6
```

To let the renderer do something new: add the method to `shared/api.ts`, handle it in `electron-main/host/`, pass it
through in `electron-preload/index.ts`, and call it through `electron-renderer/client/host.ts`.

## Replacing useEffect

| Instead of an effect that | Do this |
|---|---|
| computes state from props | compute it during render |
| resets state when an id changes | give the component a `key` |
| reacts to a click or submit | do it in the event handler |
| reads storage, a socket or a browser API | `useSyncExternalStore` in a `core/` hook |
| loads data | the framework's loader, a server component, or a query hook in `core/client` |
