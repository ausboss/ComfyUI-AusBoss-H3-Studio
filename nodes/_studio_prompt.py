"""Writes the prompt of one part the way MiniMax H3 reads it."""

from __future__ import annotations

from dataclasses import replace
import re

from ._h3_prompt_helpers import write_prompt
from ._h3_script_helpers import FRAME_WORDS, LOOKS, lower_first
from ._studio_plan import EDIT, FPS, KEEP, REFS, START, SWAP, part_pictures, speaks, used_video

CUT_TO = re.compile(r"^\s*(?:hard\s+)?cut\s+to\b\s*:?\s*", re.I)
A_PLACE = re.compile(r"^(?:the|an?)\s[^,.!?]{1,40},", re.I)  # "The street, a bus passes"
NO_MUSIC = "N/A"
QUIET = "The natural sound of the place continues throughout."


def one_line(text):
    return re.sub(r"\s+", " ", text or "").strip()


def sentence(text):
    text = one_line(text)
    return text if not text or text[-1] in ".!?\"'\u201d" else text + "."


def new_shot(text):
    """How a new shot opens: on the frame or place its line starts with, or on a new view."""
    if FRAME_WORDS.match(text) or A_PLACE.match(text):
        return f"the camera cuts to {lower_first(sentence(text))}"
    return f"the camera cuts to a new view. {text[:1].upper()}{sentence(text)[1:]}"


def words_prompt(studio, row, pictures=0, ends=False):
    """H3's plain form: what happens, the sound and the music, and where a picture sits in it."""
    text = CUT_TO.sub("", one_line(row["part"].text))
    look = LOOKS[studio.look][0] if studio.look in LOOKS else ""
    story = " ".join(words for words in (look, sentence(studio.story)) if words)
    shots = 1
    if row["part"].cut and row["follows"] and text:
        # The part opens on the end of the one before, so its new shot starts right after that.
        start = row["carry"] / FPS
        scene = f"[Shot 1] {story}\n[Shot 2] At 00:{start:06.3f}, {new_shot(text)}"
        shots = 2
    else:
        scene = " ".join(part for part in ("[Shot 1]", story, sentence(text)) if part)
    seconds = row["frames"] / FPS
    opening = ""
    if pictures == 2:
        opening = (
            "How the reference pictures align with the target video \u2014 Picture 1 (from Shot 1) aligns with the 0.00-second "
            f"mark of the target video; Picture 2 (from Shot {shots}) aligns with the {seconds:.2f}-second mark of the target video.\n\n"
        )
    elif pictures == 1 and ends:
        opening = (
            f"How the reference pictures align with the target video \u2014 <Picture 1> (from [Shot {shots}]) aligns with the "
            f"{seconds:.2f}-second mark of the target video.\n\n"
        )
    elif pictures == 1:
        opening = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n"
    return (
        f"{opening}integrated_multimodal_description: {scene}\n\n"
        f"overall_soundscape: {sentence(row['part'].sound or studio.sound) or QUIET}\n\n"
        f"non_diegetic_music: {sentence(studio.music) or NO_MUSIC}"
    )


def reference_prompt(studio, row, voice=False):
    """The form for pictures with jobs: @1 in a line is the first picture."""
    text = CUT_TO.sub("", row["part"].text.strip())
    lines = [line for line in text.splitlines() if line.strip()] or [""]
    lines[0] = " ".join(part for part in (sentence(studio.story), lines[0].strip()) if part)
    script = "\n".join(line for line in lines if line.strip())
    for label, words in (("sound", row["part"].sound or studio.sound), ("music", studio.music)):
        if words:
            script += f"\n{label}: {one_line(words)}"
    video = used_video(studio)
    job = video["job"] if video and video["job"] != KEEP else ""
    pictures = part_pictures(studio, row["index"])
    if not pictures and not job:
        return words_prompt(studio, {**row, "follows": False})  # A shot of none of them reads as plain words.
    people = [number for number, picture in pictures.items() if picture["job"] in ("person", "character sheet")]
    if people and "@" in script and f"@{people[0]}" not in script:
        script = script.replace("\n", f" @{people[0]} is in the shot.\n", 1) if "\n" in script else f"{sentence(script)} @{people[0]} is in the shot."
    return write_prompt(
        script,
        seconds=row["frames"] / FPS,
        look=studio.look if studio.look in LOOKS else "",
        voice=voice,
        jobs={number: picture["job"] for number, picture in pictures.items()},
        video=job,
        clip_sound=bool(video and video["keep_sound"] and job in (SWAP, EDIT)),
    )


def part_prompt(studio, row):
    """What H3 gets for one part: the prompt typed for it, or the one written from its words."""
    return row["part"].raw or written_prompt(studio, row)


def written_prompt(studio, row):
    if studio.mode == REFS:
        voice = studio.voice is not None and speaks(studio, replace(row["part"], raw=""))
        return reference_prompt(studio, row, voice)
    starts = studio.mode == START and row["index"] == 0 and bool(studio.pictures) and not row["keeps"]
    ends = studio.mode == START and row["last"] and len(studio.pictures) > 1
    return words_prompt(studio, row, starts + ends, ends)


ASK = """You plan a short video. It has {count} parts that play one after another: {times}.
The idea: {idea}

Write exactly {count} lines, one for each part, in order. Each line says what we see happen in that part, in one or two plain present-tense sentences: who moves, what they do, how the camera moves. Every part carries on from the end of the one before, and the last one ends the story. When a part should jump to a new place or angle, start its line with "Cut to". Do not number the lines. Do not add titles, times or notes."""


def ask_for_parts(studio, rows):
    times = ", ".join(f"part {row['index'] + 1} is {round(row['length'] / FPS)} seconds" for row in rows)
    return ASK.format(count=len(rows), times=times, idea=one_line(studio.story) or "surprise me")


def read_parts(answer, count):
    """The model's lines, without the numbers and stars it adds anyway: [{"text", "cut"}]."""
    answer = re.sub(r"<think>.*?</think>", "", str(answer or ""), flags=re.S)
    found = []
    for line in answer.splitlines():
        line = re.sub(r"[*_#`]+", "", line).strip()
        line = re.sub(r"^(?:[-\u2022]\s*)?(?:(?:part|line|shot)\s*)?\d*\s*(?:\([^)]*\))?\s*[.:)\-]\s*", "", line, flags=re.I).strip(' "')
        if len(line.split()) < 3:
            continue
        cut = bool(CUT_TO.match(line))
        line = CUT_TO.sub("", line)
        found.append({"text": line[:1].upper() + line[1:], "cut": cut})
    return found[:count]
