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


class Nested:
    """ComfyUI's picture and sound in one, as H3 hands them over."""

    def __init__(self, tensors):
        self.tensors = list(tensors)


def pixels_of(video):
    """A stand-in for H3's decoder: 17 frames for every 5 steps, each frame in the shade of its step."""
    frames = [step for step in range(video.shape[2]) for _ in range(1 if step % 5 == 0 else 4)]
    shades = video.mean((0, 1, 3, 4))[frames]
    return torch.ones(len(frames), video.shape[3] * 16, video.shape[4] * 16, 3) * shades[:, None, None, None]


def fake_core(name, **inputs):
    calls.append((name, inputs))
    if name in ("MiniMaxH3ImageToVideo", "MiniMaxH3ReferenceToVideo"):
        return [["words", {}]], {"length": inputs["length"], "width": inputs["width"], "height": inputs["height"]}
    if name == "MiniMaxH3AddGuide":
        return (inputs["positive"],)
    if name == "SamplerCustomAdvanced":
        latent = inputs["latent_image"]
        steps, size = (latent["length"] - 5) // 17 * 5 + 2, (latent["height"] // 16, latent["width"] // 16)
        shade = torch.linspace(0.2, 0.8, steps)[None, None, :, None, None]
        grain = torch.linspace(-0.01, 0.01, 24)[None, :, None, None, None]
        video = (shade + grain).expand(1, 24, steps, *size).clone()
        return ({"samples": Nested((video, torch.ones(1, 64, 1, round(latent["length"] / 24 * 40))))},)
    if name == "VAEDecode":
        return (pixels_of(inputs["samples"]["samples"].tensors[0]),)
    if name == "VAEDecodeAudio":
        steps = inputs["samples"]["samples"].tensors[1].shape[-1]
        return ({"waveform": torch.ones(1, 2, round(steps / 40 * 44100)) * 0.25, "sample_rate": 44100},)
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
        comfy.nested_tensor = types.SimpleNamespace(NestedTensor=Nested)
        helpers = types.ModuleType("node_helpers")
        helpers.conditioning_set_values = lambda positive, values: [[words, {**rest, **values}] for words, rest in positive]
        latest = types.ModuleType("comfy_api.latest")
        latest.InputImpl = types.SimpleNamespace(VideoFromFile=lambda path: path)
        graph = types.ModuleType("comfy_execution.graph_utils")
        graph.ExecutionBlocker = type("ExecutionBlocker", (), {"__init__": lambda self, message: None})
        sys.modules.update({"node_helpers": helpers, "comfy.nested_tensor": comfy.nested_tensor, "comfy": comfy, "comfy.model_management": Interrupts, "comfy.cli_args": comfy.cli_args,
                            "comfy_api": types.ModuleType("comfy_api"), "comfy_api.latest": latest,
                            "comfy_execution": types.ModuleType("comfy_execution"), "comfy_execution.graph_utils": graph})

    def setUp(self):
        calls.clear()

    def run_it(self, text):
        return N.AusBossH3Studio().run(text, "clip", prompt={"1": {}}, **dict.fromkeys(N.MODEL_INPUTS, "loaded"))

    def made(self):
        return sum(name == "SamplerCustomAdvanced" for name, _ in calls)

    def guides(self):
        """What each part made in this run was shown at its start."""
        return [inputs["conditioning"][0][1].get("minimax_keyframes") for name, inputs in calls if name == "BasicGuider"]

    def test_a_take_from_before_still_starts_the_next_part(self):
        self.run_it(project(project="older", until="aaaa"))
        rows = N.planned(N.read_studio(project(project="older")))
        paths = N.take_paths(N.project_folder(N.read_studio(project(project="older"))), "aaaa", rows[0]["key"])
        paths["end"].unlink()  # Takes made before this version have none.
        calls.clear()
        self.run_it(project(project="older"))
        guide = next(inputs for name, inputs in calls if name == "MiniMaxH3AddGuide")
        self.assertEqual((self.made(), tuple(guide["image"].shape)), (1, (39, 640, 640, 3)))
        self.assertAlmostEqual(guide["audio"]["waveform"].shape[-1] / guide["audio"]["sample_rate"], 1.625, delta=0.001)
        self.assertAlmostEqual(float(guide["image"][-1].mean()), 0.8, delta=0.02)

    def test_a_new_shot_starts_the_way_it_did(self):
        shot = json.loads(project(project="shots"))
        shot["parts"][1]["cut"] = True
        self.run_it(json.dumps(shot))
        guide = next(inputs for name, inputs in calls if name == "MiniMaxH3AddGuide")
        self.assertEqual(guide["image"].shape[0], 5)
        self.assertEqual(list((Path(BASE) / "output/h3_studio/shots").glob("*_lead.mp4")), [])

    def test_the_join_shows_the_end_that_runs_into_the_next_part(self):
        text = project(project="leads")
        rows = N.planned(N.read_studio(text))
        path = self.run_it(text)["result"][0]
        folder = Path(BASE) / "output/h3_studio/leads"
        lead = next(folder.glob("bbbb_*_lead.mp4"))
        self.assertEqual(sum(1 for _ in M.frames_of(lead)), N.LEAD)
        M.write_lead(lead, torch.ones(N.LEAD, 640, 640, 3))  # White, so it shows where the join puts it.
        for record in folder.glob("joined_*.json"):
            record.unlink()
        path = self.run_it(text)["result"][0]
        ends = rows[0]["length"]
        white = [number for number, frame in enumerate(M.frames_of(path)) if number < ends + 5 and frame.mean() > 245]
        self.assertEqual(white, list(range(ends - N.LEAD, ends)))
        # A take kept over another part before it has the end of the wrong part, so the join leaves it out.
        again = json.loads(text)
        again["parts"][0]["seed"], again["parts"][1]["pick"] = 99, rows[1]["key"]
        path = self.run_it(json.dumps(again))["result"][0]
        self.assertFalse([frame for number, frame in enumerate(M.frames_of(path)) if number < ends + 5 and frame.mean() > 245])

    def test_every_part_keeps_the_colours_of_the_one_before(self):
        torch.manual_seed(1)
        real = torch.randn(1, 24, 47, 8, 8)
        before = real[:, :, :12]
        harsher = real * 1.03 + 0.02  # What H3 does to a part it carries on from.
        self.assertLess(float((N.steady(harsher, before) - real).abs().max()), 0.001)
        flat = N.steady(torch.zeros(1, 24, 47, 8, 8), before)
        self.assertTrue(bool(torch.isfinite(flat).all()))

    def test_run_redo_and_join(self):
        path = self.run_it(project())["result"][0]
        self.assertEqual(self.made(), 2)
        rows = N.planned(N.read_studio(project()))
        frames = sum(row["length"] for row in rows)
        self.assertEqual(sum(1 for _ in M.frames_of(path)), frames)
        sound = M.read_sound(path)
        self.assertAlmostEqual(sound["waveform"].shape[-1] / 48000, frames / 24, delta=0.05)
        # The next part starts on the exact end of the one before, not on a clip of it.
        self.assertNotIn("MiniMaxH3AddGuide", [name for name, _ in calls])
        guide = self.guides()[1][0]
        self.assertEqual((guide["resolved_frame_index"], tuple(guide["latent"].shape)), (0, (1, 24, 12, 40, 40)))
        self.assertEqual(guide["audio_latent"].shape[-1], 65)
        self.assertAlmostEqual(float(guide["latent"][:, :, -1].mean()), 0.8, delta=0.001)
        shift = next(inputs for name, inputs in calls if name == "MiniMaxH3SigmaShift")
        self.assertEqual((shift["shift_video"], shift["shift_audio"]), (12.0, 3.0))
        calls.clear()
        self.assertEqual(self.run_it(project())["result"][0], path)
        self.assertEqual(calls, [])
        again = json.loads(project())
        again["parts"][1]["seed"] = 7
        self.assertNotEqual(self.run_it(json.dumps(again))["result"][0], path)
        self.assertEqual(self.made(), 1)

    def test_a_lora_for_one_part_only(self):
        parts = [{"id": name, "text": text, "seconds": 3} for name, text in (("aaaa", "It wakes up."), ("bbbb", "It runs."), ("cccc", "It stops."))]
        words = {"project": "lora", "parts": parts}
        self.run_it(project(**words, setup="A", until="bbbb"))
        self.assertEqual(self.made(), 2)
        calls.clear()
        report = N.plan_report(project(**words, setup="B"))["parts"]
        self.assertEqual([(part["ready"], part["other"]) for part in report], [(True, True), (True, True), (False, False)])
        path = self.run_it(project(**words, setup="B"))["result"][0]
        self.assertEqual(self.made(), 1)  # Part 3, and nothing before it.
        calls.clear()
        self.assertEqual(self.run_it(project(**words, setup="A"))["result"][0], path)  # Put back, the video is still finished.
        self.assertEqual(calls, [])
        parts[2]["seed"] = 99  # Redo on part 3.
        self.run_it(project(**words, setup="A", until="cccc"))
        self.assertEqual(self.made(), 1)
        self.assertEqual([part["other"] for part in N.plan_report(project(**words, setup="A"))["parts"]], [False] * 3)

    def test_the_size_of_a_turned_picture_is_read_once(self):
        from unittest import mock

        from PIL import Image
        (Path(BASE) / "input").mkdir(parents=True, exist_ok=True)
        for end in ("jpg", "png"):
            for turn in range(1, 9):
                path = Path(BASE) / "input" / f"turn{turn}.{end}"
                exif = Image.Exif()
                exif[0x0112] = turn
                Image.new("RGB", (60, 40)).save(path, exif=exif)
                self.assertEqual(M.picture_size(path.name), (60, 40) if turn < 5 else (40, 60), (end, turn))
                with mock.patch.object(Image, "open", side_effect=AssertionError("read again")):
                    M.picture_size(path.name)
        Image.new("RGB", (30, 90)).save(path)
        self.assertEqual(M.picture_size(path.name), (30, 90))

    def test_a_name_in_part_two_keeps_part_one(self):
        for number in (1, 2):
            from PIL import Image
            (Path(BASE) / "input").mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 64), (number * 90, 40, 40)).save(Path(BASE) / "input" / f"name{number}.png")
        words = {"project": "names", "mode": "refs", "pictures": [{"file": "name1.png", "job": "person"}, {"file": "name2.png", "job": "person"}]}
        one = {"id": "aaaa", "text": "Two men walk.", "seconds": 3}
        two = {"id": "bbbb", "text": "@1 sits down.", "seconds": 3}
        self.run_it(project(**words, parts=[one]))
        asked = N.plan_report(project(**words, parts=[one]))["prompts"][0]
        calls.clear()
        report = N.plan_report(project(**words, parts=[one, two]))
        self.assertEqual([(part["ready"], part["renamed"]) for part in report["parts"]], [(True, True), (False, False)])
        self.assertEqual(report["prompts"][0], asked)  # What is on screen was made with this one.
        self.run_it(project(**words, parts=[one, two]))
        self.assertEqual(self.made(), 1)
        calls.clear()
        self.run_it(project(**words, parts=[one, two]))
        self.assertEqual(calls, [])
        self.run_it(project(**words, parts=[{**one, "seed": 9}, two], until="aaaa"))
        pictures = next(inputs for name, inputs in calls if name == "MiniMaxH3ReferenceToVideo")["ref_images"]
        self.assertEqual(len(pictures), len(N.part_pictures(N.read_studio(project(**words, parts=[one, two])), 0)))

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

    def test_the_video_up_to_a_part_holds_the_takes_on_screen(self):
        first = json.loads(project(project="upto", until="aaaa"))
        mark = lambda: N.join_record(N.read_studio(json.dumps(first)), N.planned(N.read_studio(json.dumps(first)))[:1], "clip")
        self.run_it(json.dumps(first))
        self.assertTrue(N.joined_before(*mark()))
        first["parts"][0]["seed"] = 9
        self.assertFalse(N.joined_before(*mark()))  # The file is there, and holds another take.
        self.run_it(json.dumps(first))
        self.assertTrue(N.joined_before(*mark()))
        self.assertEqual(len(list((Path(BASE) / "output/h3_studio/upto").glob("up_to_part_1*.mp4"))), 1)

    def test_the_panel_finds_the_finished_video_of_older_takes(self):
        first = project(project="back")
        path = self.run_it(first)["result"][0]
        again = json.loads(first)
        again["parts"][1]["seed"], again["until"] = 9, "bbbb"
        self.run_it(json.dumps(again))
        self.assertEqual(N.plan_report(first, "clip")["joined"], {"filename": Path(path).name, "subfolder": "", "type": "output"})
        self.assertIsNone(N.plan_report(project(project="nothing"), "clip")["joined"])

    def test_the_sound_does_not_stop_where_a_part_runs_on(self):
        for cut in (False, True):
            text = json.loads(project(project=f"sound{int(cut)}"))
            text["parts"][1]["cut"] = cut
            path = self.run_it(json.dumps(text))["result"][0]
            ends = N.planned(N.read_studio(json.dumps(text)))[0]["length"] * 2000
            low = float(M.read_sound(path)["waveform"][0, 0, ends - 2400 : ends + 2400].min())
            (self.assertLess if cut else self.assertGreater)(low, 0.1 if cut else 0.23)

    def test_its_own_prompt_does_not_need_the_words(self):
        text = json.loads(project(project="unread", mode="refs", story="", pictures=[{"file": "a.png", "job": "place"}]))
        text["parts"][1]["text"] = "@4 waves."
        self.assertIn("@4", N.plan_report(json.dumps(text))["problem"])
        text["parts"][1]["raw"] = "Exactly this."
        report = N.plan_report(json.dumps(text))
        self.assertEqual((report["problem"], report["prompts"][1], report["written"][1]), ("", "Exactly this.", ""))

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

    def test_a_song_they_sing(self):
        ramp = np.repeat(np.linspace(0, 0.9, 8 * 48000, dtype=np.float32)[None], 2, 0)  # Loudness says which second it is.
        M.write_sound(Path(BASE) / "input/song.flac", ramp, 48000)
        text = json.loads(project(project="sung", song={"file": "song.flac", "sing": True, "start": 1}))
        path = self.run_it(json.dumps(text))["result"][0]
        rows = N.planned(N.read_studio(json.dumps(text)))
        heard = [inputs for name, inputs in calls if name == "MiniMaxH3AddGuide"]
        self.assertEqual([guide["frame_idx"] for guide in heard], [0, 0])
        for guide, row in zip(heard, rows):  # Each part hears its own stretch, the seconds it starts on included.
            second = 1 + (row["at"] - row["carry"]) / 24
            self.assertAlmostEqual(float(guide["audio"]["waveform"][0, 0, 0]), second * 0.9 / 8, delta=0.002)
            self.assertAlmostEqual(guide["audio"]["waveform"].shape[-1] / 48000, row["frames"] / 24, delta=0.025)
            steps = guide["audio"]["waveform"].shape[-1] / 48000 * N.SOUND_STEPS  # Part of a step makes H3 hear it late.
            self.assertAlmostEqual(steps, round(steps), delta=0.002)
        self.assertNotIn("audio_latent", self.guides()[1][0])
        for take, row in zip([M.read_sound(N.take_paths(N.project_folder(N.read_studio(json.dumps(text))), row["id"], row["key"])["sound"]) for row in rows], rows):
            self.assertAlmostEqual(float(take["waveform"][0, 0, 24000]), (1.5 + row["at"] / 24) * 0.9 / 8, delta=0.004)
        video = M.read_sound(path)["waveform"][0, 0]
        self.assertAlmostEqual(float(video[4 * 48000 - 4800 : 4 * 48000 + 4800].mean()), 5 * 0.9 / 8, delta=0.01)
        # A part where nobody sings hears no song, and not the singing before it either.
        calls.clear()
        text["parts"][1]["sings"] = False
        self.run_it(json.dumps(text))
        self.assertNotIn("MiniMaxH3AddGuide", [name for name, _ in calls])
        self.assertNotIn("audio_latent", self.guides()[0][0])
        # Too short a song is said before anything is made.
        calls.clear()
        text["parts"][1]["sings"], text["song"]["start"] = True, 6
        with self.assertRaisesRegex(ValueError, "Your song ends before part 2"):
            self.run_it(json.dumps(text))
        for start in (8, 60):
            text["song"]["start"] = start
            with self.assertRaisesRegex(ValueError, "past the end of your song, which runs 8 seconds"):
                self.run_it(json.dumps(text))
        self.assertEqual(calls, [])

    def test_a_song_starts_with_the_video_it_keeps_going(self):
        song = {"file": "song2.flac", "start": 0}
        M.write_sound(Path(BASE) / "input/song2.flac", np.full((2, 4 * 48000), 0.5, dtype=np.float32), 48000)
        wave = M.song_for(song, -39 / 24, 3)["waveform"][0, 0]
        self.assertEqual((wave.shape[0], float(wave[:77000].abs().max())), (3 * 48000, 0.0))
        self.assertGreater(float(wave[79000]), 0.4)

    def test_files_stay_in_comfys_folders(self):
        (Path(BASE) / "secret.png").write_bytes(b"x")
        for name in ("../secret.png", str(Path(BASE) / "secret.png"), "../secret.png [output]"):
            with self.assertRaises(ValueError):
                M.media_path(name)


if __name__ == "__main__":
    unittest.main()
