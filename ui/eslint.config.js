import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import importX from "eslint-plugin-import-x";
import { createNodeResolver } from "eslint-plugin-import-x";

// All feature folder names. Add new features here.
const features = [
  "dataset-select",
  "encode-input",
  "search-results",
  "neighbors",
];

// Generate cross-feature import restrictions:
// each feature can only import from itself, never from sibling features.
const crossFeatureZones = features.map((name) => ({
  target: `./src/features/${name}`,
  from: "./src/features",
  except: [`./${name}`],
}));

// Unidirectional flow: shared -> features -> app.
const unidirectionalZones = [
  // features cannot import from app
  {
    target: "./src/features",
    from: "./src/app",
  },
  // shared modules cannot import from features or app
  {
    target: ["./src/components", "./src/hooks", "./src/lib", "./src/testing"],
    from: ["./src/features", "./src/app"],
  },
];

export default defineConfig(
  js.configs.recommended,
  tseslint.configs.recommendedTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "react-hooks": reactHooks,
      "import-x": importX,
    },
    settings: {
      "import-x/resolver-next": [
        createNodeResolver({
          extensions: [".ts", ".tsx", ".js", ".jsx"],
        }),
      ],
    },
    rules: {
      // --- React hooks ---
      ...reactHooks.configs.recommended.rules,

      // --- TypeScript basics ---
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/no-explicit-any": "warn",
      "@typescript-eslint/no-deprecated": "error",

      // --- Bulletproof React enforcement ---
      "import-x/no-restricted-paths": [
        "error",
        {
          zones: [...crossFeatureZones, ...unidirectionalZones],
        },
      ],
    },
  },
  globalIgnores(["dist/", "node_modules/"]),
);
