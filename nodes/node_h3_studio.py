"""H3 Studio: a whole MiniMax H3 video planned, made and fixed in one node.

The panel keeps the project: a main prompt, a row of parts with their own
seconds and words, and the pictures, clip and sounds they use. One run makes
every part that has no saved take yet. Each part starts on the end of the one
before it, picture and sound, and is saved the moment it is done.
"""

from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path
import random
import time

from ._route_errors import safe_route_error
from ._studio_media import (
    clip_seconds, end_of_take, join_takes, media_mark, media_path, picture_size, read_clip, read_end, read_picture, read_sound,
    song_for, sound_seconds, video_size, write_end, write_lead, write_take,
)
from ._studio_plan import (
    CARRY, FPS, LONGEST, READS_ALONG, REFS, START, digest, minutes_left, plan, problem_in, read_studio,
    note_setups, part_pictures, sings_in, speaks, steps_in, sung_song, take_paths, used_pictures, used_video, used_voice, wanted,
)
from ._studio_prompt import ask_for_parts, part_prompt, read_parts, written_prompt

EVENT = "ausboss.h3_studio"
FOLDER = "h3_studio"
VOICE_SECONDS = 10
LEAD = 22  # How many frames of the part before are made again with the part that carries on from it.
SOUND_STEPS = 40  # H3's own sound has this many steps a second.
MODEL_INPUTS = ("model", "ref_model", "clip", "vae", "audio_vae", "writer")
NEEDS = {
    "model": "Connect MiniMax H3's text and frames model (fl2va) to model.",
    "ref_model": "Connect MiniMax H3's reference model (ref2va) to ref_model. The References mode runs on it.",
    "clip": "Connect H3's text encoder to clip.",
    "vae": "Connect H3's video VAE to vae.",
    "audio_vae": "Connect H3's audio VAE to audio_vae.",
    "writer": "Connect a small text model, such as Qwen3-VL 8B, to writer. It writes the parts for you.",
}
PIKA_STEPS = (1.0, 0.972973, 0.923077, 0.8, 0.571429, 0.333333, 0.0)
SAMPLING = {
    "sampling_mode": "on", "temperature": 0.7, "top_k": 40, "top_p": 0.95, "min_p": 0.0, "repetition_penalty": 1.0,
    "presence_penalty": 0.0,
}


def project_folder(studio):
    import folder_paths

    return Path(folder_paths.get_output_directory()) / FOLDER / (studio.project or "unsaved")


def own_shape(studio):
    """The first picture's shape, or the clip's, for a video that keeps it."""
    if studio.shape != "own":
        return None
    video = used_video(studio)
    try:
        if video is not None:
            return video_size(video["file"])
        pictures = used_pictures(studio)
        return picture_size(pictures[0]["file"]) if pictures else None
    except (ValueError, OSError, IndexError):
        return None


def planned(studio):
    return plan(studio, project_folder(studio), media_mark, own_shape(studio))


def song_length(studio):
    """The seconds of the song from where it starts, or 0 when that is not known."""
    try:
        return max(0.0, sound_seconds(studio.song["file"]) - studio.song["start"]) if studio.song else 0.0
    except (ValueError, OSError):
        return 0.0


def song_problem(studio, rows):
    """Says what is wrong with where the song starts, or which part comes after its end, before anything is made."""
    try:
        whole = sound_seconds(studio.song["file"]) if studio.song else 0.0
    except (ValueError, OSError):
        whole = 0.0
    if whole and studio.song["start"] >= whole - 0.5:
        return f"Song from is past the end of your song, which runs {whole:.0f} seconds. Pick an earlier second."
    length = song_length(studio) if sung_song(studio) else 0.0
    late = next((row for row in rows if length and row["song"] and row["at"] / FPS >= length - 0.5), None)
    return f"Your song ends before part {late['index'] + 1}. Take that part out, or turn Sings off on it." if late else ""


def whole_steps(seconds):
    """Seconds filled up to whole steps of H3's own sound. With part of a step left over, H3 hears it a few ms late."""
    return math.ceil(round(seconds * SOUND_STEPS, 6)) / SOUND_STEPS


def needed_inputs(studio, rows):
    """Only what this run will use, so a run with every part saved loads no model at all."""
    if studio.task == "write":
        return ["writer"]
    if all(row["ready"] for row in wanted(rows, studio.until)):
        return []
    return ["ref_model" if studio.mode == REFS else "model", "clip", "vae", "audio_vae"]


def core(name, **inputs):
    """Runs one of ComfyUI's own nodes and gives back its outputs."""
    import nodes

    found = nodes.NODE_CLASS_MAPPINGS.get(name)
    if found is None:
        raise RuntimeError(f"This ComfyUI has no {name} node. Update ComfyUI: MiniMax H3 needs a newer one.")
    if hasattr(found, "define_schema"):
        return tuple(found.execute(**inputs).result)
    return tuple(getattr(found(), found.FUNCTION)(**inputs))


def let_go():
    """What ComfyUI tidies up after each node, done after each part too."""
    import comfy.memory_management
    import comfy.model_management

    if getattr(comfy.memory_management, "aimdo_enabled", False):
        import comfy_aimdo.model_vbar

        comfy.model_management.reset_cast_buffers()
        comfy_aimdo.model_vbar.vbars_reset_watermark_limits()
    comfy.model_management.soft_empty_cache()


def steady(video, before):
    """A part in the colours and contrast of the one before it.

    Both hold the same moment: the end of the part before, and H3's copy of it at the start of this part. H3's copy comes
    out a little harsher every time, and over a long video that adds up. So the difference is taken out of the whole part."""
    copy = video[:, :, : before.shape[2]]
    over = (0, 2, 3, 4)
    level, wanted_level = copy.mean(over, keepdim=True), before.mean(over, keepdim=True)
    spread = before.std(over, keepdim=True) / copy.std(over, keepdim=True).clamp(min=1e-4)
    return (video - level) * spread.clamp(0.8, 1.25) + wanted_level


class Run:
    """One queued run of a studio node."""

    def __init__(self, studio, rows, models, node_id):
        self.studio, self.rows, self.models, self.node_id = studio, rows, models, node_id
        self.folder = project_folder(studio)

    def say(self, **words):
        try:
            from server import PromptServer

            server = PromptServer.instance
            server.send_sync(EVENT, {"node": self.node_id, "project": self.studio.project, **words}, server.client_id)
        except Exception:  # A run never stops because nobody is listening.
            pass

    def speed(self):
        if self.studio.speed != "auto":
            return self.studio.speed
        return "pika 6" if self.studio.mode == REFS else "turbo 8"

    def sampler(self):
        """(model, sampler, sigmas) for the speed LoRA in use."""
        import torch

        model = self.models["ref_model" if self.studio.mode == REFS else "model"]
        if self.speed() == "pika 6":
            return model, core("KSamplerSelect", sampler_name="lcm")[0], torch.tensor(PIKA_STEPS)
        # H3's own shift. At 6 the 8 step LoRA often left dark flecks or white scratches in the picture.
        model = core("MiniMaxH3SigmaShift", model=model, shift_video=12.0, shift_audio=3.0)[0]
        sigmas = core("BasicScheduler", model=model, scheduler="simple", steps=8, denoise=1.0)[0]
        return model, core("KSamplerSelect", sampler_name="res_multistep")[0], sigmas

    def stretch(self, row):
        """The clip's frames a part watches, the carried ones included."""
        video = used_video(self.studio)
        start = video["start"] + (row["at"] - row["carry"]) / FPS
        frames = row["frames"]
        if video["end"] > video["start"]:
            frames = min(frames, round((video["end"] - start) * FPS))
        clip = read_clip(video["file"], max(0.0, start), frames) if frames >= 5 else None
        if clip is None or clip.shape[0] < 5:
            raise ValueError(f"Your video ends before part {row['index'] + 1}. Use fewer or shorter parts, or a longer video.")
        return clip, max(0.0, start)

    def start_of(self, row):
        """(frames, sound) a part starts on, or (None, None) for a fresh start."""
        if row["keeps"]:
            video = used_video(self.studio)
            end = video["end"] or clip_seconds(video["file"])
            start = max(0.0, end - row["carry"] / FPS)
            frames = read_clip(video["file"], start, row["carry"])
            if frames is None or frames.shape[0] < row["carry"]:
                raise ValueError("The video to keep going from is too short. It needs 2 seconds at least.")
            return frames, read_sound(media_path(video["file"]), start, row["carry"] / FPS)
        if row["follows"]:
            before = self.rows[row["index"] - 1]
            return end_of_take(take_paths(self.folder, before["id"], before["key"]), row["carry"])
        return None, None

    def end_before(self, row):
        """The end of the part before as H3 made it, for a part that carries on from it. None when it was not kept."""
        if not row["follows"] or row["carry"] != CARRY:
            return None
        before = self.rows[row["index"] - 1]
        end = read_end(take_paths(self.folder, before["id"], before["key"])["end"])
        if end is None or tuple(end["video"].shape[2:]) != (steps_in(CARRY), row["height"] // 16, row["width"] // 16):
            return None
        return end

    def conditioning(self, row, prompt, end=None):
        """What H3 gets to see and hear for one part: (positive, latent)."""
        studio, models = self.studio, self.models
        size = {"width": row["width"], "height": row["height"], "length": row["frames"]}
        pictures, video = used_pictures(studio), used_video(studio)
        reads = video is not None and video["job"] in READS_ALONG
        clip_from = 0.0
        if studio.mode == REFS:
            refs = {
                "ref_images": {f"ref_image_{number}": read_picture(picture["file"]) for number, picture in enumerate(part_pictures(studio, row["index"]).values())},
                "ref_videos": {}, "ref_video_audios": {}, "ref_audios": {},
            }
            if reads:
                refs["ref_videos"]["ref_video_0"], clip_from = self.stretch(row)
            voice = used_voice(studio)
            if voice is not None and speaks(studio, row["part"]):
                sound = read_sound(media_path(voice["file"]), voice["start"], VOICE_SECONDS)
                if sound is None:
                    raise ValueError("Your voice clip has no sound from that second on. Pick another one.")
                refs["ref_audios"]["ref_audio_0"] = sound
            positive, latent = core(
                "MiniMaxH3ReferenceToVideo", clip=models["clip"], prompt=prompt, ref_image_size="match", vae=models["vae"],
                audio_vae=models["audio_vae"], **size, **refs,
            )
        else:
            frames = {}
            if studio.mode == START and pictures:
                if row["index"] == 0 and not row["keeps"]:
                    frames["first_frame"] = read_picture(pictures[0]["file"])
                if row["last"] and len(pictures) > 1:
                    frames["last_frame"] = read_picture(pictures[1]["file"])
            positive, latent = core("MiniMaxH3ImageToVideo", clip=models["clip"], vae=models["vae"], prompt=prompt, **size, **frames)

        images, sound = self.start_of(row) if end is None else (None, None)
        # The clip's own sound for the whole part, so the mouths follow it.
        along = read_sound(media_path(video["file"]), clip_from, whole_steps(row["frames"] / FPS)) if reads and video["keep_sound"] else None
        if sings_in(studio, row["part"]):
            # H3 hears the part of the song that plays here, the carried seconds included.
            along = song_for(studio.song, (row["at"] - row["carry"]) / FPS, whole_steps(row["frames"] / FPS))
        quiet = sung_song(studio) is not None and along is None  # Nobody sings here, so the singing before it is not carried on.
        sound = along or (None if quiet else sound)
        if end is not None:
            import node_helpers

            guides = list(positive[0][1].get("minimax_keyframes", []))
            guide = {"resolved_frame_index": 0, "latent": end["video"]}
            if along is None and not quiet:
                guide["audio_latent"] = end["audio"]
            positive = node_helpers.conditioning_set_values(positive, {"minimax_keyframes": [*guides, guide]})
        if images is not None or sound is not None:
            guide = {name: value for name, value in (("image", images), ("audio", sound)) if value is not None}
            positive = core(
                "MiniMaxH3AddGuide", positive=positive, latent=latent, frame_idx=0, vae=models["vae"],
                audio_vae=models["audio_vae"], **guide,
            )[0]
        return positive, latent

    def make(self, row, number, count):
        """Makes one part and saves it as a take."""
        import comfy.model_management
        import comfy.nested_tensor
        import torch

        comfy.model_management.throw_exception_if_processing_interrupted()
        began = time.time()
        prompt = part_prompt(self.studio, row)
        self.say(part=row["id"], state="making", number=number, count=count)
        logging.info("AusBoss H3 Studio | part %d of %d, %d frames", row["index"] + 1, len(self.rows), row["frames"])
        end = self.end_before(row)
        positive, latent = self.conditioning(row, prompt, end)
        model, sampler, sigmas = self.sampler()
        guider = core("BasicGuider", model=model, conditioning=positive)[0]
        noise = core("RandomNoise", noise_seed=row["seed"])[0]
        made = core("SamplerCustomAdvanced", noise=noise, guider=guider, sampler=sampler, sigmas=sigmas, latent_image=latent)[0]
        del positive, latent, guider, model
        self.say(part=row["id"], state="saving", number=number, count=count)
        video, sound = (piece.cpu().float() for piece in made["samples"].tensors)
        if end is not None:
            # The real end of the part before takes the place of H3's copy of it, so the two run into each other.
            video = steady(video, end["video"])
            video = torch.cat([end["video"], video[:, :, end["video"].shape[2] :]], 2)
        made = {"samples": comfy.nested_tensor.NestedTensor((video, sound))}
        if self.studio.tiled:
            images = core("VAEDecodeTiled", samples=made, vae=self.models["vae"], tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8)[0]
        else:
            images = core("VAEDecode", samples=made, vae=self.models["vae"])[0]
        audio = core("VAEDecodeAudio", samples=made, vae=self.models["audio_vae"])[0]
        images = images.reshape(-1, *images.shape[-3:])
        lead, images = images[: row["carry"]], images[row["carry"] :]
        audio = {"waveform": audio["waveform"][..., round(row["carry"] / FPS * audio["sample_rate"]) :], "sample_rate": audio["sample_rate"]}
        if row["song"]:  # Its take plays the song itself, not H3's copy of it.
            audio = song_for(self.studio.song, row["at"] / FPS, images.shape[0] / FPS) or audio
        paths = take_paths(self.folder, row["id"], row["key"])
        self.folder.mkdir(parents=True, exist_ok=True)
        write_take(paths, images, audio)
        if end is not None:
            write_lead(paths["lead"], lead[-LEAD:])
        whole = round(row["frames"] / FPS * SOUND_STEPS)
        write_end(paths["end"], video[:, :, -steps_in(CARRY) :], sound[..., :whole][..., -round(CARRY / FPS * SOUND_STEPS) :])
        notes = {
            "itself": row["itself"], "before": row["before"], "width": row["width"], "height": row["height"],
            "frames": int(images.shape[0]), "all_frames": row["frames"], "seed": row["seed"], "text": row["part"].text,
            "prompt": prompt, "song": row["song"], "setup": self.studio.setup, "shown": row["shown"], "had": row["had"], "took": round(time.time() - began, 1), "made": round(time.time(), 1),
        }
        paths["notes"].write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
        let_go()
        self.say(part=row["id"], state="made", number=number, count=count, key=row["key"])

    def go(self):
        """Makes what is missing, up to the part the run asks for, and gives back the rows it covers."""
        rows = wanted(self.rows, self.studio.until)
        missing = [row for row in rows if not row["ready"]]
        for number, row in enumerate(missing, 1):
            self.make(row, number, len(missing))
        return wanted(planned(self.studio), self.studio.until)


def join_record(studio, rows, prefix):
    """(where the join of these takes is written down, a mark for exactly these takes with this sound and name)."""
    video, song = used_video(studio), studio.song
    mark = digest([
        [row["key"] for row in rows], [media_mark(song["file"]), song["start"], song["level"]] if song else None,
        bool(video and video["keep_sound"]), *(["sung"] if sung_song(studio) else []), "" if part_only(studio, rows) else prefix,
    ])
    # The video up to a part is one file that every new take of it replaces.
    return project_folder(studio) / (f"up_to_part_{len(rows)}.json" if part_only(studio, rows) else f"joined_{mark}.json"), mark


def part_only(studio, rows):
    """Whether this is the video up to a part on the way to the finished one."""
    return len(rows) < len(studio.parts) and not studio.save


def joined_before(record, mark):
    """The video a join was saved as, or an empty string when there is none any more."""
    import folder_paths

    output = os.path.realpath(folder_paths.get_output_directory())
    try:
        saved = json.loads(record.read_text(encoding="utf-8"))
        path = os.path.realpath(os.path.join(output, saved["file"]))
        return path if saved.get("mark", mark) == mark and os.path.commonpath([output, path]) == output and os.path.isfile(path) else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def joined(run, rows, prefix, notes):
    """The finished video's path. The same takes with the same sound are joined once."""
    import folder_paths

    studio, folder = run.studio, run.folder
    video, song = used_video(studio), studio.song
    record, mark = join_record(studio, rows, prefix)
    path = joined_before(record, mark)
    if path:
        return path
    output = os.path.realpath(folder_paths.get_output_directory())
    width, height, frames = rows[0]["width"], rows[0]["height"], sum(row["length"] for row in rows)
    if part_only(studio, rows):
        record.unlink(missing_ok=True)  # What it says is not true from here on.
        path = str(folder / f"up_to_part_{len(rows)}.mp4")
    else:
        place, name, counter, _, _ = folder_paths.get_save_image_path(prefix, output, width, height)
        path = os.path.join(place, f"{name}_{counter:05}_.mp4")
    sound = None
    if video is not None and video["keep_sound"] and video["job"] in READS_ALONG:
        sound = read_sound(media_path(video["file"]), video["start"], frames / FPS)
    under, fade = None, False
    if song is not None:
        music = read_sound(media_path(song["file"]), song["start"], frames / FPS)
        if song["sing"]:
            sound, fade = music or sound, True
        else:
            under = (music, song["level"]) if music is not None else None
    run.say(state="joining", count=len(rows))
    takes = [take_paths(folder, row["id"], row["key"]) for row in rows]
    for take, row in zip(takes, rows):
        if row["jumps"]:  # A kept take that was made for another part before it.
            take.pop("lead")
        take["runs_on"] = row["carry"] == CARRY and row["follows"] and not row["jumps"]
    join_takes(path, takes, width, height, sound, under, notes, fade)
    record.write_text(json.dumps({"file": os.path.relpath(path, output), "mark": mark}), encoding="utf-8")
    return path


def file_of(path):
    """A file of the output folder, the way ComfyUI's own viewer asks for it."""
    import folder_paths

    inside = os.path.relpath(path, os.path.realpath(folder_paths.get_output_directory()))
    return {"filename": os.path.basename(inside), "subfolder": os.path.dirname(inside).replace(os.sep, "/"), "type": "output"}


class AusBossH3Studio:
    DESCRIPTION = (
        "Make a long video part by part. Write what it is about and a line for each part (0-5s, 5-10s and on). Make a part, "
        "look at it, redo it if you want, then make the next one, which carries on from it. Runs on MiniMax H3."
    )
    SEARCH_ALIASES = ["ausboss", "minimax h3", "h3 director", "long video", "timeline", "storyboard", "extend video", "shots"]
    CATEGORY = "\U0001f18e AusBoss/Video"
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        def lazy(kind, words):
            return (kind, {"lazy": True, "tooltip": words})

        return {
            "required": {
                "studio": ("STRING", {"default": "", "multiline": True, "dynamicPrompts": False, "tooltip": "The project. The panel fills this in."}),
                "filename_prefix": ("STRING", {"default": "h3_studio", "tooltip": "What the finished video's file is called."}),
            },
            "optional": {
                "model": lazy("MODEL", "H3's text and frames model (fl2va), with its speed LoRA. Words and Start picture run on it."),
                "ref_model": lazy("MODEL", "H3's reference model (ref2va), with its speed LoRA. References runs on it."),
                "clip": lazy("CLIP", "H3's text encoder."),
                "vae": lazy("VAE", "H3's video VAE."),
                "audio_vae": lazy("VAE", "H3's audio VAE."),
                "writer": lazy("CLIP", "Optional: a small text model such as Qwen3-VL 8B. It writes the parts from your idea."),
            },
            "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO", "unique_id": "UNIQUE_ID"},
        }

    RETURN_TYPES = ("VIDEO", "STRING")
    RETURN_NAMES = ("video", "prompts")
    OUTPUT_TOOLTIPS = ("The finished video with its sound.", "The prompt H3 got for each part.")
    FUNCTION = "run"

    @classmethod
    def IS_CHANGED(cls, studio, filename_prefix="", **_):
        try:
            project = read_studio(studio)
            if project.task == "write":
                return random.random()
            rows = wanted(planned(project), project.until)
            if not rows or not all(row["ready"] for row in rows):
                return random.random()
            return digest([row["key"] for row in rows])
        except (ValueError, OSError):
            return random.random()

    def check_lazy_status(self, studio, **given):
        project = read_studio(studio)
        return [name for name in needed_inputs(project, planned(project)) if name in given and given[name] is None]

    def run(self, studio, filename_prefix="h3_studio", prompt=None, extra_pnginfo=None, unique_id=None, **models):
        project = read_studio(studio)
        if project.task == "write":
            return self.write(project, models)
        problem = problem_in(project)
        if problem:
            raise ValueError(problem)
        rows = planned(project)
        for name in needed_inputs(project, rows):
            if models.get(name) is None:
                raise ValueError(NEEDS[name])
        problem = song_problem(project, wanted(rows, project.until))
        if problem:
            raise ValueError(problem)
        work = Run(project, rows, models, str(unique_id))
        rows = work.go()
        notes = {}
        try:
            from comfy.cli_args import args

            if not args.disable_metadata:
                if prompt is not None:
                    notes["prompt"] = json.dumps(prompt)
                for name, value in (extra_pnginfo or {}).items():
                    notes[name] = json.dumps(value)
        except ImportError:
            pass
        path = joined(work, rows, filename_prefix, notes)
        from comfy_api.latest import InputImpl

        prompts = "\n\n".join(f"--- Part {row['index'] + 1} ---\n{prompt_of(project, row)}" for row in rows)
        shown = {**file_of(path), "whole": len(rows) == len(work.rows)}
        shown["saved"] = project.save
        video = InputImpl.VideoFromFile(path)
        if not shown["whole"]:
            # What comes after this node waits for the finished video instead of getting every part on its way there.
            from comfy_execution.graph_utils import ExecutionBlocker

            video = prompts = ExecutionBlocker(None)
        return {"ui": {"ausboss_h3_studio": [shown]}, "result": (video, prompts)}

    def write(self, project, models):
        """Asks the small text model for one line for each part. Nothing changes until the user takes them."""
        from comfy_execution.graph import ExecutionBlocker

        if models.get("writer") is None:
            raise ValueError(NEEDS["writer"])
        rows = planned(project)
        if not rows:
            raise ValueError("Add the parts first. Their number and seconds tell the model how many lines to write.")
        pictures = used_pictures(project)
        picture = read_picture(pictures[0]["file"]) if pictures else None
        answer = core(
            "TextGenerate", clip=models["writer"], prompt=ask_for_parts(project, rows), max_length=80 * len(rows) + 200,
            sampling_mode={**SAMPLING, "seed": random.randrange(2**31)}, image=picture,
        )[0]
        lines = read_parts(answer, len(rows))
        if not lines:
            raise ValueError("The text model gave no usable lines. Say a little more about the video and try again.")
        blocked = ExecutionBlocker(None)
        return {"ui": {"ausboss_h3_studio_draft": lines}, "result": (blocked, blocked)}


def prompt_of(studio, row):
    """The prompt behind what is on screen: the take's own, or the one the next take is made with."""
    if row["kept"] or row["renamed"]:
        prompt = next((take.get("prompt") for take in row["takes"] if take["key"] == row["key"]), "")
        if prompt:
            return prompt
    return part_prompt(studio, row)


def written_for(studio, row):
    """What the studio would write for a part. A part with its own prompt does not need it, so there it can be nothing."""
    try:
        return written_prompt(studio, row)
    except ValueError:
        if row["part"].raw:
            return ""
        raise


def plan_report(text, prefix="h3_studio"):
    """What the panel shows about a project before it runs."""
    studio = read_studio(text)
    rows = planned(studio)
    try:
        note_setups(project_folder(studio), rows)
    except OSError:
        pass  # A folder nobody can write in still shows its takes.
    parts = []
    for row in rows:
        takes = [
            {
                "key": take["key"], "video": f"{row['id']}_{take['key']}.mp4", "picture": f"{row['id']}_{take['key']}.jpg",
                "seconds": round(take["frames"] / FPS, 3), "text": take.get("text", ""), "seed": take.get("seed", 0),
                "fits": take.get("width") == row["width"] and take.get("height") == row["height"] and take.get("song") == row["song"],
            }
            for take in row["takes"]
        ]
        parts.append(
            {
                "id": row["id"], "at": round(row["at"] / FPS, 3), "seconds": round(row["length"] / FPS, 3), "ready": row["ready"], "other": row["other"], "renamed": row["renamed"],
                "why": row["why"], "carry": round(row["carry"] / FPS, 2), "key": row["key"], "kept": row["kept"], "jumps": row["jumps"], "takes": takes,
                "lyrics": row["lyrics"],
                # The number behind what is on screen: the kept take's own, or the one the next take is made with.
                "seed": next((take["seed"] for take in takes if row["kept"] and take["key"] == row["key"]), row["seed"]),
            }
        )
    try:
        prompts, written = [prompt_of(studio, row) for row in rows], [written_for(studio, row) for row in rows]
        problem = problem_in(studio) or song_problem(studio, rows)
    except ValueError as error:
        prompts, written, problem = [], [], problem_in(studio) or str(error)
    left = minutes_left(rows)
    path = joined_before(*join_record(studio, rows, prefix)) if rows and all(row["ready"] for row in rows) else ""
    return {
        "joined": file_of(path) if path else None,  # The finished video of the takes on screen.
        "parts": parts, "folder": f"{FOLDER}/{studio.project or 'unsaved'}", "prompts": prompts, "written": written, "problem": problem,
        "width": rows[0]["width"] if rows else 0, "height": rows[0]["height"] if rows else 0,
        "seconds": round(sum(row["length"] for row in rows) / FPS, 3), "minutes": None if left is None else round(left, 1),
        "song_seconds": round(song_length(studio), 3),
        "longest": {"fresh": LONGEST / FPS, "follows": (LONGEST - CARRY) / FPS},
    }


def _register_routes():
    try:
        from aiohttp import web
        from server import PromptServer
    except Exception:
        return
    if getattr(PromptServer, "instance", None) is None or getattr(PromptServer.instance, "_ausboss_h3_studio_routes", False):
        return
    PromptServer.instance._ausboss_h3_studio_routes = True

    @PromptServer.instance.routes.post("/ausboss/h3_studio/plan")
    async def read(request):
        try:
            body = await request.json()
            return web.json_response(plan_report(str(body.get("studio", ""))[:400000], str(body.get("name") or "h3_studio")[:200]))
        except (TypeError, ValueError, AttributeError, OSError) as error:
            return web.json_response({"error": safe_route_error(error)}, status=400)


_register_routes()

NODE_CLASS_MAPPINGS = {"AUSBOSS_NODES_H3Studio": AusBossH3Studio}
NODE_DISPLAY_NAME_MAPPINGS = {"AUSBOSS_NODES_H3Studio": "H3 Studio \U0001f18e"}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
