# Generative Dash (Home Assistant custom component)

A Lovelace card, `custom:generative-dash-card`, whose **default interface is chat-style search**: you type a query, entities are
found with an offline fuzzy search, and a card is rendered only for each match using per-domain templates (lights, switches,
climate, locks, covers, media players, scenes, sensors, ...). No model, no backend and no network are involved in that mode.
An optional **Ask AI** mode plans and renders a dashboard with an LLM through the integration's two endpoints.

> **Untested in a real Home Assistant.** The author could only test the pure Python logic with fakes
> (`pytest`). The HA glue (`__init__.py`, `config_flow.py`, `views.py`) and the card in a real dashboard have never run in HA.

## Renamed from Homelab GenUI (0.6.0)
The card and integration were renamed to **Generative Dash**. The HA integration domain changed (`homelab_genui` ->
`generative_dash`), so an existing "Homelab GenUI" config entry shows as not loaded. Delete it and add "Generative Dash"
(provider options must be re-entered or left on Auto). Update card YAML to `type: custom:generative-dash-card`, remove the
old `custom_components/homelab_genui/` folder, then hard refresh the browser. There is no alias for the old names.

## Install
With HACS:
1. HACS > the three-dot menu > **Custom repositories**: add `https://github.com/sriramsv/generative-dash`, type **Integration**.
2. Find **Generative Dash** in HACS and select **Download**.
3. Restart Home Assistant.
4. Settings > Devices & services > Add integration > **Generative Dash**.
5. Leave plan/render provider on **Auto** (default): Ask AI uses the AI integrations already configured in Home Assistant, no keys to type. Or pick one specific model from the dropdown, or a manual provider with its own URL and key. Search works without any of this.

Without HACS, copy `custom_components/generative_dash/` into `<config>/custom_components/` and continue from step 3.
No Lovelace resource needs to be added: the integration loads the card itself.

## Source code
The card's source (`src/card/` and the rest of `src/`) and the tests are **not in this repository**, only the built bundle,
`custom_components/generative_dash/frontend/generative-dash-card.js`. The `npm` scripts, test results and source paths
mentioned below refer to files that are not published here, so the card cannot be rebuilt from this repository.

## Provider: Auto by default (0.4.0)
**What is discovered.** Loaded, enabled config entries of core AI integrations and their `conversation` subentries:
`llama_cpp` (entry `base_url`, optional `api_key`; subentry `chat_model`), `open_router` (entry `api_key`, base
`https://openrouter.ai/api/v1`; subentry `model`), `openai_conversation` (entry `api_key`, base `https://api.openai.com/v1`;
subentry `chat_model`) and `ollama` (entry `url` -> `<url>/v1`; subentry `model`). Anthropic and Google are not
OpenAI-compatible and are skipped. An endpoint is usable when its URL is valid http(s) and it has a key or is local
(private/LAN/loopback host).

**Dropdown.** The plan and render provider selectors list, at form time: `Auto (best available)`, one entry per usable
discovered model (for example `llama.cpp: Qwen3.6 35B A3B MLX 4bit (local)`, `OpenRouter: <model> (cloud)`), then the
`Manual:` OpenRouter / oMLX / OpenAI-compatible options. A stored value that no longer exists is shown as
`Unavailable: <value>` so the form still opens, and at call time it falls back to Auto. Plan/render model fields are now
optional overrides: empty (or the old 0.3 defaults) means use the discovered model.

**Selection policy (Auto, both roles).** Local sources with the largest parsed model size (`35b` beats `1.5b`), then other
local sources, then cloud. Deterministic. With a 35B and a 1.5B llama.cpp model plus OpenRouter, both roles use the 35B.

**Fallbacks.** A manual provider with an empty API key falls back to discovery; if nothing usable is found, the error is
"No AI provider found: add an AI integration in Home Assistant (llama.cpp, OpenRouter, OpenAI, Ollama) or set a provider key
in this integration's options." A 401/403 from a provider reads "provider rejected the API key (HTTP 401): set the key in the
integration options or let Home Assistant discover one".

**Privacy.** The discovered endpoint and key are used server-side only and are never sent to the browser. `GET
/api/generative_dash/providers` (authenticated) returns only source, title, model and local/usable flags for the effective plan
and render choice and the discovered list, so the card can show "Using: llama.cpp / Qwen3.6-35B (local)".

## Upgrading to 0.4.0
Existing entries keep loading. Entries saved with `openrouter` + `omlx` and empty keys (which answered HTTP 401) now fall back
to discovery automatically. Default providers for new entries are Auto. Restart HA fully after updating
(`after_dependencies` now lists the discoverable integrations so they load first).

## Upgrading to 0.3.0 (sidebar panel removed)
The **GenUI** sidebar entry is gone: it disappears after the next HA restart (a full restart, not a reload). Existing config
entries keep working: the old `sidebar_title` and `admin_only` keys in the stored entry data/options are ignored, never read
and never cause an error (the options form simply no longer offers them). The bundle is now
`/generative_dash/generative-dash-card.js` (cache-busted with `?v=0.3.0`); no Lovelace resource has to be added or changed.

## The card
The integration serves `custom_components/generative_dash/frontend/generative-dash-card.js` (single ES module, about 1.1 MB raw /
289 KB gzip, built from `src/card/` with `npm run build:card`) and calls `frontend.add_extra_js_url` for
`/generative_dash/generative-dash-card.js?v=<version>`, so `custom:generative-dash-card` is defined on every dashboard page and listed
in the card picker ("Search your entities, get the right card for each result"). If the file is missing a warning is logged.
Python changes need a full HA restart; HA has no API to remove an extra JS url, so unloading the integration leaves it
registered (harmless: the bundle never defines an element twice). The card renders in an open shadow root with its own
emotion cache, MUI dialogs stay inside it, and the theme follows `hass.themes.darkMode` plus HA's CSS variables.

### Search (default)
Type a query; after 150 ms (or Enter) the card shows one card per matching entity, grouped by domain. Chips show how the query
was read (domain, state, area, leftover name words) and each chip is removable. Empty query shows suggestion chips; "Show more"
reveals further hits. Examples:

| Query | Finds |
|---|---|
| `lights on in the kitchen` | lights that are on, area Kitchen |
| `kitchn lamp` | typo tolerant: kitchen lights |
| `unavailable` | every unavailable entity |
| `which doors are open` | door contact sensors that are open |
| `low battery` | battery sensors below 20 % |
| `bedroom temperature` | temperature sensors in the bedroom |
| `thermostat`, `locks`, `all lights`, `presence` | by domain |

**Results are real Home Assistant cards.** When HA's `window.loadCardHelpers()` is available (every dashboard), each hit is a native
Lovelace card created with `createCardElement` (tile with features for lights, switches, fans, locks, covers, climate, media
players, selects and numbers; scene/script/button tiles that call their service; `sensor`/`gauge` cards with a 24 h graph for
numeric sensors; plain tiles with more-info for everything else), in a responsive grid grouped by area. Taps, holds, sliders and
more-info dialogs behave exactly as on a normal dashboard and respect the logged-in user's permissions; this card does not call
services for them. Results open in a **dropdown** under the search bar (Escape, outside click or clearing closes it;
ArrowDown moves into the results); set `results: inline` to show them inside the card. Graph words (`graph`, `chart`, `trend`,
`history`, `last 48h`, `3 days`, `last week`) add one combined `history-graph` card for the matching numeric sensors
(`temperature graph`, `power last 24h`). Without `loadCardHelpers` (the dev stub page, tests) the card falls back to its own
Material look-alike cards described below.

Fallback (non-native) rendering uses the preset for its domain: lights grouped by room, switches/fans as toggles, climate (temperature, target
slider, HVAC mode), locks (state and confirmed Lock/Unlock), covers (open/close/stop, position slider when supported), media
players (play/pause, volume), scenes/scripts/buttons as buttons, `input_number` sliders, `input_select` selects, sensors as
KPI/gauge, everything else (binary sensors, people, trackers, automations) as a read-only state tile. Only services in the
shared act table are ever offered; sensitive ones (locks, covers, scripts) ask for confirmation, and writes go through
`hass.callService`. If a strict reading finds nothing (for example `front door` when the door is a lock), the words are
retried as plain name matches.

### Layout
The **search / Ask AI bar is always the top element** of the card (a `title`, when set, sits above it in HA's card-header style; with no `title` the bar is the first thing you see). The bar is one input with a compact **Search | Ask AI** toggle next to it. Under the bar is the **body**: your pinned content (`preset:` static view and/or `pinned_entities:`, up to 24 entities as native HA cards), always visible, scrolling on its own and filling the card when it is stretched. With nothing pinned the card is just the bar.

### Ask AI (optional)
Switch the toggle to **Ask AI**, type a request and press Enter (or the send icon). The answer opens in the **same dropdown as Search**: a popover under the bar (inside the shadow root, fixed position, bar width, max 70vh with its own scroll, Escape or an outside click closes it, `aria-live` status for loading and errors). It shows suggestion chips on focus when the input is empty, a skeleton while loading, then the streamed dashboard; errors show inline in the popover. Closing keeps the last answer: focus the input to reopen it; a new request replaces it. The clear (x) button inside the input empties the input and the answer. Native cards in the answer stay interactive; only a more-info dialog closes the popover. `results: inline` renders results under the bar inside the card body instead, for both modes. The card calls, with
`hass.fetchWithAuth(hass.hassUrl(path))`:
- `POST /api/generative_dash/plan` `{"message"}` -> `{"calls":[...],"degraded":false}` (tools: `search_entities`, `get_entity`, `list_areas`). `degraded: true` means the model plan was empty, unusable or failed and keyword hints stood in (hints are only a fallback: when the model returned valid calls they win and no hint searches are appended). The plan never errors to the browser for LLM failures or timeouts.
- `POST /api/generative_dash/render` `{"message","results":[...]}` -> streamed openui-lang text

**Ask AI is one model call by default** (`ask_render: direct`): the planner picks the searches, the card runs them locally and shows the matching entities as cards in the browser (controls first, capped at `limit`, default 24), so `/render` is not called. `ask_render: model` keeps the old plan + render calls, where the render model also writes the answer.

**Direct render rule.** The card uses the entities of the FIRST `search_entities` call that returned any entity, plus every `get_entity` result; later broad searches are ignored. If that leaves nothing (empty or degraded plan), the card runs the same offline search as Search mode over your entities with your message, and shows "Nothing matched" only if that is empty too. If the plan request itself fails (network, HTTP error, timeout) in direct mode, the card also falls back to the offline search and shows a small caption at the top of the popover: "AI planning unavailable, showing search results". `ask_render: model` is unchanged.

**plan_thinking (0.6.3).** Options setting `off` (default) | `on`. With `off`, plan calls to LOCAL endpoints (discovered source marked local, provider oMLX, or a private/LAN URL) send `chat_template_kwargs: {"enable_thinking": false}`, which turns a 2-15 s reasoning plan into about 0.5 s. If the provider answers HTTP 400/422 to that extra field, the call is retried once without it and the integration remembers (in memory, per endpoint) not to send it again until restart. Cloud endpoints and render calls never get it. `on` leaves the model default. The plan timeout is 45 s for local endpoints and 90 s for cloud.

**Ask AI shows only the cards**: no dashboard title, room headings or summary tiles (KpiCard, gauges, grids), controllable entities first, then status ones. Set `show_headings: true` to keep the title, headings and summaries. `control_first: true` (default) orders Search and Ask AI results in four tiers: 0 devices you operate (light, switch, cover, lock, climate, media_player, fan, camera, scene...), 1 status (sensor, binary_sensor, person...), 2 helpers and plumbing (input_*, number, select, script, automation, timer...), 3 anything `unavailable` or `unknown` (always last, unless the query asks for those states). A query that names a plumbing domain ("automations", "scripts", "helpers", "settings", "timers") lifts it to tier 0 for that query. Asking for "scenes" also lifts scripts, because many houses build their scenes as scripts ("Living Room: Day Scene"). `false` restores pure relevance order but keeps the unavailable demotion.

**Hidden entities (0.6.4).** Entities with an entity category (config, diagnostic) or hidden in the registry are left out of Search and Ask AI results, before ranking and before the limit. Words like `diagnostic`, `config`, `hidden` or `all entities` in the query bring them back for that query; `include_hidden: true` brings them back always.

**Ask AI needs a provider key** (OpenRouter, or an oMLX / OpenAI-compatible endpoint) configured in the integration; if the call
fails the card shows "Could not reach Home Assistant" or the error inline. Both endpoints require HA authentication. Limits:
256 KB body (413), JSON only (415), 10 requests per 10 s per user (429), unknown tools 400. Errors are JSON `{"error": "..."}`.
The last mode is remembered per card in `sessionStorage` (keys prefixed `generative-dash:`).

### Configuration
```yaml
type: custom:generative-dash-card
title: Search            # optional, max 60 chars
mode: search             # optional: search (default) | ask
domains: [light, switch] # optional, up to 12; restricts what search can return
query: lights on         # optional, max 80 chars; runs on load
limit: 24                # optional, 1-100, default 24 results before "Show more"
height: 520              # optional, 120-2000 px; omit to fill whatever the layout gives the card
results: dropdown        # optional: dropdown (default) | inline (both modes)
pinned_entities: [light.kitchen_lamp, climate.hall]  # optional, up to 24, native cards below the bar
show_headings: false     # optional: keep the title/headings/summaries of Ask AI answers (default false)
control_first: true      # optional: tiered order, devices before status before helpers, unavailable last (default true)
include_hidden: false    # optional: also show config, diagnostic and hidden entities (default false)
ask_render: direct       # optional: direct (default, one model call) | model (plan + render call)
exclude_domains: [update]            # optional: hide these domains from results
exclude_entities: [light.test_lamp]  # optional: hide these entities
cards:                   # optional: pin a card per domain or entity id (entity wins over domain)
  climate: thermostat
suggestions:             # optional, up to 6 strings of max 80 chars (default: lights on, unavailable, low battery, doors open, temperature)
  - lights on
  - low battery
```
#### Option reference

Every card option. Anything not listed here and not a standard HA card key is rejected; a near-miss spelling is reported
with a suggestion (`unknown option "limt" (did you mean "limit"?)`).

| Option | Type | Default | Range / values | What it does |
| --- | --- | --- | --- | --- |
| `type` | string | - | `custom:generative-dash-card` | Required by HA. |
| `mode` | string | `search` | `search`, `ask` | Interface the card opens in. The Search / Ask AI toggle switches it at any time. |
| `results` | string | `dropdown` | `dropdown`, `inline` | Results float under the bar, or render inside the card. Both modes. |
| `limit` | integer | 24 (50 with `preset`) | 1-100 | Results shown before "Show more". |
| `domains` | list | all | up to 12 | Restricts what search can return to these domains. |
| `exclude_domains` | list | none | up to 12 | Never show these domains. |
| `exclude_entities` | list | none | up to 200 | Never show these entities. |
| `query` | string | none | max 80 chars | Search that runs on load. |
| `suggestions` | list | lights on, unavailable, low battery, doors open, temperature | up to 6, max 80 chars each | Chips shown before you type, until you have recent queries (see `recent_queries`). |
| `assist_agent` | string | none | `default`, or a `conversation.*` agent id | Lets **Ask** hand commands and questions to this conversation agent. `default` uses Home Assistant's preferred agent. See "Ask: Assist, Ask AI and search in one box". |
| `show_events` | boolean | `true` for a chip, else `false` | | Show what automations send as `generative_dash_show` events. See "Show things from automations". |
| `ask_route` | string | `auto` | `auto`, `assist`, `ask` | Where Ask sends a request when `assist_agent` is set: classify each one (`auto`), or always Assist, or always Ask AI. |
| `recent_queries` | integer | 6 | 0-12 | Remember this many recent queries (Search and Ask AI keep separate lists, in this browser) and show them as chips instead of the canned `suggestions`. Each chip has an x to forget it. A search counts once its results stay on screen for 1.5 s; an Ask counts when sent. `0` turns it off and always shows `suggestions`. |
| `title` | string | none | max 60 chars | Heading above the bar. |
| `columns` | integer | by width | 1-6 | Fixed column count for result cards (Search, Ask AI, `pinned_entities`). By default: 1 under 320px, 2 up to 720px, auto-fill wider. |
| `control_first` | boolean | `true` | | Order: devices, then status, then helpers, unavailable last. `false` keeps only the unavailable demotion. |
| `include_hidden` | boolean | `false` | | Also show config, diagnostic and hidden entities. Battery-level sensors are always shown. A query with "diagnostic", "config" or "hidden" switches it on for that search. |
| `cards` | map | defaults | domain or entity id -> card type | Pin a card type per domain or entity (entity wins). See "Pinning cards". |
| `pinned_entities` | list | none | up to 24 | Native cards always shown under the bar, in this order. |
| `calendar_card` | string or map | HA's native `calendar` card | card type, or a card config with a `type` | Card used for calendar answers. See "Calendar queries". |
| `ask_render` | string | `direct` | `direct`, `model` | Ask AI: `direct` builds the cards in the browser after one plan call; `model` adds a second render call to the LLM. |
| `show_headings` | boolean | `false` | | Ask AI: keep the answer's title, headings and summary blocks (default: just the cards). |
| `height` | integer (px) | fills the layout | 120-2000 | Fixed card height. |
| `chip` | boolean | `false` | | Show a chip that unfolds the bar. See "Chip mode and pinning". |
| `chip_label` | string | icon only | max 20 chars | Text on the chip. |
| `close_after` | number (min) | 2 | 0-60 | Chip folds after this many idle minutes; 0 never. |
| `position` | string | `inline` | `inline`, `bottom-right` | `bottom-right` pins the card as a floating overlay; the bar and results open upward. |
| `offset_bottom` | number (px) | above the navbar | 0-400 | Distance from the bottom edge when pinned. |
| `offset_right` | number (px) | 8 (16 from 1100px) | 0-400 | Distance from the right edge when pinned. |
| `preset` | string | none | `light`, `switch`, `climate`, `lock`, `sensor`, `ask` | Pinned static view with no search box (see "Pinned static view"). `ask` is the legacy spelling of `mode: ask`. |
| `area` | string | none | max 60 chars | Preset only: fuzzy match against area names. |
| `name` | string | none | max 80 chars | Preset only: fuzzy name filter. |
| `entities` | list | none | up to 50 | Preset only: show exactly these entities. |
| `group_by_area` | boolean | `true` for `light`, else `false` | | Preset only: one section per area. |

Standard HA keys are accepted and ignored by the parser: `grid_options`, `layout_options`, `view_layout`, `visibility`,
`column_span`, `row_span`, `card_mod`, `card_type`. In a sections view the card defaults to full width and can be resized
to any size.

The integration's own options (provider, model, API keys) are not card options; they are set under
Settings, Devices & services, Generative Dash. See "Provider".

Invalid options throw a config error. A visual editor (`ha-form`) offers mode,
domains, query, limit, title and height, with the pinned view, `pinned_entities` and the toggles under an expandable **Advanced** section, plus a **Domain cards** section (below the form) listing every domain in your HA with its entity count, the default card, a card-type override (written to `cards`) and a Reset button; overridden domains are marked and sorted first.

### Default card per domain
Generated from `src/native/domainCards.ts` by `npm run docs:domains` (a test fails if this block is out of date).

<!-- domain-cards:start -->
| Domain | Name | Default card |
| --- | --- | --- |
| `light` | Lights | tile: light brightness; tap toggles |
| `switch` | Switches | tile: toggle; tap toggles |
| `input_boolean` | Input booleans | tile: toggle; tap toggles |
| `automation` | Automations | tile: toggle; tap toggles |
| `fan` | Fans | tile: fan speed; tap toggles |
| `group` | Groups | tile; tap toggles |
| `humidifier` | Humidifiers | tile: humidifier toggle, target humidity; tap toggles |
| `lock` | Locks | tile: lock commands; tap opens more-info. unlocking asks for confirmation |
| `cover` | Covers | tile: cover open close; tap opens more-info. adds the position slider only when the cover reports a position |
| `valve` | Valves | tile: valve open close; tap opens more-info |
| `vacuum` | Vacuums | tile: vacuum commands, vacuum fan speed; tap opens more-info |
| `lawn_mower` | Lawn mowers | tile: lawn mower commands; tap opens more-info |
| `water_heater` | Water heaters | tile: water heater operation modes; tap opens more-info |
| `timer` | Timers | tile: timer actions; tap opens more-info |
| `counter` | Counters | tile: counter actions; tap opens more-info |
| `update` | Updates | tile: update actions; tap opens more-info |
| `climate` | Climate | tile: target temperature; tap opens more-info. adds HVAC mode buttons only when the thermostat reports its modes |
| `media_player` | Media players | tile: media player playback, media player volume slider; tap opens more-info |
| `select` | Selects | tile: select options; tap opens more-info. up to 4 options show as buttons, more as HA's dropdown |
| `input_select` | Input selects | tile: select options; tap opens more-info. up to 4 options show as buttons, more as HA's dropdown |
| `number` | Numbers | tile: numeric input; tap opens more-info |
| `input_number` | Input numbers | tile: numeric input; tap opens more-info |
| `scene` | Scenes | tile; tap calls scene.turn_on |
| `script` | Scripts | tile; tap calls script.turn_on |
| `button` | Buttons | tile; tap calls button.press |
| `input_button` | Input buttons | tile; tap calls input_button.press |
| `alarm_control_panel` | Alarm panels | tile; tap opens more-info. plain tile: arming and disarming is sensitive (codes) |
| `sensor` | Sensors | sensor; tap opens more-info. numeric sensors (unit or numeric device class) become a graph card; battery and humidity in % become a gauge |
| anything else | - | tile; tap opens more-info |
<!-- domain-cards:end -->

### Pinning cards (`cards`)
Keys are a domain (`light`) or an entity id (`light.kitchen_lamp`); the entity pin wins over the domain pin, which wins over the
built-in default. A value is either a card type or a full card config where the literal `{entity}` is replaced by the entity id
(plain string substitution, nothing is evaluated). Max 40 pins, 2 KB each, depth 3. Built-in types must be known real card types
(`tile, thermostat, gauge, sensor, entity, button, entity-button, light, humidifier, media-control, alarm-panel,
weather-forecast, picture-entity, plant-status`, plus `glance, history-graph, statistics-graph, logbook, markdown, entities,
picture-glance` in object form); `custom:*` cards (Mushroom, Fluvy, ...) are accepted as is. A pinned custom card that is not
installed falls back to the default card and shows one "card type X not installed" chip per type.

```yaml
cards:
  climate: thermostat                      # shorthand: {type: thermostat, entity: <id>}
  light:                                   # Mushroom (or a Fluvy card: type: custom:fluvy-...)
    type: custom:mushroom-light-card
    entity: "{entity}"
    show_brightness_control: true
  sensor: gauge                            # shorthand for every sensor...
  light.kitchen_lamp: tile                 # ...and one entity override
exclude_domains: [update]
exclude_entities: [light.test_lamp]
```
The visual editor has a **Pinned cards** row list under **Advanced**.

### Chip mode and pinning (`chip`, `position`)

The card can be just a small chip that unfolds the search / Ask AI bar, optionally pinned to the bottom right of the
screen. This replaces wrapping the card in `mod-card` + an expander + a chips card.

```yaml
type: custom:generative-dash-card
mode: ask
results: dropdown
limit: 4
chip: true
position: bottom-right
close_after: 2
grid_options:
  columns: full
```

| Option | Default | Meaning |
|---|---|---|
| `chip` | `false` | Show only a round chip (search icon). A tap unfolds the bar and focuses the input; the chip becomes a close button. |
| `chip_label` | none | Text next to the icon (max 20 characters), for example `Ask`. Without it the chip is icon-only. |
| `close_after` | `2` | Minutes of inactivity before the bar folds again. `0` never. Typing, focus, pointer or key activity inside the card restarts the timer. |
| `position` | `inline` | `bottom-right` pins the card (fixed) above the navbar: 8px from the right and above the 56px navbar on phones, 16px/16px from 1100px wide. |
| `offset_bottom`, `offset_right` | unset | Pixel overrides (0..400) for the pinned layout, on every screen size. |

How it folds: the chip again, **Escape** (the first Escape closes an open dropdown, the next folds the bar and focuses
the chip), a tap **outside** the card (taps inside the card, its dropdown and HA's own more-info or confirm dialogs do
not count), or the idle timer. Folding closes the dropdown but keeps your query and the last answer, so unfolding picks
up where you left off. The bar stays mounted while folded.

When pinned, the card takes no space in the layout (one grid row), only the chip or the unfolded bar take taps, the bar
unfolds **upward** above the chip (320 to 560px wide, 380px from 1100px), and the results dropdown opens upward too,
flipping if there is no room. `position: bottom-right` also works without `chip` (the bar is always visible).
The `card-mod` wrapper is not needed. Caveat: `position: fixed` is relative to the screen unless an ancestor has a CSS
`transform`, `filter` or `contain`, which can happen in some custom layouts.

### Calendar queries (`calendar_card`)

A query with a calendar word (`calendar`, `schedule`, `agenda`, `events`, `appointments`) shows **one combined calendar card**
for your `calendar.*` entities instead of a tile per calendar. A period word picks the view:

| Query | View |
| --- | --- |
| `calendar today`, `tomorrow's agenda` | day (`dayGridDay`) |
| `schedule`, `calendar this week`, `weekly events` | week list (`listWeek`, the default) |
| `calendar this month`, `monthly calendar` | month grid (`dayGridMonth`) |

Words left over name the calendar: `alex calendar this month` shows only the calendar named Alex. A **calendar** chip
sits next to the result count; removing it searches the remaining words as plain text. In a calendar query "today" means the
calendar, never a history graph. The week list is the default because it fits the narrow popover; the month grid is tall.

By default the card is HA's built-in `calendar` card. To use another calendar card, set `calendar_card`. It receives the
calendar entity ids as `entities` unless you set your own:

```yaml
calendar_card: custom:atomic-calendar-revive          # a type: gets entities: [calendar.a, calendar.b, ...]
# or a full card config (your options are kept):
calendar_card:
  type: custom:atomic-calendar-revive
  maxDaysToShow: 7
```

If the custom card is not installed, the built-in calendar is shown with a warning chip. The per-domain `cards:` pins still
apply to single calendar tiles (for example in a plain `calendar` entity search with no period word, which this does not
change). Ask AI answers do not use this yet.

### Go to dashboards and views

Type or ask where to go and the card shows buttons that navigate inside Home Assistant (no page reload). Nothing is
configured or hard-coded: the places are read from HA when you start typing, then cached for 5 minutes.

- **Sidebar panels** (History, Logbook, Settings, your own panels) with the same names the sidebar shows.
- **Views of every dashboard you can read**, including subviews (per-room pages that a dashboard links to). Views hidden with
  `visible:` (or restricted to other users) are left out. A dashboard that cannot be read is skipped quietly.

| You type | Result |
| --- | --- |
| `go to living room`, `open the kitchen`, `take me to history`, `switch to guest room view` | Only the matching buttons. Words may be partial or slightly misspelt (`go to living`, `open bedrom`). |
| `living room` (just the name of a place) | The button above the normal entity results. |
| `living room lights`, `kitchen temperature` | Normal search; a longer query never becomes navigation. |
| `show me lights on` | Normal search (a verb alone is not enough; the words must match a place). |

In Ask AI a request like `take me to the kitchen` shows the buttons directly and does not call the model. A tap also folds
the chip and closes the results. Navigation only ever uses internal paths.

### Ask: Assist, Ask AI and search in one box

Without `assist_agent`, **Ask** is Ask AI (the planner that builds cards), as before. Set it and Ask becomes one box that sends each
request where it belongs; there is no extra button.

```yaml
assist_agent: conversation.home_assistant   # or: default (HA's preferred agent), or any conversation.* id
ask_route: auto                             # auto (default) | assist | ask
```

| You type | It goes to |
| --- | --- |
| `go to living room` | navigation buttons (checked first, against your real dashboards and views) |
| a command: `turn off the lamp`, `unlock the front door` | **Assist** |
| a question: `which lights are on`, `who is home`, `how many doors are unlocked` | **Assist** |
| the state of one device: `front door status`, `is the front door locked`, `is the garage open` | **the card itself**, from your entities: a sentence per device plus its card, no Assist or model call. When no device matches it asks Assist instead. |
| `show me the controls for the fan`, `dashboard for the garage` | **Ask AI** (builds cards) |
| a keyword: `lamp`, `low battery` | the offline **search** |
| `calendar today`, `temperature graph last 24h` | the offline search (it has the calendar and graph cards) |
| anything the classifier is not sure about (below 80% confidence) | the offline **search**, which can never act on anything |

Under the answer a small line says who answered ("Answered by Assist", "From your devices") with a one-tap **Try Ask AI instead** (or **Try Assist
instead**). That re-sends the same text and keeps the correction on this browser (`localStorage`
`generative-dash:route-feedback`, the last 100) as raw material for improving the corpus. With `ask_route` pinned the line stays but
there is no override.

- **Assist's reply** shows as text. Follow-ups reuse the conversation; the clear button starts a new one. Cards under it: for a command,
  the entities Assist acted on; for a question, only the entities its answer names ("which lights are on" shows those lights, not every
  light HA considered); none when the answer names none ("4", "yes").
- **Assist cannot help** (it does not understand, the request fails, or 30 s pass): in `auto` the card first tries your own devices
  ("Assist had no answer, so this comes from your devices"), then Ask AI ("Assist had no answer, so Ask AI answered"). Ask AI itself
  falls back to an offline search when no provider is reachable. Pinned to Assist, the failure is shown with a plain search of what
  you typed. (HA's built-in agent only understands fixed sentence patterns and only entities exposed to it, so it misses many everyday
  questions; an LLM-backed agent as `assist_agent` handles more.)
- **Commands run immediately**, as Assist normally does; Assist's own rules still apply (only entities you exposed to it). The
  exception is a command that probably touches a **lock, an alarm panel, or a garage / gate / door cover**: the card first shows who it
  would touch with **Run it** and **Cancel**. Assist has no dry run, so the devices are found by matching your words against the
  names of your locks, alarm panels and garage/gate/door covers, and it leans towards asking. Polite phrasing ("can you please unlock
  the front door") asks too, and so does a whole-home command ("lock up the house" lists your locks); questions never ask.
- Assist answers share Ask's recent-queries list.

#### The intent classifier

The router is a small Naive Bayes text classifier (`wink-naive-bayes-text-classifier`, about 3 KB) with six labels: navigate, command,
question, status, show, search. It runs in the browser on the text alone: no network and no model call, microseconds per request. Its features
are the words, the first word and first pair, word pairs, a length bucket, and a quick rule-based guess from the first word.

Trained at build time from `src/intent/corpus.json` (336 phrases, 56 per label) with polite wrappers ("can you ...", "... please") and single-letter typos
added to the training data only. Measured on data it had not seen: **92% in repeated 5-fold cross-validation, 90% on a 60-phrase hard set (polite wrappers,
look-alike phrasing), 100% on a 12-phrase typo set** (small, so noisy). It is at least 80% sure about 97% of requests, and 93% of those are
right; the rest go to the safe search. A test also checks that none of the evaluation phrases are in the corpus. The phrases were written
by hand for this house, so real use will differ. Tests fail if the numbers drop. To improve it, add phrases to the corpus and run
`npm run train:intent` (rewrites `src/intent/model.json`; a test checks the committed model matches the corpus).

### Show things from automations

An automation (or a script, or Developer Tools) can put something on the card by firing the `generative_dash_show` event. The card
unfolds its chip, shows it, and folds it again after `close_after` seconds. It needs no restart and no service: the card listens on
the connection the dashboard already has. A chip listens by default; a plain card needs `show_events: true`.

```yaml
automation:
  - alias: Doorbell
    triggers:
      - trigger: state
        entity_id: binary_sensor.doorbell
        to: "on"
    actions:
      - event: generative_dash_show
        event_data:
          title: Front door
          message: Someone is at the front door
          entities: [lock.front_door, camera.front_door]
          close_after: 60
```

| Field | What it does |
| --- | --- |
| `message` | A line of plain text (up to 300 characters). Templates work: `"{{ trigger.to_state.name }} is open"`. |
| `title` | A heading above it (up to 60). |
| `entities` | Entity ids to show as cards (up to 8): a list or a comma-separated string, or `entity_id`. Ids that do not exist are dropped. A tap acts on them as usual. |
| `status` | A phrase answered like Ask's status route: `"front door status"` shows each device's state and its cards. |
| `query` | A search to run: `"low battery"` shows the matching cards (up to 4). |
| `navigate` and `navigate_title` | A button to an internal path (`/lovelace-home/kitchen`); a tap goes there and folds the chip. |
| `close_after` | Seconds until it goes away by itself, 0 to 600; `0` keeps it until dismissed. Default 30. Touching the content stops the countdown. |
| `user` | Only for this person: a user name or id, or a list. Without it every open dashboard shows it. |

At least one of `message`, `entities`, `status`, `query` or `navigate` is needed; anything else in the payload is ignored.

```yaml
      # Garage left open: show the cover, so it can be closed from the card
      - event: generative_dash_show
        event_data:
          message: "The garage has been open for 10 minutes"
          entities: [cover.garage_door]
          close_after: 0
      # A person's own reminder
      - event: generative_dash_show
        event_data: { message: "Laundry is done", user: alex, close_after: 20 }
      # Let the card say the state itself
      - event: generative_dash_show
        event_data: { title: Night check, status: "front door status" }
```

Good to know: it only appears on dashboards that are open and visible (a sleeping phone shows it when it wakes), and only on views that
include the card (the Ask chip is on every view). Text is shown as plain text, never as HTML; paths must be internal; and the card only
**shows** things: nothing is changed unless someone taps a card. A newer event replaces an older one, and a message arriving while you are
using the bar replaces what was on screen (typing, the clear button, Escape or the x dismiss it). To try it, open Developer Tools,
Events, fire `generative_dash_show` with `{"message": "Hello", "entities": ["light.some_light"]}`.

### Result columns (`columns`)

Result cards (Search, Ask AI and `pinned_entities`) wrap to columns by the width of the card or popover:
**1 column** under 320px, **2 columns** up to 720px (every card-sized popover, so 4 results wrap to **2x2**), and
auto-fill (about 170px per card) when wider. Set `columns: 1..6` to force a fixed count whatever the width, for example
`columns: 2` for a 2x2 Ask chip. This is separate from `grid_options.columns`, which is the card's size in the sections
layout.

### Resizing
In sections views drag the card's handles to any size (the card declares `min_columns: 3`, `min_rows: 1` and no maximum); in masonry
and panel views it fills the space it gets. Omit `height` to fill the layout, or set a fixed pixel height. The layout can
also be set per card:

```yaml
grid_options: { columns: 12, rows: 4 }    # sections view
layout_options: { grid_columns: 4 }       # alias used by some HA versions
```
With no height the card is just the search bar (about 96 px) in dropdown mode and at least 320 px in Ask AI. The result grid uses
1 column below 320 px, 2 below 560 px and auto-fills above; the header compacts at small widths.

### Pinned static view (optional, advanced)
`preset: light|switch|climate|lock|sensor` pins the card to a fixed, non-search view built by the same per-domain builders
(no search box). `preset: ask` is the legacy spelling of `mode: ask` and still works.

```yaml
type: custom:generative-dash-card
preset: light
area: living room       # optional, fuzzy match against area names
group_by_area: true     # default true for light, false otherwise
columns: 2              # optional 1-6
limit: 20               # optional 1-100 (default 50)
entities: [light.a]     # optional, up to 50; exactly these
name: lamp              # optional fuzzy name filter
```

## Privacy
Your request and the entity summaries returned by the client tools are sent to the configured LLM provider
(OpenRouter or any OpenAI-compatible host). With oMLX (or another LAN endpoint) for both stages nothing leaves your LAN.
API keys are stored in the HA config entry and scrubbed from errors and logs.

## First load checklist (verify on first load)
- The card renders (not blank) in a dashboard and in the card picker. The shadow-DOM styling of MUI (colours, dialogs) has only been checked in jsdom, never visually in HA; neither has the `ha-form` visual editor, including its expandable "Advanced" section.
- `/generative_dash/generative-dash-card.js` returns 200 with a JavaScript content-type.
- `/api/generative_dash/plan` returns 200 from the browser (logged in) for a simple message (Ask AI only).
- Options changes reload the integration (uses `OptionsFlowWithReload` when available, else an update listener).

## Troubleshooting
- Card looks old after an update (no chip, old layout): the browser cached the bundle (its URL stays `?v=<version>`). Hard refresh (Cmd/Ctrl+Shift+R) on each device, or bump the integration version and restart HA.
- Card not found: bundle missing; check the log for the warning, then download the integration again.
- 503 `not configured`: integration not set up or failed to load (Ask AI only).
- Render shows "Render failed": see the cause on the dashboard and the HA log (`custom_components.generative_dash`).
- 429: more than 10 requests in 10 seconds.
- Plan returns `{"calls":[]}`: the model output was unusable and no keyword hint matched; rephrase.
