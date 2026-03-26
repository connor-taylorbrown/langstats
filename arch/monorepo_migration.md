# Monorepo Migration

## Motivation

The repo currently treats Python as the host language and TypeScript as a guest
nested inside it. This creates three concrete problems:

### 1. Project-specific paths in global config

`~/.claude/settings.json` stores worktree symlink directories. The current
config has `["venv", "ui/node_modules"]` — the second entry is project-specific
and will collide or accumulate as more projects are built. The ideal config is:

```json
"symlinkDirectories": [".venv", "node_modules"]
```

Both names are language-standard conventions. For this to work, both dependency
directories must live at the repo root.

### 2. CLAUDE.md and AGENTS.md are Python-first

Root `CLAUDE.md` is entirely Python-oriented: commands, conventions, definition
of done all assume Python. UI instructions are deferred to `ui/CLAUDE.md` via a
pointer. `AGENTS.md` has separate Python/UI preflight sections, separate
workflow sections, and separate DoD sections — all in one file that mixes
concerns.

After the migration, each package has its own `CLAUDE.md` with its own commands,
conventions, and DoD. The root `CLAUDE.md` holds only repo-wide concerns (specs,
agent permissions, TDD policy). `AGENTS.md` dispatches to the appropriate
package's `CLAUDE.md` rather than duplicating instructions.

### 3. Pre-commit hook is not composable

The hook has one bash script with two hardcoded sections (ruff, eslint). Each
section knows about the other's directory structure. Adding a third language or
tool means editing a monolithic script. After the migration, each package owns a
lint script and the hook dispatches based on which files are staged.

## Target structure

```
langstats/                          <- repo root
  .venv/                            <- Python deps (managed by uv)
  node_modules/                     <- Node deps (hoisted from ui/)
  pyproject.toml                    <- uv workspace root + npm workspace root
  package.json                      <- npm workspace root: {"workspaces": ["ui"]}
  uv.lock                          <- uv lockfile (committed)
  server/                           <- Python package
    langstats/                      <- Python source (moved from root)
    app.py                          <- Flask app (already here)
    tests/                          <- Python tests (moved from root)
    pyproject.toml                  <- Python deps (replaces requirements.txt)
    vulture_whitelist.py            <- moved from root
    CLAUDE.md                       <- Python-specific commands, conventions, DoD
    lint.sh                         <- ruff + vulture (extracted from pre-commit)
  ui/                               <- TypeScript package
    src/
    package.json                    <- workspace member (already here)
    eslint.config.js
    tsconfig.json
    CLAUDE.md                       <- already here, UI-specific
    lint.sh                         <- eslint wrapper (extracted from pre-commit)
  arch/                             <- stays at root
  data/                             <- stays at root
  README.md                         <- stays at root
  CLAUDE.md                         <- repo-wide only (specs, TDD, agent config)
  AGENTS.md                         <- simplified, dispatches to package CLAUDE.md
  .gitignore
  .env.example
```

## Migration steps

All moves use `git mv` to preserve history.

### Step 1: Move Python into server/

```bash
git mv langstats server/langstats
git mv tests server/tests
git mv vulture_whitelist.py server/vulture_whitelist.py
git mv segmentation.ipynb server/segmentation.ipynb
```

`server/app.py` already exists — no move needed. `requirements.txt` is
replaced by `server/pyproject.toml` (see Step 2) — delete it after migration.

### Step 2: Set up uv workspace

Create root `pyproject.toml` as the uv workspace root:

```toml
[project]
name = "langstats-workspace"
version = "0.0.0"
requires-python = ">=3.11"

[tool.uv.workspace]
members = ["server"]
```

Create `server/pyproject.toml` with deps from the old `requirements.txt`:

```toml
[project]
name = "langstats"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "flask",
    "flask-cors",
    "flask-swagger-ui",
    "python-dotenv",
    "pandas",
    "scipy",
    "gensim",
    "scikit-learn",
    "matplotlib",
]

[project.optional-dependencies]
dev = [
    "pytest",
    "pytest-cov",
    "ruff",
    "vulture",
    "ipykernel",
]
```

Delete old `requirements.txt`. Remove old `venv/` directory.

Run `uv sync` from root. This creates `.venv/` at root with all deps
installed. Update `.gitignore` from `venv/` to `.venv/`.

### Step 3: Fix Python imports and commands

After the move, commands use `uv run` — no path management needed:

```bash
cd server && uv run pytest tests/ -v -W error
cd server && uv run python -m langstats.api.loader --archive-dir ../data/subs --db ../search.db
```

`uv run` automatically activates the workspace `.venv/` and resolves the
correct package. No `../` paths, no symlinks, no manual venv activation.

No Python import paths change — `langstats/` is still a package, just nested
one level deeper. `python -m langstats.api.loader` still works because the
working directory is `server/` and Python finds the `langstats` package there.

### Step 4: Hoist node_modules via npm workspaces

Create root `package.json`:

```json
{
  "private": true,
  "workspaces": ["ui"]
}
```

Run `npm install` from root. This hoists `ui/node_modules` to root
`node_modules/`. `ui/package.json` stays unchanged — it still declares its own
deps. npm resolves them from the hoisted root.

Update `.gitignore`: replace `node_modules/` entry (already covers root).

### Step 5: Extract lint scripts

Create `server/lint.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
staged="$1"  # newline-separated file list, paths relative to repo root
# Strip server/ prefix for ruff
relative=$(echo "$staged" | sed 's|^server/||')
uv run ruff check $relative
uv run vulture langstats/ tests/ vulture_whitelist.py
```

Create `ui/lint.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
staged="$1"  # newline-separated file list, paths relative to repo root
relative=$(echo "$staged" | sed 's|^ui/||')
npx eslint $relative
```

Replace `.git/hooks/pre-commit`:

```bash
#!/usr/bin/env bash
set -euo pipefail

py_staged=$(git diff --cached --name-only --diff-filter=ACM -- 'server/*.py' 'server/**/*.py')
if [ -n "$py_staged" ]; then
    server/lint.sh "$py_staged"
fi

ts_staged=$(git diff --cached --name-only --diff-filter=ACM -- 'ui/src/**/*.ts' 'ui/src/**/*.tsx')
if [ -n "$ts_staged" ]; then
    ui/lint.sh "$ts_staged"
fi
```

Each package owns its own lint logic. The hook just dispatches.

### Step 6: Split CLAUDE.md

**Root `CLAUDE.md`** — repo-wide concerns only:

- Pointer to `server/CLAUDE.md` for Python work
- Pointer to `ui/CLAUDE.md` for UI work
- Spec-writing conventions (shared)
- Agent permissions note (shared)
- Red-green TDD policy (shared)

**`server/CLAUDE.md`** — Python-specific:

- Commands (`uv run pytest tests/ -v -W error`)
- Conventions (test structure, fixtures, ruff)
- Definition of done (tests, ruff, openapi, test_overview, README)

**`ui/CLAUDE.md`** — already exists, no change needed.

### Step 7: Simplify AGENTS.md

Remove duplicated Python/UI workflow and DoD sections. Replace with:

```markdown
## Before you start

1. Read root `CLAUDE.md` for repo-wide policies.
2. Read the `CLAUDE.md` in the package you're working on (`server/` or `ui/`).
3. Read the spec you've been assigned (under `arch/`).
4. Read the source files the spec touches.

## Preflight check

Run the preflight for the package you're working on — see that package's
`CLAUDE.md` for commands.
```

Preflight commands move into each package's `CLAUDE.md`.

### Step 8: Update ~/.claude/settings.json

```json
{
  "worktree": {
    "symlinkDirectories": [".venv", "node_modules"]
  }
}
```

Generic. Works for any project following the convention.

### Step 9: Update README.md

Update the directory structure section. The `langstats/` package path in
examples changes from `langstats/` to `server/langstats/`. CLI invocations
change to `cd server && ...`.

### Step 10: Update arch/api/test_overview.md

All test paths change from `tests/` to `server/tests/`. Mechanical
find-and-replace.

## What does NOT change

- Python import paths (`from langstats.api.store import ...`) — unchanged
  because `langstats/` is still a package, the working directory is `server/`
- `arch/` stays at root — specs are repo-wide
- `data/` stays at root — shared corpus data
- `.env.example` stays at root — server reads it at runtime
- `ui/` internal structure — unchanged
- Feature architecture rules — unchanged

## Verification

After migration:

1. `cd server && uv run pytest tests/ -v -W error` — all pass
2. `cd ui && npx tsc --noEmit` — clean
3. `cd ui && npx vitest run --passWithNoTests` — clean
4. `npm run lint --workspace=ui` — clean (from root)
5. Pre-commit hook fires correctly for both Python and TypeScript changes
6. Agent worktree preflight passes for both packages
