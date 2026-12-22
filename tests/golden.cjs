// Scores Ask on sample queries for your own home. Run (jsdom as in card.test.cjs):
//   NODE_PATH=/tmp/gd/node_modules node tests/golden.cjs [path to a readable card file, default src/]
// Set HA_URL and HA_TOKEN (a long-lived token) to also send the queries that go to the AI to your real model, one call each.
// tests/golden.local.json (ignored by git, it lists your devices):
//   { entities: [{ entity_id, name, state, domain, device_class?, area?, hidden? }], running: [timer ids],
//     cases: [[query, "local" | "history" | "assist" | "nothing", [acceptable first devices], kind]] }
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { JSDOM } = require("jsdom");

const { entities, running, cases } = JSON.parse(readFileSync(join(__dirname, "golden.local.json"), "utf8"));
const card = process.argv[2] ?? join(__dirname, "../src/generative-dash-card.js");
const { window } = new JSDOM("", { url: "http://ha.test/", runScripts: "outside-only" });
window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
window.ResizeObserver = class {};
Object.assign(window, { TextDecoder, TextEncoder, structuredClone, fetch() {} });
window.eval(`${readFileSync(card, "utf8")};window.ask={zb,bP,WP,stateAnswer,historyAnswer,TIMER_ASK,COMMAND_VERB,aiDevices}`);
const { zb, bP, WP, stateAnswer, historyAnswer, TIMER_ASK, COMMAND_VERB, aiDevices } = window.ask;

const home = entities.map((e) => (running.includes(e.entity_id) ? { ...e, state: "active", finishes_at: new Date(Date.now() + 95e3).toISOString() } : e));
const areas = [...new Set(home.flatMap((e) => (e.area ? [e.area] : [])))].map((name) => ({ id: name, name }));
const host = { entities: () => home, areas: () => areas, history: async () => ({}) };

// What the ranker finds, and whether useRoutedAsk would leave the request to the AI (then the ranker only fills the wait).
function ask(query) {
	const past = historyAnswer(query, host);
	if (past) return { route: "history", ids: past.pending.entityIds };
	const { route, intent } = bP(query, { assist: true, mode: "auto" }), timer = TIMER_ASK.test(query);
	if (intent === "command" && COMMAND_VERB.test(query)) return { route: "assist", ids: [] };
	const answer = timer ? stateAnswer(query, home) : route === "status" ? WP(query, home, areas) ?? stateAnswer(query, home) : null;
	if (answer && (timer || answer.entityIds.length === 1)) return { route: "local", ids: [...answer.entityIds] };
	const ids = zb(home, areas, query, { limit: 4, single: true }).hits.map((h) => h.entity.entity_id);
	return { route: ids.length > 0 ? "local" : "assist", ids, ai: intent === "question" || ids.length !== 1 };
}

const score = {}, times = [], sizes = [], unseen = [], real = [];
let toAi = 0;
const count = (kind, ok) => { const s = (score[kind] ??= { right: 0, of: 0 }); s.of++; s.right += ok; };
for (const [query, want, ids, kind] of cases) {
	const start = performance.now(), got = ask(query);
	times.push(performance.now() - start);
	if (got.ai) {
		const lines = aiDevices(query, home), sent = new Set(lines.map((l) => l.split(" | ")[0]));
		toAi++, sizes.push(lines.join("\n").length);
		if (ids.length > 0 && !ids.some((id) => sent.has(id))) unseen.push(query);
		real.push({ query, ids, kind, devices: lines });
	}
	const ok = want === "nothing" || want === "assist" ? got.route === "assist" : got.route === want && ids.includes(got.ids[0]);
	count(kind, ok);
	if (!ok) console.log(`${kind}: "${query}" -> ${got.route} ${got.ids.join(", ")}`);
}
// Every name that only one shown device has must find that device first.
const shown = home.filter((e) => !e.hidden), names = Map.groupBy(shown, (e) => e.name.toLowerCase());
const misses = [];
for (const e of shown) {
	if (names.get(e.name.toLowerCase()).length > 1) continue;
	const first = zb(home, areas, e.name, { limit: 4, single: true }).hits[0]?.entity.entity_id, ok = first === e.entity_id;
	count("own name", ok);
	if (!ok) misses.push(`own name: "${e.name}" (${e.entity_id}) -> ${first}`);
}
console.log(misses.slice(0, 40).join("\n"));
console.table(score);
times.sort((a, b) => a - b);
console.log(`${times.length} queries: median ${times[times.length >> 1].toFixed(1)} ms, slowest ${times.at(-1).toFixed(0)} ms`);
sizes.sort((a, b) => a - b);
console.log(`${toAi} of them go to the AI, with ${sizes[sizes.length >> 1]} characters of devices (median, most ${sizes.at(-1)}). Right device not in the list: ${unseen.join(", ") || "never"}`);

// Two at a time, and slower than the integration's limit of 10 requests in 10 seconds.
async function askModel() {
	const ai = { right: 0, of: real.length }, took = [], queue = [...real];
	const worker = async () => {
		for (let c; (c = queue.shift()); ) {
			const start = performance.now();
			const res = await fetch(`${process.env.HA_URL}/api/generative_dash/plan`, {
				method: "POST",
				headers: { "content-type": "application/json", authorization: `Bearer ${process.env.HA_TOKEN}` },
				body: JSON.stringify({ message: c.query, devices: c.devices, now: new Date().toString() }),
			});
			const { calls = [] } = res.ok ? await res.json() : {}, args = calls.find((x) => x.tool === "show_cards")?.args;
			const ok = c.ids.length > 0 ? c.ids.includes(args?.entity_ids[0]) : args?.entity_ids.length === 0;
			took.push(performance.now() - start), (ai.right += ok);
			if (!ok) console.log(`AI ${c.kind}: "${c.query}" -> ${args ? `${args.answer} [${args.entity_ids.join(", ")}]` : `no answer (HTTP ${res.status})`}`);
			await new Promise((r) => setTimeout(r, Math.max(0, 2200 - took.at(-1))));
		}
	};
	await Promise.all([worker(), worker()]);
	took.sort((a, b) => a - b);
	console.log(`AI: ${ai.right} of ${ai.of} right, median ${(took[took.length >> 1] / 1000).toFixed(1)} s, slowest ${(took.at(-1) / 1000).toFixed(1)} s`);
}
if (process.env.HA_URL && process.env.HA_TOKEN && real.length > 0) askModel();
