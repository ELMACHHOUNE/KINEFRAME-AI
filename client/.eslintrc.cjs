module.exports = {
  root: true,
  env: { browser: true, es2021: true, node: true },
  extends: ["eslint:recommended", "plugin:react/jsx-runtime", "plugin:react-hooks/recommended"],
  ignorePatterns: ["dist", "node_modules"],
  parserOptions: { ecmaVersion: "latest", sourceType: "module", ecmaFeatures: { jsx: true } },
  plugins: ["react", "react-refresh"],
  settings: { react: { version: "detect" } },
  rules: {
    "no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
    "react/jsx-uses-vars": "error",
    "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
  },
  overrides: [
    { files: ["src/**/*.test.{js,jsx}", "src/test/**"], env: { node: true } },
    { files: ["src/main.jsx"], rules: { "react-refresh/only-export-components": "off" } },
  ],
};
