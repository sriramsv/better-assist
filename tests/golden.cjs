// Scores Ask on sample queries for your own home. Run (jsdom as in card.test.cjs):
//   NODE_PATH=/tmp/gd/node_modules node tests/golden.cjs [path to the card file]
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
window.eval(`${readFileSync(card, "utf8")};window.ask={zb,bP,WP,stateAnswer,historyAnswer,TIMER_ASK,COMMAND_VERB}`);
const { zb, bP, WP, stateAnswer, historyAnswer, TIMER_ASK, COMMAND_VERB } = window.ask;

const home = entities.map((e) => (running.includes(e.entity_id) ? { ...e, state: "active", finishes_at: new Date(Date.now() + 95e3).toISOString() } : e));
const areas = [...new Set(home.flatMap((e) => (e.area ? [e.area] : [])))].map((name) => ({ id: name, name }));
const host = { entities: () => home, areas: () => areas, history: async () => ({}) };

// The first step of useRoutedAsk: what is answered without Assist or AI, and with which devices.
function ask(query) {
	const past = historyAnswer(query, host);
	if (past) return { route: "history", ids: past.pending.entityIds };
	const { route, intent } = bP(query, { assist: true, mode: "auto" });
	const hits = () => zb(home, areas, query, { limit: 4, single: true }).hits.map((h) => h.entity.entity_id);
	if (route === "status" || (route !== "ask" && intent !== "command" && TIMER_ASK.test(query))) {
		const answer = (TIMER_ASK.test(query) ? null : WP(query, home, areas)) ?? stateAnswer(query, home);
		if (answer) return { route: "local", ids: [...answer.entityIds] };
		if (route === "status") return { route: "assist", ids: [] };
	}
	const ids = route === "assist" && (intent !== "command" || COMMAND_VERB.test(query)) ? [] : hits();
	return { route: ids.length > 0 ? "local" : "assist", ids };
}

const score = {}, times = [];
const count = (kind, ok) => { const s = (score[kind] ??= { right: 0, of: 0 }); s.of++; s.right += ok; };
for (const [query, want, ids, kind] of cases) {
	const start = performance.now(), got = ask(query);
	times.push(performance.now() - start);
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
