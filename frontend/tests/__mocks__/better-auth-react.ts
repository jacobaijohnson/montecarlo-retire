/**
 * Jest mock for better-auth/react (ESM module that can't be imported in Jest)
 */
export const createAuthClient = jest.fn(() => ({
  signIn: {
    email: jest.fn().mockResolvedValue({ data: { user: { id: "test-user" } } }),
  },
  signUp: {
    email: jest.fn().mockResolvedValue({ data: { user: { id: "test-user" } } }),
  },
  signOut: jest.fn().mockResolvedValue({}),
  getSession: jest.fn().mockResolvedValue({
    data: {
      user: { id: "test-user", email: "test@example.com", name: "Test User" },
      session: { id: "sess-1", token: "mock-session-token" },
    },
  }),
  useSession: jest.fn(() => ({
    data: {
      user: { id: "test-user", email: "test@example.com", name: "Test User" },
      session: { id: "sess-1" },
    },
    isPending: false,
    error: null,
  })),
  token: jest.fn().mockResolvedValue({ token: "mock-jwt-token" }),
  $Infer: {},
}));
