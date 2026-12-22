"""Constants for Generative Dash."""

from __future__ import annotations

DOMAIN = "generative_dash"
VERSION = "0.6.6"
URL_BASE = "/generative_dash"
CARD_JS = "generative-dash-card.js"

LEGACY_MODELS = ("", "anthropic/claude-haiku-5.5", "Qwen3.6-35B-A3B-MLX-4bit")
NO_PROVIDER_MSG = (
    "No AI provider found: add an AI integration in Home Assistant (llama.cpp, OpenRouter, OpenAI, Ollama) "
    "or set a provider key in this integration's options."
)
RENDER_PROMPTS = ("full", "compact")
PLAN_THINKING = ("off", "on")

CONF_PLAN_PROVIDER = "plan_provider"
CONF_RENDER_PROVIDER = "render_provider"
CONF_OPENROUTER_URL = "openrouter_base_url"
CONF_OPENROUTER_KEY = "openrouter_api_key"
CONF_OMLX_URL = "omlx_base_url"
CONF_OMLX_KEY = "omlx_api_key"
CONF_COMPAT_URL = "openai_compatible_base_url"
CONF_COMPAT_KEY = "openai_compatible_api_key"
CONF_PLAN_MODEL = "plan_model"
CONF_RENDER_MODEL = "render_model"
CONF_RENDER_PROMPT = "render_prompt"
CONF_PLAN_THINKING = "plan_thinking"

# manual provider: (url option, key option)
MANUAL = {
    "openrouter": (CONF_OPENROUTER_URL, CONF_OPENROUTER_KEY),
    "omlx": (CONF_OMLX_URL, CONF_OMLX_KEY),
    "openai_compatible": (CONF_COMPAT_URL, CONF_COMPAT_KEY),
}
ROLES = {"plan": (CONF_PLAN_PROVIDER, CONF_PLAN_MODEL), "render": (CONF_RENDER_PROVIDER, CONF_RENDER_MODEL)}

DEFAULTS: dict[str, object] = {
    CONF_PLAN_PROVIDER: "auto",
    CONF_RENDER_PROVIDER: "auto",
    CONF_OPENROUTER_URL: "https://openrouter.ai/api/v1",
    CONF_OPENROUTER_KEY: "",
    CONF_OMLX_URL: "http://localhost:8000/v1",
    CONF_OMLX_KEY: "",
    CONF_COMPAT_URL: "",
    CONF_COMPAT_KEY: "",
    CONF_PLAN_MODEL: "",
    CONF_RENDER_MODEL: "",
    CONF_RENDER_PROMPT: "full",
    CONF_PLAN_THINKING: "off",
}

MAX_CALLS = 6
MAX_BODY_BYTES = 256 * 1024
MAX_MESSAGE = 1000
MAX_DEVICES = 400
MAX_DEVICE_CHARS = 300
MAX_CARDS = 12
MAX_ANSWER = 600
RATE_LIMIT = 10
RATE_WINDOW = 10.0
PLAN_TIMEOUT = 90.0  # cloud endpoints
PLAN_TIMEOUT_LOCAL = 45.0
NO_THINKING_BODY = {"chat_template_kwargs": {"enable_thinking": False}}
RENDER_TIMEOUT = 180.0
MAX_TOTAL_CHARS = 40_000
MAX_STRING = 600
MAX_ARRAY = 50
