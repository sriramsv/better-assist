"""Backend checks without Home Assistant. Run: uv run --no-project --with aiohttp python -m unittest discover tests"""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path

import aiohttp
from aiohttp import web

ROOT = Path(__file__).parents[1] / "custom_components" / "generative_dash"
_pkg = types.ModuleType("gd")  # a stand-in package, so __init__.py (which needs homeassistant) is not run
_pkg.__path__ = [str(ROOT)]
sys.modules["gd"] = _pkg

from gd import answer, clean, discover, handlers, llm_client, plan, ratelimit, render, resolve, validate  # noqa: E402

CLOUD = {
    "domain": "open_router", "entry_id": "e", "title": "OR", "loaded": True, "disabled": False, "data": {"api_key": "k"},
    "subentries": [{"subentry_id": "s", "title": "t", "subentry_type": "conversation", "data": {"model": "cloud/m"}}],
}


def resolver(url: str, key: str = "", provider: str = "omlx") -> resolve.Resolver:
    prefix = provider
    cfg = {"plan_provider": provider, "plan_model": "m", f"{prefix}_base_url": url, f"{prefix}_api_key": key}
    return resolve.Resolver(cfg, lambda: [CLOUD])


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

        async def tool_ok(request: web.Request) -> web.Response:
            body = await request.json()
            self.bodies.append(body)
            if "tool_choice" in body:
                return web.Response(status=400)
            args = '{"answer":"The Desk Lamp is on.","entity_ids":["light.desk","light.made_up","light.desk"]}'
            call = {"type": "function", "function": {"name": "show_cards", "arguments": args}}
            return web.json_response({"choices": [{"message": {"content": None, "tool_calls": [call]}}]})

        self.bodies: list[dict] = []
        app = web.Application()
        for name, handler in (("split", split), ("stalled", stalled_error), ("plan", plan_ok), ("tool", tool_ok)):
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

    async def test_answer_is_a_checked_tool_call(self) -> None:
        devices = answer.clean_devices(["light.desk | Desk Lamp |  | light |\non", "not a device", 5])
        self.assertEqual(devices, ["light.desk | Desk Lamp | | light | on"])
        client = self.client("tool")
        for sent in (2, 3):  # a provider that refuses tool_choice is asked without it, and remembered
            calls, degraded = await answer.make_answer(client, "is the desk lamp on", devices, "now")
            args = {"answer": "The Desk Lamp is on.", "entity_ids": ["light.desk"]}
            self.assertEqual((calls, degraded), ([{"tool": "show_cards", "args": args}], False))
            self.assertEqual(len(self.bodies), sent)
        self.assertEqual(self.bodies[-1]["tools"], [answer.SHOW_CARDS])
        self.assertIn("light.desk | Desk Lamp", self.bodies[-1]["messages"][1]["content"])

    async def test_answer_failure_is_degraded(self) -> None:
        for name in ("stalled", "plan"):  # an error, and a reply that is not a show_cards call
            self.assertEqual(await answer.make_answer(self.client(name), "x", ["light.a | A"], "now"), ([], True))

    async def test_handlers_validate_then_answer(self) -> None:
        client = self.client("plan")
        backend = handlers.Backend(client, client, "full", ratelimit.RateLimiter(3, 60), resolver("http://localhost/v1"))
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
        self.assertIsNone(answer.parse_answer("The lamp is on.", ["light.a | A"]))

    def test_no_module_is_mistaken_for_an_ha_llm_platform(self) -> None:
        self.assertFalse((ROOT / "llm.py").exists())

    def test_oversized_request_with_empty_result_terminates(self) -> None:
        args = {k: ["y" * 600] * 50 for k in "ab"}
        results = render.validate_results([{"tool": "get_entity", "args": args, "result": None}])
        self.assertLessEqual(len(render._fit(results)), render.MAX_TOTAL_CHARS)

    def test_large_list_is_shrunk_not_dropped(self) -> None:
        results = [{"tool": "search_entities", "args": {}, "result": [{"n": "y" * 600}] * 100}]
        self.assertGreater(len(json.loads(render._fit(results))[0]["result"]), 1)

    def test_local_provider_without_key_is_used(self) -> None:
        for provider in ("omlx", "openai_compatible"):
            choice = resolver("http://localhost:8000/v1", provider=provider).describe()["plan"]
            self.assertEqual((choice["source"], choice["local"]), (provider, True))

    def test_cloud_url_without_key_falls_back(self) -> None:
        for provider in ("omlx", "openai_compatible"):
            choice = resolver("https://llm.example.com/v1", provider=provider).describe()["plan"]
            self.assertEqual(choice["source"], "open_router")

    def test_api_keys_stay_out_of_repr(self) -> None:
        found = discover.discover([{**CLOUD, "data": {"api_key": "sekret"}}])
        self.assertEqual(discover.pick(found), found[0])
        self.assertNotIn("sekret", repr(found))

    def test_form_validation(self) -> None:
        self.assertEqual(validate.validate_input({}), {})
        self.assertEqual(
            validate.validate_input({"plan_provider": "omlx", "omlx_base_url": "nope", "plan_thinking": "x"}),
            {"plan_model": "model_required", "omlx_base_url": "invalid_url", "plan_thinking": "invalid_plan_thinking"},
        )

    def test_clean_strips_thinking_fences_and_trailing_prose(self) -> None:
        async def run() -> str:
            async def source():
                for chunk in ("<thi", "nk>x = 1</think>Sure:\n```\nroot = A(\n", "  1)\n```\nDone = no"):
                    yield chunk

            return "".join([c async for c in clean.clean_stream(source())])

        self.assertEqual(asyncio.run(run()), "root = A(\n  1)\n")


if __name__ == "__main__":
    unittest.main()
