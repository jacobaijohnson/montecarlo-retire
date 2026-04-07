"""AI Advisor tab — Ollama-based personalized retirement advice.

Extracted from streamlit_app.py tab_ai(). Handles:
- Ollama server connection & auto-detection
- Model selection with info badges
- 6 analysis types (ELI5, actionable, full, improvements, beginner, Q&A)
- Streaming response display with collapsible thinking
- Quick question buttons
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

import streamlit as st


def render_ai_advisor(
    scenario: Any = None,
    result: Optional[Any] = None,
) -> None:
    """Render the AI advisor tab.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None (falls back to session_state)
    """
    from retire.engine.ollama_advisor import detect_ollama_servers, OllamaConfig, OllamaAdvisor
    from retire.engine.ollama_advisor import check_ollama_status

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")

    st.header("🤖 AI Retirement Advisor")
    st.markdown("*Powered by Ollama (local, private)*")

    # Connection settings
    with st.expander("🔌 AI Connection & Server Settings", expanded=st.session_state.ollama_ok is None):
        _render_connection_settings(detect_ollama_servers, check_ollama_status)

    st.divider()

    if not st.session_state.ollama_ok:
        st.info("👆 Connect to Ollama first to use AI features")
        return

    if not r:
        st.warning("⚠️ Run a simulation in the Monte Carlo tab first!")
        return

    available_models = st.session_state.get('ollama_models', ['llama3.2:3b'])

    model_info = {
        'llama3.2:latest': '3B - Fast, good quality (recommended)',
        'llama3.2:3b': '3B - Fast, good quality (recommended)',
        'llama3.2:1b': '1B - Fastest, basic questions',
        'llama3.1:latest': '8B - High quality, slower',
        'llama3.1:8b': '8B - High quality, slower',
        'llama3.1:70b': '70B - Best quality, very slow',
        'mistral:latest': '7B - Good reasoning',
        'mistral:7b': '7B - Good reasoning',
        'phi3:latest': '3.8B - Fast, good for summaries',
        'phi3:mini': '3.8B - Fast, good for summaries',
        'qwen2.5:latest': '7B - Detailed analysis',
        'qwen2.5:7b': '7B - Detailed analysis',
        'codellama:latest': '7B - Code-focused',
        'llama3.2-vision:latest': '11B - Vision capable (for documents)',
    }

    def format_model_option(model: str) -> str:
        info = model_info.get(model, '')
        return f"{model} ({info})" if info else model

    col1, col2 = st.columns([1, 1])

    with col1:
        model_display = {m: format_model_option(m) for m in available_models}
        selected_model = st.selectbox(
            "🧠 Select AI Model", available_models,
            format_func=lambda x: model_display.get(x, x),
        )
        if selected_model in ['llama3.2:3b', 'llama3.2:latest']:
            st.caption("✅ Recommended - good balance of speed and quality")
        elif '70b' in selected_model or '34b' in selected_model:
            st.caption("⚠️ Very large model - may be slow")

    with col2:
        analysis = st.selectbox("📋 Analysis Type", [
            "🎯 ELI5 Complete Review", "⚡ Actionable Advice", "📊 Full Analysis",
            "💡 Improvements", "📖 Beginner Summary", "❓ Ask Question",
        ])

    analysis_descriptions = {
        "🎯 ELI5 Complete Review": "**Best for most users!** Reviews ALL your numbers in super simple language.",
        "⚡ Actionable Advice": "**What should I DO?** Specific actions for this week, this month, and this year.",
        "📊 Full Analysis": "Comprehensive analysis of your entire scenario.",
        "💡 Improvements": "Get 5-7 specific suggestions to improve your plan, ranked by impact.",
        "📖 Beginner Summary": "Simple explanation for someone new to retirement planning.",
        "❓ Ask Question": "Ask anything about YOUR specific scenario. The AI has all your data.",
    }
    st.info(analysis_descriptions.get(analysis, ""))

    question = None
    if analysis == "❓ Ask Question":
        question = st.text_area(
            "Your question:", max_chars=500, height=100,
            placeholder="Examples:\n• Should I delay Social Security?\n• What if I retire 2 years earlier?\n• How much more do I need to save?",
        )

    if st.button("🚀 Get AI Insights", type="primary", width="stretch"):
        if analysis == "❓ Ask Question" and not question:
            st.warning("Please enter a question first!")
            return

        _run_ai_analysis(s, r, selected_model, analysis, question, OllamaConfig, OllamaAdvisor)

    # Quick questions
    st.divider()
    st.markdown("### 💬 Quick Questions")
    st.caption("Click any question to ask it:")

    quick_questions = [
        "What's the single biggest risk in my plan?",
        "Should I delay Social Security?",
        "Am I saving enough?",
        "What withdrawal rate is actually safe for me?",
        "What happens if the market crashes right when I retire?",
        "Should I do Roth conversions?",
    ]

    cols = st.columns(2)
    for i, q in enumerate(quick_questions):
        with cols[i % 2]:
            if st.button(q, key=f"quick_q_{i}", width="stretch"):
                st.session_state.quick_question = q
                st.rerun()

    if st.session_state.get('quick_question'):
        q = st.session_state.quick_question
        st.session_state.quick_question = None
        _run_quick_question(s, r, q, available_models[0], OllamaConfig, OllamaAdvisor)


# Connection settings

def _render_connection_settings(detect_ollama_servers, check_ollama_status):
    """Render Ollama server connection UI."""
    col1, col2 = st.columns([2, 1])

    with col1:
        default_host = st.session_state.get('ollama_host', 'http://localhost:11434')
        ollama_host = st.text_input("Ollama Server URL", value=default_host, key="ollama_host_input",
                                     help="Default: http://localhost:11434")
        if ollama_host != default_host:
            st.session_state.ollama_host = ollama_host

        if st.session_state.ollama_ok is None:
            st.warning("⚠️ Not connected - click 'Test Connection' to check")
        elif st.session_state.ollama_ok:
            models = st.session_state.get('ollama_models', [])
            host = st.session_state.get('ollama_host', 'localhost:11434')
            st.success(f"✅ Connected to {host}! {len(models)} model(s) available")
            if models:
                st.caption(f"Models: {', '.join(models[:5])}{'...' if len(models) > 5 else ''}")
        else:
            st.error("❌ Ollama not running or unreachable")
            st.markdown("**Setup:** Install Ollama (https://ollama.ai), `ollama pull llama3.2:3b`, `ollama serve`")

    with col2:
        if st.button("🔄 Test Connection", type="secondary"):
            with st.spinner("Checking..."):
                try:
                    status = asyncio.run(check_ollama_status(ollama_host))
                    st.session_state.ollama_ok = status.get('connected', False)
                    st.session_state.ollama_models = status.get('models', [])
                    st.rerun()
                except Exception as e:
                    st.session_state.ollama_ok = False
                    st.session_state.ollama_models = []
                    st.error(f"❌ {e}")

        if st.button("🔍 Auto-Detect Servers", type="secondary"):
            with st.spinner("Scanning for Ollama servers..."):
                try:
                    servers = asyncio.run(detect_ollama_servers())
                    if servers:
                        st.session_state.detected_servers = servers
                        st.success(f"✅ Found {len(servers)} server(s)!")
                    else:
                        st.session_state.detected_servers = []
                        st.warning("No Ollama servers found on common addresses")
                except Exception as e:
                    st.error(f"❌ Error scanning: {e}")

    if st.session_state.get('detected_servers'):
        st.divider()
        st.markdown("**🖥️ Detected Servers:**")
        for srv in st.session_state.detected_servers:
            col_info, col_btn = st.columns([3, 1])
            with col_info:
                st.markdown(f"**{srv['host']}** - {srv['model_count']} model(s)")
                if srv['models']:
                    st.caption(f"Models: {', '.join(srv['models'][:3])}")
            with col_btn:
                if st.button("Use This", key=f"use_server_{srv['host']}", type="primary"):
                    st.session_state.ollama_host = srv['host']
                    st.session_state.ollama_ok = True
                    st.session_state.ollama_models = srv['models']
                    if 'ollama_host_input' in st.session_state:
                        del st.session_state['ollama_host_input']
                    st.success(f"✅ Connected to {srv['host']}")
                    st.rerun()


# AI execution

def _run_ai_analysis(s, r, selected_model, analysis, question, OllamaConfig, OllamaAdvisor):
    """Run the selected AI analysis type with streaming."""
    full_response = ""
    ollama_host = st.session_state.get('ollama_host', 'http://localhost:11434')

    try:
        cfg = OllamaConfig(model=selected_model, host=ollama_host)

        with st.status(f"💭 Thinking with {selected_model}...", expanded=True) as status:
            thinking_container = st.empty()

            async def stream_response():
                nonlocal full_response
                async with OllamaAdvisor(cfg) as adv:
                    if analysis == "🎯 ELI5 Complete Review":
                        stress_results = st.session_state.get('whatif', None)
                        sens_results = st.session_state.get('sensitivity', None)
                        async for token in adv.eli5_complete_review(s, r, stress_test_results=stress_results, sensitivity_results=sens_results):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")
                    elif analysis == "⚡ Actionable Advice":
                        async for token in adv.actionable_advice_stream(s, r):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")
                    elif analysis == "📊 Full Analysis":
                        async for token in adv.analyze_scenario_stream(s, r):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")
                    elif analysis == "💡 Improvements":
                        async for token in adv.suggest_improvements_stream(s, r):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")
                    elif analysis == "📖 Beginner Summary":
                        async for token in adv.summarize_for_beginner_stream(s, r):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")
                    elif question:
                        async for token in adv.answer_question_stream(s, r, question):
                            full_response += token
                            thinking_container.markdown(full_response + "▌")

            asyncio.run(stream_response())
            thinking_container.markdown(full_response)
            status.update(label="💭 Thinking complete!", state="complete", expanded=False)

        st.markdown("### ✅ AI Response")
        st.markdown(full_response)

    except Exception as e:
        st.error(f"❌ Error from {selected_model}: {e}")
        st.caption("Try a different model or check that Ollama is running.")


def _run_quick_question(s, r, question, model, OllamaConfig, OllamaAdvisor):
    """Run a quick question with streaming."""
    full_response = ""
    ollama_host = st.session_state.get('ollama_host', 'http://localhost:11434')

    try:
        cfg = OllamaConfig(model=model, host=ollama_host)

        with st.status(f"💭 Answering: {question}", expanded=True) as status:
            thinking_container = st.empty()

            async def stream_response():
                nonlocal full_response
                async with OllamaAdvisor(cfg) as adv:
                    async for token in adv.answer_question_stream(s, r, question):
                        full_response += token
                        thinking_container.markdown(full_response + "▌")

            asyncio.run(stream_response())
            thinking_container.markdown(full_response)
            status.update(label="✅ Complete", state="complete", expanded=False)

        st.markdown("### ✅ AI Response")
        st.markdown(full_response)

    except Exception as e:
        st.error(f"❌ Error: {e}")
