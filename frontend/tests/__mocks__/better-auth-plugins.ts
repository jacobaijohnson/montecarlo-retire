/**
 * Jest mock for better-auth/client/plugins (ESM module)
 */
export const jwtClient = jest.fn(() => ({
  id: "jwt-client",
  $InferServerPlugin: {},
}));

export const adminClient = jest.fn(() => ({
  id: "admin-client",
  $InferServerPlugin: {},
}));
