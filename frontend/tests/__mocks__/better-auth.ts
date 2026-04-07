/**
 * Jest mock for better-auth (server-side ESM module)
 */
export const betterAuth = jest.fn(() => ({
  handler: jest.fn(),
  api: {},
}));

export const jwt = jest.fn(() => ({
  id: "jwt",
}));
