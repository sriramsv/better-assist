# Homelab GenUI (Home Assistant custom component)

A sidebar panel named **GenUI** that plans which Home Assistant data to fetch, then renders a dashboard with an LLM.
The backend (plan and render endpoints) runs inside Home Assistant; no separate server is needed.

> **Untested in a real Home Assistant.** The author could only test the pure Python logic with fakes
> (`pytest`). The HA glue (`__init__.py`, `config_flow.py`, `views.py`, panel registration) has never run in HA.

## Install
1. Copy `custom_components/homelab_genui/` into `<config>/custom_components/` (or add this repo to HACS as a custom repository).
2. Restart Home Assistant.
3. Settings > Devices & services > Add integration > **Homelab GenUI**.
4. Choose plan/render providers, base URLs, models and API keys (defaults: OpenRouter for planning, oMLX on the LAN for rendering). Sidebar title and "admin only" are in the options.

## The panel
The integration registers a sidebar panel named **GenUI** (url `/homelab-genui`). The JS bundle is a custom element
`homelab-genui-panel` receiving the standard panel properties `hass`, `narrow`, `route`, `panel`. It is built from
`src/panel/` and committed at `custom_components/homelab_genui/frontend/homelab-genui-panel.js` (single ES module,
about 1.0 MB raw / 270 KB gzip); if missing, a warning is logged and the integration still runs (the panel is empty).
HA loads it as a module via `panel_custom` (`module_url` = `/homelab_genui/homelab-genui-panel.js?v=<version>`), the
element renders in an open shadow root with its own emotion style cache, MUI portals (dialogs, menus) stay inside it,
and the theme follows `hass.themes.darkMode` plus HA's CSS variables (`--primary-color`, `--card-background-color`, ...).
Rebuild after any change under `src/`: `npm run build:panel` (prints raw and gzip size). In narrow mode the panel shows a
menu button that fires `hass-toggle-menu` so HA's own sidebar opens. The Node-only features (data-source list, render
model select, server audit log) are replaced by a "Home Assistant: connected" chip and a session-only list of the
writes performed from this panel. The panel calls, with `hass.fetchWithAuth(hass.hassUrl(path))`:
- `POST /api/homelab_genui/plan` `{"message"}` -> `{"calls":[...]}` (tools: `search_entities`, `get_entity`, `list_areas`)
- `POST /api/homelab_genui/render` `{"message","results":[...]}` -> streamed openui-lang text

Try the panel without HA: `npm run dev:panel` serves `/dev/panel.html` with a fake `hass` (see the root README).

Both require HA authentication. Limits: 256 KB body (413), JSON only (415), 10 requests per 10 s per user (429), unknown tools 400. Errors are JSON `{"error": "..."}`.

## The dashboard card
The same bundle also defines the Lovelace custom card `custom:homelab-genui-card`: a compact, fixed-height variant of the
app (optional title row, scrollable output, suggestion chips, composer, a "New" button; no drawer or history). It uses the
same host mode, write policy and confirm dialog as the panel. No manual Lovelace resource is needed: the integration calls
`frontend.add_extra_js_url` for `/homelab_genui/homelab-genui-panel.js?v=<version>`, so the card is defined on every
dashboard page and listed in the card picker. Python changes need a full HA restart (not a reload); HA has no API to remove
an extra JS url, so unloading the integration leaves it registered (harmless: the bundle never defines an element twice).

```yaml
type: custom:homelab-genui-card
title: GenUI            # optional, max 60 chars
height: 520             # optional, 240-1200 px, default 520
suggestions:            # optional, up to 6 strings of max 80 chars (default: four built-in examples)
  - which lights are on?
  - what is unavailable?
```
Invalid options throw a config error in the card editor/dashboard. In sections views the card takes 12 columns.

### Preset cards (offline)
`preset: light|switch|climate|lock|sensor` turns the card into a fixed-purpose card that is rendered from the entities
already in the browser (`hass.states`). **Preset cards need no integration backend, no LLM and no network; the integration
only serves the JS.** They go through the same renderer, component library, write policy and confirm dialog as the chat
card (locks ask before locking/unlocking). `preset: ask` (the default) is the chat card above. No composer is shown in
preset mode; the card height is automatic unless `height` is set.

```yaml
type: custom:homelab-genui-card
preset: light
title: Lights
area: living room       # optional, fuzzy match against area names
group_by_area: true     # default true for light, false otherwise
```
```yaml
type: custom:homelab-genui-card
preset: climate
entities: [climate.hall, climate.bedroom]   # optional, up to 50; exactly these
```
```yaml
type: custom:homelab-genui-card
preset: sensor
name: battery           # optional fuzzy name filter, max 80 chars
columns: 3              # optional 1-6 (default auto)
limit: 20               # optional 1-100 (default 50)
```
| preset | shows |
|---|---|
| `light` | a Room per area with LightCards (switch, brightness slider) |
| `switch` | `switch` and `input_boolean` as toggles |
| `climate` | per thermostat: current temperature, target slider (`climate.set_temperature`), mode select (`climate.set_hvac_mode`) |
| `lock` | per lock: state tile and a Lock/Unlock button (confirmed) |
| `sensor` | gauges for battery/humidity, KPI cards (value + unit) for the rest, ordered by device class (or area with `group_by_area`) |

Only entities that exist in Home Assistant are shown; an empty result says "No lights match". Output is deterministic
(sorted by name). A visual editor (`ha-form`: preset, title, area, entities, name, group by area, columns, limit, height)
opens from the card picker; YAML works too.

## Privacy
Your request and the entity summaries returned by the client tools are sent to the configured LLM provider
(OpenRouter or any OpenAI-compatible host). With oMLX (or another LAN endpoint) for both stages nothing leaves your LAN.
API keys are stored in the HA config entry and scrubbed from errors and logs.

## First load checklist (verify on first load)
- The **GenUI** panel appears in the sidebar and renders (not blank). The shadow-DOM styling of MUI (colours, dialogs, drawer) has only been checked in jsdom, never visually in HA. The `panel_custom.async_register_panel` keyword arguments
  (`webcomponent_name`, `frontend_url_path`, `module_url`, `sidebar_title`, `sidebar_icon`, `require_admin`, `config`)
  are unverified; they live in one function, `_register_panel` in `__init__.py`.
- `/api/homelab_genui/plan` returns 200 from the browser (logged in) for a simple message.
- `/homelab_genui/homelab-genui-panel.js` returns 200 with a JavaScript content-type.
- Options changes reload the integration (uses `OptionsFlowWithReload` when available, else an update listener).

## Troubleshooting
- Empty panel: bundle missing; check the log for the warning, then run `npm run build:panel`.
- 503 `not configured`: integration not set up or failed to load.
- Render shows "Render failed": see the cause on the dashboard and the HA log (`custom_components.homelab_genui`).
- 429: more than 10 requests in 10 seconds.
- Plan returns `{"calls":[]}`: the model output was unusable and no keyword hint matched; rephrase.
