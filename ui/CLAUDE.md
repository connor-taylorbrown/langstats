# UI Development Guide

## Bulletproof React Feature Architecture

Based on [bulletproof-react](https://github.com/alan2207/bulletproof-react/blob/master/docs/project-structure.md).

### Structure

- `src/features/<name>/` — each feature owns its api, components, hooks, types, utils
- `src/components/` — shared components (used by 2+ features)
- `src/hooks/` — shared hooks
- `src/lib/` — preconfigured libraries (HTTP client, etc.)
- `src/testing/` — test utilities and MSW handlers
- `src/app/` — App.tsx, main.tsx, top-level wiring

### Feature rules

- A feature folder contains only what that feature needs: `api/`, `components/`, `hooks/`, `types/`, `utils/`. Omit empty folders.
- **No cross-feature imports.** Features must not import from other features. Compose features at the app level.
- **Unidirectional flow:** shared (`components/`, `hooks/`, `lib/`) -> `features/` -> `app/`. Never import backwards.
- **No barrel files.** Import directly from the file, not from an `index.ts`. Barrel files break Vite tree-shaking.
- **Colocate types** with the module that defines them. No central `types.ts` file.
- **Colocate tests** next to source: `hooks/useEncode.ts` -> `hooks/__tests__/useEncode.test.ts`.
- Before adding, removing, or restructuring tests, read `arch/ui/test_overview.md` for a map of existing coverage

### Adding a feature

1. Create `src/features/<name>/`.
2. Add only the subfolders you need (api/, components/, hooks/, types/).
3. Keep API calls private to the feature — if two features need the same call, move it to `src/lib/`.
4. Wire the feature into the app via `src/app/`.

### Linting

ESLint enforces the feature rules above via `import-x/no-restricted-paths`. Pre-commit runs eslint on staged `.ts`/`.tsx` files automatically.

To add a new feature, add its folder name to the `features` array in `eslint.config.js`.

**Do not change** the following without reading the [ESLint post-mortem](../arch/postmortem/eslint_import_x_setup.md):
- The `createNodeResolver` + `resolver-next` settings — removing them makes `import-x` rules silently pass on `.ts` imports.
- The `recommendedTypeChecked` config + `projectService` parser options — `no-deprecated` and other type-aware rules will crash without them.
- The `defineConfig` wrapper from `eslint/config` — `tseslint.config` is deprecated.

### Red-green TDD

Non-negotiable — same discipline as the Python side (see root `CLAUDE.md`).

For every behaviour change:

1. **Red:** Write a failing test. Run it (`npm test`) and confirm it fails.
2. **Green:** Write the minimum code to make it pass.
3. **Refactor** only once green.

Alternate: one test, then the code to pass it. Do not write all tests first.
Do not write production code without a failing test driving it.

### Type checking

Run `npx tsc --noEmit` after each red-green cycle. TypeScript errors are bugs —
fix them immediately, not at the end. The type checker is a faster feedback loop
than tests for catching interface mismatches.

### Linting

ESLint can be deferred to the definition-of-done check before committing, but
it must pass before a commit lands. Run `npm run lint` at the end.

### Definition of done (UI)

Before committing, all of these must pass:

```
cd ui && npx tsc --noEmit          # 1. type check
cd ui && npm test                  # 2. all vitest tests pass
cd ui && npm run lint              # 3. eslint clean
```

4. Test overview (`arch/ui/test_overview.md`) updated if tests added/removed/restructured

### Preflight check

```
test -d node_modules || npm install
cd ui && npx tsc --noEmit
cd ui && npx vitest run --passWithNoTests 2>&1 | tail -5
```

`node_modules` lives at the repo root (npm workspaces hoist it). It is
normally symlinked into agent worktrees via `~/.claude/settings.json`
(`worktree.symlinkDirectories`). The `npm install` fallback handles the
case where the symlink is missing.

### Commands

```
cd ui && npm test                  # vitest
cd ui && npx tsc --noEmit          # type check
cd ui && npm run lint              # eslint
cd ui && npm run build             # production build (runs tsc + vite)
```
