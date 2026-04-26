"""Unit tests for AI Advisor model selection and filtering logic.

Tests the model capability filtering, recommended model ordering,
and task-to-capability mapping in the advisor API.
"""


# Test Data

# Mirror of RECOMMENDED_MODELS from advisor.py for testing
TEST_MODELS = {
    "llama3.2": {
        "description": "Latest Llama 3.2",
        "size": "3B",
        "capabilities": ["text"],
        "recommended_for": ["quick analysis"],
        "recommended": True,
        "order": 1,
    },
    "llama3.2-vision": {
        "description": "Llama 3.2 with vision",
        "size": "11B",
        "capabilities": ["text", "vision"],
        "recommended_for": ["document extraction"],
        "recommended": True,
        "order": 2,
    },
    "llama3.1": {
        "description": "Llama 3.1",
        "size": "8B",
        "capabilities": ["text"],
        "recommended_for": ["full analysis"],
        "recommended": True,
        "order": 3,
    },
    "mistral": {
        "description": "Mistral 7B",
        "size": "7B",
        "capabilities": ["text"],
        "recommended_for": ["general use"],
        "recommended": False,
        "order": 4,
    },
    "phi3": {
        "description": "Microsoft Phi-3",
        "size": "3.8B",
        "capabilities": ["text"],
        "recommended_for": ["quick suggestions"],
        "recommended": False,
        "order": 5,
    },
    "qwen2.5": {
        "description": "Qwen 2.5",
        "size": "7B",
        "capabilities": ["text"],
        "recommended_for": ["detailed analysis"],
        "recommended": False,
        "order": 6,
    },
}

TEST_TASK_CAPABILITIES = {
    "analyze": "text",
    "question": "text",
    "explain": "text",
    "suggestions": "text",
    "upload": "vision",
    "extract": "vision",
}


# Helper Functions for Testing


def filter_models_by_capability(
    models: dict,
    installed_models: list[str],
    required_capability: str,
) -> list[dict]:
    """Filter models by installation status and capability.

    This mirrors the logic in the JavaScript model selector.
    """
    result = []

    for name, info in models.items():
        # Check if installed (handle version tags like "llama3.2:latest")
        is_installed = any(
            name == installed or installed.startswith(f"{name}:") for installed in installed_models
        )

        if not is_installed:
            continue

        has_capability = required_capability in info["capabilities"]

        result.append(
            {
                "name": name,
                **info,
                "installed": True,
                "disabled": not has_capability,
                "disabled_reason": f"Requires {required_capability} capability"
                if not has_capability
                else None,
            }
        )

    # Sort by order
    return sorted(result, key=lambda m: m["order"])


def get_recommended_models(models: list[dict]) -> list[dict]:
    """Get only recommended models from a filtered list."""
    return [m for m in models if m.get("recommended", False)]


def get_non_recommended_models(models: list[dict]) -> list[dict]:
    """Get only non-recommended models from a filtered list."""
    return [m for m in models if not m.get("recommended", False)]


def has_vision_model(models: dict, installed_models: list[str]) -> bool:
    """Check if any installed model has vision capability."""
    for name, info in models.items():
        is_installed = any(
            name == installed or installed.startswith(f"{name}:") for installed in installed_models
        )
        if is_installed and "vision" in info["capabilities"]:
            return True
    return False


def get_capability_for_task(task: str) -> str:
    """Get required capability for a task."""
    return TEST_TASK_CAPABILITIES.get(task, "text")


# Tests: Model Registry Structure


class TestModelRegistry:
    """Tests for model registry data structure."""

    def test_model_count(self):
        """Should have expected number of models."""
        assert len(TEST_MODELS) == 6

    def test_all_models_have_required_fields(self):
        """All models should have required fields."""
        required_fields = [
            "description",
            "size",
            "capabilities",
            "recommended_for",
            "recommended",
            "order",
        ]

        for name, info in TEST_MODELS.items():
            for field in required_fields:
                assert field in info, f"Model {name} missing field: {field}"

    def test_recommended_models_have_lower_order(self):
        """Recommended models should have lower order values."""
        recommended = [info for info in TEST_MODELS.values() if info["recommended"]]
        non_recommended = [info for info in TEST_MODELS.values() if not info["recommended"]]

        max_recommended_order = max(m["order"] for m in recommended)
        min_non_recommended_order = min(m["order"] for m in non_recommended)

        assert max_recommended_order < min_non_recommended_order

    def test_only_vision_model_has_vision_capability(self):
        """Only llama3.2-vision should have vision capability."""
        vision_models = [
            name for name, info in TEST_MODELS.items() if "vision" in info["capabilities"]
        ]
        assert vision_models == ["llama3.2-vision"]

    def test_all_models_have_text_capability(self):
        """All models should have text capability."""
        for name, info in TEST_MODELS.items():
            assert "text" in info["capabilities"], f"Model {name} should have text capability"


# Tests: Task Capabilities


class TestTaskCapabilities:
    """Tests for task to capability mapping."""

    def test_text_tasks(self):
        """Analyze, question, explain, suggestions should require text."""
        text_tasks = ["analyze", "question", "explain", "suggestions"]
        for task in text_tasks:
            assert get_capability_for_task(task) == "text"

    def test_vision_tasks(self):
        """Upload and extract should require vision."""
        vision_tasks = ["upload", "extract"]
        for task in vision_tasks:
            assert get_capability_for_task(task) == "vision"

    def test_unknown_task_defaults_to_text(self):
        """Unknown tasks should default to text capability."""
        assert get_capability_for_task("unknown") == "text"
        assert get_capability_for_task("random") == "text"


# Tests: Model Filtering


class TestModelFiltering:
    """Tests for model filtering logic."""

    def test_empty_installed_models(self):
        """No models available when none installed."""
        result = filter_models_by_capability(TEST_MODELS, [], "text")
        assert len(result) == 0

    def test_filter_by_installed(self):
        """Should only include installed models."""
        installed = ["llama3.2", "mistral"]
        result = filter_models_by_capability(TEST_MODELS, installed, "text")

        names = [m["name"] for m in result]
        assert "llama3.2" in names
        assert "mistral" in names
        assert "llama3.1" not in names

    def test_model_matching_with_version_tags(self):
        """Should match models with version tags like :latest."""
        installed = ["llama3.2:latest", "mistral:7b-instruct"]
        result = filter_models_by_capability(TEST_MODELS, installed, "text")

        names = [m["name"] for m in result]
        assert "llama3.2" in names
        assert "mistral" in names

    def test_ordering_by_order_field(self):
        """Models should be sorted by order field."""
        installed = ["mistral", "llama3.2", "phi3", "llama3.1"]
        result = filter_models_by_capability(TEST_MODELS, installed, "text")

        names = [m["name"] for m in result]
        assert names == ["llama3.2", "llama3.1", "mistral", "phi3"]


# Tests: Capability-Based Disabling


class TestCapabilityDisabling:
    """Tests for capability-based model disabling."""

    def test_all_enabled_for_text_task(self):
        """All models should be enabled for text tasks."""
        installed = ["llama3.2", "llama3.2-vision", "mistral"]
        result = filter_models_by_capability(TEST_MODELS, installed, "text")

        for model in result:
            assert model["disabled"] is False, f"{model['name']} should be enabled for text"
            assert model["disabled_reason"] is None

    def test_only_vision_enabled_for_vision_task(self):
        """Only vision model should be enabled for vision tasks."""
        installed = ["llama3.2", "llama3.2-vision", "mistral"]
        result = filter_models_by_capability(TEST_MODELS, installed, "vision")

        for model in result:
            if model["name"] == "llama3.2-vision":
                assert model["disabled"] is False
                assert model["disabled_reason"] is None
            else:
                assert model["disabled"] is True
                assert model["disabled_reason"] == "Requires vision capability"

    def test_disabled_reason_message(self):
        """Disabled models should have correct reason message."""
        installed = ["llama3.2"]
        result = filter_models_by_capability(TEST_MODELS, installed, "vision")

        assert len(result) == 1
        assert result[0]["disabled"] is True
        assert result[0]["disabled_reason"] == "Requires vision capability"


# Tests: Vision Model Detection


class TestVisionModelDetection:
    """Tests for vision model detection."""

    def test_has_vision_when_installed(self):
        """Should detect vision model when installed."""
        installed = ["llama3.2", "llama3.2-vision"]
        assert has_vision_model(TEST_MODELS, installed) is True

    def test_no_vision_when_not_installed(self):
        """Should detect no vision when only text models installed."""
        installed = ["llama3.2", "mistral", "phi3"]
        assert has_vision_model(TEST_MODELS, installed) is False

    def test_vision_detection_with_version_tag(self):
        """Should detect vision model with version tag."""
        installed = ["llama3.2-vision:11b"]
        assert has_vision_model(TEST_MODELS, installed) is True


# Tests: Recommended Model Filtering


class TestRecommendedFiltering:
    """Tests for recommended model filtering."""

    def test_get_recommended_models(self):
        """Should filter to only recommended models."""
        installed = ["llama3.2", "llama3.2-vision", "mistral", "phi3"]
        all_models = filter_models_by_capability(TEST_MODELS, installed, "text")
        recommended = get_recommended_models(all_models)

        assert len(recommended) == 2
        names = [m["name"] for m in recommended]
        assert "llama3.2" in names
        assert "llama3.2-vision" in names

    def test_get_non_recommended_models(self):
        """Should filter to only non-recommended models."""
        installed = ["llama3.2", "llama3.2-vision", "mistral", "phi3"]
        all_models = filter_models_by_capability(TEST_MODELS, installed, "text")
        non_recommended = get_non_recommended_models(all_models)

        assert len(non_recommended) == 2
        names = [m["name"] for m in non_recommended]
        assert "mistral" in names
        assert "phi3" in names


# Tests: Model Selection Logic


class TestModelSelection:
    """Tests for model selection behavior."""

    def test_can_select_enabled_model(self):
        """Should allow selecting an enabled model."""
        installed = ["llama3.2", "mistral"]
        models = filter_models_by_capability(TEST_MODELS, installed, "text")

        llama = next(m for m in models if m["name"] == "llama3.2")
        assert llama["disabled"] is False

    def test_cannot_select_disabled_model(self):
        """Should prevent selecting a disabled model."""
        installed = ["llama3.2", "mistral"]
        models = filter_models_by_capability(TEST_MODELS, installed, "vision")

        llama = next(m for m in models if m["name"] == "llama3.2")
        assert llama["disabled"] is True


# Tests: Auto-Switch Logic


class TestAutoSwitchLogic:
    """Tests for automatic model switching when task changes."""

    def test_find_compatible_model_for_vision(self):
        """Should find compatible model when switching to vision task."""
        installed = ["llama3.2", "llama3.2-vision", "mistral"]
        models = filter_models_by_capability(TEST_MODELS, installed, "vision")

        compatible = next((m for m in models if not m["disabled"]), None)
        assert compatible is not None
        assert compatible["name"] == "llama3.2-vision"

    def test_no_compatible_model_for_vision(self):
        """Should find no compatible model when no vision model installed."""
        installed = ["llama3.2", "mistral"]
        models = filter_models_by_capability(TEST_MODELS, installed, "vision")

        compatible = next((m for m in models if not m["disabled"]), None)
        assert compatible is None

    def test_vision_model_stays_selected_for_text(self):
        """Vision model should stay selected when switching to text task."""
        installed = ["llama3.2", "llama3.2-vision"]

        # Simulate: vision model selected, then switch to text task
        text_models = filter_models_by_capability(TEST_MODELS, installed, "text")
        vision_model = next(m for m in text_models if m["name"] == "llama3.2-vision")

        # Vision model has text capability, so should be enabled
        assert vision_model["disabled"] is False


# Integration Tests


class TestIntegration:
    """Integration tests for complete filtering workflows."""

    def test_full_workflow_text_to_vision(self):
        """Test switching from text task to vision task."""
        installed = ["llama3.2", "llama3.2-vision", "mistral"]

        # Start with text task
        text_models = filter_models_by_capability(TEST_MODELS, installed, "text")
        assert all(not m["disabled"] for m in text_models)

        # Select llama3.2
        selected = "llama3.2"

        # Switch to vision task
        vision_models = filter_models_by_capability(TEST_MODELS, installed, "vision")
        current_model = next(m for m in vision_models if m["name"] == selected)

        # Current model is disabled
        assert current_model["disabled"] is True

        # Find new compatible model
        new_model = next((m for m in vision_models if not m["disabled"]), None)
        assert new_model is not None
        assert new_model["name"] == "llama3.2-vision"

    def test_recommended_first_in_selector(self):
        """Recommended models should appear first in selector."""
        installed = ["qwen2.5", "phi3", "llama3.2", "mistral", "llama3.2-vision"]
        models = filter_models_by_capability(TEST_MODELS, installed, "text")

        # First two should be recommended
        assert models[0]["recommended"] is True
        assert models[1]["recommended"] is True

        # Order should be: llama3.2 (1), llama3.2-vision (2), mistral (4), phi3 (5), qwen2.5 (6)
        names = [m["name"] for m in models]
        assert names == ["llama3.2", "llama3.2-vision", "mistral", "phi3", "qwen2.5"]
