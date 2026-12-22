# Better-Assist

Formerly Generative Dash. The IDs keep the old name, so existing setups keep working: the card type `custom:generative-dash-card`, the
`generative_dash` integration and the `generative_dash_show` event.

A Home Assistant integration and Lovelace card that turns a search box into a dashboard. Type what you are looking for and
get real Home Assistant cards for it. Ask a question or give a command and it can hand it to Assist or to an AI model.

![Searching for lights that are on](docs/images/search.png)

## What it does

- **Search** finds entities by name, room, type or state, with typo tolerance. It runs in the browser, with no model or network.
- **Matches as you type**, in Search and in Ask. Nothing leaves the browser until you press Enter.
- **Ask** (optional) routes each request to Assist, an AI model, the offline search or a page in Home Assistant.
- **No card for it?** With `assist_agent` set, a request that matches nothing gets the reply from Assist instead.
- **One clear match, one card:** `desk lamp` shows just that lamp, with the other matches behind **Show more**.
- **History questions** such as `when did the garage last open` are answered from Home Assistant's own history.
- **Automations** can show messages and cards on it with the `generative_dash_show` event.
- Calendar questions show a calendar, and words like `graph` or `last 24h` add a history graph.

| Ask about a device | Control what you find |
| --- | --- |
| ![The front door status with its lock card](docs/images/ask.png) | ![Thermostats found by search](docs/images/climate.png) |

Screenshots use Home Assistant's demo devices.

## Install

1. In HACS, open the three-dot menu, choose **Custom repositories**, add `https://github.com/sriramsv/generative-dash` as an **Integration**.
2. Find **Better-Assist**, select **Download**, and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration > Better-Assist**.
4. Add the card to a dashboard. No Lovelace resource is needed.

```yaml
type: custom:generative-dash-card
```

## Common options

```yaml
type: custom:generative-dash-card
mode: ask                                   # search (default) or ask
assist_agent: conversation.home_assistant   # lets Ask use Assist
results: dropdown                           # dropdown (default) or inline
chip: true                                  # fold the bar into a chip
position: bottom-right                      # pin it to the corner
```

The [reference](docs/reference.md) covers every option, the query words, AI providers and automation events.

## AI provider

Search needs none. **Ask AI** uses an AI integration you already have in Home Assistant (llama.cpp, OpenRouter, OpenAI or
Ollama), or a URL and key you set in this integration's options.

## Privacy

Search stays in your browser, except that with `assist_agent` set, pressing Enter on a search with no results sends it to Assist. Ask AI sends your request and a list of up to 400 devices (names, rooms and current states, including who is home) to the configured provider; with a
local model for both stages nothing leaves your network. API keys are kept in Home Assistant and never sent to the browser.

## Troubleshooting

- Card looks old after an update (no chip, old layout): the browser cached the bundle (its URL stays `?v=<version>`). Hard refresh (Cmd/Ctrl+Shift+R) on each device, or bump the integration version and restart HA.
- Card not found: bundle missing; check the log for the warning, then download the integration again.
- 503 `not configured`: integration not set up or failed to load (Ask AI only).
- Render shows "Render failed": see the cause on the dashboard and the HA log (`custom_components.generative_dash`).
- 429: more than 10 requests in 10 seconds.
- Plan returns `{"calls":[]}`: the model output was unusable and no keyword hint matched; rephrase.

## Source code

The card's original TypeScript source is not included. Edit `src/generative-dash-card.js` (the readable bundle), then build the minified
file that ships:

```sh
npx esbuild@0.28.2 src/generative-dash-card.js --bundle --format=esm --minify --charset=utf8 --legal-comments=inline \
  --outfile=custom_components/generative_dash/frontend/generative-dash-card.js --allow-overwrite
```

The tests run against the shipped file; how to run them is at the top of each file in `tests/`.
