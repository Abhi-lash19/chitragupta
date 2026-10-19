import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  { rules: { "react/no-danger": "error" } },
  globalIgnores([".next/**", ".cache/**", "node_modules/**", "playwright-report/**", "test-results/**",
                 "src/lib/api/schema.gen.ts", "next-env.d.ts"]),
]);
