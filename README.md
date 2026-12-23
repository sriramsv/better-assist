# Dynamic Assist

Ask your home a question and get the answer with real Home Assistant cards. Dynamic Assist is an integration and a dashboard card.

![Searching for lights that are on](docs/images/search.png)

## What you can type

| You type | You get |
| --- | --- |
| `desk lamp` | That lamp's card. Matches show as you type. |
| `which lights are on`, `how warm is the bedroom` | The answer at once from your devices, with their cards |
| `why is the hallway so cold` | The matching cards at once, then a short answer from your AI model |
| `turn off the kitchen lights` | Home Assistant's Assist does it |
| `running timers` | What is running and how long is left |
| `when did the garage last open` | The answer from Home Assistant's history |
| `calendar today`, `power last 24h` | A calendar or a graph |

**Voice:** tap the mic in Ask and speak. The answer is read aloud.

Automations can show messages and cards on it too, with the `dynamic_assist_show` event.

| Ask about a device | Control what you find |
| --- | --- |
| ![The front door status with its lock card](docs/images/ask.png) | ![Thermostats found by search](docs/images/climate.png) |

Screenshots use Home Assistant's demo devices.

## Install

1. In HACS, open the three-dot menu, choose **Custom repositories** and add `https://github.com/sriramsv/dynamic-assist` as an **Integration**.
2. Find **Dynamic Assist**, select **Download**, and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration > Dynamic Assist**.
4. Add the card to a dashboard:

```yaml
type: custom:dynamic-assist-card
mode: ask   # search (default) or ask
```

Dynamic Assist uses one of your **Assist assistants** for speech, commands and answers. It starts with your preferred one; pick another
under **Settings > Devices & services > Dynamic Assist > Configure**. Models are chosen per assistant, under **Settings > Voice assistants**.

To fold it into a chip in the corner, add `chip: true` and `position: bottom-right`. The [reference](docs/reference.md) covers every option.

### Coming from Better-Assist or Generative Dash

Both are earlier names of this integration. The IDs changed, so it installs as a new one:

1. Delete the old integration, and remove it in HACS.
2. Install Dynamic Assist as above.
3. In dashboards, change `custom:better-assist-card` or `custom:generative-dash-card` to `custom:dynamic-assist-card`. In automations,
   change `better_assist_show` or `generative_dash_show` to `dynamic_assist_show`.

## AI and privacy

Searching, and simple questions about the current state, need no AI and stay in your browser. Other questions go to the model behind your pipeline's conversation agent. For answers with
matching cards, that agent must come from llama.cpp, OpenRouter, OpenAI or Ollama; with any other agent, its reply is shown as text.

A question sends your words and a list of up to 60 devices to that AI: names, rooms and current states, including who is home. With a
local model this stays on your network. API keys stay in Home Assistant and are never sent to the browser. To keep questions away from
the AI, set `ask_route: assist`.

## Troubleshooting

| Problem | Try |
| --- | --- |
| The card looks old after an update | Hard refresh the browser (Cmd/Ctrl+Shift+R) on each device |
| The card is not found | Check that the integration is added, then download it again and restart |
| "AI planning unavailable" | Check your Assist pipeline's conversation agent, then the Home Assistant log for `custom_components.dynamic_assist` |
| Error 429 | More than 10 requests in 10 seconds; wait a moment |

## Development

The card's original TypeScript source is not included. Edit the readable bundle in `src/`, then build the file that ships:

```sh
npx esbuild@0.28.2 src/dynamic-assist-card.js --bundle --format=esm --minify --charset=utf8 --legal-comments=inline \
  --outfile=custom_components/dynamic_assist/frontend/dynamic-assist-card.js --allow-overwrite
```

How to run the tests is at the top of each file in `tests/`.
