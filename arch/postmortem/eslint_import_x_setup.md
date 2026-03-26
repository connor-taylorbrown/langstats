# Post-mortem: ESLint config for TypeScript + import-x

**Date:** 2026-03-27

## What happened

Setting up ESLint with `import-x/no-restricted-paths` and type-aware rules for
Bulletproof React enforcement took multiple rounds. Two separate classes of
failure: silent pass on import rules, and missing type information for
type-checked rules.

## Timeline

### Attempt 1: Plugin registered, no resolver

```js
plugins: { "import-x": importX },
rules: { "import-x/no-restricted-paths": ["error", { zones: [...] }] },
```

**Result:** eslint exited 0 on a file with a cross-feature import. No errors, no
warnings. `--print-config` confirmed the rule was active with correct zones.

**Root cause:** `no-restricted-paths` must resolve import specifiers to absolute
filesystem paths to match them against zone boundaries. Without a resolver that
understands `.ts`/`.tsx` extensions, the import `../dataset-select/api` could not
be resolved, and the rule silently skipped it.

**Why it was hard to diagnose:** The rule does not warn when resolution fails. It
treats an unresolvable import as "not in any restricted zone" and passes. The
`--debug` output did not mention import-x rule execution at all — only core
eslint rules appeared.

### Attempt 2: flatConfigs.typescript preset

```js
import importX from "eslint-plugin-import-x";
// ...
importX.flatConfigs.typescript,
```

**Result:** `Resolve error: typescript with invalid interface loaded as resolver`.

**Root cause:** The `flatConfigs.typescript` preset configures the legacy
`import-x/resolver` setting, which expects `eslint-import-resolver-typescript`
as a separate package. We didn't have that installed, and the preset's built-in
resolver interface didn't match what the rule expected.

### Attempt 3: createNodeResolver (success)

```js
import { createNodeResolver } from "eslint-plugin-import-x";
// ...
settings: {
  "import-x/resolver-next": [
    createNodeResolver({ extensions: [".ts", ".tsx", ".js", ".jsx"] }),
  ],
},
```

**Result:** Cross-feature imports flagged correctly. Same-feature imports pass.
Unidirectional flow violations caught.

**Why this works:** `createNodeResolver` is import-x's built-in Node resolver
for the `resolver-next` API (flat config native). It resolves `.ts`/`.tsx`
without needing a separate resolver package.

### Attempt 4: `no-deprecated` without type information

```js
"@typescript-eslint/no-deprecated": "error",
// with tseslint.configs.recommended (not type-checked)
```

**Result:** `Error while loading rule '@typescript-eslint/no-deprecated': You
have used a rule which requires type information, but don't have parserOptions
set to generate type information for this file.`

**Root cause:** `no-deprecated` is a type-aware rule — it needs the TypeScript
compiler to resolve `@deprecated` JSDoc tags. The `recommended` config set does
not enable type checking. Required changes:

1. Switch from `tseslint.configs.recommended` to
   `tseslint.configs.recommendedTypeChecked`.
2. Add `languageOptions.parserOptions.projectService: true` and
   `tsconfigRootDir`.
3. Ensure `tsconfig.json` exists with `"include": ["src"]`.

### Attempt 5: `tseslint.config` deprecated

The initial config used `tseslint.config(...)` as the top-level wrapper.
`tseslint.config` is deprecated since typescript-eslint #10935 in favour of
`defineConfig` from `eslint/config` (ESLint >=9.22). Replaced with:

```js
import { defineConfig, globalIgnores } from "eslint/config";
// ...
export default defineConfig(
  js.configs.recommended,
  tseslint.configs.recommendedTypeChecked,
  { /* custom rules */ },
  globalIgnores(["dist/", "node_modules/"]),
);
```

## Lessons

1. **`import-x` path-based rules require an explicit resolver for TypeScript.**
   The plugin does not resolve `.ts` imports out of the box. Without a resolver,
   path-based rules (`no-restricted-paths`, `no-cycle`, etc.) silently pass.

2. **Silent pass on resolution failure is a dangerous default.** The rule should
   at minimum warn when it cannot resolve an import it's trying to restrict.
   Expect this class of bug when configuring any import-x path rule.

3. **Use `createNodeResolver` + `resolver-next`, not `flatConfigs.typescript`.**
   The preset pulls in legacy resolver config that requires an extra package.
   The `resolver-next` API is the flat-config-native path and works with the
   built-in resolver.

4. **Type-aware rules need `recommendedTypeChecked` + `projectService`.**
   Rules like `no-deprecated` require the TypeScript compiler. Using plain
   `recommended` will crash at runtime, not at config load time.

5. **Use `defineConfig` from `eslint/config`, not `tseslint.config`.**
   `tseslint.config` is deprecated. `defineConfig` is a near drop-in replacement
   available since ESLint 9.22. Use `globalIgnores()` instead of an ignores
   object.

6. **Always test lint rules with a known-bad file.** Create a file that should
   fail, run the linter, and confirm it fails before trusting the setup. A
   passing lint run on a bad file is worse than a lint error — it gives false
   confidence.
