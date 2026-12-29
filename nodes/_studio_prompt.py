"""Writes the prompt of one part the way MiniMax H3 reads it."""

from __future__ import annotations

from dataclasses import replace
import re

from ._h3_cast_helpers import Cast, number_pictures
from ._h3_prompt_helpers import clean_words, write_prompt
from ._h3_script_helpers import FRAME_WORDS, LOOKS, QUIET as SILENT, SIGN_CUE, SPEECH_CUE, lower_first
from ._studio_plan import EDIT, FPS, KEEP, REFS, START, SWAP, part_pictures, sings_in, speaks, sung_song, used_video

CUT_TO = re.compile(r"^\s*(?:hard\s+)?cut\s+to\b\s*:?\s*", re.I)
A_PLACE = re.compile(r"^(?:the|an?)\s[^,.!?]{1,40},", re.I)  # "The street, a bus passes"
NO_MUSIC = "N/A"
QUIET = "The natural sound of the place continues throughout."
SINGING = r"(?:sing|rap|chant|hum)(?:s|ing|ping|ming)?"
SINGS = re.compile(rf"\b{SINGING}\b", re.I)
DOES_IT = re.compile(r"(?:\b(?:is|are|was|were|will|keeps?|starts?|begins?|\w+ to)\s+)*(?:\b\w+ly\s+)?$", re.I)  # "is softly" singing
STAND_IN = "zqlyric"
QUOTED = re.compile(r'[ \t]*,?[ \t]*["\u201c]([^"\u201c\u201d]+)["\u201d][.,;!?]?')
ONLY_THE_SONG = "Only the song is heard, its singing voice and its music."
LIPS = "The jaw and lips of {who} move clearly with every word of the song."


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


def singing(text):
    """(where it starts, where it ends) of the words that say somebody sings, or None. A humming fan is not somebody."""
    found = []
    for verb in SINGS.finditer(text):
        starts = DOES_IT.search(text, 0, verb.start()).start()
        found.append((starts, verb.end()))
        if starts < verb.start() or not re.fullmatch(r"(?:sing|rap|chant|hum)\w*ing", verb.group(0), re.I):
            return found[-1]
    return found[0] if found else None


def with_lines(text, lines):
    """A part's words with the lines of the song that are sung in it, right where its words say somebody sings."""
    lines = [line for line in (re.sub('["\u201c\u201d]', "", line).strip() for line in lines) if line]
    if not lines:
        return text
    words = " ".join(line if line[-1] in ".,!?;:" else line + "," for line in lines).rstrip(",;:")
    verb = singing(text)
    if not verb:
        return f'"{words}" {text}'.strip()  # On their own in front, they are what the singer of the part sings.
    ends = re.search(r"[.!?;\n]|$", text[verb[1] :]).start() + verb[1]
    if SIGN_CUE.search(text[:ends] + ", ") and not SPEECH_CUE.search(text[:ends] + ", "):
        ends = verb[1]  # "sings on the stage under a neon sign": in front of the sign, or they read as the words on it.
    return f'{text[:ends].rstrip(" ,")}, "{words}"{text[ends:]}'


def take_lyrics(text, put, language="English"):
    """The text with put(number, words) where each sung line stood, and how many there were. Words on a sign stay."""
    count = 0

    def swap(match):
        nonlocal count
        before = match.string[: match.start()] + " "
        if SIGN_CUE.search(before) and not SPEECH_CUE.search(before):
            return match.group(0)
        count += 1
        return put(count - 1, f"<d>[{language}] {clean_words(match.group(1))}</d>")

    return QUOTED.sub(swap, text), count


def sung_words(text, language="English"):
    """A part's line in H3's plain form, for a part where somebody sings the song."""
    if not SINGS.search(QUOTED.sub("", text)):  # The line does not say so itself. Quoted words alone are its lyrics.
        text = f"The singer sings the song{text}" if QUOTED.match(text) else f"The singer is in the shot and sings the song. {text}"
    text, lines = take_lyrics(text, lambda _, words: f", {words}", language)
    if lines:  # H3 wants to know whose the sung words are.
        at = singing(text)[0]
        text = f"{text[:at]}(S1) {text[at:]}"
    return f"{text if text.endswith('</d>') else sentence(text)} {LIPS.format(who='the singer')}"


def who_sings(text, people):
    """The people a line says sing: the ones right before the word, or the first one named in front of it."""
    found = set()
    for clause in re.split(r"[.!?;\n]", QUOTED.sub("", text)):
        after = 0
        for verb in SINGS.finditer(clause):
            before = clause[after : verb.start()]
            beside = re.search(r"(?:@\d(?:\s*,\s*(?:and\s+)?|\s+and\s+))*@\d(?:\s+\w+ly)?\s*$", before)
            found.update(int(number) for number in (re.findall(r"@(\d)", beside.group(0)) if beside else re.findall(r"@(\d)", before)[:1]))
            after = verb.end()
    return [number for number in people if number in found]


def sung_script(text, people, language="English"):
    """(script, lyrics, singers) of a References part where somebody sings. A stand-in word holds the place of each sung
    line, because H3's own form would read it as speech, with the lips closed before and after it."""
    lyrics = []

    def keep(number, words):
        lyrics.append(words)
        return f" {STAND_IN}{chr(97 + number)}"

    if SINGS.search(QUOTED.sub("", text)):
        singers = who_sings(text, people) or people  # "They sing" is everyone.
    else:  # The line does not say so itself. Quoted words alone are its lyrics.
        singers = people[:1]
        who = f"@{singers[0]}" if singers else "The singer"
        text = f"{who} sings the song{text}" if QUOTED.match(text) else f"{who} sings the song. {text}"
    return take_lyrics(text, keep, language)[0], lyrics, singers


def at_once(body, text):
    """The scene without the seconds the writer gives each sentence, unless the line has times of its own."""
    timed = re.search(r"\d\s*(?:s|sec|seconds)\b|\d:\d\d", text)
    return re.sub(r"(?<!\] )At %s, (.)" % (r"00:00\.0+" if timed else r"\d\d:\d\d\.\d+"), lambda match: match.group(1).upper(), body)


def put_song(prompt, text, lyrics, singers, silent):
    """The prompt with its sung lines in place, and whose lips move. singers and silent are H3's names for the people."""
    head, mark, body = prompt.partition("detailed_description:")
    head = re.sub(rf"\s*{STAND_IN}[a-z]", "", head, flags=re.I)
    if singers:
        head = head.replace("\n\nretention_analysis:", f" {' and '.join(singers)} {'sing' if singers[1:] else 'sings'} the song.\n\nretention_analysis:", 1)
    body, tail, rest = body.partition("\n\noverall_soundscape:")
    body = at_once(body, text)  # The song starts at once, so nothing waits its turn.
    if lyrics:  # H3 wants to know whose the sung words are.
        voices = []

        def number(match):
            if match.group(0) not in voices:
                voices.append(match.group(0))
            return f"{match.group(0)} (S{voices.index(match.group(0)) + 1})"

        one = f"(?:{'|'.join(map(re.escape, singers))})" if singers else r"<Subject \d>"
        together = rf"(?:{one}(?:, and |, | and ))*{one}(?=(?: [\w'-]+){{0,6}}? {SINGING}\b)"
        body = re.sub(together, lambda match: re.sub(r"<Subject \d>", number, match.group(0)), body, flags=re.I)
        stretches = re.split(rf"({STAND_IN}[a-z])", body, flags=re.I)
        for who in singers:  # Named further from the word, as in "@1 looks at @2 and sings".
            places = [place for place in range(0, len(stretches) - 1, 2) if who in stretches[place]]
            if who not in voices and places:
                place = next((place for place in reversed(places) if "(S" not in stretches[place]), places[-1])
                voices.append(who)
                before, _, after = stretches[place].rpartition(who)
                stretches[place] = f"{before}{who} (S{len(voices)}){after}"
        body = "".join(stretches)
    body = re.sub(rf"[\s,]*{STAND_IN}([a-z])[.,;]?", lambda match: f", {lyrics[ord(match.group(1).lower()) - 97]}", body, flags=re.I)
    lines = [LIPS.format(who=who) for who in singers or ["the singer"]] + [SILENT.format(speaker=who) for who in silent]
    return head + mark + " ".join([body, *lines]) + tail + rest


def words_prompt(studio, row, pictures=0, ends=False):
    """H3's plain form: what happens, the sound and the music, and where a picture sits in it."""
    text = CUT_TO.sub("", one_line(row["part"].text))
    if sings_in(studio, row["part"]):
        text = sung_words(with_lines(text, row["lyrics"]), studio.language)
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
    pictures, video = part_pictures(studio, row["index"]), used_video(studio)
    people = [number for number, picture in pictures.items() if picture["job"] in ("person", "character sheet")]
    lyrics, singers = [], None
    if sings_in(studio, row["part"]) and (not video or video["job"] not in (SWAP, EDIT)):  # Those two keep the clip's own lips.
        text, lyrics, singers = sung_script(with_lines(text, row["lyrics"]), people, studio.language)
    lines = [line for line in text.splitlines() if line.strip()] or [""]
    lines[0] = " ".join(part for part in (sentence(studio.story), lines[0].strip()) if part)
    script = "\n".join(line for line in lines if line.strip())
    for label, words in (("sound", row["part"].sound or studio.sound), ("music", studio.music)):
        if words:
            script += f"\n{label}: {one_line(words)}"
    job = video["job"] if video and video["job"] != KEEP else ""
    if not pictures and not job:
        return words_prompt(studio, {**row, "follows": False})  # A shot of none of them reads as plain words.
    if people and "@" in script and f"@{people[0]}" not in script:
        script = script.replace("\n", f" @{people[0]} is in the shot.\n", 1) if "\n" in script else f"{sentence(script)} @{people[0]} is in the shot."
    jobs = {number: picture["job"] for number, picture in pictures.items()}
    unnamed = [number for number, job_ in jobs.items() if job_ in ("person", "character sheet", "thing", "outfit") and f"@{number}" not in script]
    if unnamed and ("@" in script or any(jobs[number] in ("thing", "outfit") for number in unnamed)):  # Nobody has to type a name.
        worn = [number for number in unnamed if jobs[number] == "outfit" and people]
        there = " and ".join(f"@{number}" for number in unnamed if number not in worn)
        first = [f"{there} {'are' if ' and ' in there else 'is'} in the shot."] if there else []
        script = " ".join([*first, *(f"@{people[0]} wears @{number}." for number in worn), script])
    prompt = write_prompt(
        script,
        seconds=row["frames"] / FPS,
        look=studio.look if studio.look in LOOKS else "",
        language=studio.language,
        voice=voice,
        jobs=jobs,
        video=job,
        clip_sound=bool(video and video["keep_sound"] and job in (SWAP, EDIT)),
    )
    if singers is None:  # H3 only wants a time where the picture cuts, or where the line has times of its own.
        head, mark, body = prompt.partition("detailed_description:")
        return head + mark + at_once(body, text)
    names = Cast(number_pictures(jobs, job), job).subjects
    return put_song(prompt, text, lyrics, [names[number] for number in singers], [names[number] for number in people if number not in singers])


def part_prompt(studio, row):
    """What H3 gets for one part: the prompt typed for it, or the one written from its words."""
    return row["part"].raw or written_prompt(studio, row)


def written_prompt(studio, row):
    if sung_song(studio):  # The song is all the finished video plays.
        sound = ONLY_THE_SONG if sings_in(studio, row["part"]) else ""
        studio = replace(studio, sound=sound, music="")
        row = {**row, "part": replace(row["part"], sound="")}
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
