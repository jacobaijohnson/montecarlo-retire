/**
 * Unit Tests for Model Selector Filtering Logic
 *
 * These tests verify the model filtering, capability checking,
 * and auto-switching behavior of the AI model selector.
 *
 * Run with: node model-selector.test.js
 * Or integrate with Jest/Mocha test runner
 */

// ============================================================================
// Test Setup - Mock the component's core filtering logic
// ============================================================================

const MODEL_REGISTRY = {
    'llama3.2': {
        description: 'Latest Llama 3.2',
        size: '3B',
        capabilities: ['text'],
        recommendedFor: ['quick analysis'],
        recommended: true,
        order: 1,
    },
    'llama3.2-vision': {
        description: 'Llama 3.2 with vision',
        size: '11B',
        capabilities: ['text', 'vision'],
        recommendedFor: ['document extraction'],
        recommended: true,
        order: 2,
    },
    'llama3.1': {
        description: 'Llama 3.1',
        size: '8B',
        capabilities: ['text'],
        recommendedFor: ['full analysis'],
        recommended: true,
        order: 3,
    },
    'mistral': {
        description: 'Mistral 7B',
        size: '7B',
        capabilities: ['text'],
        recommendedFor: ['general use'],
        recommended: false,
        order: 4,
    },
    'phi3': {
        description: 'Microsoft Phi-3',
        size: '3.8B',
        capabilities: ['text'],
        recommendedFor: ['quick suggestions'],
        recommended: false,
        order: 5,
    },
    'qwen2.5': {
        description: 'Qwen 2.5',
        size: '7B',
        capabilities: ['text'],
        recommendedFor: ['detailed analysis'],
        recommended: false,
        order: 6,
    },
};

const TASK_CAPABILITIES = {
    'analyze': 'text',
    'question': 'text',
    'explain': 'text',
    'suggestions': 'text',
    'upload': 'vision',
    'extract': 'vision',
};

/**
 * Creates a mock model selector state object for testing
 */
function createMockSelector(installedModels = [], currentTask = 'analyze') {
    const models = Object.entries(MODEL_REGISTRY).map(([name, info]) => ({
        name,
        ...info,
    }));

    return {
        ms_models: models,
        ms_installedModels: installedModels,
        ms_currentTask: currentTask,
        ms_selectedModel: null,

        get ms_requiredCapability() {
            return TASK_CAPABILITIES[this.ms_currentTask] || 'text';
        },

        get ms_availableModels() {
            return this.ms_models
                .filter(m => this.ms_installedModels.some(installed =>
                    installed === m.name || installed.startsWith(`${m.name}:`)
                ))
                .map(m => ({
                    ...m,
                    installed: true,
                    disabled: !m.capabilities.includes(this.ms_requiredCapability),
                    disabledReason: !m.capabilities.includes(this.ms_requiredCapability)
                        ? `Requires ${this.ms_requiredCapability} capability`
                        : null,
                }))
                .sort((a, b) => a.order - b.order);
        },

        get ms_hasVisionModel() {
            return this.ms_models
                .filter(m => this.ms_installedModels.some(installed =>
                    installed === m.name || installed.startsWith(`${m.name}:`)
                ))
                .some(m => m.capabilities.includes('vision'));
        },

        ms_setTask(task) {
            this.ms_currentTask = task;

            if (this.ms_selectedModel) {
                const currentModel = this.ms_availableModels.find(m => m.name === this.ms_selectedModel);
                if (currentModel?.disabled) {
                    const compatibleModel = this.ms_availableModels.find(m => !m.disabled);
                    if (compatibleModel) {
                        this.ms_selectedModel = compatibleModel.name;
                    }
                }
            }
        },

        ms_selectModel(modelName) {
            const model = this.ms_availableModels.find(m => m.name === modelName);
            if (model && !model.disabled) {
                this.ms_selectedModel = modelName;
                return true;
            }
            return false;
        },
    };
}

// ============================================================================
// Test Runner
// ============================================================================

let passedTests = 0;
let failedTests = 0;

function assert(condition, message) {
    if (condition) {
        passedTests++;
        console.log(`  ✓ ${message}`);
    } else {
        failedTests++;
        console.log(`  ✗ ${message}`);
    }
}

function assertEqual(actual, expected, message) {
    const condition = JSON.stringify(actual) === JSON.stringify(expected);
    if (condition) {
        passedTests++;
        console.log(`  ✓ ${message}`);
    } else {
        failedTests++;
        console.log(`  ✗ ${message}`);
        console.log(`    Expected: ${JSON.stringify(expected)}`);
        console.log(`    Actual:   ${JSON.stringify(actual)}`);
    }
}

function describe(name, fn) {
    console.log(`\n${name}`);
    fn();
}

// ============================================================================
// Tests
// ============================================================================

describe('MODEL_REGISTRY', () => {
    assert(Object.keys(MODEL_REGISTRY).length === 6, 'Should have 6 models registered');

    assert(MODEL_REGISTRY['llama3.2'].recommended === true, 'llama3.2 should be recommended');
    assert(MODEL_REGISTRY['mistral'].recommended === false, 'mistral should not be recommended');

    assert(
        MODEL_REGISTRY['llama3.2-vision'].capabilities.includes('vision'),
        'llama3.2-vision should have vision capability'
    );

    assert(
        !MODEL_REGISTRY['llama3.2'].capabilities.includes('vision'),
        'llama3.2 should NOT have vision capability'
    );
});

describe('TASK_CAPABILITIES', () => {
    assertEqual(TASK_CAPABILITIES['analyze'], 'text', 'analyze task requires text capability');
    assertEqual(TASK_CAPABILITIES['upload'], 'vision', 'upload task requires vision capability');
    assertEqual(TASK_CAPABILITIES['extract'], 'vision', 'extract task requires vision capability');
});

describe('ms_availableModels filtering', () => {
    // Test with no models installed
    const emptySelector = createMockSelector([]);
    assertEqual(emptySelector.ms_availableModels.length, 0, 'No models available when none installed');

    // Test with some models installed
    const partialSelector = createMockSelector(['llama3.2', 'mistral']);
    assertEqual(partialSelector.ms_availableModels.length, 2, 'Shows only installed models');

    // Test model name matching with version tags
    const taggedSelector = createMockSelector(['llama3.2:latest', 'mistral:7b']);
    assertEqual(taggedSelector.ms_availableModels.length, 2, 'Matches models with version tags');
});

describe('ms_availableModels ordering', () => {
    const selector = createMockSelector(['mistral', 'llama3.2', 'phi3', 'llama3.1']);
    const modelNames = selector.ms_availableModels.map(m => m.name);

    assertEqual(
        modelNames,
        ['llama3.2', 'llama3.1', 'mistral', 'phi3'],
        'Models should be sorted by order field (recommended first)'
    );
});

describe('Capability-based disabling for text tasks', () => {
    const selector = createMockSelector(['llama3.2', 'llama3.2-vision', 'mistral'], 'analyze');

    const llama32 = selector.ms_availableModels.find(m => m.name === 'llama3.2');
    const llamaVision = selector.ms_availableModels.find(m => m.name === 'llama3.2-vision');
    const mistral = selector.ms_availableModels.find(m => m.name === 'mistral');

    assert(llama32.disabled === false, 'llama3.2 should be enabled for text task');
    assert(llamaVision.disabled === false, 'llama3.2-vision should be enabled for text task (has text capability)');
    assert(mistral.disabled === false, 'mistral should be enabled for text task');
});

describe('Capability-based disabling for vision tasks', () => {
    const selector = createMockSelector(['llama3.2', 'llama3.2-vision', 'mistral'], 'upload');

    const llama32 = selector.ms_availableModels.find(m => m.name === 'llama3.2');
    const llamaVision = selector.ms_availableModels.find(m => m.name === 'llama3.2-vision');
    const mistral = selector.ms_availableModels.find(m => m.name === 'mistral');

    assert(llama32.disabled === true, 'llama3.2 should be DISABLED for vision task');
    assert(llamaVision.disabled === false, 'llama3.2-vision should be enabled for vision task');
    assert(mistral.disabled === true, 'mistral should be DISABLED for vision task');

    assertEqual(
        llama32.disabledReason,
        'Requires vision capability',
        'Disabled models should have reason'
    );
    assertEqual(llamaVision.disabledReason, null, 'Enabled models should have no disabled reason');
});

describe('ms_hasVisionModel', () => {
    const withVision = createMockSelector(['llama3.2', 'llama3.2-vision']);
    assert(withVision.ms_hasVisionModel === true, 'Should detect vision model when installed');

    const withoutVision = createMockSelector(['llama3.2', 'mistral', 'phi3']);
    assert(withoutVision.ms_hasVisionModel === false, 'Should detect no vision model when not installed');

    // Vision model check should NOT depend on current task
    const visionTaskNoVisionModel = createMockSelector(['llama3.2'], 'upload');
    assert(
        visionTaskNoVisionModel.ms_hasVisionModel === false,
        'hasVisionModel should be false even on upload task if no vision model installed'
    );
});

describe('ms_selectModel', () => {
    const selector = createMockSelector(['llama3.2', 'llama3.2-vision', 'mistral'], 'analyze');

    // Can select enabled model
    const result1 = selector.ms_selectModel('llama3.2');
    assert(result1 === true, 'Should return true when selecting enabled model');
    assertEqual(selector.ms_selectedModel, 'llama3.2', 'Selected model should be set');

    // Cannot select non-existent model
    const result2 = selector.ms_selectModel('nonexistent');
    assert(result2 === false, 'Should return false for non-existent model');

    // Cannot select disabled model
    selector.ms_currentTask = 'upload'; // Switch to vision task
    const result3 = selector.ms_selectModel('mistral'); // mistral doesn't have vision
    assert(result3 === false, 'Should return false when selecting disabled model');
});

describe('ms_setTask auto-switching', () => {
    const selector = createMockSelector(['llama3.2', 'llama3.2-vision', 'mistral'], 'analyze');

    // Select a text-only model
    selector.ms_selectModel('llama3.2');
    assertEqual(selector.ms_selectedModel, 'llama3.2', 'Initial model should be llama3.2');

    // Switch to vision task - should auto-switch to vision model
    selector.ms_setTask('upload');
    assertEqual(
        selector.ms_selectedModel,
        'llama3.2-vision',
        'Should auto-switch to vision model when task changes to upload'
    );

    // Switch back to text task - should stay on current model (vision model supports text)
    selector.ms_setTask('analyze');
    assertEqual(
        selector.ms_selectedModel,
        'llama3.2-vision',
        'Should stay on vision model for text task (it has text capability)'
    );
});

describe('ms_setTask with no compatible model', () => {
    // Only text models installed, switch to vision task
    const selector = createMockSelector(['llama3.2', 'mistral'], 'analyze');
    selector.ms_selectModel('llama3.2');

    selector.ms_setTask('upload');

    // All models are disabled, no auto-switch possible
    const allDisabled = selector.ms_availableModels.every(m => m.disabled);
    assert(allDisabled === true, 'All models should be disabled for vision task when no vision model');
});

describe('ms_requiredCapability', () => {
    const selector = createMockSelector([]);

    selector.ms_currentTask = 'analyze';
    assertEqual(selector.ms_requiredCapability, 'text', 'analyze requires text');

    selector.ms_currentTask = 'question';
    assertEqual(selector.ms_requiredCapability, 'text', 'question requires text');

    selector.ms_currentTask = 'upload';
    assertEqual(selector.ms_requiredCapability, 'vision', 'upload requires vision');

    selector.ms_currentTask = 'extract';
    assertEqual(selector.ms_requiredCapability, 'vision', 'extract requires vision');

    selector.ms_currentTask = 'unknown';
    assertEqual(selector.ms_requiredCapability, 'text', 'unknown task defaults to text');
});

describe('Recommended models filtering', () => {
    const selector = createMockSelector(['llama3.2', 'llama3.2-vision', 'mistral', 'phi3']);

    const recommended = selector.ms_availableModels.filter(m => m.recommended);
    const nonRecommended = selector.ms_availableModels.filter(m => !m.recommended);

    assertEqual(recommended.length, 2, 'Should have 2 recommended models');
    assertEqual(nonRecommended.length, 2, 'Should have 2 non-recommended models');

    assert(
        recommended.every(m => ['llama3.2', 'llama3.2-vision'].includes(m.name)),
        'Recommended should be llama3.2 and llama3.2-vision'
    );
});

describe('Model matching with version suffixes', () => {
    const selector = createMockSelector([
        'llama3.2:latest',
        'llama3.2-vision:11b',
        'mistral:7b-instruct',
    ]);

    assertEqual(
        selector.ms_availableModels.length,
        3,
        'Should match models with various version suffixes'
    );

    const modelNames = selector.ms_availableModels.map(m => m.name);
    assert(modelNames.includes('llama3.2'), 'Should match llama3.2:latest');
    assert(modelNames.includes('llama3.2-vision'), 'Should match llama3.2-vision:11b');
    assert(modelNames.includes('mistral'), 'Should match mistral:7b-instruct');
});

// ============================================================================
// Results
// ============================================================================

console.log('\n' + '='.repeat(60));
console.log(`Tests: ${passedTests} passed, ${failedTests} failed`);
console.log('='.repeat(60));

if (failedTests > 0) {
    process.exit(1);
}
