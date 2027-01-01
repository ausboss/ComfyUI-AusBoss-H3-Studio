"""What a studio project asks for, and which of its parts are already made.

The panel keeps a project as one piece of JSON. This reads it, works out how
long each part runs on H3's grid, and gives every part a key made from
everything that shapes it. A part whose key has a saved take is not made
again. Plain Python, so the tests run without a server.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re

from ._h3_script_helpers import SIGN_CUE, SPEECH_CUE, read_script
from ._studio_lyrics import lines_between

FPS = 24
CARRY = 39  # The frames a part starts on: the end of the one before.
# A new shot only needs to see who and what was there, and the full 39 are more likely to leave lines on the new view.
CARRY_CUT = 5
LONGEST = 362  # H3 was trained up to this many frames.
SHORTEST_SECONDS = 3
LONGEST_SECONDS = 15
MOST_PARTS = 24
MOST_PICTURES = 9
MOST_TEXT = 8000
MOST_PROMPT = 20000

WORDS, START, REFS = "words", "start", "refs"
MODES = (WORDS, START, REFS)

SIZES = {
    "draft": {"wide": (832, 480), "tall": (480, 832), "square": (640, 640)},
    "full": {"wide": (1344, 768), "tall": (768, 1344), "square": (1024, 1024)},
}
AREAS = {"draft": 832 * 480, "full": 1344 * 768}

PICTURE_JOBS = ("person", "character sheet", "place", "outfit", "thing", "style", "start on it", "end on it")
MOVES, SWAP, EDIT, KEEP = "copy its moves", "swap the person", "change something", "keep going"
VIDEO_JOBS = (MOVES, SWAP, EDIT, KEEP)
READS_ALONG = (MOVES, SWAP, EDIT)  # Each part watches its own stretch of the video.
SPEEDS = ("auto", "turbo 8", "pika 6")
LANGUAGES = ("English", "Chinese", "Japanese", "Korean", "Spanish", "French", "German", "Italian", "Portuguese", "Russian")

ID = re.compile(r"[a-z0-9]{4,24}")
PRONOUN = re.compile(r"\b(?:he|she|they|him|her|them|his|their)\b", re.I)
KEY = re.compile(r"[0-9a-f]{16}")


@dataclass
class Part:
    id: str
    text: str = ""
    sound: str = ""  # What this part sounds like. Empty: the same as the whole video.
    raw: str = ""  # The part's own prompt, word for word. Empty: the studio writes it.
    seconds: float = 5.0
    cut: bool = False
    sings: bool = True  # Only counts with a song they sing.
    seed: int | None = None
    pick: str = ""


@dataclass
class Studio:
    project: str = ""
    mode: str = WORDS
    shape: str = "wide"
    size: str = "full"
    story: str = ""
    sound: str = ""
    music: str = ""
    look: str = ""
    lyrics: str = ""  # The song's words, a line each, with the second it starts: "[0:12.5] Come on home".
    language: str = LANGUAGES[0]
    seed: int = 1
    speed: str = "auto"
    tiled: bool = False
    setup: str = ""
    until: str = ""
    save: bool = False  # Save the parts so far like a finished video.
    task: str = "make"
    pictures: list = field(default_factory=list)
    video: dict | None = None
    voice: dict | None = None
    song: dict | None = None
    parts: list = field(default_factory=list)


def _text(value, most=MOST_TEXT):
    return str(value or "")[:most]


def _number(value, low, high, otherwise):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return otherwise
    return min(max(number, low), high) if math.isfinite(number) else otherwise


def _one_of(value, choices, otherwise):
    return value if value in choices else otherwise


def _seed(value):
    try:
        return int(value) % 2**63 if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _media(value, jobs=(), otherwise=""):
    """One picture, video or sound of the project, or None."""
    if not isinstance(value, dict) or not _text(value.get("file"), 400).strip():
        return None
    return {
        "file": _text(value["file"], 400).strip(),
        "job": _one_of(value.get("job"), jobs, otherwise),
        "start": _number(value.get("start"), 0, 86400, 0.0),
        "end": _number(value.get("end"), 0, 86400, 0.0),
        "level": _number(value.get("level"), 0, 1, 0.5),
        "keep_sound": bool(value.get("keep_sound")),
        "sing": bool(value.get("sing")),
    }


def read_studio(text):
    """The project a panel saved. Anything odd falls back to its default."""
    try:
        data = json.loads(text) if str(text or "").strip() else {}
    except (TypeError, ValueError) as error:
        raise ValueError("The studio's saved project could not be read. Add the node again to start a new one.") from error
    if not isinstance(data, dict):
        data = {}
    parts, seen = [], set()
    for number, row in enumerate(list(data.get("parts") or [])[:MOST_PARTS], 1):
        if not isinstance(row, dict):
            continue
        # A part is never left out over its id: one written by hand gets its place in the list instead.
        name = str(row.get("id", ""))
        if not ID.fullmatch(name) or name in seen:
            name = f"part{number}"
        seen.add(name)
        pick = str(row.get("pick") or "")
        parts.append(
            Part(
                id=name,
                text=_text(row.get("text")).strip(),
                sound=_text(row.get("sound"), 1000).strip(),
                raw=_text(row.get("raw"), MOST_PROMPT).strip(),
                seconds=_number(row.get("seconds"), SHORTEST_SECONDS, LONGEST_SECONDS, 5.0),
                cut=bool(row.get("cut")),
                sings=bool(row.get("sings", True)),
                seed=_seed(row.get("seed")),
                pick=pick if KEY.fullmatch(pick) else "",
            )
        )
    project = str(data.get("project") or "")
    pictures = [_media(row, PICTURE_JOBS, "person") for row in list(data.get("pictures") or [])[:MOST_PICTURES]]
    return Studio(
        project=project if ID.fullmatch(project) else "",
        mode=_one_of(data.get("mode"), MODES, WORDS),
        shape=_one_of(data.get("shape"), ("wide", "tall", "square", "own"), "wide"),
        size=_one_of(data.get("size"), tuple(SIZES), "full"),
        story=_text(data.get("story")).strip(),
        sound=_text(data.get("sound"), 1000).strip(),
        music=_text(data.get("music"), 1000).strip(),
        look=_text(data.get("look"), 60).strip(),
        lyrics=_text(data.get("lyrics"), MOST_PROMPT).strip(),
        language=_one_of(data.get("language"), LANGUAGES, LANGUAGES[0]),
        seed=_seed(data.get("seed")) or 0,
        speed=_one_of(data.get("speed"), SPEEDS, "auto"),
        tiled=bool(data.get("tiled")),
        setup=_text(data.get("setup"), 100000),
        until=_text(data.get("until"), 24),
        save=bool(data.get("save")),
        task=_one_of(data.get("task"), ("make", "write"), "make"),
        pictures=[picture for picture in pictures if picture],
        video=_media(data.get("video"), VIDEO_JOBS, MOVES),
        voice=_media(data.get("voice")),
        song=_media(data.get("song")),
        parts=parts,
    )


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def frames_for(seconds, carry):
    """H3's nearest length: 5 frames plus steps of 17, the carried ones included."""
    frames = max(1, round((seconds * FPS + carry - 5) / 17)) * 17 + 5
    while frames - carry < CARRY:  # The next part starts on this many of its frames.
        frames += 17
    return min(frames, LONGEST)


def steps_in(frames):
    """How many steps of H3's own video hold this many frames. Only for lengths on its grid, such as 5, 22 and 39."""
    return (frames - 5) // 17 * 5 + 2


def shape_of(studio, own=None):
    """(width, height), on the grid of 32 H3 works in. own is the shape of the first picture or the video."""
    if studio.shape != "own":
        return SIZES[studio.size][studio.shape]
    if not own:
        return SIZES[studio.size]["wide"]
    ratio = min(max(own[0] / own[1], 0.4), 2.5)
    height = math.sqrt(AREAS[studio.size] / ratio)
    return max(320, round(height * ratio / 32) * 32), max(320, round(height / 32) * 32)


def used_pictures(studio):
    """The pictures this mode shows H3. Words only shows none, and a start picture mode shows two at most."""
    if studio.mode == WORDS:
        return []
    return studio.pictures[:2] if studio.mode == START else studio.pictures


def names_in(studio, *parts):
    """The pictures that the main prompt and these parts name with @1."""
    return {int(number) for number in re.findall(r"@(\d)\b", " ".join([studio.story, *(part.text for part in parts)]))}


def part_pictures(studio, index, names=None):
    """{number: picture} for one part of a References video: the ones it names with @1, and the ones that count for
    every part. So a part never shows H3 a thing it has no words for, and changing a picture only remakes its parts.
    When no part names any, nobody has to: they all go along.
    The picture the video starts or ends on is a person like any other in a part that names it somewhere in between.
    names stands for the pictures named anywhere, to see what the part shows when no other part names any."""
    numbered = dict(enumerate(studio.pictures, 1))
    named = names_in(studio, studio.parts[index])
    anywhere = names_in(studio, *studio.parts) if names is None else named | set(names)
    people = [number for number, picture in numbered.items() if picture["job"] in ("person", "character sheet")]
    swaps = studio.video is not None and studio.video["job"] == SWAP
    words = studio.parts[index].text
    fresh = index == 0 or studio.parts[index].cut
    # The first person is in a part that names nobody, unless it is a new shot of something else altogether.
    between = {
        number for number in named & set(numbered) if numbered[number]["job"] in ("start on it", "end on it")
        and index != (0 if numbered[number]["job"] == "start on it" else len(studio.parts) - 1)
    }
    alone = not named & {*people, *between} and (not fresh or not words or not anywhere & set(people) or bool(PRONOUN.search(words)))
    chosen = set() if anywhere else {number for number, picture in numbered.items() if picture["job"] not in ("start on it", "end on it")}
    for number, picture in list(numbered.items()):
        job = picture["job"]
        if job in ("start on it", "end on it"):
            use = index == (0 if job == "start on it" else len(studio.parts) - 1)
            if not use and number in named:
                numbered[number], use = {**picture, "job": "person"}, True
        elif number in named or job == "style":
            use = True
        elif job in ("person", "character sheet"):
            use = swaps or (number == people[0] and alone)
        else:
            use = job == "place" and number not in anywhere
        if use:
            chosen.add(number)
    return {number: numbered[number] for number in sorted(chosen)}


def used_video(studio):
    if not studio.video:
        return None
    return studio.video if studio.mode == REFS or studio.video["job"] == KEEP else None


def used_voice(studio):
    return studio.voice if studio.mode == REFS else None


def sung_song(studio):
    """The song people in the video sing, or None when it only plays under it."""
    return studio.song if studio.song and studio.song["sing"] else None


def sings_in(studio, part):
    """Whether somebody sings the song in this part, so H3 hears it."""
    return sung_song(studio) is not None and part.sings


def has_line(text):
    """Whether somebody says something in a part's words, read the way its prompt is written. A sign's words do not count."""
    return any(moment.speech for moment in read_script(text).moments)


QUOTES = re.compile(r'["\u201c]([^"\u201c\u201d]+)["\u201d]')


def own_lyrics(text):
    """Whether a part's own words already say what is sung in it."""
    return any(SPEECH_CUE.search(text[: quote.start()] + " ") or not SIGN_CUE.search(text[: quote.start()] + " ") for quote in QUOTES.finditer(text))


def prompt_has_line(prompt):
    """The same for a whole prompt. H3's own form marks what is said with <d>."""
    return "<d>" in prompt or own_lyrics(prompt)


def speaks(studio, part):
    """Whether somebody says a line in this part, so the voice clip goes along. A sung line has the song's own voice."""
    if sings_in(studio, part):
        return False
    return prompt_has_line(part.raw) if part.raw else has_line(f"{studio.story}\n{part.text}")


def take_paths(folder, part_id, key):
    base = Path(folder) / f"{part_id}_{key}"
    return {kind: base.with_name(base.name + end) for kind, end in
            (("video", ".mp4"), ("sound", ".flac"), ("picture", ".jpg"), ("notes", ".json"), ("end", "_end.safetensors"),
             ("lead", "_lead.mp4"))}


def read_take(folder, part_id, key):
    """What a saved take says about itself, or None when any of it is missing."""
    paths = take_paths(folder, part_id, key)
    try:
        notes = json.loads(paths["notes"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(notes, dict) or not all(paths[kind].is_file() for kind in ("video", "sound")):
        return None
    return notes


def takes_of(folder, part_id):
    """Every saved take of a part, oldest first."""
    found = []
    try:
        names = os.listdir(folder)
    except OSError:
        return found
    for name in names:
        match = re.fullmatch(rf"{re.escape(part_id)}_([0-9a-f]{{16}})\.json", name)
        notes = read_take(folder, part_id, match.group(1)) if match else None
        if notes:
            found.append({**notes, "key": match.group(1)})
    return sorted(found, key=lambda take: (take.get("made", 0), take["key"]))


def plan(studio, folder, mark=lambda name: name, own=None):
    """One row for each part, in order: how long it runs, what it starts on, its key and whether it is made.

    mark(name) stands for a file's content (its size and date), so a replaced picture is a new picture."""
    width, height = shape_of(studio, own)
    mark = lru_cache(maxsize=None)(mark)  # One look at each file is enough.
    pictures, video, voice = used_pictures(studio), used_video(studio), used_voice(studio)
    shared = {
        "v": 1, "mode": studio.mode, "size": [width, height], "story": studio.story, "sound": studio.sound,
        "music": studio.music, "look": studio.look, "speed": studio.speed, "setup": studio.setup,
        "tiled": studio.tiled,
    }
    if sung_song(studio):  # The song is all the finished video plays, so these change nothing.
        shared["sound"] = shared["music"] = ""
    rows, at, before = [], 0, ""

    def carried(index):
        """How many frames of the one before a part starts on."""
        part = studio.parts[index]
        if index > 0 and not (part.cut and studio.mode == REFS):
            return CARRY_CUT if part.cut and (part.text.strip() or part.raw) else CARRY
        return CARRY if index == 0 and video is not None and video["job"] == KEEP else 0

    def lines_of(index):
        """The lyrics that are sung in a part. Every part counts, so a line always has exactly one."""
        starts, second = [row["at"] / FPS for row in rows], at / FPS
        for later in range(index, len(studio.parts)):
            starts.append(second)
            second += (frames_for(studio.parts[later].seconds, carried(later)) - carried(later)) / FPS
        return lines_between(studio.lyrics, [0, *(studio.song["start"] + start for start in [*starts, second]), 1e9])[index + 1]

    def shown_in(index, names=None):
        return [[number, mark(picture["file"]), picture["job"]] for number, picture in part_pictures(studio, index, names).items()]

    had = [[number, mark(picture["file"]), picture["job"]] for number, picture in enumerate(pictures, 1)] if studio.mode == REFS else None
    for index, part in enumerate(studio.parts):
        last = index == len(studio.parts) - 1
        follows = index > 0 and not (part.cut and studio.mode == REFS)
        keeps = index == 0 and video is not None and video["job"] == KEEP
        carry = carried(index)
        frames = frames_for(part.seconds, carry)
        seed = part.seed if part.seed is not None else (studio.seed + index) % 2**63
        recipe = {**shared, "sound": "" if sung_song(studio) else part.sound or studio.sound, "text": part.text, "cut": part.cut and index > 0, "frames": frames, "seed": seed}
        if part.raw:  # Its own prompt says all of it, so a change to the words does not make this part again.
            recipe.update({"raw": part.raw, **dict.fromkeys(("story", "sound", "music", "look", "text"), "")})
        if studio.mode == REFS:
            recipe["pictures"] = shown_in(index)
        if studio.mode == START and index == 0 and pictures and not keeps:
            recipe["start"] = mark(pictures[0]["file"])
        if studio.mode == START and last and len(pictures) > 1:
            recipe["end"] = mark(pictures[1]["file"])
        if keeps:
            recipe["video"] = [mark(video["file"]), video["job"], video["end"]]
        elif video is not None and video["job"] in READS_ALONG:
            recipe["video"] = [mark(video["file"]), video["job"], video["start"], at, video["keep_sound"]]
        if voice is not None and speaks(studio, part):
            recipe["voice"] = [mark(voice["file"]), voice["start"]]
        words = []
        if sings_in(studio, part):
            lips = studio.mode == REFS and video is not None and video["job"] in (SWAP, EDIT)  # Those keep the clip's own.
            if studio.lyrics and not lips and not part.raw and not own_lyrics(part.text):
                words = lines_of(index)
            if words:
                recipe["lyrics"] = words
            recipe["song"] = [mark(studio.song["file"]), round(studio.song["start"] + at / FPS, 3)]
        takes = takes_of(folder, part.id)
        fits = {take["key"]: take for take in takes if take.get("width") == width and take.get("height") == height}
        if studio.language != LANGUAGES[0] and not part.raw and (words or ((studio.mode == REFS or sings_in(studio, part)) and own_lyrics(f"{studio.story} {part.text}"))):
            recipe["language"] = studio.language
        # Low memory changes how a take is made, not what is in it. So one made the other way still counts.
        # So does one made with other models or LoRAs: a part that is done stays until somebody asks for another take.
        # And one made when other parts named other pictures: words in one part never undo another that is done.
        start = before if follows else ""
        itself, shown = digest(recipe), recipe.get("pictures")
        alone = shown_in(index, ()) if studio.mode == REFS else None  # When no other part names any.
        setups = list(dict.fromkeys([studio.setup, *(take["setup"] for take in reversed(takes) if isinstance(take.get("setup"), str))]))
        ways, same = {}, set()  # How each take that fits was made, and the takes of this very part on any start.
        for take in reversed(takes):
            views = [shown]
            if studio.mode == REFS:
                views = [shown, alone] if "had" not in take else [take["shown"]] if still_shows(take, shown, had) else [shown]
            for view in views:
                way = recipe if view is None else {**recipe, "pictures": view}
                for setup in [take["setup"]] if isinstance(take.get("setup"), str) else setups:
                    for tiled in (studio.tiled, not studio.tiled):
                        one = digest({**way, "setup": setup, "tiled": tiled})
                        if one == take.get("itself"):
                            same.add(take["key"])
                        if digest([one, start]) == take["key"]:
                            ways.setdefault(take["key"], (setup, view))
        # What it would be made with now goes first, then the newest.
        fitting = sorted((one for one in ways if one in fits), key=lambda one: (ways[one][1] != shown, ways[one][0] != studio.setup))
        key = fitting[0] if fitting else digest([itself, start])
        # A kept take only fits the stretch of the song it was made to.
        kept = part.pick if part.pick in fits and fits[part.pick].get("song") == recipe.get("song") else ""
        take = fits.get(kept or key)
        why = ""
        if take is None:
            why = "new" if not takes else "before" if same else "changed"
        length = int(take["frames"]) if take else frames - carry
        setup, view = ways.get(kept or key, (None, shown)) if take else (None, shown)
        rows.append(
            {
                "part": part, "index": index, "id": part.id, "follows": follows, "keeps": keeps, "last": last,
                "carry": carry, "frames": frames, "seed": seed, "song": recipe.get("song"), "lyrics": words, "itself": itself, "key": kept or key, "kept": bool(kept),
                "ready": take is not None, "why": why, "at": at, "length": length, "takes": takes,
                "width": width, "height": height,
                # The models its take was made with, or None when nobody knows, and whether those are other ones than now.
                "setup": setup, "other": bool(take) and take.get("setup", studio.setup) != studio.setup,
                # What it shows, all the pictures there were to show, and whether a new take would show other ones.
                "shown": view, "had": had, "renamed": view != shown,
                "jumps": bool(kept and follows and take.get("before") and take["before"] != before),
                "before": before if follows else "",
            }
        )
        at += length
        before = kept or key
    return rows


def still_shows(take, shown, had):
    """Whether a take only shows other pictures than a new one would because of names typed in other parts.
    Not when one of them was changed, taken out or added since, and not when the video starts or ends on another part."""
    was, old = take.get("shown"), take.get("had")
    if not all(isinstance(rows, list) and all(isinstance(row, list) and len(row) == 3 and isinstance(row[0], int) for row in rows) for rows in (was, old)):
        return False
    numbers = {row[0] for row in [*was, *shown]}
    ends = [[row for row in rows if row[2] in ("start on it", "end on it")] for rows in (was, shown)]
    return ends[0] == ends[1] and all([row for row in old if row[0] == number] == [row for row in had if row[0] == number] for number in numbers)


def note_setups(folder, rows):
    """Writes down which models and pictures a take was made with, for takes saved before they said so themselves."""
    for row in rows:
        take = next((take for take in row["takes"] if take["key"] == row["key"]), None)
        known = {} if take is None or row["setup"] is None else {name: row[name] for name in ("setup", "shown", "had") if name not in take and row[name] is not None}
        if not known:
            continue
        notes = take_paths(folder, row["id"], row["key"])["notes"]
        new = notes.with_suffix(".new")
        new.write_text(json.dumps({**{name: value for name, value in take.items() if name != "key"}, **known}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(new, notes)


def wanted(rows, until=""):
    """The rows a run covers: all of them, or up to and with one part."""
    for row in rows:
        if until and row["id"] == until:
            return rows[: row["index"] + 1]
    return rows


def minutes_left(rows):
    """How long the parts still to make will take, from how long this project's takes took. None before the first."""
    speeds = sorted(
        take["took"] / (take["width"] * take["height"] * take["all_frames"])
        for row in rows for take in row["takes"] if take.get("took") and take.get("all_frames")
    )
    if not speeds:
        return None
    return sum(speeds[len(speeds) // 2] * row["width"] * row["height"] * row["frames"] for row in rows if not row["ready"]) / 60


def problem_in(studio):
    """The first thing that keeps a run from starting, in plain words, or an empty string."""
    if not studio.parts:
        return "Add a part first: one line for what happens in it."
    if studio.mode == START and not studio.pictures and not (studio.video and studio.video["job"] == KEEP):
        return "Add the picture the video starts on, or pick Words."
    video = used_video(studio)
    if studio.mode == REFS and not studio.pictures and video is None:
        return "Add a picture of who or what is in the video, or pick Words."
    if video is not None and video["job"] in (MOVES, SWAP) and not any(p["job"] in ("person", "character sheet") for p in studio.pictures):
        return "Add a picture of your person, and pick person for it."
    if video is not None and video["job"] == SWAP:
        return ""
    for number, part in enumerate(studio.parts, 1):
        if not part.text and not part.raw and not studio.story:
            return f"Type what happens in part {number}."
    return ""
