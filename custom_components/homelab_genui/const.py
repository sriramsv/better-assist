"""Constants for Homelab GenUI."""

from __future__ import annotations

DOMAIN = "homelab_genui"
VERSION = "0.2.0"
URL_BASE = "/homelab_genui"
PANEL_URL_PATH = "homelab-genui"
PANEL_ELEMENT = "homelab-genui-panel"
PANEL_JS = "homelab-genui-panel.js"
PANEL_ICON = "mdi:view-dashboard-edit-outline"

PROVIDERS = ("openrouter", "omlx", "openai_compatible")
RENDER_PROMPTS = ("full", "compact")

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
CONF_SIDEBAR_TITLE = "sidebar_title"
CONF_ADMIN_ONLY = "admin_only"

DEFAULTS: dict[str, object] = {
    CONF_PLAN_PROVIDER: "openrouter",
    CONF_RENDER_PROVIDER: "omlx",
    CONF_OPENROUTER_URL: "https://openrouter.ai/api/v1",
    CONF_OPENROUTER_KEY: "",
    CONF_OMLX_URL: "http://localhost:8000/v1",
    CONF_OMLX_KEY: "",
    CONF_COMPAT_URL: "",
    CONF_COMPAT_KEY: "",
    CONF_PLAN_MODEL: "anthropic/claude-haiku-5.5",
    CONF_RENDER_MODEL: "Qwen3.6-35B-A3B-MLX-4bit",
    CONF_RENDER_PROMPT: "full",
    CONF_SIDEBAR_TITLE: "GenUI",
    CONF_ADMIN_ONLY: False,
}

MAX_CALLS = 6
MAX_BODY_BYTES = 256 * 1024
MAX_MESSAGE = 1000
RATE_LIMIT = 10
RATE_WINDOW = 10.0
PLAN_TIMEOUT = 90.0
RENDER_TIMEOUT = 180.0
MAX_TOTAL_CHARS = 40_000
MAX_STRING = 600
MAX_ARRAY = 50
