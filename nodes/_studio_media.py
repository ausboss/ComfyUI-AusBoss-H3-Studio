"""Reads and writes the studio's pictures, clips and sounds.

Every file comes from ComfyUI's input, output or temp folder and is named the
way ComfyUI names it ("clip.mp4 [output]"). Nothing else is opened.
"""

from __future__ import annotations

from collections import deque
from fractions import Fraction
from functools import lru_cache
import os

import numpy as np

from ._studio_plan import FPS

BT709 = 1


def media_path(name):
    """The file a panel names, inside one of ComfyUI's own folders."""
    import folder_paths

    plain, folder = folder_paths.annotated_filepath(str(name))
    folder = os.path.realpath(folder or folder_paths.get_input_directory())
    path = os.path.realpath(os.path.join(folder, plain))
    if os.path.commonpath([folder, path]) != folder or not os.path.isfile(path):
        raise ValueError(f"{os.path.basename(plain) or 'A file'} is not in ComfyUI's folder any more. Add it again.")
    return path


def media_mark(name):
    """Stands for a file's content in a part's key: a replaced file is a new one."""
    try:
        state = os.stat(media_path(name))
    except (ValueError, OSError):
        return [name, 0, 0]
    return [name, state.st_size, state.st_mtime_ns]


def picture_size(name):
    return _size_of(*media_mark(name)[1:], media_path(name))


@lru_cache(maxsize=64)
def _size_of(_size, _changed, path):
    """(width, height) as the picture is meant to be seen. A big one is slow to read, so each is read once."""
    from PIL import Image

    with Image.open(path) as picture:
        turned = picture.getexif().get(0x0112) in (5, 6, 7, 8)
        return picture.size[::-1] if turned else picture.size


def video_size(name):
    import av

    with av.open(media_path(name)) as clip:
        stream = clip.streams.video[0]
        return stream.width, stream.height


def read_picture(name):
    """An IMAGE of one picture. See-through parts turn white."""
    import torch
    from PIL import Image, ImageOps

    with Image.open(media_path(name)) as picture:
        picture = ImageOps.exif_transpose(picture)
        if "A" in picture.getbands() or "transparency" in picture.info:
            picture = picture.convert("RGBA")
            ground = Image.new("RGBA", picture.size, "white")
            picture = Image.alpha_composite(ground, picture)
        pixels = np.asarray(picture.convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(pixels.copy())[None]


def _pixels(frame, width=None, height=None):
    return frame.reformat(width=width, height=height, format="rgb24", src_colorspace=frame.colorspace if frame.colorspace != 2 else BT709).to_ndarray()


def read_clip(name, start, frames, most_pixels=1344 * 768):
    """frames of a clip at H3's 24 a second from start on, as an IMAGE. Fewer when the clip ends first."""
    import av
    import torch

    kept = []
    with av.open(media_path(name)) as clip:
        stream = clip.streams.video[0]
        stream.thread_type = "AUTO"
        scale = min(1.0, (most_pixels / (stream.width * stream.height)) ** 0.5)
        width, height = (max(2, round(side * scale / 2) * 2) for side in (stream.width, stream.height))
        begins = float((stream.start_time or 0) * stream.time_base)
        if start > 0:
            clip.seek(int((begins + start) / stream.time_base), stream=stream, backward=True)
        previous = None
        for frame in clip.decode(stream):
            if frame.pts is None:
                continue
            time = float(frame.pts * frame.time_base) - begins - start
            # Each of the 24 moments shows the frame that is on screen then.
            while previous is not None and len(kept) < frames and len(kept) / FPS < time - 1e-4:
                kept.append(previous)
            if len(kept) >= frames:
                break
            if time > -1.0:  # A seek lands on an earlier key frame; those frames only lead up to the start.
                previous = _pixels(frame, width, height)
        if previous is not None and len(kept) < frames:
            kept.append(previous)
    if not kept:
        return None
    return torch.from_numpy(np.stack(kept)).float() / 255.0


def clip_seconds(name):
    import av

    with av.open(media_path(name)) as clip:
        stream = clip.streams.video[0]
        if stream.duration:
            return float(stream.duration * stream.time_base)
        return float(clip.duration or 0) / av.time_base


def sound_seconds(name):
    """How long a sound runs. 0 when the file does not say."""
    import av

    with av.open(media_path(name)) as source:
        return float(source.duration or 0) / av.time_base


def song_for(song, seconds, length):
    """The stretch of a song that plays from a second of the video on. Before the video starts it is silent."""
    early = max(0.0, -seconds)
    sound = read_sound(media_path(song["file"]), song["start"] + max(0.0, seconds), length - early) if length > early else None
    if sound is not None and early:
        import torch

        quiet = torch.zeros(1, 2, round(early * sound["sample_rate"]))
        sound = {**sound, "waveform": torch.cat([quiet, sound["waveform"]], -1)}
    return sound


def read_sound(path, start=0.0, seconds=None, rate=48000):
    """An AUDIO in stereo, or None for a file with no sound."""
    import av
    import torch

    pieces = []
    with av.open(path) as source:
        if not source.streams.audio:
            return None
        stream = source.streams.audio[0]
        turn = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
        for frame in source.decode(stream):
            pieces.extend(piece.to_ndarray() for piece in turn.resample(frame))
        pieces.extend(piece.to_ndarray() for piece in turn.resample(None))
    if not pieces:
        return None
    wave = np.concatenate(pieces, axis=1)
    first = round(start * rate)
    wave = wave[:, first : None if seconds is None else first + round(seconds * rate)]
    return {"waveform": torch.from_numpy(wave.copy())[None], "sample_rate": rate} if wave.shape[1] else None


def fit_sound(audio, samples, rate):
    """(2, samples) of an AUDIO, cut or filled up with silence, at rate."""
    if audio is None:
        return np.zeros((2, samples), dtype=np.float32)
    wave = audio["waveform"][0].float().cpu().numpy()
    if wave.shape[0] == 1:
        wave = np.repeat(wave, 2, axis=0)
    wave = wave[:2]
    if int(audio["sample_rate"]) != rate:
        old = np.arange(wave.shape[1]) / audio["sample_rate"]
        new = np.arange(round(wave.shape[1] * rate / audio["sample_rate"])) / rate
        wave = np.stack([np.interp(new, old, channel) for channel in wave])
    wave = wave[:, :samples].astype(np.float32)
    return np.pad(wave, ((0, 0), (0, samples - wave.shape[1])))


class ClipWriter:
    """An mp4 that is written frame by frame, so a long video never sits in memory."""

    def __init__(self, path, width, height, rate, crf, notes=None):
        import av

        self.av = av
        self.file = av.open(str(path), "w", format="mp4", options={"movflags": "+faststart+use_metadata_tags"})
        for name, words in (notes or {}).items():
            self.file.metadata[name] = words
        self.video = self.file.add_stream("libx264", rate=FPS, options={"crf": str(crf), "preset": "fast"})
        self.video.width, self.video.height, self.video.pix_fmt = width, height, "yuv420p"
        self.video.time_base = Fraction(1, FPS)
        context = self.video.codec_context
        context.color_range, context.colorspace, context.color_primaries, context.color_trc = 1, BT709, BT709, BT709
        self.sound = self.file.add_stream("aac", rate=rate, layout="stereo")
        self.sound.bit_rate = 256000
        self.rate = rate
        self.count = 0

    def picture(self, pixels):
        frame = self.av.VideoFrame.from_ndarray(pixels, format="rgb24")
        frame = frame.reformat(format="yuv420p", dst_colorspace=BT709)
        frame.pts, frame.time_base = self.count, Fraction(1, FPS)
        self.count += 1
        self.file.mux(self.video.encode(frame))

    def close(self, wave):
        self.file.mux(self.video.encode())
        frame = self.av.AudioFrame.from_ndarray(np.ascontiguousarray(wave.astype(np.float32)), format="fltp", layout="stereo")
        frame.sample_rate, frame.pts, frame.time_base = self.rate, 0, Fraction(1, self.rate)
        self.file.mux(self.sound.encode(frame))
        self.file.mux(self.sound.encode())
        self.file.close()


def write_sound(path, wave, rate):
    """The exact sound of a take, for the next part to start on and for the join."""
    import av

    with av.open(str(path), "w", format="flac") as file:
        stream = file.add_stream("flac", rate=rate, layout="stereo")
        whole = np.clip(np.round(wave.T.reshape(1, -1) * 32767), -32768, 32767).astype(np.int16)
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(whole), format="s16", layout="stereo")
        frame.sample_rate, frame.pts, frame.time_base = rate, 0, Fraction(1, rate)
        file.mux(stream.encode(frame))
        file.mux(stream.encode())


def as_bytes(image):
    return (image[..., :3].clamp(0, 1) * 255).round().byte().cpu().numpy()


def write_take(paths, images, audio):
    """A part's clip, its exact sound and a small picture. The notes go last, by the caller: they say it is whole."""
    from PIL import Image

    rate = int(audio["sample_rate"]) if audio else 48000
    count, height, width = images.shape[:3]
    wave = fit_sound(audio, round(count / FPS * rate), rate)
    part = paths["video"].with_suffix(".part")
    writer = ClipWriter(part, width, height, rate, crf=10)
    for image in images:
        writer.picture(as_bytes(image))
    writer.close(wave)
    write_sound(paths["sound"], wave, rate)
    small = Image.fromarray(as_bytes(images[min(count - 1, 12)]))
    small.thumbnail((320, 320))
    small.save(paths["picture"], quality=85)
    os.replace(part, paths["video"])


def write_lead(path, images):
    """The end of the part before, made again so it runs into this one. The join shows it instead of the old end."""
    count, height, width = images.shape[:3]
    part = path.with_suffix(".part")
    writer = ClipWriter(part, width, height, 48000, crf=10)
    for image in images:
        writer.picture(as_bytes(image))
    writer.close(fit_sound(None, count * 48000 // FPS, 48000))
    os.replace(part, path)


def write_end(path, video, audio):
    """The end of a take the way H3 made it, before it became a clip. The next part starts on this exact picture."""
    from safetensors.torch import save_file

    part = path.with_suffix(".part")
    save_file({"video": video.float().cpu().contiguous(), "audio": audio.float().cpu().contiguous()}, str(part))
    os.replace(part, path)


def read_end(path):
    """What write_end kept, or None for a take from before there was one."""
    from safetensors.torch import load_file

    try:
        kept = load_file(str(path))
    except Exception:  # Missing or cut short: the part starts on the clip's frames instead.
        return None
    return kept if {"video", "audio"} <= set(kept) else None


def frames_of(path):
    import av

    with av.open(str(path)) as clip:
        stream = clip.streams.video[0]
        stream.thread_type = "AUTO"
        for frame in clip.decode(stream):
            yield _pixels(frame)


def end_of_take(paths, count):
    """The last frames of a take and the sound under them, for the next part to start on."""
    import torch

    last = deque(frames_of(paths["video"]), maxlen=count)
    sound = read_sound(str(paths["sound"]))
    if sound is not None:
        sound["waveform"] = sound["waveform"][..., -round(count / FPS * sound["sample_rate"]) :]
    return torch.from_numpy(np.stack(last)).float() / 255.0, sound


def with_lead(frames, lead):
    """The frames of a take, its last ones swapped for lead."""
    held = deque()
    for pixels in frames:
        held.append(pixels)
        if len(held) > len(lead):
            yield held.popleft()
    yield from lead if len(held) == len(lead) else held


def join_takes(path, takes, width, height, sound=None, song=None, notes=None, fade=False, step=lambda done: None):
    """One video of the takes, in order. sound replaces what H3 made, and song goes under it: (AUDIO, level).
    fade lets the last second of sound die away, for a song that is longer than the video.

    A take with a "lead" shows how the one before it ends, so nothing jumps where they meet. The sound of one that
    "runs_on" goes straight through: it only starts on the level the one before ends on."""
    rate, waves = 48000, []
    writer = ClipWriter(path, width, height, rate, crf=16, notes=notes)
    for number, take in enumerate(takes):
        before = writer.count
        after = takes[number + 1].get("lead") if number + 1 < len(takes) else None
        lead = list(frames_of(after)) if after is not None and os.path.isfile(after) else []
        for pixels in with_lead(frames_of(take["video"]), lead):
            writer.picture(pixels)
        samples = round(writer.count / FPS * rate) - round(before / FPS * rate)
        wave = read_sound(str(take["sound"]), rate=rate)
        short = 0 if wave is None else samples - wave["waveform"].shape[-1]
        wave = fit_sound(wave, samples, rate)
        if 0 < short < 480:  # Another sample rate can leave it a few samples short. That is not a silence.
            wave[:, -short:] = wave[:, -short - 1 : -short]
        up = np.linspace(0, 1, min(240, samples), dtype=np.float32)  # 5 ms, so a new shot never clicks.
        if waves and take.get("runs_on"):
            wave[:, : len(up)] += (waves[-1][:, -1:] - wave[:, :1]) * (1 - up)
        else:
            wave[:, : len(up)] *= up
            if waves:
                waves[-1][:, -240:] *= np.linspace(1, 0, min(240, waves[-1].shape[1]), dtype=np.float32)
        waves.append(wave)
        step(number + 1)
    waves[-1][:, -240:] *= np.linspace(1, 0, min(240, waves[-1].shape[1]), dtype=np.float32)
    whole = np.concatenate(waves, axis=1)
    if sound is not None:
        whole = fit_sound(sound, whole.shape[1], rate)
        if fade:
            ends = min(rate, whole.shape[1])
            whole[:, -ends:] *= np.linspace(1, 0, ends, dtype=np.float32)
    if song is not None:
        under = fit_sound(song[0], whole.shape[1], rate) * song[1]
        ends = min(rate, under.shape[1])
        under[:, -ends:] *= np.linspace(1, 0, ends, dtype=np.float32)
        whole = whole + under
        whole *= min(1.0, 0.97 / max(float(np.abs(whole).max()), 1e-6))
    writer.close(whole)
