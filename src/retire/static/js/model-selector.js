/**
 * AI Model Selector Component
 *
 * Handles model selection with capability-based filtering.
 * Models without required capabilities are disabled with explanatory tooltips.
 */

// Model definitions with capabilities and metadata
const MODEL_REGISTRY = {
    'llama3.2': {
        description: 'Latest Llama 3.2 - Fast, efficient, great for general analysis',
        size: '3B',
        capabilities: ['text'],
        recommendedFor: ['quick analysis', 'questions', 'suggestions'],
        recommended: true,
        order: 1,
    },
    'llama3.2-vision': {
        description: 'Llama 3.2 with vision - Can analyze images and documents',
        size: '11B',
        capabilities: ['text', 'vision'],
        recommendedFor: ['document extraction', 'image analysis'],
        recommended: true,
        order: 2,
    },
    'llama3.1': {
        description: 'Llama 3.1 - Powerful reasoning for complex analysis',
        size: '8B',
        capabilities: ['text'],
        recommendedFor: ['full analysis', 'complex questions'],
        recommended: true,
        order: 3,
    },
    'mistral': {
        description: 'Mistral 7B - Good balance of speed and quality',
        size: '7B',
        capabilities: ['text'],
        recommendedFor: ['general use'],
        recommended: false,
        order: 4,
    },
    'phi3': {
        description: 'Microsoft Phi-3 - Very fast, good for simple tasks',
        size: '3.8B',
        capabilities: ['text'],
        recommendedFor: ['quick suggestions', 'simple questions'],
        recommended: false,
        order: 5,
    },
    'qwen2.5': {
        description: 'Qwen 2.5 - Strong multilingual and reasoning capabilities',
        size: '7B',
        capabilities: ['text'],
        recommendedFor: ['detailed analysis', 'calculations'],
        recommended: false,
        order: 6,
    },
};

// Task to capability mapping
const TASK_CAPABILITIES = {
    'analyze': 'text',
    'question': 'text',
    'explain': 'text',
    'suggestions': 'text',
    'upload': 'vision',
    'extract': 'vision',
};

/**
 * Combined AI Advisor Panel with Model Selector
 * Single component to avoid property collisions from spread operator
 */
function aiAdvisorPanel() {
    return {
        // =====================================================================
        // Model Selector State (prefixed with ms_)
        // =====================================================================
        ms_models: [],
        ms_installedModels: [],
        ms_selectedModel: null,
        ms_currentTask: 'analyze',
        ms_loading: true,
        ms_error: null,
        ms_ollamaAvailable: false,
        ms_showDropdown: false,

        // =====================================================================
        // Advisor Panel State (prefixed with ap_)
        // =====================================================================
        ap_scenarioId: null,
        ap_activeTab: 'analyze',
        ap_analysisType: 'full',
        ap_question: '',
        ap_response: null,
        ap_loading: false,
        ap_error: null,

        // File upload state
        ap_uploadedFile: null,
        ap_extractedData: null,
        ap_extracting: false,

        // =====================================================================
        // Model Selector Computed Properties
        // =====================================================================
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

        get ms_selectedModelInfo() {
            return this.ms_models.find(m => m.name === this.ms_selectedModel);
        },

        /**
         * Check if a vision-capable model is installed.
         * This checks against installed models directly, not filtered by current task.
         */
        get ms_hasVisionModel() {
            return this.ms_models
                .filter(m => this.ms_installedModels.some(installed =>
                    installed === m.name || installed.startsWith(`${m.name}:`)
                ))
                .some(m => m.capabilities.includes('vision'));
        },

        // =====================================================================
        // Initialization
        // =====================================================================
        async init() {
            // Initialize advisor panel
            const pathMatch = window.location.pathname.match(/\/scenarios\/([^/]+)/);
            if (pathMatch) {
                this.ap_scenarioId = pathMatch[1];
            }

            // Initialize model selector
            await this.ms_init();
        },

        async ms_init() {
            this.ms_loading = true;
            this.ms_error = null;

            // Convert registry to array
            this.ms_models = Object.entries(MODEL_REGISTRY).map(([name, info]) => ({
                name,
                ...info,
            }));

            try {
                // Check Ollama status and get installed models
                const response = await fetch('/api/advisor/status');
                if (response.ok) {
                    const data = await response.json();
                    this.ms_ollamaAvailable = data.ollama_running;
                    this.ms_installedModels = data.available_models || [];

                    // Set default model
                    if (this.ms_installedModels.length > 0) {
                        // Prefer recommended model that's installed
                        const defaultModel = this.ms_availableModels.find(m =>
                            m.recommended && !m.disabled
                        ) || this.ms_availableModels.find(m => !m.disabled);

                        if (defaultModel) {
                            this.ms_selectedModel = defaultModel.name;
                        }
                    }
                } else {
                    this.ms_error = 'Failed to connect to AI advisor';
                    this.ms_ollamaAvailable = false;
                }
            } catch (err) {
                this.ms_error = 'Failed to load models. Is Ollama running?';
                this.ms_ollamaAvailable = false;
            }

            this.ms_loading = false;
        },

        // =====================================================================
        // Model Selector Methods
        // =====================================================================
        ms_setTask(task) {
            this.ms_currentTask = task;

            // Auto-switch model if current one doesn't support the task
            if (this.ms_selectedModel) {
                const currentModel = this.ms_availableModels.find(m => m.name === this.ms_selectedModel);
                if (currentModel?.disabled) {
                    // Find first compatible model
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
                this.ms_showDropdown = false;
            }
        },

        async ms_pullModel(modelName) {
            if (!this.ms_ollamaAvailable) {
                alert('Ollama is not running. Please start it first.');
                return;
            }

            try {
                const eventSource = new EventSource(`/api/advisor/models/${modelName}/pull`);

                eventSource.onmessage = (event) => {
                    const data = JSON.parse(event.data);

                    if (data.completed || data.status === 'success') {
                        eventSource.close();
                        this.ms_init(); // Refresh model list
                        window.showToast?.(`Model ${modelName} installed successfully`, 'success');
                    }
                };

                eventSource.onerror = () => {
                    eventSource.close();
                    window.showToast?.(`Failed to install ${modelName}`, 'error');
                };
            } catch (err) {
                window.showToast?.(`Failed to install ${modelName}`, 'error');
            }
        },

        ms_getCapabilityBadgeClass(capability) {
            switch (capability) {
                case 'vision':
                    return 'bg-purple-100 text-purple-800';
                case 'text':
                    return 'bg-blue-100 text-blue-800';
                default:
                    return 'bg-gray-100 text-gray-800';
            }
        },

        ms_getModelStatusClass(model) {
            if (model.disabled) {
                return 'opacity-50 cursor-not-allowed bg-gray-50';
            }
            if (model.name === this.ms_selectedModel) {
                return 'bg-blue-50 border-blue-500';
            }
            return 'hover:bg-gray-50 cursor-pointer';
        },

        // =====================================================================
        // Advisor Panel Methods
        // =====================================================================
        ap_setTab(tab) {
            this.ap_activeTab = tab;
            this.ap_response = null;
            this.ap_error = null;

            // Update model selector task for capability filtering
            this.ms_setTask(tab);
        },

        async ap_runAnalysis() {
            if (!this.ap_scenarioId || !this.ms_selectedModel) return;

            this.ap_loading = true;
            this.ap_error = null;
            this.ap_response = null;

            try {
                const response = await fetch(`/api/advisor/analyze/${this.ap_scenarioId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        analysis_type: this.ap_analysisType,
                        model: this.ms_selectedModel,
                    }),
                });

                if (response.ok) {
                    const data = await response.json();
                    this.ap_response = data.analysis;
                } else {
                    const error = await response.json();
                    this.ap_error = error.detail || 'Analysis failed';
                }
            } catch (err) {
                this.ap_error = 'Failed to connect to AI advisor';
            }

            this.ap_loading = false;
        },

        async ap_askQuestion() {
            if (!this.ap_scenarioId || !this.ms_selectedModel || !this.ap_question.trim()) return;

            this.ap_loading = true;
            this.ap_error = null;
            this.ap_response = null;

            try {
                const response = await fetch(`/api/advisor/question/${this.ap_scenarioId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        question: this.ap_question,
                        model: this.ms_selectedModel,
                    }),
                });

                if (response.ok) {
                    const data = await response.json();
                    this.ap_response = data.answer;
                } else {
                    const error = await response.json();
                    this.ap_error = error.detail || 'Failed to get answer';
                }
            } catch (err) {
                this.ap_error = 'Failed to connect to AI advisor';
            }

            this.ap_loading = false;
        },

        async ap_getExplanation() {
            if (!this.ap_scenarioId || !this.ms_selectedModel) return;

            this.ap_loading = true;
            this.ap_error = null;
            this.ap_response = null;

            try {
                const response = await fetch(`/api/advisor/explain/${this.ap_scenarioId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ model: this.ms_selectedModel }),
                });

                if (response.ok) {
                    const data = await response.json();
                    this.ap_response = data.explanation;
                } else {
                    const error = await response.json();
                    this.ap_error = error.detail || 'Failed to get explanation';
                }
            } catch (err) {
                this.ap_error = 'Failed to connect to AI advisor';
            }

            this.ap_loading = false;
        },

        ap_handleFileSelect(event) {
            const file = event.target.files[0];
            if (file) {
                this.ap_uploadedFile = file;
                this.ap_extractedData = null;
            }
        },

        async ap_extractFromDocument() {
            if (!this.ap_uploadedFile) return;

            this.ap_extracting = true;
            this.ap_error = null;

            const formData = new FormData();
            formData.append('file', this.ap_uploadedFile);

            try {
                const response = await fetch('/api/advisor/upload', {
                    method: 'POST',
                    body: formData,
                });

                if (response.ok) {
                    this.ap_extractedData = await response.json();
                } else {
                    const error = await response.json();
                    this.ap_error = error.detail || 'Extraction failed';
                }
            } catch (err) {
                this.ap_error = 'Failed to process document';
            }

            this.ap_extracting = false;
        },

        async ap_mergeExtractedData() {
            if (!this.ap_scenarioId || !this.ap_extractedData) return;

            try {
                const response = await fetch(`/api/advisor/merge/${this.ap_scenarioId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(this.ap_extractedData),
                });

                if (response.ok) {
                    window.showToast?.('Data merged successfully', 'success');
                    window.location.reload();
                } else {
                    const error = await response.json();
                    this.ap_error = error.detail || 'Merge failed';
                }
            } catch (err) {
                this.ap_error = 'Failed to merge data';
            }
        },

        ap_formatResponse(text) {
            if (!text) return '';

            // Convert markdown-style formatting to HTML
            return text
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/\*(.*?)\*/g, '<em>$1</em>')
                .replace(/^\d+\.\s/gm, '<br>• ')
                .replace(/^-\s/gm, '<br>• ')
                .replace(/\n\n/g, '<br><br>')
                .replace(/\n/g, '<br>');
        },
    };
}

// Register Alpine component when Alpine loads
document.addEventListener('alpine:init', () => {
    Alpine.data('aiAdvisorPanel', aiAdvisorPanel);
});

// Export for use in other scripts
window.ModelSelector = {
    MODEL_REGISTRY,
    TASK_CAPABILITIES,
};
