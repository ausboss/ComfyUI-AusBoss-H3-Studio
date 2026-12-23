"""A whole run with ComfyUI's H3 nodes stood in for, on real files."""

import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from loader import fake_folders, load

BASE = tempfile.mkdtemp(dir="/dev/shm" if Path("/dev/shm").is_dir() else None)
fake_folders(BASE)

import numpy as np
import torch

M = load("_studio_media")
N = load("node_h3_studio")

calls = []


def fake_core(name, **inputs):
    calls.append((name, inputs))
    if name in ("MiniMaxH3ImageToVideo", "MiniMaxH3ReferenceToVideo"):
        return "positive", {"length": inputs["length"], "width": inputs["width"], "height": inputs["height"]}
    if name == "MiniMaxH3AddGuide":
        return ("guided",)
    if name == "SamplerCustomAdvanced":
        return (inputs["latent_image"],)
    if name == "VAEDecode":
        latent = inputs["samples"]
        shade = torch.linspace(0.2, 0.8, latent["length"])[:, None, None, None]
        return (torch.ones(latent["length"], latent["height"], latent["width"], 3) * shade,)
    if name == "VAEDecodeAudio":
        return ({"waveform": torch.ones(1, 2, round(inputs["samples"]["length"] / 24 * 44100)) * 0.25, "sample_rate": 44100},)
    if name == "BasicScheduler":
        return (torch.tensor([1.0, 0.0]),)
    return ("x",)


class Interrupts:
    @staticmethod
    def throw_exception_if_processing_interrupted():
        pass


def project(**words):
    return json.dumps({"project": "run1", "story": "A robot.", "size": "draft", "shape": "square", "parts": [
        {"id": "aaaa", "text": "It wakes up.", "seconds": 3}, {"id": "bbbb", "text": "It runs.", "seconds": 3}], **words})


class WholeRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        N.core, N.let_go = fake_core, lambda: None
        comfy = types.ModuleType("comfy")
        comfy.model_management = Interrupts
        comfy.cli_args = types.SimpleNamespace(args=types.SimpleNamespace(disable_metadata=False))
        latest = types.ModuleType("comfy_api.latest")
        latest.InputImpl = types.SimpleNamespace(VideoFromFile=lambda path: path)
        graph = types.ModuleType("comfy_execution.graph_utils")
        graph.ExecutionBlocker = type("ExecutionBlocker", (), {"__init__": lambda self, message: None})
        sys.modules.update({"comfy": comfy, "comfy.model_management": Interrupts, "comfy.cli_args": comfy.cli_args,
                            "comfy_api": types.ModuleType("comfy_api"), "comfy_api.latest": latest,
                            "comfy_execution": types.ModuleType("comfy_execution"), "comfy_execution.graph_utils": graph})

    def setUp(self):
        calls.clear()

    def run_it(self, text):
        return N.AusBossH3Studio().run(text, "clip", prompt={"1": {}}, **dict.fromkeys(N.MODEL_INPUTS, "loaded"))

    def made(self):
        return sum(name == "SamplerCustomAdvanced" for name, _ in calls)

    def test_run_redo_and_join(self):
        path = self.run_it(project())["result"][0]
        self.assertEqual(self.made(), 2)
        rows = N.planned(N.read_studio(project()))
        frames = sum(row["length"] for row in rows)
        self.assertEqual(sum(1 for _ in M.frames_of(path)), frames)
        sound = M.read_sound(path)
        self.assertAlmostEqual(sound["waveform"].shape[-1] / 48000, frames / 24, delta=0.05)
        guide = next(inputs for name, inputs in calls if name == "MiniMaxH3AddGuide")
        self.assertEqual(tuple(guide["image"].shape), (39, 640, 640, 3))
        self.assertAlmostEqual(guide["audio"]["waveform"].shape[-1] / guide["audio"]["sample_rate"], 1.625, delta=0.001)
        shift = next(inputs for name, inputs in calls if name == "MiniMaxH3SigmaShift")
        self.assertEqual((shift["shift_video"], shift["shift_audio"]), (12.0, 3.0))
        # The next part starts on the shade the one before ended with.
        self.assertAlmostEqual(float(guide["image"][-1].mean()), 0.8, delta=0.02)
        calls.clear()
        self.assertEqual(self.run_it(project())["result"][0], path)
        self.assertEqual(calls, [])
        again = json.loads(project())
        again["parts"][1]["seed"] = 7
        self.assertNotEqual(self.run_it(json.dumps(again))["result"][0], path)
        self.assertEqual(self.made(), 1)

    def test_the_panel_shows_the_seed_of_the_take_on_screen(self):
        first = json.loads(project(project="seeds", seed=5))
        self.run_it(json.dumps(first))
        report = N.plan_report(json.dumps(first))["parts"]
        self.assertEqual([part["seed"] for part in report], [5, 6])
        again = json.loads(json.dumps(first))
        again["parts"][0]["seed"] = 77
        self.assertEqual(N.plan_report(json.dumps(again))["parts"][0]["seed"], 77)
        # Going back to the old take shows the seed it was made with.
        again["parts"][0]["pick"] = report[0]["key"]
        self.assertEqual(N.plan_report(json.dumps(again))["parts"][0]["seed"], 5)

    def test_its_own_prompt_reaches_h3(self):
        first = json.loads(project(project="raws"))
        self.run_it(json.dumps(first))
        report = N.plan_report(json.dumps(first))
        self.assertEqual(report["prompts"], report["written"])
        self.assertEqual([part["carry"] for part in report["parts"]], [0, 1.62])
        calls.clear()
        again = json.loads(json.dumps(first))
        again["parts"][1]["raw"] = "Exactly this."
        prompts = self.run_it(json.dumps(again))["result"][1]
        sent = [inputs["prompt"] for name, inputs in calls if name == "MiniMaxH3ImageToVideo"]
        self.assertEqual(sent, ["Exactly this."])
        self.assertTrue(prompts.endswith("--- Part 2 ---\nExactly this."))
        changed = N.plan_report(json.dumps(again))
        self.assertEqual((changed["prompts"][1], changed["written"]), ("Exactly this.", report["written"]))
        # The older take on the arrows shows the prompt it was made with.
        again["parts"][1]["pick"] = report["parts"][1]["key"]
        self.assertEqual(N.plan_report(json.dumps(again))["prompts"], report["prompts"])

    def test_only_the_models_a_run_needs(self):
        node = N.AusBossH3Studio()
        nothing = dict.fromkeys(N.MODEL_INPUTS)
        fresh = project(project="lazy1")
        self.assertEqual(node.check_lazy_status(fresh, **nothing), ["model", "clip", "vae", "audio_vae"])
        self.assertEqual(node.check_lazy_status(fresh, clip=None, vae="loaded"), ["clip"])
        self.assertEqual(node.check_lazy_status(project(project="lazy1", task="write"), **nothing), ["writer"])
        self.run_it(fresh)
        self.assertEqual(node.check_lazy_status(fresh, **nothing), [])
        with self.assertRaisesRegex(ValueError, "ref_model"):
            node.run(project(project="lazy2", mode="refs", pictures=[{"file": "x.png"}]))

    def test_up_to_one_part(self):
        shown = self.run_it(project(project="until", until="aaaa"))["ui"]["ausboss_h3_studio"][0]
        self.assertEqual((self.made(), shown["whole"], shown["subfolder"]), (1, False, "h3_studio/until"))

    def test_the_parts_so_far_are_saved_like_a_finished_video(self):
        self.run_it(project(project="keep1", until="aaaa"))
        made = self.made()
        done = self.run_it(project(project="keep1", until="aaaa", save=True))
        shown = done["ui"]["ausboss_h3_studio"][0]
        self.assertEqual((self.made(), shown["whole"], shown["saved"], shown["subfolder"]), (made, False, True, ""))
        self.assertEqual(type(done["result"][0]).__name__, "ExecutionBlocker")

    def test_colours_survive_the_file(self):
        colours = np.zeros((40, 64, 96, 3), dtype=np.float32)
        colours[:, :, :32], colours[:, :, 32:64], colours[:, :, 64:] = (0.8, 0.2, 0.1), (0.1, 0.6, 0.3), (0.2, 0.3, 0.8)
        paths = {kind: Path(BASE) / f"c{end}" for kind, end in (("video", ".mp4"), ("sound", ".flac"), ("picture", ".jpg"))}
        M.write_take(paths, torch.from_numpy(colours), None)
        back, _ = M.end_of_take(paths, 39)
        self.assertLess(float((back[:, :, 10:20] - torch.from_numpy(colours)[:39, :, 10:20]).abs().max()), 0.03)

    def test_clip_at_24_a_second_from_a_start(self):
        paths = {kind: Path(BASE) / "input" / f"v{end}" for kind, end in (("video", ".mp4"), ("sound", ".flac"), ("picture", ".jpg"))}
        ramp = torch.linspace(0, 1, 72)[:, None, None, None] * torch.ones(72, 64, 64, 3)
        M.write_take(paths, ramp, None)
        clip = M.read_clip("v.mp4", 1.0, 24)
        self.assertEqual(clip.shape[0], 24)
        self.assertAlmostEqual(float(clip[0].mean()), 24 / 71, delta=0.02)
        self.assertEqual(M.read_clip("v.mp4", 2.0, 240).shape[0], 24)

    def test_files_stay_in_comfys_folders(self):
        (Path(BASE) / "secret.png").write_bytes(b"x")
        for name in ("../secret.png", str(Path(BASE) / "secret.png"), "../secret.png [output]"):
            with self.assertRaises(ValueError):
                M.media_path(name)


if __name__ == "__main__":
    unittest.main()
