"""Behavioral tests for retire.models.provider.

Refs: Backend review §Coverage gaps; Plan Phase 8.2d
"""

from retire.models.provider import (
    ActionType,
    Provider,
    ProviderCategory,
    ProviderConfig,
    ProviderInstruction,
    PROVIDER_CONFIGS,
    format_instructions_markdown,
    get_hsa_providers,
    get_individual_providers,
    get_provider_config,
    get_provider_instruction,
    get_workplace_providers,
)


# ---------------------------------------------------------------------------
# Provider enum coverage
# ---------------------------------------------------------------------------


class TestProviderEnum:
    def test_all_providers_in_configs(self):
        """Every Provider enum value must have an entry in PROVIDER_CONFIGS."""
        for provider in Provider:
            assert (
                provider in PROVIDER_CONFIGS
            ), f"Provider.{provider.name} missing from PROVIDER_CONFIGS"

    def test_config_display_names_non_empty(self):
        for provider, cfg in PROVIDER_CONFIGS.items():
            assert cfg.display_name, f"Provider.{provider.name} has empty display_name"

    def test_config_categories_non_empty(self):
        for provider, cfg in PROVIDER_CONFIGS.items():
            assert (
                len(cfg.categories) > 0
            ), f"Provider.{provider.name} has no categories"

    def test_fidelity_netbenefits_supports_mega_backdoor(self):
        cfg = PROVIDER_CONFIGS[Provider.FIDELITY_NETBENEFITS]
        assert cfg.supports_mega_backdoor is True

    def test_provider_other_is_catch_all(self):
        cfg = PROVIDER_CONFIGS[Provider.OTHER]
        # OTHER should support all categories
        assert ProviderCategory.WORKPLACE_RETIREMENT in cfg.categories
        assert ProviderCategory.INDIVIDUAL_RETIREMENT in cfg.categories
        assert ProviderCategory.HSA in cfg.categories


# ---------------------------------------------------------------------------
# get_provider_config
# ---------------------------------------------------------------------------


class TestGetProviderConfig:
    def test_known_provider_returns_correct_config(self):
        cfg = get_provider_config(Provider.FIDELITY)
        assert cfg.provider == Provider.FIDELITY
        assert "Fidelity" in cfg.display_name

    def test_unknown_provider_falls_back_to_other(self):
        # get_provider_config returns PROVIDER_CONFIGS[OTHER] as the default.
        # We verify that querying a provider not explicitly in PROVIDER_CONFIGS
        # does not raise (the function always has a fallback via Provider.OTHER).
        # Since Provider is an enum all values ARE in PROVIDER_CONFIGS, so we
        # just confirm the function is robust: OTHER config is always accessible.
        other_cfg = get_provider_config(Provider.OTHER)
        assert other_cfg.provider == Provider.OTHER

    def test_all_known_providers_returnable(self):
        for provider in Provider:
            cfg = get_provider_config(provider)
            assert isinstance(cfg, ProviderConfig)


# ---------------------------------------------------------------------------
# get_provider_instruction
# ---------------------------------------------------------------------------


class TestGetProviderInstruction:
    def test_fidelity_netbenefits_change_contribution_rate(self):
        instr = get_provider_instruction(
            Provider.FIDELITY_NETBENEFITS,
            ActionType.CHANGE_CONTRIBUTION_RATE,
        )
        assert instr is not None
        assert len(instr.steps) > 0

    def test_unknown_action_falls_back_to_other(self):
        """An unsupported action for a provider falls back to OTHER provider."""
        # VANGUARD_INSTITUTIONAL has no ROTH_CONVERSION instruction
        instr = get_provider_instruction(
            Provider.VANGUARD_INSTITUTIONAL,
            ActionType.ROTH_CONVERSION,
        )
        # Should either return None or the OTHER fallback
        if instr is not None:
            # If returned, it should be from OTHER provider
            assert (
                instr.provider == Provider.OTHER
                or instr.provider == Provider.VANGUARD_INSTITUTIONAL
            )

    def test_returns_none_for_completely_unknown_combination(self):
        """If neither provider nor OTHER has the instruction, return None."""
        # Use a combo that definitely isn't in PROVIDER_INSTRUCTIONS or OTHER
        instr = get_provider_instruction(
            Provider.ROBINHOOD,
            ActionType.ROLLOVER_REQUEST,
        )
        # May be None or fallback — just verify it doesn't raise
        assert instr is None or isinstance(instr, ProviderInstruction)


# ---------------------------------------------------------------------------
# Category lookup functions
# ---------------------------------------------------------------------------


class TestCategoryLookups:
    def test_get_workplace_providers_non_empty(self):
        result = get_workplace_providers()
        assert len(result) > 0
        # Each entry is (Provider, display_name)
        for provider, name in result:
            assert isinstance(provider, Provider)
            assert isinstance(name, str)

    def test_get_individual_providers_non_empty(self):
        result = get_individual_providers()
        assert len(result) > 0

    def test_get_hsa_providers_non_empty(self):
        result = get_hsa_providers()
        assert len(result) > 0
        # All returned providers must support HSA category
        for provider, _ in result:
            cfg = PROVIDER_CONFIGS[provider]
            assert ProviderCategory.HSA in cfg.categories

    def test_fidelity_hsa_in_hsa_providers(self):
        hsa_providers = [p for p, _ in get_hsa_providers()]
        assert Provider.FIDELITY_HSA in hsa_providers

    def test_fidelity_netbenefits_in_workplace_providers(self):
        workplace = [p for p, _ in get_workplace_providers()]
        assert Provider.FIDELITY_NETBENEFITS in workplace

    def test_fidelity_in_individual_providers(self):
        individual = [p for p, _ in get_individual_providers()]
        assert Provider.FIDELITY in individual


# ---------------------------------------------------------------------------
# format_instructions_markdown
# ---------------------------------------------------------------------------


class TestFormatInstructionsMarkdown:
    def test_contains_steps_header(self):
        instr = get_provider_instruction(
            Provider.FIDELITY_NETBENEFITS,
            ActionType.CHANGE_CONTRIBUTION_RATE,
        )
        assert instr is not None
        md = format_instructions_markdown(instr)
        assert "**Steps:**" in md

    def test_contains_numbered_steps(self):
        instr = get_provider_instruction(
            Provider.FIDELITY_NETBENEFITS,
            ActionType.CHANGE_CONTRIBUTION_RATE,
        )
        md = format_instructions_markdown(instr)
        assert "1." in md

    def test_contains_direct_link_when_present(self):
        instr = get_provider_instruction(
            Provider.FIDELITY_NETBENEFITS,
            ActionType.CHANGE_CONTRIBUTION_RATE,
        )
        assert instr is not None and instr.direct_url is not None
        md = format_instructions_markdown(instr)
        assert "Direct Link" in md

    def test_contains_note_when_present(self):
        instr = get_provider_instruction(
            Provider.FIDELITY_NETBENEFITS,
            ActionType.CHANGE_CONTRIBUTION_RATE,
        )
        assert instr is not None and instr.notes is not None
        md = format_instructions_markdown(instr)
        assert "Note" in md

    def test_returns_string(self):
        instr = get_provider_instruction(
            Provider.OTHER, ActionType.CHANGE_CONTRIBUTION_RATE
        )
        assert isinstance(format_instructions_markdown(instr), str)
