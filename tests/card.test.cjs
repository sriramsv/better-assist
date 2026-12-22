// Drives the shipped card in a DOM. Run (jsdom is not a dependency of this repo):
//   npm i --prefix /tmp/gd jsdom && NODE_PATH=/tmp/gd/node_modules node --test tests/card.test.cjs
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { JSDOM } = require("jsdom");

const BUNDLE = readFileSync(join(__dirname, "../custom_components/generative_dash/frontend/generative-dash-card.js"), "utf8");
const UNKNOWN = "Sorry, I could not understand that";
const speech = (type, text) => ({ response: { response_type: type, speech: { plain: { speech: text } }, data: {} }, conversation_id: "c1" });

async function until(check, what, ms = 4000) {
	for (const end = Date.now() + ms; Date.now() < end; await new Promise((r) => setTimeout(r, 20))) if (check()) return;
	assert.fail(`timed out waiting for ${what}`);
}

async function open(t, { config = {}, reply = speech("query_answer", "It is a fine day"), calls = [] } = {}) {
	const dom = new JSDOM("<!doctype html><body></body>", { url: "http://ha.test/", runScripts: "outside-only", pretendToBeVisual: true });
	const { window } = dom;
	t.after(() => window.close());
	const log = { assist: [], plan: [] };
	window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
	window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
	Object.assign(window, { fetch: async () => assert.fail("unexpected fetch"), TextDecoder, TextEncoder, Response, structuredClone });
	window.eval(BUNDLE);
	const card = window.document.createElement("generative-dash-card");
	card.setConfig({ type: "custom:generative-dash-card", mode: "ask", assist_agent: "default", ...config });
	const state = (entity_id, s, friendly_name) => ({ entity_id, state: s, attributes: { friendly_name }, last_changed: "", last_updated: "", context: {} });
	card.hass = {
		states: { "light.desk": state("light.desk", "on", "Desk lamp"), "lock.front_door": state("lock.front_door", "locked", "Front door") },
		entities: {}, devices: {}, areas: {}, floors: {}, panels: {}, services: {}, language: "en", locale: { language: "en" },
		themes: { darkMode: false }, user: { id: "u", name: "u" }, config: {}, localize: () => "",
		callWS: async () => [], callService: async () => ({}),
		connection: { subscribeEvents: async () => () => {}, sendMessagePromise: async () => [] },
		callApi: async (_m, _p, body) => (log.assist.push(body.text), reply),
		fetchWithAuth: async (_u, init) => (log.plan.push(JSON.parse(init.body).message), new Response(JSON.stringify({ calls, degraded: false }))),
	};
	window.document.body.append(card);
	const root = () => card.shadowRoot;
	await until(() => root().querySelector("input"), "the search box");
	return {
		log,
		text: () => root().textContent,
		route: () => root().querySelector("[data-route]")?.getAttribute("data-route"),
		click: (selector) => root().querySelector(selector).click(),
		submit(value) {
			const input = root().querySelector("input");
			Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(input, value);
			input.dispatchEvent(new window.Event("input", { bubbles: true }));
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
	card.submit("zzqx");
	await until(() => card.log.plan.length === 1 && card.text().includes(UNKNOWN), "the Assist reply");
	await new Promise((r) => setTimeout(r, 300));
	assert.deepEqual([card.log.assist.length, card.log.plan.length], [1, 1]);
	assert.ok(card.text().includes(UNKNOWN));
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

test("without assist_agent nothing reaches Assist", async (t) => {
	const card = await open(t, { config: { mode: "search", assist_agent: undefined } });
	card.submit("zzqx");
	await until(() => card.text().includes("Nothing matches"), "the empty result");
	assert.deepEqual(card.log.assist, []);
});
