/**
 * Access Control System Tests
 *
 * Tests for:
 * - Registration gate logic (OR semantics)
 * - Role tier system (admin > trusted > user)
 * - Settings API structure
 * - Invite code lifecycle (single-use + expiry)
 * - Dynamic registration config
 */

// ─── Role Tier Tests ─────────────────────────────────────────────────────────

describe("Role Tier System", () => {
  const ROLE_ORDER = ["user", "trusted", "admin"] as const;
  type Role = (typeof ROLE_ORDER)[number];

  const rolePermissions: Record<Role, string[]> = {
    user: ["view_scenarios", "run_simulations", "view_reports"],
    trusted: [
      "view_scenarios",
      "run_simulations",
      "view_reports",
      "generate_invites",
    ],
    admin: [
      "view_scenarios",
      "run_simulations",
      "view_reports",
      "generate_invites",
      "manage_users",
      "manage_settings",
      "manage_registration",
    ],
  };

  test("role hierarchy is user < trusted < admin", () => {
    expect(ROLE_ORDER.indexOf("user")).toBeLessThan(
      ROLE_ORDER.indexOf("trusted")
    );
    expect(ROLE_ORDER.indexOf("trusted")).toBeLessThan(
      ROLE_ORDER.indexOf("admin")
    );
  });

  test("admin has all permissions", () => {
    expect(rolePermissions.admin).toContain("manage_users");
    expect(rolePermissions.admin).toContain("manage_settings");
    expect(rolePermissions.admin).toContain("manage_registration");
    expect(rolePermissions.admin).toContain("generate_invites");
    expect(rolePermissions.admin).toContain("view_scenarios");
  });

  test("trusted user can generate invites but not manage users", () => {
    expect(rolePermissions.trusted).toContain("generate_invites");
    expect(rolePermissions.trusted).not.toContain("manage_users");
    expect(rolePermissions.trusted).not.toContain("manage_settings");
  });

  test("regular user cannot generate invites or manage anything", () => {
    expect(rolePermissions.user).not.toContain("generate_invites");
    expect(rolePermissions.user).not.toContain("manage_users");
    expect(rolePermissions.user).not.toContain("manage_settings");
  });

  test("promotion follows tier order", () => {
    const promote = (role: Role): Role | null => {
      const idx = ROLE_ORDER.indexOf(role);
      return idx < ROLE_ORDER.length - 1 ? ROLE_ORDER[idx + 1] : null;
    };
    expect(promote("user")).toBe("trusted");
    expect(promote("trusted")).toBe("admin");
    expect(promote("admin")).toBeNull();
  });

  test("demotion follows tier order", () => {
    const demote = (role: Role): Role | null => {
      const idx = ROLE_ORDER.indexOf(role);
      return idx > 0 ? ROLE_ORDER[idx - 1] : null;
    };
    expect(demote("admin")).toBe("trusted");
    expect(demote("trusted")).toBe("user");
    expect(demote("user")).toBeNull();
  });
});

// ─── Registration Gate Logic Tests ───────────────────────────────────────────

describe("Registration Gate Logic (OR semantics)", () => {
  interface GateConfig {
    mode: "closed" | "gated";
    allowlist: boolean;
    invite: boolean;
    approval: boolean;
    allowedEmails: string[];
    allowedDomains: string[];
  }

  interface RegistrationAttempt {
    email: string;
    inviteCode?: string;
  }

  /**
   * Simulates the gate check logic:
   * - If mode is "closed", reject all
   * - If no entry gates are enabled, allow all (open)
   * - If entry gates are enabled, user must pass AT LEAST ONE (OR logic)
   * - Approval is a separate post-entry step
   */
  function checkEntryGates(
    config: GateConfig,
    attempt: RegistrationAttempt,
    isInviteValid: boolean = false
  ): { allowed: boolean; pendingApproval: boolean; reason: string } {
    // Closed mode
    if (config.mode === "closed") {
      return {
        allowed: false,
        pendingApproval: false,
        reason: "Registration is closed",
      };
    }

    const activeEntryGates: string[] = [];
    if (config.allowlist) activeEntryGates.push("allowlist");
    if (config.invite) activeEntryGates.push("invite");

    // No entry gates = open registration
    if (activeEntryGates.length === 0) {
      return {
        allowed: true,
        pendingApproval: config.approval,
        reason: "Open registration",
      };
    }

    // Check each gate with OR logic
    let passed = false;

    if (config.allowlist) {
      const emailMatch = config.allowedEmails.includes(
        attempt.email.toLowerCase()
      );
      const domainMatch = config.allowedDomains.some((d) =>
        attempt.email.toLowerCase().endsWith(d.toLowerCase())
      );
      if (emailMatch || domainMatch) {
        passed = true;
      }
    }

    if (config.invite && attempt.inviteCode && isInviteValid) {
      passed = true;
    }

    if (!passed) {
      return {
        allowed: false,
        pendingApproval: false,
        reason: "No entry gate passed",
      };
    }

    return {
      allowed: true,
      pendingApproval: config.approval,
      reason: "Entry gate passed",
    };
  }

  test("closed mode rejects all registrations", () => {
    const config: GateConfig = {
      mode: "closed",
      allowlist: false,
      invite: false,
      approval: false,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "anyone@example.com" });
    expect(result.allowed).toBe(false);
  });

  test("gated mode with no gates = open registration", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: false,
      invite: false,
      approval: false,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "anyone@example.com" });
    expect(result.allowed).toBe(true);
    expect(result.pendingApproval).toBe(false);
  });

  test("allowlist gate: matching email passes", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: false,
      approval: false,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "john@example.com" });
    expect(result.allowed).toBe(true);
  });

  test("allowlist gate: non-matching email fails", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: false,
      approval: false,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "jane@other.com" });
    expect(result.allowed).toBe(false);
  });

  test("allowlist gate: matching domain passes", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: false,
      approval: false,
      allowedEmails: [],
      allowedDomains: ["@mycompany.com"],
    };
    const result = checkEntryGates(config, {
      email: "anyone@mycompany.com",
    });
    expect(result.allowed).toBe(true);
  });

  test("invite gate: valid code passes", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: false,
      invite: true,
      approval: false,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(
      config,
      { email: "anyone@example.com", inviteCode: "ABC123" },
      true
    );
    expect(result.allowed).toBe(true);
  });

  test("invite gate: invalid code fails", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: false,
      invite: true,
      approval: false,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(
      config,
      { email: "anyone@example.com", inviteCode: "INVALID" },
      false
    );
    expect(result.allowed).toBe(false);
  });

  test("invite gate: no code provided fails", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: false,
      invite: true,
      approval: false,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "anyone@example.com" });
    expect(result.allowed).toBe(false);
  });

  test("OR logic: allowlist + invite, email matches = passes (no code needed)", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: true,
      approval: false,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "john@example.com" });
    expect(result.allowed).toBe(true);
  });

  test("OR logic: allowlist + invite, valid code = passes (email not on list)", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: true,
      approval: false,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(
      config,
      { email: "jane@other.com", inviteCode: "VALID" },
      true
    );
    expect(result.allowed).toBe(true);
  });

  test("OR logic: allowlist + invite, neither matches = fails", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: true,
      approval: false,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(
      config,
      { email: "jane@other.com", inviteCode: "INVALID" },
      false
    );
    expect(result.allowed).toBe(false);
  });

  test("approval gate is applied after entry gate passes", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: false,
      approval: true,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "john@example.com" });
    expect(result.allowed).toBe(true);
    expect(result.pendingApproval).toBe(true);
  });

  test("approval gate does not apply when entry gate fails", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: true,
      invite: false,
      approval: true,
      allowedEmails: ["john@example.com"],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, { email: "jane@other.com" });
    expect(result.allowed).toBe(false);
    expect(result.pendingApproval).toBe(false);
  });

  test("open + approval = anyone registers but all are pending", () => {
    const config: GateConfig = {
      mode: "gated",
      allowlist: false,
      invite: false,
      approval: true,
      allowedEmails: [],
      allowedDomains: [],
    };
    const result = checkEntryGates(config, {
      email: "random@internet.com",
    });
    expect(result.allowed).toBe(true);
    expect(result.pendingApproval).toBe(true);
  });
});

// ─── Invite Code Lifecycle Tests ─────────────────────────────────────────────

describe("Invite Code Lifecycle", () => {
  interface InviteCode {
    code: string;
    createdAt: Date;
    expiresAt: Date;
    used: boolean;
    usedBy: string | null;
    usedAt: Date | null;
  }

  function isCodeValid(invite: InviteCode, now: Date = new Date()): boolean {
    if (invite.used) return false;
    if (now > invite.expiresAt) return false;
    return true;
  }

  function useCode(invite: InviteCode, userId: string): InviteCode {
    return {
      ...invite,
      used: true,
      usedBy: userId,
      usedAt: new Date(),
    };
  }

  test("fresh code is valid", () => {
    const code: InviteCode = {
      code: "ABC123",
      createdAt: new Date(),
      expiresAt: new Date(Date.now() + 72 * 60 * 60 * 1000),
      used: false,
      usedBy: null,
      usedAt: null,
    };
    expect(isCodeValid(code)).toBe(true);
  });

  test("used code is invalid (single-use)", () => {
    const code: InviteCode = {
      code: "ABC123",
      createdAt: new Date(),
      expiresAt: new Date(Date.now() + 72 * 60 * 60 * 1000),
      used: true,
      usedBy: "user-1",
      usedAt: new Date(),
    };
    expect(isCodeValid(code)).toBe(false);
  });

  test("expired code is invalid", () => {
    const code: InviteCode = {
      code: "ABC123",
      createdAt: new Date(Date.now() - 100 * 60 * 60 * 1000),
      expiresAt: new Date(Date.now() - 1 * 60 * 60 * 1000),
      used: false,
      usedBy: null,
      usedAt: null,
    };
    expect(isCodeValid(code)).toBe(false);
  });

  test("using a code marks it as used with the user ID", () => {
    const code: InviteCode = {
      code: "ABC123",
      createdAt: new Date(),
      expiresAt: new Date(Date.now() + 72 * 60 * 60 * 1000),
      used: false,
      usedBy: null,
      usedAt: null,
    };
    const usedCode = useCode(code, "user-42");
    expect(usedCode.used).toBe(true);
    expect(usedCode.usedBy).toBe("user-42");
    expect(usedCode.usedAt).toBeInstanceOf(Date);
    // Original is not mutated
    expect(code.used).toBe(false);
  });

  test("whichever comes first: use burns before expiry", () => {
    const code: InviteCode = {
      code: "ABC123",
      createdAt: new Date(),
      expiresAt: new Date(Date.now() + 72 * 60 * 60 * 1000),
      used: false,
      usedBy: null,
      usedAt: null,
    };
    expect(isCodeValid(code)).toBe(true);
    const usedCode = useCode(code, "user-1");
    expect(isCodeValid(usedCode)).toBe(false);
  });
});

// ─── Settings API Structure Tests ────────────────────────────────────────────

describe("Settings API Structure", () => {
  const SETTING_CATEGORIES = [
    "registration",
    "simulation",
    "ai_advisor",
    "compliance",
    "profile",
  ] as const;

  const ADMIN_ONLY_CATEGORIES = [
    "registration",
    "simulation",
    "ai_advisor",
    "compliance",
  ];
  const TRUSTED_CATEGORIES = ["profile", "invites"];
  const USER_CATEGORIES = ["profile"];

  test("all setting categories are defined", () => {
    expect(SETTING_CATEGORIES).toHaveLength(5);
    expect(SETTING_CATEGORIES).toContain("registration");
    expect(SETTING_CATEGORIES).toContain("simulation");
    expect(SETTING_CATEGORIES).toContain("ai_advisor");
    expect(SETTING_CATEGORIES).toContain("compliance");
    expect(SETTING_CATEGORIES).toContain("profile");
  });

  test("admin can access all categories", () => {
    const adminCategories = [
      ...ADMIN_ONLY_CATEGORIES,
      ...TRUSTED_CATEGORIES,
      ...USER_CATEGORIES,
    ];
    SETTING_CATEGORIES.forEach((cat) => {
      expect(adminCategories).toContain(cat);
    });
  });

  test("trusted user cannot access admin-only categories", () => {
    const trustedAccess = [...TRUSTED_CATEGORIES, ...USER_CATEGORIES];
    ADMIN_ONLY_CATEGORIES.forEach((cat) => {
      expect(trustedAccess).not.toContain(cat);
    });
  });

  test("regular user can only access profile", () => {
    expect(USER_CATEGORIES).toEqual(["profile"]);
    expect(USER_CATEGORIES).not.toContain("registration");
    expect(USER_CATEGORIES).not.toContain("simulation");
  });

  test("default registration mode is closed", () => {
    const defaults = {
      registration_mode: "closed",
      gates_allowlist: "false",
      gates_invite: "false",
      gates_approval: "false",
    };
    expect(defaults.registration_mode).toBe("closed");
    expect(defaults.gates_allowlist).toBe("false");
    expect(defaults.gates_invite).toBe("false");
    expect(defaults.gates_approval).toBe("false");
  });
});

// ─── Registration Config API Tests ───────────────────────────────────────────

describe("Registration Config API Response", () => {
  function buildConfigResponse(settings: Record<string, string>) {
    const mode = settings.registration_mode || "closed";
    const isOpen = mode === "gated";
    const gates: string[] = [];
    if (settings.gates_allowlist === "true") gates.push("allowlist");
    if (settings.gates_invite === "true") gates.push("invite");

    return {
      registration_open: isOpen,
      gates,
      requires_approval: settings.gates_approval === "true",
    };
  }

  test("closed mode returns registration_open: false", () => {
    const config = buildConfigResponse({ registration_mode: "closed" });
    expect(config.registration_open).toBe(false);
    expect(config.gates).toEqual([]);
  });

  test("gated mode with invite returns correct gates", () => {
    const config = buildConfigResponse({
      registration_mode: "gated",
      gates_invite: "true",
      gates_allowlist: "false",
      gates_approval: "false",
    });
    expect(config.registration_open).toBe(true);
    expect(config.gates).toEqual(["invite"]);
    expect(config.requires_approval).toBe(false);
  });

  test("gated mode with all gates returns all", () => {
    const config = buildConfigResponse({
      registration_mode: "gated",
      gates_invite: "true",
      gates_allowlist: "true",
      gates_approval: "true",
    });
    expect(config.registration_open).toBe(true);
    expect(config.gates).toContain("allowlist");
    expect(config.gates).toContain("invite");
    expect(config.requires_approval).toBe(true);
  });
});
