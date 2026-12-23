"""Constants for Dynamic Assist."""

from __future__ import annotations

DOMAIN = "dynamic_assist"
VERSION = "0.4.0"
URL_BASE = "/dynamic_assist"
CARD_JS = "dynamic-assist-card.js"

CONF_PIPELINE = "pipeline"
PREFERRED = "preferred"  # what Home Assistant's assistant picker sends for the preferred one

NO_PROVIDER_MSG = (
    "The assistant chosen for Dynamic Assist has no AI model Dynamic Assist can use: under Settings > Voice assistants, choose a "
    "conversation agent from llama.cpp, OpenRouter, OpenAI or Ollama."
)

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
