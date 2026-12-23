# Dynamic Assist reference

[Back to the README](../README.md)

## Search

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
numeric sensors; pictures for cameras and images; the weather forecast; to-do lists; editable rows for texts, dates and times; plain tiles with more-info for everything else), in a responsive grid grouped by area. Taps, holds, sliders and
more-info dialogs behave exactly as on a normal dashboard and respect the logged-in user's permissions; this card does not call
services for them. Results open in a **dropdown** under the search bar (Escape, outside click or clearing closes it;
ArrowDown moves into the results); set `results: inline` to show them inside the card. Graph words (`graph`, `chart`, `trend`,
`history`, `last 48h`, `3 days`, `last week`) add one combined `history-graph` card for the matching numeric sensors
(`temperature graph`, `power last 24h`).

## Layout

The **search / Ask AI bar is always the top element** of the card (a `title`, when set, sits above it in HA's card-header style; with no `title` the bar is the first thing you see). The bar is one input with a compact **Search | Ask AI** toggle next to it. Under the bar is the **body**: your pinned content (`preset:` static view and/or `pinned_entities:`, up to 24 entities as native HA cards), always visible, scrolling on its own and filling the card when it is stretched. With nothing pinned the card is just the bar.

**Ranking.** Every word must match: in the name, the kind of device ("lamp" is a light), its state, or its room and entity id, which
count for less. The last kind named is what you want, so `kitchen light timer` finds the timer, not the lights. Results of that kind
come first, then full-name matches, then controls before sensors and settings, then the closest name. Words of 4 letters or more may
have a typo. The query is read as written, then without filler words, then without the state (`garage door open` while it is closed).
`tests/golden.cjs` scores this on sample queries for your own home; the queries and device list stay in a file git ignores.

## Ask AI

Switch the toggle to **Ask AI**, type a request and press Enter (or the send icon). The answer opens in the **same dropdown as Search**: a popover under the bar (inside the shadow root, fixed position, bar width, max 70vh with its own scroll, Escape or an outside click closes it, `aria-live` status for loading and errors). It shows suggestion chips on focus when the input is empty, the matching cards at once with a spinner above them, then the answer in its place; errors show inline in the popover. Closing keeps the last answer: focus the input to reopen it; a new request replaces it. The clear (x) button inside the input empties the input and the answer. Native cards in the answer stay interactive; only a more-info dialog closes the popover. `results: inline` renders results under the bar inside the card body instead, for both modes. The card calls, with
`hass.fetchWithAuth(hass.hassUrl(path))`:
- `POST /api/dynamic_assist/plan` `{"message","devices":[...],"now"}` -> `{"calls":[{"tool":"show_cards","args":{"answer","entity_ids"}}],"degraded":false,"unavailable":false}`. Without `devices` (used by `ask_render: model`) it returns searches instead (tools: `search_entities`, `get_entity`, `list_areas`). `degraded: true` means the model failed or gave no usable answer; `unavailable: true` means there was no model to ask. The endpoint never errors to the browser for LLM failures or timeouts.
- `POST /api/dynamic_assist/render` `{"message","results":[...]}` -> streamed openui-lang text

**Ask AI is one model call by default** (`ask_render: direct`). The card sends your request with a list of devices, one line each: `entity_id | name | room | kind | state`. That is at most 60 devices, never hidden ones: about half are the closest matches to your words, the rest are main devices of every kind (lights, doors, climate, media, people, timers, scripts, presence, temperature...). A short list keeps the model fast; a question about more than 60 matching devices sees only part of them. The model must reply with one JSON object: the answer in one or two sentences and the entity ids to show, best first, at most 12. Entity ids that were not in the list are dropped. The card shows the sentence and builds a real card for each id. The prompt is `ANSWER_SYSTEM` in `answer.py`. No tools are sent, because agents that have their own lose a step on them. A reply in words also works: the card shows it with the devices it names. `ask_render: model` keeps the older plan + render calls.

**While it waits** the card already shows the matches it found, with a spinner above them. They stay when the answer arrives, unless the AI picked other devices. If the AI is not reachable or gives no usable answer, they stay too, with the caption "AI planning unavailable, showing search results".

**Thinking is off for local models.** Calls to a local endpoint (private/LAN URL) send `chat_template_kwargs: {"enable_thinking": false}`, which turns a 2-15 s reasoning reply into about 0.5 s. If the provider answers HTTP 400/422 to that extra field, the call is retried once without it and the integration remembers (in memory, per endpoint) not to send it again until restart. Cloud endpoints and render calls never get it. The timeout is 45 s for local endpoints and 90 s for cloud.

**Ask AI shows only the cards**: no dashboard title, room headings or summary tiles (KpiCard, gauges, grids), controllable entities first, then status ones. Set `show_headings: true` to keep the title, headings and summaries. `control_first: true` (default) orders Search and Ask AI results in four tiers: 0 devices you operate (light, switch, cover, lock, climate, media_player, fan, camera, scene...), 1 status (sensor, binary_sensor, person...), 2 helpers and plumbing (input_*, number, select, script, automation, timer...), 3 anything `unavailable` or `unknown` (always last, unless the query asks for those states). A query that names a plumbing domain ("automations", "scripts", "helpers", "settings", "timers") lifts it to tier 0 for that query. Asking for "scenes" also lifts scripts, because many houses build their scenes as scripts ("Living Room: Day Scene"). `false` restores pure relevance order but keeps the unavailable demotion.

**Hidden entities.** Entities with an entity category (config, diagnostic) or hidden in the registry are left out of Search and Ask AI results, before ranking and before the limit. Words like `diagnostic`, `config`, `hidden` or `all entities` in the query bring them back for that query; `include_hidden: true` brings them back always.

**Ask AI needs a model** behind the chosen assistant (see "AI model"); if the call
fails the card shows "Could not reach Home Assistant" or the error inline. Both endpoints require HA authentication. Limits:
256 KB body (413), JSON only (415), 10 requests per 10 s per user (429), unknown tools 400. Errors are JSON `{"error": "..."}`.
The last mode is remembered per card in `sessionStorage` (keys prefixed `dynamic-assist:`).

## AI model

The integration has one setting: the **Assistant** (an Assist pipeline), under Settings > Devices & services > Dynamic Assist >
Configure. The default is your preferred one. On each request it finds the config entry behind that assistant's conversation agent and
calls that model directly. A change to the setting or the assistant applies to the next question. If the chosen assistant is deleted,
requests fail with an error instead of moving to another one.

**Supported agents.** Conversation agents of `llama_cpp` (any OpenAI-compatible server at its URL), `open_router`,
`openai_conversation` and `ollama` (through its `/v1` API). The entry must be loaded and have a key or a local (private/LAN/loopback)
URL. The model's name comes from the agent; its own prompt and exposed-entities setting are not used for this call.

**Other agents**, including the built-in one: there is no direct call. Questions go to the agent as a normal Assist request and its reply
is shown as text.

**Privacy.** The endpoint and key are used server-side only and are never sent to the browser. `GET /api/dynamic_assist/providers`
(authenticated) returns `{"ai": {"source", "title", "model", "local"}}`, or `{"ai": null}` when no model can be called directly.

## Card options

```yaml
type: custom:dynamic-assist-card
title: Search            # optional, max 60 chars
mode: search             # optional: search (default) | ask
domains: [light, switch] # optional, up to 12; restricts what search can return
query: lights on         # optional, max 80 chars; runs on load
limit: 24                # optional, 1-100, default 24 results before "Show more"
height: 520              # optional, 120-2000 px; omit to fill whatever the layout gives the card
results: dropdown        # optional: dropdown (default) | inline (both modes)
popup_size: normal       # optional: normal (default) | large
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
| `type` | string | - | `custom:dynamic-assist-card` | Required by HA. |
| `mode` | string | `search` | `search`, `ask` | Interface the card opens in. The Search / Ask AI toggle switches it at any time. |
| `results` | string | `dropdown` | `dropdown`, `inline` | Results float under the bar, or render inside the card. Both modes. |
| `popup_size` | string | `normal` | `normal`, `large` | How big the `dropdown` popup is. `normal`: the width of the bar, 320 to 560px, up to 70% of the screen height. `large`: up to 1000px wide and nearly the full height, so more cards fit side by side. |
| `limit` | integer | 24 (50 with `preset`) | 1-100 | Results shown before "Show more". |
| `domains` | list | all | up to 12 | Restricts what search can return to these domains. |
| `exclude_domains` | list | none | up to 12 | Never show these domains. |
| `exclude_entities` | list | none | up to 200 | Never show these entities. |
| `query` | string | none | max 80 chars | Search that runs on load. |
| `suggestions` | list | lights on, unavailable, low battery, doors open, temperature | up to 6, max 80 chars each | Chips shown before you type, until you have recent queries (see `recent_queries`). |
| `assist_agent` | string | `default` with `mode: ask`, else none | `default`, or a `conversation.*` agent id | Where **Ask** sends commands and what the AI could not answer. `default` is the assistant from the integration's settings. See "Ask: Assist, Ask AI and search in one box". |
| `show_events` | boolean | `true` for a chip, else `false` | | Show what automations send as `dynamic_assist_show` events. See "Show things from automations". |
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

The AI model is not a card option; it comes from the assistant in the integration's settings. See "AI model".

Invalid options throw a config error. A visual editor (`ha-form`) offers mode,
domains, query, limit, title and height, with the pinned view, `pinned_entities` and the toggles under an expandable **Advanced** section, plus a **Domain cards** section (below the form) listing every domain in your HA with its entity count, the default card, a card-type override (written to `cards`) and a Reset button; overridden domains are marked and sorted first.

## Default card per domain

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
| `siren` | Sirens | tile; tap toggles. switching asks for confirmation |
| `remote` | Remotes | tile; tap toggles |
| `camera`, `image` | Cameras, Images | picture-entity; tap opens more-info |
| `weather` | Weather | weather-forecast (daily); tap opens more-info |
| `todo` | To-do lists | todo-list |
| `text`, `input_text`, `date`, `time`, `datetime`, `input_datetime` | Texts, Dates, Times | entities; a row you can edit |
| anything else | - | tile; tap opens more-info |

## Pinning cards

Keys are a domain (`light`) or an entity id (`light.kitchen_lamp`); the entity pin wins over the domain pin, which wins over the
built-in default. A value is either a card type or a full card config where the literal `{entity}` is replaced by the entity id
(plain string substitution, nothing is evaluated). Max 40 pins, 2 KB each, depth 3. Built-in types must be known real card types
(`tile, thermostat, gauge, sensor, entity, button, entity-button, light, humidifier, media-control, alarm-panel,
weather-forecast, picture-entity, todo-list, plant-status`, plus `glance, history-graph, statistics-graph, logbook, markdown, entities,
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

## Chip mode and pinning

The card can be just a small chip that unfolds the search / Ask AI bar, optionally pinned to the bottom right of the
screen. This replaces wrapping the card in `mod-card` + an expander + a chips card.

```yaml
type: custom:dynamic-assist-card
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

## Calendar queries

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

## Go to dashboards and views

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

## Ask: Assist, Ask AI and search in one box

**Ask** is one box that sends each request where it belongs; there is no extra button. A card in `mode: search` needs `assist_agent`
for this; without it, its Ask toggle is only Ask AI.

```yaml
assist_agent: default   # the assistant from the settings (default), or any conversation.* id
ask_route: auto         # auto (default) | assist | ask
```

| You type | It goes to |
| --- | --- |
| `go to living room` | navigation buttons (checked first, against your real dashboards and views) |
| a command: `turn off the lamp`, `unlock the front door` | **Assist** |
| what is in a state now: `which lights are on`, `any doors open`, `are all the doors locked`, `who is home`, `how warm is the bedroom` | **the card itself**, when it understands every word, no Assist or model call |
| any other question: `why are the lights on`, `which lights are not on` | **Ask AI**; **Assist** when the assistant has no model the card can ask directly |
| the state of one device: `front door status`, `is the front door locked`, `is the garage open` | **the card itself**, from your entities: a sentence plus its card, no Assist or model call. When it is not clear which device, **Ask AI**. |
| the past: `when did the garage last open`, `how long has the back door been unlocked` | **the card itself**, from Home Assistant's history (see below) |
| a timer: `running timers`, `how long is left on the kitchen timer` | **the card itself**, with the time left |
| one named device: `desk lamp`, `kitchen night scene`, `show me the controls for the fan` | the offline **search**: its card at full width |
| anything else: `kitchen lights`, `low battery`, `couch lamp` | **Ask AI**, with the offline matches shown at once |
| `calendar today`, `temperature graph last 24h` | the offline search (it has the calendar and graph cards) |
| nothing matches and there is no model to ask | **Assist**, and its reply is shown (see below) |

Under the answer a small line says who answered ("Answered by Assist", "From your devices") with a one-tap **Try Ask AI instead** (or **Try Assist
instead**). That re-sends the same text and keeps the correction on this browser (`localStorage`
`dynamic-assist:route-feedback`, the last 100) as raw material for improving the corpus. With `ask_route` pinned the line stays but
there is no override.

- **Assist's reply** shows as text. Follow-ups reuse the conversation; the clear button starts a new one. Cards under it: for a command,
  the entities Assist acted on; for a question, only the entities its answer names ("which lights are on" shows those lights, not every
  light HA considered); none when the answer names none ("4", "yes").
- **Assist cannot help** (it does not understand, the request fails, or 60 s pass): in `auto` the card first tries your own devices
  ("Assist had no answer, so this comes from your devices"), then Ask AI ("Assist had no answer, so Ask AI answered"). Ask AI itself
  falls back to an offline search when no provider is reachable. Pinned to Assist, the failure is shown with a plain search of what
  you typed. (HA's built-in agent only understands fixed sentence patterns and only entities exposed to it, so it misses many everyday
  questions; an LLM-backed agent as `assist_agent` handles more.)
- **History questions** (in `auto`) start with `when did/was`, `what time did`, `last time`, `how long ago` or `how long has`, and name a
  device and one of: opened, closed, locked, unlocked, armed, disarmed, turned on, turned off, arrived home, left home, changed. The card
  reads the last day, then the last 31 days; it can only go back as far as your recorder keeps history (10 days by default). Restarts are
  not counted as changes. With no single match it answers for the best 3; more than 6 possible devices, or a failed read, goes to Assist.
- **While you type**, Ask shows the same live matches as Search, found in the browser. Enter sends the request.
- **Calls per request**: typing makes none. Pressing Enter makes at most one Ask AI call (two with `ask_render: model`) and one Assist
  call, and many requests need neither. An unusable model reply is not retried, and the question is not sent to the same AI again through Assist; the matching cards stay.
- **Turn the AI off for a card** with `ask_route: assist`, or use Search mode, which never calls it.
- **No answer** (in `auto`): when there is no model to ask directly and no card, the request goes to Assist and its
  reply is shown, even when that reply is that it did not understand. Assist is asked once per request, and never after you chose
  **Try Ask AI instead** yourself. In Search mode the same happens when you press Enter on a search with no results (typing alone never
  sends anything); the card then switches to Ask.
- **Commands run immediately**, as Assist normally does; Assist's own rules still apply (only entities you exposed to it). The
  exception is a command that probably touches a **lock, an alarm panel, or a garage / gate / door cover**: the card first shows who it
  would touch with **Run it** and **Cancel**. Assist has no dry run, so the devices are found by matching your words against the
  names of your locks, alarm panels and garage/gate/door covers, and it leans towards asking. Polite phrasing ("can you please unlock
  the front door") asks too, and so does a whole-home command ("lock up the house" lists your locks); questions never ask.
- Assist answers share Ask's recent-queries list.

The router is a small text classifier that runs in the browser: no network and no model call. It is at least 80% sure about most requests; anything below that is treated as a question for Ask AI, unless it names one device. Its training phrases are in English and were written for one home, so expect misses.

## Voice

In Ask, the mic button records a question and the answer is read aloud. Typed questions stay silent.

- It uses the assistant from the integration's settings (see "AI model"): its speech-to-text and its text-to-speech. In between,
  the text goes through Ask as if you typed it, so locks, alarms and garage doors still ask first.
- Recording ends when you stop talking, or when you tap the button again. Tap it while it speaks to stop.
- The mic needs `https` (or `localhost`) and permission in the browser or app. Without `https` the button is not shown.
- Nothing is recorded until you tap the button, and the microphone is released when the recording ends.

## Show things from automations

An automation (or a script, or Developer Tools) can put something on the card by firing the `dynamic_assist_show` event. The card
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
      - event: dynamic_assist_show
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
      - event: dynamic_assist_show
        event_data:
          message: "The garage has been open for 10 minutes"
          entities: [cover.garage_door]
          close_after: 0
      # A person's own reminder
      - event: dynamic_assist_show
        event_data: { message: "Laundry is done", user: alex, close_after: 20 }
      # Let the card say the state itself
      - event: dynamic_assist_show
        event_data: { title: Night check, status: "front door status" }
```

Good to know: it only appears on dashboards that are open and visible (a sleeping phone shows it when it wakes), and only on views that
include the card (the Ask chip is on every view). Text is shown as plain text, never as HTML; paths must be internal; and the card only
**shows** things: nothing is changed unless someone taps a card. A newer event replaces an older one, and a message arriving while you are
using the bar replaces what was on screen (typing, the clear button, Escape or the x dismiss it). To try it, open Developer Tools,
Events, fire `dynamic_assist_show` with `{"message": "Hello", "entities": ["light.some_light"]}`.

## One clear match

Results are ranked by how much of a device's name you typed: `desk lamp` is 100% of "Desk lamp" and 67% of "Desk lamp battery". When exactly
one device is a full match, only its card is shown and **Show more** brings back the rest. This applies to Search, Ask AI (with
`ask_render: direct`), device status and history answers. A room (`bedroom`), a category or plural (`temperature`, `bedroom lights`), a
partial name, or two devices with the same name still show the list. Controls are still listed before sensors.

## Result columns

Result cards (Search, Ask AI and `pinned_entities`) wrap to columns by the width of the card or popover:
**1 column** under 320px, **2 columns** up to 720px (every card-sized popover, so 4 results wrap to **2x2**), and
auto-fill (about 170px per card) when wider. Set `columns: 1..6` to force a fixed count whatever the width, for example
`columns: 2` for a 2x2 Ask chip. A single result always uses the full width. This is separate from `grid_options.columns`, which is the card's size in the sections
layout.

## Resizing

In sections views drag the card's handles to any size (the card declares `min_columns: 3`, `min_rows: 1` and no maximum); in masonry
and panel views it fills the space it gets. Omit `height` to fill the layout, or set a fixed pixel height. The layout can
also be set per card:

```yaml
grid_options: { columns: 12, rows: 4 }    # sections view
layout_options: { grid_columns: 4 }       # alias used by some HA versions
```
With no height the card is just the search bar (about 96 px) in dropdown mode and at least 320 px in Ask AI. The result grid uses
1 column below 320 px, 2 below 560 px and auto-fills above; the header compacts at small widths.

## Pinned static view

`preset: light|switch|climate|lock|sensor` pins the card to a fixed, non-search view built by the same per-domain builders
(no search box). `preset: ask` is the legacy spelling of `mode: ask` and still works.

```yaml
type: custom:dynamic-assist-card
preset: light
area: living room       # optional, fuzzy match against area names
group_by_area: true     # default true for light, false otherwise
columns: 2              # optional 1-6
limit: 20               # optional 1-100 (default 50)
entities: [light.a]     # optional, up to 50; exactly these
name: lamp              # optional fuzzy name filter
```
