/** @type {import('jest').Config} */
module.exports = {
  testEnvironment: "jsdom",
  setupFilesAfterEnv: ["<rootDir>/tests/setup.ts"],
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
    "\\.(css|less|scss|sass)$": "identity-obj-proxy",
    // Mock ESM-only packages that Jest can't transform
    "^better-auth/react$": "<rootDir>/tests/__mocks__/better-auth-react.ts",
    "^better-auth/client/plugins$": "<rootDir>/tests/__mocks__/better-auth-plugins.ts",
    "^better-auth$": "<rootDir>/tests/__mocks__/better-auth.ts",
  },
  transform: {
    "^.+\\.tsx?$": [
      "ts-jest",
      {
        tsconfig: {
          target: "ES2017",
          module: "nodenext",
          moduleResolution: "nodenext",
          jsx: "react-jsx",
          esModuleInterop: true,
          strict: true,
          rootDir: ".",
          paths: {
            "@/*": ["./src/*"],
          },
        },
      },
    ],
  },
  testPathIgnorePatterns: ["/node_modules/", "/.next/"],
};
