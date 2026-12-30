"""After an update the browser must not run old H3 Studio scripts."""

import asyncio
from pathlib import Path
import re
import sys
import tempfile
import unittest

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

sys.path.insert(0, str(Path(__file__).parent))
from loader import ROOT, load

cache = load("_frontend_cache")
PACK = "ComfyUI-AusBoss-H3-Studio"


def get(js, path, token="t0", headers=None):
    async def core(request):
        return web.Response(text="from ComfyUI", content_type="text/javascript")

    middleware = cache.make_revalidate_middleware(PACK, js, token)
    return asyncio.run(middleware(make_mocked_request("GET", path, headers=headers or {}), core))


class FrontendCache(unittest.TestCase):
    def test_the_entry_script_asks_for_new_addresses_after_an_update(self):
        with tempfile.TemporaryDirectory() as folder:
            js = Path(folder)
            (js / "a.js").write_text('import * as S from "./state.mjs";')
            (js / "state.mjs").write_text("export const a = 1;")
            before = cache.compute_module_token(js)
            (js / "state.mjs").write_text("export const a = 2;")
            after = cache.compute_module_token(js)
            self.assertNotEqual(before, after)
            response = get(js, f"/extensions/{PACK}/a.js", after)
            self.assertIn(f"./state.mjs?v={after}", response.body.decode())
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_modules_are_checked_before_reuse(self):
        js = ROOT / "js"
        address = f"/extensions/{PACK}/h3_studio/css.mjs"
        first = get(js, address)
        self.assertEqual(first.headers["Cache-Control"], "no-cache")
        self.assertEqual(get(js, address, headers={"If-None-Match": first.headers["ETag"]}).status, 304)
        self.assertEqual(get(js, f"/extensions/{PACK}/h3_studio/state.mjs").headers["Cache-Control"], "no-cache")

    def test_other_addresses_are_left_to_comfyui(self):
        js = ROOT / "js"
        for path in ("/extensions/other-pack/h3_studio/css.mjs", "/prompt"):
            response = get(js, path)
            self.assertEqual(response.text, "from ComfyUI")
            self.assertNotIn("Cache-Control", response.headers)
        self.assertEqual(get(js, f"/extensions/{PACK}/../../secret.js").text, "from ComfyUI")

    def test_every_import_in_the_pack_gets_the_tag(self):
        named = re.compile(r"""["'][^"'\n]*\.mjs["']""")
        for path in sorted((ROOT / "js").rglob("*")):
            if path.suffix in (".js", ".mjs"):
                source = path.read_text(encoding="utf-8")
                self.assertEqual(len(named.findall(source)), len(cache._MODULE_IMPORT.findall(source)), path.name)

    def test_the_pack_turns_it_on(self):
        self.assertIn("\nregister_frontend_cache_guard()\n", (ROOT / "__init__.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
