// Drives the shipped card in a DOM. Run (jsdom is not a dependency of this repo):
//   npm i --prefix /tmp/gd jsdom && NODE_PATH=/tmp/gd/node_modules node --test tests/card.test.cjs
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { JSDOM } = require("jsdom");

const BUNDLE = readFileSync(join(__dirname, "../custom_components/dynamic_assist/frontend/dynamic-assist-card.js"), "utf8");
const UNKNOWN = "Sorry, I could not understand that";
const entity = (entity_id, state, friendly_name, more = {}) => ({ entity_id, state, attributes: { friendly_name, ...more }, last_changed: "", last_updated: "", context: {} });
const HOME = [entity("light.desk", "on", "Desk lamp"), entity("lock.front_door", "locked", "Front door")];
const speech = (type, text) => ({ response: { response_type: type, speech: { plain: { speech: text } }, data: {} }, conversation_id: "c1" });

// The pipeline's own agent: replies to a text the way assist_pipeline/run does.
const pipelineReply = (log, reply) => async (send, { start_stage, input, pipeline }) => {
	log.pipelines.push(pipeline);
	assert.equal(start_stage, "intent");
	log.assist.push(input.text);
	for (const event of [{ type: "run-start", data: {} }, { type: "intent-end", data: { intent_output: reply } }, { type: "run-end" }]) setTimeout(() => send(event));
	return () => {};
};

const showCards = (answer, entity_ids) => ({ tool: "show_cards", args: { answer, entity_ids } });

async function until(check, what, ms = 4000) {
	for (const end = Date.now() + ms; Date.now() < end; await new Promise((r) => setTimeout(r, 20))) if (check()) return;
	assert.fail(`timed out waiting for ${what}`);
}

async function open(t, { config = {}, reply = speech("query_answer", "It is a fine day"), calls = [], states = HOME, history, native = false, failed = false, thinking, voice, pipeline = null } = {}) {
	const dom = new JSDOM("<!doctype html><body></body>", { url: "http://ha.test/", runScripts: "outside-only", pretendToBeVisual: true });
	const { window } = dom;
	t.after(() => window.close());
	const log = { assist: [], pipelines: [], agents: [], plan: [], sent: [], history: [], configs: [] };
	log.ask = pipelineReply(log, reply);
	window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
	window.ResizeObserver = class {
		constructor(callback) { this.callback = callback; }
		observe() { this.callback([{ contentRect: { width: 500 } }]); }
		unobserve() {}
		disconnect() {}
	};
	if (native) window.loadCardHelpers = async () => ({ createCardElement: (config) => (log.configs.push(config), window.document.createElement("div")) });
	Object.assign(window, { fetch: async () => assert.fail("unexpected fetch"), TextDecoder, TextEncoder, Response, structuredClone });
	voice?.(window, log);
	window.eval(BUNDLE);
	const card = window.document.createElement("dynamic-assist-card");
	card.setConfig({ type: "custom:dynamic-assist-card", mode: "ask", assist_agent: "default", ...config });
	card.hass = {
		states: Object.fromEntries(states.map((e) => [e.entity_id, e])),
		entities: Object.fromEntries(states.map(({ entity_id }) => [entity_id, { entity_id, area_id: entity_id.includes("bedroom") ? "bedroom" : null }])),
		devices: {}, areas: { bedroom: { area_id: "bedroom", name: "Bedroom" } }, floors: {}, panels: {}, services: {}, language: "en", locale: { language: "en" },
		themes: { darkMode: false }, user: { id: "u", name: "u" }, config: {}, localize: () => "",
		callWS: async (msg) => (msg.type === "history/history_during_period" ? (log.history.push(msg), history(msg)) : msg.type === "dynamic_assist/pipeline" ? { pipeline } : []), callService: async () => ({}),
		connection: { subscribeEvents: async () => () => {}, sendMessagePromise: async () => [], subscribeMessage: log.ask, ...log.connection },
		callApi: async (_m, _p, body) => (log.assist.push(body.text), log.agents.push(body.agent_id), reply),
		fetchWithAuth: async (_u, init) => {
			const body = JSON.parse(init.body);
			log.sent.push(body), log.plan.push(body.message);
			await thinking;
			const degraded = failed || calls.length === 0;
			return new Response(JSON.stringify({ calls, degraded, unavailable: degraded && !failed }));
		},
	};
	window.document.body.append(card);
	const root = () => card.shadowRoot;
	await until(() => root().querySelector("input"), "the search box");
	return {
		log,
		text: () => root().textContent,
		cards: () => {
			const copy = window.document.createElement("div");
			copy.innerHTML = root().querySelector("#app").innerHTML;
			copy.querySelectorAll(".MuiChip-root").forEach((chip) => chip.remove()); // filter chips repeat room names
			return copy.textContent;
		},
		route: () => root().querySelector("[data-route]")?.getAttribute("data-route"),
		click: (selector) => root().querySelector(selector).click(),
		has: (selector, inApp = true) => root().querySelector(inApp ? `#app ${selector}` : selector) !== null,
		popup: () => {
			const popper = root().querySelector(".MuiPopper-root");
			return { popper: popper.style, panel: window.getComputedStyle(popper.querySelector(".MuiPaper-root")) };
		},
		columns: () => root().querySelector("[data-columns]")?.getAttribute("data-columns"),
		clickText: (label) => [...root().querySelectorAll("button")].find((b) => b.textContent === label).click(),
		type(value) {
			const input = root().querySelector("input");
			Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(input, value);
			input.dispatchEvent(new window.Event("input", { bubbles: true }));
		},
		submit(value) {
			this.type(value);
			setTimeout(() => root().querySelector("form").dispatchEvent(new window.Event("submit", { bubbles: true, cancelable: true })), 30);
		},
	};
}

test("a search with a match shows it and does not call Assist", async (t) => {
	const card = await open(t);
	card.submit("lamp");
	await until(() => card.route() === "search", "the search route");
	await new Promise((r) => setTimeout(r, 200));
	assert.deepEqual(card.log.assist, []);
	assert.match(card.text(), /1 result/);
});

test("a search without a match shows the Assist answer", async (t) => {
	const card = await open(t);
	card.submit("zzqx");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.deepEqual(card.log.assist, ["zzqx"]);
});

test("Ask AI without a match shows the Assist answer", async (t) => {
	const card = await open(t);
	card.submit("show me the controls for the zzqx");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.equal(card.log.plan.length, 1);
	assert.equal(card.log.assist.length, 1);
});

test("when nothing can answer, Assist's own reply is shown and each is asked once", async (t) => {
	const card = await open(t, { reply: speech("error", UNKNOWN) });
	card.submit("which zzqx is on");
	await until(() => card.log.plan.length === 1 && card.text().includes(UNKNOWN), "the Assist reply");
	await new Promise((r) => setTimeout(r, 300));
	assert.deepEqual([card.log.assist.length, card.log.plan.length], [1, 1]);
	assert.ok(card.text().includes(UNKNOWN));
});

test("a search without a match costs one Assist and one Ask AI call at most", async (t) => {
	const card = await open(t, { reply: speech("error", UNKNOWN) });
	card.submit("zzqx");
	await until(() => card.log.plan.length === 1 && card.text().includes(UNKNOWN), "the Assist reply");
	await new Promise((r) => setTimeout(r, 300));
	assert.deepEqual([card.log.assist.length, card.log.plan.length], [1, 1]);
});

test("choosing Ask AI by hand never sends the command to Assist again", async (t) => {
	const card = await open(t, { reply: speech("action_done", "Done it") });
	card.submit("turn off the zzqx");
	await until(() => card.text().includes("Done it"), "the Assist answer");
	card.click("[data-route-switch=ask]");
	await until(() => card.log.plan.length === 1, "the plan call");
	await new Promise((r) => setTimeout(r, 300));
	assert.equal(card.log.assist.length, 1);
	assert.equal(card.route(), "ask");
});

test("Enter on an empty search result asks Assist in search mode", async (t) => {
	const card = await open(t, { config: { mode: "search" } });
	card.submit("zzqx");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.equal(card.log.assist.length, 1);
});

test("Ask uses the pipeline's agent unless the card names one", async (t) => {
	for (const [assist_agent, agents] of [[undefined, []], ["default", []], ["conversation.other", ["conversation.other"]]]) {
		const card = await open(t, { config: { assist_agent }, reply: speech("action_done", "Done it") });
		card.submit("turn off the zzqx");
		await until(() => card.text().includes("Done it"), "the Assist answer");
		assert.deepEqual([card.log.assist, card.log.agents], [["turn off the zzqx"], agents]);
	}
});

test("the assistant chosen in the settings is used for commands, listening and speaking", async (t) => {
	for (const pipeline of [null, "01abc"]) {
		const card = await open(t, { pipeline, reply: speech("action_done", "Done it"), voice: voicePipeline({ heard: "turn off the zzqx" }) });
		card.click("[data-voice]");
		await until(() => card.log.said.length === 1, "the spoken reply");
		const want = pipeline ?? undefined;
		assert.deepEqual([card.log.pipelines, card.log.runs.map((r) => [r.start_stage, r.pipeline])], [[want], [["stt", want], ["tts", want]]]);
	}
});

test("a pipeline error is shown", async (t) => {
	const subscribeMessage = async (send) => (setTimeout(() => send({ type: "error", data: { code: "intent-failed", message: "The agent is offline" } })), () => {});
	const card = await open(t, { config: { ask_route: "assist" }, voice: (_w, log) => (log.connection = { subscribeMessage }) });
	card.submit("turn off the zzqx");
	await until(() => card.text().includes("The agent is offline"), "the error");
});

test("a search card without assist_agent sends nothing to Assist", async (t) => {
	const card = await open(t, { config: { mode: "search", assist_agent: undefined } });
	card.submit("zzqx");
	await until(() => card.text().includes("Nothing matches"), "the empty result");
	assert.deepEqual(card.log.assist, []);
});

const temperature = { device_class: "temperature", unit_of_measurement: "C" };
const MANY = [
	entity("light.desk", "on", "Desk lamp"),
	entity("light.desk_strip", "on", "Desk lamp strip"),
	entity("sensor.desk_battery", "80", "Desk lamp battery", { device_class: "battery" }),
	entity("light.bedroom", "on", "Bedroom"),
	entity("light.bedroom_lamp", "on", "Bedroom lamp"),
	entity("light.bedroom_shelf", "on", "Bedroom shelf"),
	entity("sensor.temperature", "20", "Temperature", temperature),
	entity("sensor.attic", "25", "Attic temperature", temperature),
	entity("lock.front_door", "locked", "Front door"),
	entity("binary_sensor.front_door", "off", "Front door", { device_class: "door" }),
	entity("cover.garage", "closed", "Garage door", { device_class: "garage" }),
	entity("binary_sensor.garage_side", "off", "Garage side door", { device_class: "door" }),
	entity("fan.twin_a", "on", "Twin"),
	entity("switch.twin_b", "on", "Twin"),
];
// "Bedroom" is left out below: the room name is also printed on the cards
const shown = (card) => [...new Set(MANY.map((e) => e.attributes.friendly_name))].filter((name) => name !== "Bedroom").filter((name) => new RegExp(`${name}(?! (?:lamp|strip|battery|shelf))`).test(card.cards()));

for (const [query, expected] of [
	["desk lamp", ["Desk lamp"]],
	["dsek lamp", ["Desk lamp"]],
	["desk lamp strip", ["Desk lamp strip"]],
	["the bedroom lamp", ["Bedroom lamp"]],
	["garage door", ["Garage door"]],
	["garage", ["Garage door"]],
	["desk", ["Desk lamp", "Desk lamp strip", "Desk lamp battery"]],
	["bedroom", ["Bedroom lamp", "Bedroom shelf"]],
	["temperature", ["Temperature", "Attic temperature"]],
	["bedroom lights", ["Bedroom lamp", "Bedroom shelf"]],
]) {
	test(`search "${query}" shows ${expected.join(", ")}`, async (t) => {
		const card = await open(t, { config: { mode: "search", results: "inline" }, states: MANY });
		card.submit(query);
		await until(() => /\d+ results?/.test(card.text()), "results");
		await new Promise((r) => setTimeout(r, 250));
		assert.deepEqual(shown(card), expected);
	});
}

test("popup_size: large opens a bigger popup", async (t) => {
	for (const [popup_size, width, maxHeight] of [[undefined, "500px", "537.6px"], ["large", "1000px", "608px"]]) {
		const card = await open(t, { config: { mode: "search", popup_size }, states: MANY });
		card.type("lamp");
		await until(() => card.has(".MuiPopper-root", false), "the popup");
		const { popper, panel } = card.popup();
		assert.deepEqual([popper.width, panel.maxHeight], [width, maxHeight]);
	}
	await assert.rejects(open(t, { config: { popup_size: "huge" } }), /popup_size must be one of normal, large/);
});

test("two devices with the same name are both shown", async (t) => {
	const card = await open(t, { config: { mode: "search", results: "inline" }, states: MANY });
	card.submit("twin");
	await until(() => card.text().includes("2 results"), "results");
	assert.ok(!card.text().includes("Show more"));
});

for (const mode of ["search", "ask"]) {
	test(`Show more brings back the other matches in ${mode} mode`, async (t) => {
		const card = await open(t, { config: { mode, results: "inline" }, states: MANY });
		card.submit("desk lamp");
		await until(() => card.text().includes("Show more"), "Show more");
		assert.deepEqual(shown(card), ["Desk lamp"]);
		card.clickText("Show more");
		await until(() => card.text().includes("Desk lamp strip"), "the other matches");
	});
}

test("Ask AI shows the one named device first, then the rest", async (t) => {
	const calls = [{ tool: "search_entities", args: { query: "desk lamp" } }];
	const card = await open(t, { config: { results: "inline", ask_route: "ask" }, states: MANY, calls });
	card.submit("show me the controls for the desk lamp");
	await until(() => card.text().includes("Showing 1 of 2"), "one card");
	assert.ok(!card.text().includes("Desk lamp strip"));
	card.clickText("Show more");
	await until(() => card.text().includes("Desk lamp strip"), "the other matches");
});

test("a lock question is answered by the lock alone", async (t) => {
	const card = await open(t, { config: { results: "inline" }, states: MANY });
	card.submit("is the front door locked");
	await until(() => card.text().includes("Front door is locked"), "the status");
	assert.ok(!card.text().includes("Front door is closed"));
});

const HOUR = 3600;
const ago = (hours) => Date.now() / 1000 - hours * HOUR;
const past = (rows) => (msg) => Object.fromEntries(msg.entity_ids.map((id) => [id, (rows[id] ?? []).filter((r) => r.lu * 1000 >= Date.parse(msg.start_time))]));

for (const [query, rows, expected] of [
	["when did the garage door last open", [["closed", 9], ["open", 3], ["closed", 2]], /Garage door last opened .+ \(3 hours ago\)/],
	["when was the garage door last closed?", [["open", 9], ["closed", 2], ["unavailable", 1], ["closed", 0.5]], /Garage door last closed .+ \(2 hours ago\)/],
	["when did the garage door last open", [["closed", 200], ["open", 100], ["closed", 99]], /Garage door last opened on .+ \(4 days ago\)/],
	["when did the garage door last open", [["closed", 9]], /No record of when Garage door last opened/],
	["how long has the garage door been closed", [["open", 9], ["closed", 2]], /Garage door has been closed for 2 hours, since/],
	["how long has the garage door been open", [["closed", 9], ["open", 5], ["closed", 2]], /Garage door is closed\. Garage door last opened/],
]) {
	test(`history: ${query} -> ${expected.source}`, async (t) => {
		const card = await open(t, { states: MANY, history: past({ "cover.garage": rows.map(([s, h]) => ({ s, lu: ago(h) })) }) });
		card.submit(query);
		await until(() => expected.test(card.text()), "the history answer");
		assert.deepEqual([...card.log.history[0].entity_ids], ["cover.garage"]);
		assert.deepEqual(card.log.assist, []);
		assert.match(card.text(), /From your device history/);
	});
}

test("history: a failed read goes to Assist", async (t) => {
	const card = await open(t, { states: MANY, history: () => Promise.reject(new Error("no recorder")) });
	card.submit("when did the garage door last open");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.equal(card.log.assist.length, 1);
});

test("history: a late answer does not replace a newer request", async (t) => {
	let finish;
	const card = await open(t, { states: MANY, history: () => new Promise((r) => (finish = r)) });
	card.submit("when did the garage door last open");
	await until(() => finish, "the history call");
	card.submit("desk lamp strip");
	await until(() => card.route() === "search", "the search");
	finish({ "cover.garage": [{ s: "closed", lu: ago(5) }, { s: "open", lu: ago(1) }] });
	await new Promise((r) => setTimeout(r, 200));
	assert.equal(card.route(), "search");
});

test("history: a person coming home, and questions it leaves to Assist", async (t) => {
	const states = [...MANY, entity("person.alex", "home", "Alex"), entity("device_tracker.alex", "home", "Alex phone")];
	const history = past({ "person.alex": [{ s: "not_home", lu: ago(8) }, { s: "work", lu: ago(7) }, { s: "home", lu: ago(1) }] });
	const card = await open(t, { states, history });
	card.submit("when did alex get home");
	await until(() => /Alex last arrived home .+\(1 hour ago\)/.test(card.text()), "the history answer");
	card.submit("when did alex leave");
	await until(() => /No record of when Alex last left home|Alex has been away/.test(card.text()), "no earlier departure on record");
	const reads = card.log.history.length;
	card.submit("when will the garage door open");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.equal(card.log.history.length, reads);
});

test("lists are ordered by how much of the name was typed", async (t) => {
	const states = [entity("light.a", "on", "Alpha desk corner shelf"), entity("light.b", "on", "Zulu desk")];
	const card = await open(t, { config: { mode: "search", results: "inline" }, states });
	card.submit("desk");
	await until(() => card.text().includes("2 results"), "results");
	assert.ok(card.cards().indexOf("Zulu desk") < card.cards().indexOf("Alpha desk corner shelf"));
});

test("history: a control answers before a sensor that shares its name", async (t) => {
	const history = past({ "cover.garage": [{ s: "closed", lu: ago(5) }, { s: "open", lu: ago(1) }] });
	const card = await open(t, { states: MANY, history });
	card.submit("when did the garage last open");
	await until(() => card.text().includes("Garage door last opened"), "the history answer");
	assert.deepEqual([...card.log.history[0].entity_ids], ["cover.garage"]);
});

for (const results of ["dropdown", "inline"]) {
	test(`Ask shows matches while typing and sends nothing (${results})`, async (t) => {
		const card = await open(t, { config: { results }, states: MANY });
		card.type("desk lamp");
		await until(() => card.text().includes("2 results"), "live results");
		assert.equal(card.route(), undefined);
		card.type("turn off zzqx");
		await until(() => card.text().includes("Press Enter to ask"), "the Enter hint");
		assert.deepEqual([card.log.assist.length, card.log.plan.length], [0, 0]);
	});
}

test("Ask: Enter replaces the live matches with the answer, and editing brings them back", async (t) => {
	const card = await open(t, { states: MANY, calls: [showCards("Six lights are on.", [])] });
	card.submit("why are the lights on");
	await until(() => card.text().includes("Six lights are on."), "the AI answer");
	assert.doesNotMatch(card.text(), /\d+ results?/);
	card.type("twin");
	await until(() => card.text().includes("2 results"), "live results");
	assert.ok(!card.text().includes("Six lights are on."));
	card.type("why are the lights on");
	await until(() => card.text().includes("Six lights are on."), "the same answer");
	assert.equal(card.log.plan.length, 1);
});

for (const [what, submit, native, single] of [
	["a search result", "desk lamp", true, true],
	["several search results", "desk", true, false],
	["a history answer", "when did the garage last open", true, true],
	["an Ask AI card", "show me the controls for the desk lamp", false, true],
	["several Ask AI cards", "show me the controls for the desk", false, false],
]) {
	test(`${what} uses ${single ? "the full width" : "two columns"}`, async (t) => {
		const calls = [{ tool: "search_entities", args: { query: submit.includes("lamp") ? "desk lamp" : "desk" } }];
		const card = await open(t, { config: what.includes("Ask AI") ? { ask_route: "ask" } : {}, states: MANY, native, calls, history: past({}) });
		card.submit(submit);
		await until(() => card.route() && card.columns(), "the result grid");
		await new Promise((r) => setTimeout(r, 200));
		assert.equal(card.columns(), single ? "1" : "2");
	});
}

const timers = (kitchen, more) => [
	...MANY,
	entity("light.kitchen", "on", "Kitchen lamp"),
	entity("light.kitchen_strip", "off", "Kitchen light strip"),
	entity("input_number.kitchen_light_timeout", "2", "Kitchen Light Timeout"),
	entity("timer.kitchen_light_timeout", kitchen, "Kitchen Light Timeout", more),
	entity("timer.rack_fan", "idle", "Rack Fan Timer"),
];
const running = timers("active", { finishes_at: new Date(Date.now() + 5 * 60e3).toISOString() });

for (const [query, states, expected] of [
	["running timer", running, /Kitchen Light Timeout is running, about 5 minutes left \(until .+\)/],
	["which timers are running", running, /Kitchen Light Timeout is running/],
	["is the kitchen light timeout running", running, /Yes, Kitchen Light Timeout is running/],
	["how long is left on the kitchen light timeout", running, /about 5 minutes left/],
	["is the kitchen light timer running", timers("idle"), /No, Kitchen Light Timeout is not running/],
	["running timers", timers("idle"), /None of your 2 timers are running/],
]) {
	test(`timers: "${query}" (${states === running ? "running" : "idle"}) is answered without Assist or AI`, async (t) => {
		const card = await open(t, { states });
		card.submit(query);
		await until(() => expected.test(card.text()), "the timer answer");
		assert.deepEqual([card.log.assist.length, card.log.plan.length], [0, 0]);
		assert.doesNotMatch(card.text(), /Kitchen lamp|Kitchen light strip/);
	});
}

test("the timer is found, not the lights, while typing and with 'show me'", async (t) => {
	const card = await open(t, { config: { results: "inline" }, states: running });
	card.type("kitchen light timer");
	await until(() => card.text().includes("1 result"), "the live result");
	assert.match(card.cards(), /Kitchen Light Timeout/);
	assert.doesNotMatch(card.cards(), /Kitchen lamp|Kitchen light strip/);
	card.submit("show me the kitchen light timer");
	await until(() => card.route() === "status", "the timer answer");
	assert.equal(card.log.plan.length, 0);
});

test("starting a timer is still a command for Assist", async (t) => {
	const card = await open(t, { states: running });
	card.submit("turn off the kitchen light timer");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.equal(card.log.assist.length, 1);
});

const HOUSE = [
	entity("vacuum.robo", "docked", "Robo X1"),
	entity("sensor.robo_battery", "72", "Robo X1 Battery", { device_class: "battery" }),
	entity("sensor.sink_battery", "90", "Sink Battery", { device_class: "battery" }),
	entity("script.night", "off", "Kitchen: Night Scene"),
	entity("cover.garage", "closed", "Garage Door", { device_class: "garage" }),
	entity("lock.garage", "unlocked", "Garage Lock Remote"),
	entity("input_select.trash", "Inside", "Trash Location"),
];
for (const [query, shown, hidden] of [
	["vacuum battery", /Robo X1 Battery/, /Sink/],
	["kitchen night scene", /Kitchen: Night Scene/, /Garage/],
	["garbage", /Trash Location/, /Garage/],
	["is the garage locked", /No, Garage Lock Remote is unlocked/, /Garage Door/],
]) {
	test(`ranking: "${query}" is found without Assist or AI`, async (t) => {
		const card = await open(t, { config: { results: "inline" }, states: HOUSE });
		card.submit(query);
		await until(() => shown.test(card.cards()), "the device");
		assert.doesNotMatch(card.cards(), hidden);
		assert.deepEqual([card.log.assist.length, card.log.plan.length], [0, 0]);
	});
}

test("blinds do not find the garage door", async (t) => {
	const card = await open(t, { states: HOUSE });
	card.submit("blinds");
	await until(() => card.log.assist.length === 1, "the Assist call");
});

test("a command that spells out a device's name still goes to Assist", async (t) => {
	const card = await open(t, { states: [...HOUSE, entity("script.dim", "off", "Turn Off Sofa Lamp")] });
	card.submit("turn off sofa lamp");
	await until(() => card.log.assist.length === 1, "the Assist call");
});

test("the matching cards show at once and stay; the AI adds its answer and only changes the cards when it picks others", async (t) => {
	for (const [picked, after] of [
		[["light.bedroom_lamp", "light.gone"], ["Bedroom lamp"]],
		[[], ["Bedroom lamp", "Bedroom shelf"]],
	]) {
		let answer;
		const card = await open(t, { config: { results: "inline" }, states: MANY, calls: [showCards("One is too bright.", picked)], thinking: new Promise((r) => (answer = r)) });
		card.submit("bedroom lights");
		await until(() => card.text().includes("Thinking..."), "the spinner");
		await until(() => shown(card).length === 2, "the matches while it waits");
		answer();
		await until(() => card.text().includes("One is too bright."), "the answer");
		assert.ok(!card.has(".MuiCircularProgress-root"));
		assert.deepEqual(shown(card), after);
		assert.deepEqual([card.log.plan.length, card.log.assist.length], [1, 0]);
		const [{ devices, now }] = card.log.sent;
		assert.ok(devices.includes("light.bedroom_lamp | Bedroom lamp | Bedroom | light | on"), devices.join("\n"));
		assert.ok(now.length > 10);
	}
});

test("the AI gets the 60 most relevant devices, the asked ones first and some of every kind", async (t) => {
	const many = Array.from({ length: 100 }, (_, i) => entity(`light.l${i}`, "on", `Spot ${i}`));
	const card = await open(t, { states: [...many, ...MANY], calls: [showCards("Fine.", [])] });
	card.submit("why is the garage door noisy");
	await until(() => card.text().includes("Fine."), "the answer");
	const { devices } = card.log.sent[0];
	assert.equal(devices.length, 60);
	assert.match(devices[0], /garage/i);
	assert.ok(devices.some((d) => d.startsWith("lock.front_door")));
	card.submit("why is every spot noisy"); // 100 devices match: still room for the other kinds
	await until(() => card.log.sent.length === 2, "the second question");
	assert.ok(card.log.sent[1].devices.some((d) => d.startsWith("lock.front_door")));
});

test("an AI answer without cards is shown, not replaced by Assist", async (t) => {
	const card = await open(t, { calls: [showCards("I can't find a pool pump in your home.", [])] });
	card.submit("where is the pool pump");
	await until(() => card.text().includes("I can't find a pool pump"), "the answer");
	await new Promise((r) => setTimeout(r, 200));
	assert.deepEqual(card.log.assist, []);
});

test("without a model to ask directly, a question goes to Assist and a search shows its matches", async (t) => {
	const card = await open(t, { config: { results: "inline" }, states: MANY });
	card.submit("why are the lights on");
	await until(() => card.text().includes("It is a fine day"), "the Assist answer");
	assert.deepEqual([card.log.plan.length, card.log.assist.length], [1, 1]);
	card.submit("bedroom lights");
	await until(() => card.text().includes("showing search results") && /Bedroom shelf/.test(card.cards()), "the search results");
	assert.deepEqual([card.log.plan.length, card.log.assist.length], [2, 1]);
});

test("a model that was asked and failed is not asked again through Assist", async (t) => {
	for (const query of ["why are the bedroom lights on", "why is the zzqx loud"]) {
		const card = await open(t, { config: { results: "inline" }, states: MANY, failed: true });
		card.submit(query);
		await until(() => card.text().includes("showing search results"), "the notice");
		await new Promise((r) => setTimeout(r, 300));
		assert.deepEqual([card.log.plan.length, card.log.assist.length], [1, 0]);
	}
});

const OPEN = MANY.map((e) => (e.entity_id === "cover.garage" ? entity("cover.garage", "open", "Garage door", { device_class: "garage" }) : e.entity_id === "light.desk" ? entity("light.desk", "off", "Desk lamp") : e));
const PEOPLE = (a, b) => [entity("person.a", a, "Alex"), entity("person.b", b, "Sam")];
for (const [query, states, expected] of [
	["which lights are on", MANY, /5 lights are on: [\w ]+, [\w ]+, [\w ]+ and 2 more/],
	["how many lights are on", OPEN, /4 lights are on/],
	["which bedroom lights are off", MANY, /None of your 3 matching lights are off/],
	["any doors open", MANY, /None of your 3 doors are open/],
	["are any doors open", OPEN, /Yes, Garage door is open/],
	["are any doors open", MANY, /No, none of your 3 doors are open/],
	["are all the lights on", OPEN, /No, Desk lamp is off/],
	["are all the lights on", MANY, /Yes, all 5 lights are on/],
	["are all the doors locked", MANY, /Yes, Front door is locked/],
	["how warm is the attic", MANY, /Attic temperature is 25 C/],
	["which lights are on", [...MANY, entity("light.gone", "unavailable", "Porch")], /1 is not reporting/],
	["are all the lights off", [entity("light.a", "off", "Hall"), entity("light.b", "off", "Porch"), entity("light.c", "unavailable", "Shed")], /Yes, all 2 lights are off[^]*1 is not reporting/],
	["is the heating on", [entity("climate.a", "heat", "Hall thermostat")], /Yes, Hall thermostat is heat/],
	["any media on", [entity("media_player.a", "playing", "Radio"), entity("media_player.b", "off", "Stereo")], /Radio is playing/],
	["who is home", PEOPLE("home", "home"), /Alex is home[^]*Sam is home/],
	["who is home", PEOPLE("not_home", "home"), /Sam is home/],
]) {
	test(`"${query}" -> ${expected.source} without Assist or AI`, async (t) => {
		const card = await open(t, { states });
		card.submit(query);
		await until(() => expected.test(card.text()), "the answer");
		assert.deepEqual([card.log.assist.length, card.log.plan.length], [0, 0]);
	});
}

test("questions the states cannot answer still go to the AI", async (t) => {
	for (const query of ["which lights are not on", "how long have the lights been on", "how much power do the lights use", "why are the lights on", "did I leave the lights on", "are any speakers on"]) {
		const card = await open(t, { states: [...MANY, entity("media_player.a", "off", "Radio"), entity("media_player.b", "off", "Stereo")], calls: [showCards("From the AI.", [])], history: () => Promise.reject(new Error("no recorder")) });
		card.submit(query);
		await until(() => card.log.plan.length + card.log.assist.length === 1, query);
	}
});

const CARDS = [
	["camera.porch", { type: "picture-entity", entity: "camera.porch" }],
	["image.map", { type: "picture-entity", entity: "image.map" }],
	["weather.home", { type: "weather-forecast", entity: "weather.home", forecast_type: "daily" }],
	["todo.list", { type: "todo-list", entity: "todo.list" }],
	...["text.a", "input_text.a", "date.a", "time.a", "datetime.a", "input_datetime.a"].map((id) => [id, { type: "entities", entities: [id], show_header_toggle: false }]),
	["remote.tv", { type: "tile", entity: "remote.tv", tap_action: { action: "toggle" }, hold_action: { action: "more-info" } }],
];
test("each kind of device gets the Home Assistant card that fits it", async (t) => {
	for (const [id, expected] of CARDS) {
		const card = await open(t, { config: { mode: "search" }, states: [entity(id, "on", "Quokka")], native: true });
		card.type("quokka");
		await until(() => card.log.configs.length > 0, `the card for ${id}`);
		assert.deepEqual(JSON.parse(JSON.stringify(card.log.configs[0])), expected);
	}
});

test("a siren asks before it switches", async (t) => {
	const card = await open(t, { config: { mode: "search" }, states: [entity("siren.a", "off", "Quokka")], native: true });
	card.type("quokka");
	await until(() => card.log.configs.length > 0, "the card");
	const { tap_action, features } = card.log.configs[0];
	assert.equal(tap_action.action, "toggle");
	assert.ok(tap_action.confirmation.text);
	assert.equal(features, undefined);
});

// A microphone, speaker and Assist pipeline that hear `heard` and record what is said.
const voicePipeline = ({ heard = "is the front door locked", mic = async () => {}, silence = true } = {}) => (window, log) => {
	Object.assign(log, { frames: [], runs: [], said: [], played: 0, micOff: 0 });
	const node = () => ({ connect() {}, disconnect() {}, port: {} });
	window.isSecureContext = true;
	window.URL.createObjectURL = () => "blob:x";
	window.URL.revokeObjectURL = () => {};
	Object.defineProperty(window.navigator, "mediaDevices", { value: { getUserMedia: async () => (await mic(), { getTracks: () => [{ stop: () => log.micOff++ }] }) } });
	window.AudioWorkletNode = class { constructor() { Object.assign(this, node()); log.recorder = this; } };
	window.AudioContext = class {
		sampleRate = 48000;
		audioWorklet = { addModule: async () => {} };
		resume() {}
		createMediaStreamSource() { return node(); }
		async decodeAudioData() { return {}; }
		createBufferSource() { const s = { ...node(), start: () => { log.played++; log.endSpeech = () => s.onended(); }, stop: () => log.stopped = true }; return s; }
	};
	window.fetch = async (url) => (assert.equal(url, "/api/tts_proxy/a.mp3"), new Response(new Uint8Array(4)));
	log.connection = {
		socket: { send: (frame) => log.frames.push([...frame]) },
		subscribeMessage: async (send, message) => {
			if (message.start_stage === "intent") return log.ask(send, message);
			log.runs.push(message);
			const step = (type, data) => setTimeout(() => send({ type, data }), 10);
			if (message.start_stage === "tts") {
				log.said.push(message.input.text);
				step("tts-end", { tts_output: { url: "/api/tts_proxy/a.mp3" } }), step("run-end");
				return () => {};
			}
			log.recorder.port.onmessage({ data: new Int16Array([1, 2]) }); // spoken before the pipeline is ready
			step("run-start", { runner_data: { stt_binary_handler_id: 7 } }), step("stt-start");
			log.finish = () => (step("stt-end", { stt_output: { text: heard } }), step("run-end"));
			if (silence) setTimeout(() => (step("stt-vad-end"), log.finish()), 60);
			return () => {};
		},
	};
};

test("voice: a spoken question is answered on the card and out loud, a typed one is silent", async (t) => {
	const card = await open(t, { voice: voicePipeline() });
	card.click("[data-voice]");
	await until(() => card.log.played === 1, "the spoken answer");
	assert.deepEqual(card.log.said, ["Yes, Front door is locked"]);
	assert.match(card.text(), /Yes, Front door is locked/);
	assert.deepEqual(card.log.frames[0], [7, 1, 0, 2, 0]);
	assert.equal(card.log.micOff, 1);
	assert.deepEqual([card.log.runs[0].start_stage, card.log.runs[0].end_stage, card.log.runs[0].input.sample_rate], ["stt", "stt", 48000]);
	assert.ok(card.has("[data-voice=speaking]", false));
	card.log.endSpeech();
	await until(() => card.has("[data-voice=idle]", false), "silence");
	card.submit("desk lamp");
	await until(() => card.route() === "search", "the search");
	await new Promise((r) => setTimeout(r, 400));
	assert.equal(card.log.said.length, 1);
});

test("voice: a tap ends the recording, and a tap while it speaks stops it", async (t) => {
	const card = await open(t, { voice: voicePipeline({ heard: "Desk lamp.", silence: false }) });
	card.click("[data-voice]");
	await until(() => card.log.frames.length === 1, "the first sound");
	card.click("[data-voice=listening]");
	assert.deepEqual(card.log.frames.at(-1), [7]);
	card.log.finish();
	await until(() => card.log.played === 1, "the spoken answer");
	assert.deepEqual(card.log.said, ["Desk lamp is on"]);
	card.click("[data-voice=speaking]");
	assert.ok(card.log.stopped);
	await until(() => card.has("[data-voice=idle]", false), "silence");
});

test("voice: an Assist reply and an AI answer are spoken once, after the final answer is known", async (t) => {
	const spoken = async (heard, options) => {
		const card = await open(t, { ...options, voice: voicePipeline({ heard }) });
		card.click("[data-voice]");
		await until(() => card.log.played > 0, "the spoken answer");
		await new Promise((r) => setTimeout(r, 400));
		return card.log.said;
	};
	assert.deepEqual(await spoken("turn on the desk lamp", { reply: speech("action_done", "Turned on the lamp") }), ["Turned on the lamp"]);
	assert.deepEqual(await spoken("why is the light on", { calls: [showCards("One light is on.", ["light.desk"])] }), ["One light is on."]);
	assert.deepEqual(await spoken("why is the light on"), ["It is a fine day"]);
	assert.deepEqual(await spoken("which lights are on"), ["Desk lamp is on"]);
	assert.deepEqual(await spoken("unlock the front door"), ["Please confirm that on the screen."]);
});

test("voice: problems are shown, and nothing is asked", async (t) => {
	for (const [options, message] of [
		[{ mic: async () => { throw Object.assign(new Error("denied"), { name: "NotAllowedError" }); } }, "The microphone is blocked"],
		[{ heard: " " }, "I did not hear anything"],
	]) {
		const card = await open(t, { voice: voicePipeline(options) });
		card.click("[data-voice]");
		await until(() => card.text().includes(message), message);
		assert.ok(card.has("[data-voice=idle]", false));
		assert.deepEqual([card.log.assist.length, card.log.plan.length, card.log.said.length], [0, 0, 0]);
	}
});

test("voice: stopping before the microphone is allowed, and no button without a secure page", async (t) => {
	let allow;
	const card = await open(t, { voice: voicePipeline({ mic: () => new Promise((r) => (allow = r)) }) });
	card.click("[data-voice]");
	await until(() => card.has("[data-voice=listening]", false), "listening");
	card.click("[data-voice=listening]");
	allow();
	await until(() => card.log.micOff === 1 && card.has("[data-voice=idle]", false), "the microphone to turn off");
	assert.equal(card.log.runs.length, 0);
	assert.ok(!(await open(t)).has("[data-voice]", false));
});
