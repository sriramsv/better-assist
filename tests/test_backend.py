"""Backend checks without Home Assistant. Run: uv run --no-project --with aiohttp python -m unittest discover tests"""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path

import aiohttp
from aiohttp import web

ROOT = Path(__file__).parents[1] / "custom_components" / "dynamic_assist"
_pkg = types.ModuleType("gd")  # a stand-in package, so __init__.py (which needs homeassistant) is not run
_pkg.__path__ = [str(ROOT)]
sys.modules["gd"] = _pkg

from gd import answer, clean, const, discover, handlers, llm_client, plan, ratelimit, render, resolve  # noqa: E402

AGENT = {"domain": "llama_cpp", "title": "Local", "data": {"base_url": "http://192.168.1.5:8080/v1"}, "options": {"chat_model": "m"}}


class Http(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        async def split(request: web.Request) -> web.StreamResponse:
            resp = web.StreamResponse()
            await resp.prepare(request)
            line = 'data: {"choices":[{"delta":{"content":"21°C"}}]}'.encode()  # no final newline
            at = line.index("°".encode()) + 1
            await resp.write(line[:at])
            await asyncio.sleep(0.1)
            await resp.write(line[at:])
            return resp

        async def stalled_error(request: web.Request) -> web.StreamResponse:
            resp = web.StreamResponse(status=500)
            await resp.prepare(request)
            await resp.write(b"x")
            await asyncio.sleep(1)
            return resp

        async def plan_ok(request: web.Request) -> web.Response:
            if "chat_template_kwargs" in await request.json():
                return web.Response(status=400)
            content = '{"calls":[{"tool":"search_entities","args":{"query":"garage"}}]}'
            return web.json_response({"choices": [{"message": {"content": content}}]})

        async def json_ok(request: web.Request) -> web.Response:
            self.bodies.append(await request.json())
            content = '```json\n{"answer":"The Desk Lamp is on.","entity_ids":["light.desk","light.made_up","light.desk"]}\n```'
            return web.json_response({"choices": [{"message": {"content": content}}]})

        self.bodies: list[dict] = []
        app = web.Application()
        for name, handler in (("split", split), ("stalled", stalled_error), ("plan", plan_ok), ("json", json_ok)):
            app.router.add_post(f"/{name}/chat/completions", handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.base = f"http://127.0.0.1:{self.runner.addresses[0][1]}"
        self.session = aiohttp.ClientSession()

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.runner.cleanup()

    def client(self, name: str, extra: dict | None = None) -> llm_client.HttpLlm:
        return llm_client.HttpLlm(self.session, llm_client.Endpoint(f"{self.base}/{name}", "k", "m", extra_body=extra))

    async def test_stream_keeps_split_characters_and_last_line(self) -> None:
        self.assertEqual("".join([c async for c in self.client("split").stream([], 5)]), "21°C")

    async def test_stalled_error_body_is_an_llm_error(self) -> None:
        with self.assertRaises(llm_client.LlmError):
            await self.client("stalled").complete([], 0.3)

    async def test_plan_retries_without_extra_body(self) -> None:
        calls, degraded = await plan.make_plan(self.client("plan", {"chat_template_kwargs": {}}), "garage")
        self.assertEqual((calls, degraded), ([{"tool": "search_entities", "args": {"query": "garage"}}], False))

    async def test_answer_is_checked_and_costs_one_plain_request(self) -> None:
        devices = answer.clean_devices(["light.desk | Desk Lamp |  | light |\non", "not a device", 5])
        self.assertEqual(devices, ["light.desk | Desk Lamp | | light | on"])
        calls, degraded = await answer.make_answer(self.client("json"), "is the desk lamp on", devices, "now")
        args = {"answer": "The Desk Lamp is on.", "entity_ids": ["light.desk"]}
        self.assertEqual((calls, degraded), ([{"tool": "show_cards", "args": args}], False))
        self.assertEqual(len(self.bodies), 1)
        self.assertNotIn("tools", self.bodies[0])  # agents with their own tools waste a step on ours
        self.assertIn("light.desk | Desk Lamp", self.bodies[0]["messages"][1]["content"])

    async def test_answer_failure_is_degraded(self) -> None:
        for name in ("stalled", "plan"):  # an error, and a reply that is not a show_cards call
            self.assertEqual(await answer.make_answer(self.client(name), "x", ["light.a | A"], "now"), ([], True))

    async def test_handlers_validate_then_answer(self) -> None:
        client = self.client("plan")
        backend = handlers.Backend(client, client, ratelimit.RateLimiter(3, 60), resolve.Resolver(lambda: AGENT))
        app = web.Application()
        app.router.add_post("/plan", lambda r: handlers.handle_plan(r, backend, "u"))
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        url = f"http://127.0.0.1:{runner.addresses[0][1]}/plan"
        statuses = []
        for body in ([], {"message": ""}, {"message": "garage"}, {"message": "garage"}):
            async with self.session.post(url, json=body) as res:
                statuses.append(res.status)
        self.assertEqual(statuses, [400, 400, 200, 429])

    async def test_the_card_learns_whether_a_model_was_asked(self) -> None:
        for agent, unavailable in ((AGENT, False), (None, True)):
            resolver = resolve.Resolver(lambda agent=agent: agent)
            llm = self.client("stalled") if agent else resolve.LazyLlm(self.session, resolver, "plan")
            backend = handlers.Backend(llm, llm, ratelimit.RateLimiter(3, 60), resolver)
            app = web.Application()
            app.router.add_post("/plan", lambda r, backend=backend: handlers.handle_plan(r, backend, "u"))
            runner = web.AppRunner(app)
            await runner.setup()
            self.addAsyncCleanup(runner.cleanup)
            await web.TCPSite(runner, "127.0.0.1", 0).start()
            url = f"http://127.0.0.1:{runner.addresses[0][1]}/plan"
            async with self.session.post(url, json={"message": "x", "devices": ["light.a | A"]}) as res:
                self.assertEqual(await res.json(), {"calls": [], "degraded": True, "unavailable": unavailable})


class OneCall(unittest.IsolatedAsyncioTestCase):
    async def test_unusable_reply_costs_one_model_call(self) -> None:
        class Prose:
            calls = 0

            async def complete(self, messages, timeout):
                self.calls += 1
                return "I would look at the lights."

        llm = Prose()
        calls, degraded = await plan.make_plan(llm, "kitchen lights")
        self.assertEqual((llm.calls, degraded, calls[0]["args"]["domain"]), (1, True, "light"))


class Pure(unittest.TestCase):
    def test_answer_written_as_text_is_read(self) -> None:
        text = '<think>{hm}</think>{"name":"show_cards","arguments":{"answer":"Yes.","entity_ids":["light.a","light.b"]}}'
        self.assertEqual(answer.parse_answer(text, ["light.a | A"]), {"answer": "Yes.", "entity_ids": ["light.a"]})
        self.assertIsNone(answer.parse_answer('{"calls":[]}', ["light.a | A"]))
        for text, want in (
            ('show_cards(answer="I can\'t find a {hot} tub (sorry).", entity_ids=[])', ("I can't find a {hot} tub (sorry).", [])),
            ("Sure: show_cards(entity_ids=['light.a'], answer='It is on.')", ("It is on.", ["light.a"])),
            ('Here you go:\n{"answer":"On {now}.","entity_ids":["light.a"]}\nAnything else?', ("On {now}.", ["light.a"])),
            ('{"answer":"The Desk is on.","entity_ids":["light.a"', ("The Desk is on.", ["light.a"])),
            ('{"answer":"Lamp A is on.","entity_ids":[]}', ("Lamp A is on.", ["light.a"])),  # named but not listed
        ):
            self.assertEqual(answer.parse_answer(text, ["light.a | Lamp A"]), {"answer": want[0], "entity_ids": want[1]})
        self.assertIsNone(answer.parse_answer("show_cards(answer=broken", ["light.a | A"]))

    def test_an_agent_that_answers_in_words_gets_the_cards_it_names(self) -> None:
        devices = ["light.desk | Desk Lamp | | light | on", "sensor.desk | Desk Lamp Battery | | sensor | 80", "light.am | Am | | light | on"]
        for text, ids in (
            ("<think>x</think>The desk lamp battery is at 80%.", ["sensor.desk"]),
            ("Desk Lamp Battery is low, Desk Lamp is on.", ["sensor.desk", "light.desk"]),
            ("I am not sure. Same here.", []),
        ):
            self.assertEqual(answer.parse_answer(text, devices)["entity_ids"], ids)
        self.assertIsNone(answer.parse_answer("<think>x</think> ", devices))

    def test_no_module_is_mistaken_for_an_ha_llm_platform(self) -> None:
        self.assertFalse((ROOT / "llm.py").exists())

    def test_oversized_request_with_empty_result_terminates(self) -> None:
        args = {k: ["y" * 600] * 50 for k in "ab"}
        results = render.validate_results([{"tool": "get_entity", "args": args, "result": None}])
        self.assertLessEqual(len(render._fit(results)), render.MAX_TOTAL_CHARS)

    def test_large_list_is_shrunk_not_dropped(self) -> None:
        results = [{"tool": "search_entities", "args": {}, "result": [{"n": "y" * 600}] * 100}]
        self.assertGreater(len(json.loads(render._fit(results))[0]["result"]), 1)

    def test_the_model_is_the_one_behind_the_pipeline(self) -> None:
        agent = AGENT
        resolver = resolve.Resolver(lambda: agent)
        self.assertEqual(resolver.describe(), {"ai": {"source": "llama_cpp", "title": "Local", "model": "m", "local": True}})
        self.assertEqual(resolver.endpoint("plan").extra_body, const.NO_THINKING_BODY)
        self.assertIsNone(resolver.endpoint("render").extra_body)
        agent = {"domain": "open_router", "title": "OR", "data": {"api_key": "sekret"}, "options": {"model": "cloud/m"}}
        endpoint = resolver.endpoint("plan")  # the pipeline changed: no reload needed
        self.assertEqual((endpoint.base_url, endpoint.model, endpoint.extra_body), (discover.OPENROUTER_BASE, "cloud/m", None))
        self.assertNotIn("sekret", repr(resolver.resolve()) + str(resolver.describe()))

    def test_an_agent_that_cannot_be_called_is_an_llm_error(self) -> None:
        no_key = {"domain": "openai_conversation", "title": "x", "data": {}, "options": {"chat_model": "m"}}
        other = {"domain": "anthropic", "title": "x", "data": {"api_key": "k"}, "options": {"chat_model": "m"}}
        for agent in (None, no_key, other, {**AGENT, "options": {}}, {**AGENT, "data": {"base_url": "nope"}}):
            resolver = resolve.Resolver(lambda agent=agent: agent)
            self.assertEqual(resolver.describe(), {"ai": None})
            with self.assertRaisesRegex(llm_client.LlmError, "assistant chosen"):
                resolver.endpoint("plan")

    def test_clean_strips_thinking_fences_and_trailing_prose(self) -> None:
        async def run() -> str:
            async def source():
                for chunk in ("<thi", "nk>x = 1</think>Sure:\n```\nroot = A(\n", "  1)\n```\nDone = no"):
                    yield chunk

            return "".join([c async for c in clean.clean_stream(source())])

        self.assertEqual(asyncio.run(run()), "root = A(\n  1)\n")


if __name__ == "__main__":
    unittest.main()
