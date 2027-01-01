import json
import re
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from loader import load

P = load("_studio_plan")
W = load("_studio_prompt")
L = load("_studio_lyrics")


def studio(**words):
    data = {"project": "proj1", "story": "A robot in a workshop.", "parts": [
        {"id": "aaaa", "text": "It wakes up.", "seconds": 5}, {"id": "bbbb", "text": "It climbs down.", "seconds": 5},
        {"id": "cccc", "text": "It opens the door.", "seconds": 5}]}
    return P.read_studio(json.dumps({**data, **words}))


def save(folder, row, **more):
    paths = P.take_paths(folder, row["id"], row["key"])
    for kind in ("video", "sound"):
        paths[kind].write_bytes(b"x")
    paths["notes"].write_text(json.dumps({"itself": row["itself"], "before": row["before"], "width": row["width"], "height": row["height"],
                                          "frames": row["frames"] - row["carry"], "all_frames": row["frames"], "took": 100, "made": 1, **more}))


class Plan(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(dir="/dev/shm" if Path("/dev/shm").is_dir() else None)

    def rows(self, project):
        return P.plan(project, self.folder)

    def made(self, project):
        for index in range(len(project.parts)):
            row = self.rows(project)[index]
            if not row["ready"]:
                save(self.folder, row)
        return self.rows(project)

    def states(self, project):
        return [(row["ready"], row["why"]) for row in self.rows(project)]

    def test_the_line_under_the_pictures_says_what_the_prompt_says(self):
        shown = (Path(__file__).parents[1] / "js/h3_studio/state.mjs").read_text(encoding="utf-8")
        said = dict(re.findall(r'^  "?([a-z ]+)"?: "(.+)",$', shown.split("export const ADDED = {")[1].split("};")[0], re.M))
        self.assertEqual({"person", "character sheet", "place", "thing"}, set(said))
        part = [{"id": "aaaa", "text": "@1 waves."}]
        for job, kept in said.items():
            project = studio(mode="refs", story="", pictures=[{"file": "1.png", "job": job}], parts=part)
            self.assertRegex(W.part_prompt(project, self.rows(project)[0]), f"with the same {kept}[.,]")
        dressed = re.search(r'export const DRESSED = "(.+)"', shown)[1]
        project = studio(mode="refs", story="", pictures=[{"file": "1.png", "job": "person"}, {"file": "2.png", "job": "outfit"}],
                         parts=[{"id": "aaaa", "text": "@1 wears @2."}])
        self.assertIn(f"with the same {dressed}.", W.part_prompt(project, self.rows(project)[0]))

    def test_no_picture_sets_the_colours(self):
        def described(*jobs):
            project = studio(mode="refs", story="", pictures=[{"file": f"{n}.png", "job": job} for n, job in enumerate(jobs)],
                             parts=[{"id": "aaaa", "text": "She walks along a sunny beach."}])
            return W.part_prompt(project, self.rows(project)[0]).split("detailed_description:\n")[1].split("\n\n")[0]

        for job in ("person", "character sheet", "outfit", "thing", "place", "start on it"):
            self.assertNotIn("keeps the", described(job), job)
        self.assertTrue(described("person").startswith("[Shot 1] "))
        self.assertNotIn("keeps the", described("person", "place"))

    def test_what_you_type_beats_what_the_picture_shows(self):
        project = studio(mode="refs", story="", pictures=[{"file": "1.png", "job": "person"}], parts=[{"id": "aaaa", "text": "@1 wears no gloves."}])
        prompt = W.part_prompt(project, self.rows(project)[0])
        self.assertIn("the same face, hair and clothes, except where the script changes them.", prompt)
        self.assertIn("the face, hair and clothes are retained, except where the script changes them.", prompt)

    def test_a_song_they_sing_belongs_to_the_part_it_plays_in(self):
        song = {"file": "song.wav", "start": 4}
        under, sung, later = (self.rows(studio(song={**song, **more})) for more in ({}, {"sing": True}, {"sing": True, "start": 9}))
        plain = self.rows(studio())
        self.assertEqual([row["key"] for row in plain], [row["key"] for row in under])  # Only laid under it, so no part changes.
        for one, two, three in zip(under, sung, later):
            self.assertEqual(3, len({one["itself"], two["itself"], three["itself"]}))
        # The song is all that is heard, so other sounds change nothing.
        loud = self.rows(studio(song={**song, "sing": True}, sound="Rain", music="Drums"))
        self.assertEqual([row["key"] for row in sung], [row["key"] for row in loud])

    def test_a_part_can_leave_the_singing_out(self):
        parts = [{"id": "aaaa", "text": "She sings."}, {"id": "bbbb", "text": "A crowd claps.", "sings": False}]
        project = studio(song={"file": "song.wav", "sing": True}, parts=parts)
        first, second = self.rows(project)
        self.assertEqual((["song.wav", 0.0], None), (first["song"], second["song"]))
        self.assertNotIn("sings", W.part_prompt(project, second))
        self.assertTrue(studio(parts=parts).parts[0].sings)

    def test_sentences_get_no_times_of_their_own(self):
        pictures = [{"file": "a.png", "job": "person"}]
        for text, times in (("A wooden table. @1 sits alone. She smiles. Keep her face as in the picture.", []), ("0-2s @1 sits. 2-5s She smiles.", ["At 00:02.000"])):
            for song in (None, {"file": "song.wav", "sing": True}):
                parts = [{"id": "aaaa", "text": text, "sings": False}]
                project = studio(mode="refs", story="A tavern at night. Warm light.", song=song, pictures=pictures, parts=parts)
                self.assertEqual(times, re.findall(r"At \d\d:\d\d\.\d+", W.part_prompt(project, self.rows(project)[0])))

    def test_nobody_has_to_type_a_name(self):
        def first(text, *jobs, **words):
            pictures = [{"file": f"{number}.png", "job": job} for number, job in enumerate(jobs)]
            project = studio(mode="refs", story="", pictures=pictures, parts=[{"id": "aaaa", "text": text}], **words)
            return list(P.part_pictures(project, 0)), W.part_prompt(project, self.rows(project)[0])
        song = {"song": {"file": "song.wav", "sing": True}}
        for text, jobs, words in (("The man hands the woman a cup.", ("person", "person"), {}), ("She waves a sword.", ("person", "thing"), {}), ("She walks in.", ("person", "outfit", "place", "style"), {}),
                                  ('"Come on home"', ("person", "person"), song), ("She sings with a guitar.", ("person", "thing"), song), ("A car drives by.", ("thing",), {})):
            shown, prompt = first(text, *jobs, **words)
            self.assertEqual(shown, list(range(1, len(jobs) + 1)), text)
            for number in shown:
                self.assertIn(f"<Subject {number}>", prompt.partition("detailed_description:")[2] if jobs[number - 1] != "style" else prompt, text)

    def test_a_kept_take_only_fits_its_own_stretch_of_the_song(self):
        song = {"file": "song.wav", "sing": True}
        row = self.rows(studio(song=song))[1]
        save(self.folder, row, song=row["song"])
        parts = [{"id": "aaaa", "text": "It wakes up."}, {"id": "bbbb", "text": "It climbs down.", "pick": row["key"]}]
        self.assertTrue(self.rows(studio(song=song, parts=parts))[1]["kept"])
        self.assertFalse(self.rows(studio(song={**song, "start": 3}, parts=parts))[1]["kept"])
        self.assertFalse(self.rows(studio(parts=parts))[1]["kept"])

    def sung(self, text, mode="refs", people=2):
        pictures = [{"file": f"{number}.png", "job": "person"} for number in range(people)]
        project = studio(mode=mode, song={"file": "song.wav", "sing": True}, pictures=pictures, parts=[{"id": "aaaa", "text": text}])
        return W.part_prompt(project, self.rows(project)[0])

    def test_a_singer_sings_from_the_start(self):
        prompt = self.sung('@1 sings softly, "Come on home". @2 listens.')
        self.assertIn("<Subject 1> (S1) sings softly, <d>[English] Come on home.</d> <Subject 2> listens. The jaw and lips of <Subject 1> move", prompt)
        self.assertIn("<Subject 2> stays silent with the lips closed.", prompt)
        for words in ("At 00:", "<Subject 1> stays silent", "closes the lips", "zq"):
            self.assertNotIn(words, prompt)

    def test_who_sings(self):
        for text, names in (("@1 looks at @2 and sings.", "1"), ("@1 and @2 sing together.", "12"), ('@2 sings "Hey" and @1 sings "Ho".', "12"),
                            ("They sing: @1, @2.", "12"), ('"Come on home"', "1"), ("@2 walks past @1.", "1")):
            prompt = self.sung(text)
            self.assertEqual(names, "".join(n for n in "12" if f"lips of <Subject {n}> move" in prompt), text)

    def test_h3_hears_whose_the_sung_words_are(self):
        for text, start in (('@1 is singing "Come on home"', "<Subject 1> (S1) is singing, <d>"), ('@1 starts to sing "Come on home"', "<Subject 1> (S1) starts to sing, <d>"),
                            ('@1 leans on the bar and sings "Come on home"', "<Subject 1> (S1) leans on"), ('@1 looks at @2 and sings "Come on home"', "<Subject 1> (S1) looks at <Subject 2> and")):
            self.assertIn(start, self.sung(text), text)
        self.assertIn("She (S1) is softly singing, <d>", self.sung('She is softly singing "Come on home"', "start", 1))

    def test_a_sung_line_in_plain_words(self):
        prompt = self.sung('She sings "Come on home" beside a sign that reads "OPEN"', "start", 1)
        self.assertIn('She (S1) sings, <d>[English] Come on home.</d> beside a sign that reads "OPEN"', prompt)
        self.assertIn("Only the song is heard", prompt)
        self.assertIn("The singer is in the shot and sings the song. A street at night.", self.sung("A street at night.", "words"))

    def test_lengths_sit_on_the_grid(self):
        for seconds in (3, 3.5, 5, 8, 12, 15):
            for carry in (0, P.CARRY):
                frames = P.frames_for(seconds, carry)
                self.assertEqual(frames % 17, 5)
                self.assertLessEqual(frames, P.LONGEST)
                self.assertGreaterEqual(frames - carry, P.CARRY)
        self.assertEqual(P.frames_for(5, 0), 124)

    def test_a_part_is_never_left_out_over_its_id(self):
        made = studio(parts=[{"id": "one", "text": "a"}, {"id": "same", "text": "b"}, {"id": "same", "text": "c"}, {"text": "d"}])
        self.assertEqual([part.text for part in made.parts], ["a", "b", "c", "d"])
        self.assertEqual(len({part.id for part in made.parts}), 4)

    def test_a_second_run_makes_nothing(self):
        rows = self.made(studio())
        self.assertTrue(all(row["ready"] for row in rows))
        self.assertEqual([row["at"] for row in rows], [0, 124, 124 + rows[1]["length"]])

    def test_changing_a_part_remakes_it_and_what_follows(self):
        self.made(studio())
        project = studio()
        project.parts[1].text = "It falls."
        self.assertEqual(self.states(project), [(True, ""), (False, "changed"), (False, "before")])

    def test_going_back_finds_the_old_take(self):
        self.made(studio())
        project = studio()
        project.parts[1].text = "It falls."
        self.made(project)
        self.assertTrue(all(row["ready"] for row in self.rows(studio())))
        self.assertEqual(len(self.rows(studio())[1]["takes"]), 2)

    def test_a_kept_take_stays_and_the_next_part_follows_it(self):
        first = self.made(studio())
        project = studio()
        project.parts[1].seed = 99
        self.made(project)
        project = studio()
        project.parts[1].seed = 99
        project.parts[1].pick = first[1]["key"]
        rows = self.rows(project)
        self.assertEqual(rows[1]["key"], first[1]["key"])
        self.assertTrue(rows[1]["kept"])
        self.assertTrue(rows[2]["ready"])  # Made from that very take before.

    def test_a_new_shot_starts_from_fewer_frames(self):
        project = studio()
        project.parts[1].cut = True
        rows = P.plan(project, self.folder)
        self.assertEqual([row["carry"] for row in rows], [0, P.CARRY_CUT, P.CARRY])
        self.assertEqual(rows[1]["length"], P.plan(studio(), self.folder)[1]["length"])  # The part itself runs as long.
        project.parts[1].text = " "  # With no words there is no new view to cut to.
        self.assertEqual(P.plan(project, self.folder)[1]["carry"], P.CARRY)

    def test_a_new_shot_with_references_stands_alone(self):
        words = {"mode": "refs", "pictures": [{"file": "a.png", "job": "person"}]}
        project = studio(**words)
        project.parts[1].cut = True
        rows = self.made(project)
        self.assertFalse(rows[1]["follows"])
        project.parts[0].text = "It waves."
        self.assertEqual(self.states(project), [(False, "changed"), (True, ""), (True, "")])

    def test_low_memory_keeps_the_takes(self):
        self.made(studio())
        low = self.rows(studio(tiled=True))
        self.assertTrue(all(row["ready"] for row in low))
        # Turned on halfway, the parts made before it stay and the rest follow them.
        half = studio(project="half", tiled=False)
        half.parts[0].seed = 4
        save(self.folder, self.rows(half)[0])
        half.tiled = True
        self.assertEqual([row["ready"] for row in self.made(half)], [True] * 3)
        half.tiled = False
        self.assertEqual([row["ready"] for row in self.rows(half)], [True] * 3)
        self.assertEqual(self.states(studio(story="Else.", tiled=True))[0], (False, "changed"))

    def made_with(self, setup, count=3, **words):
        """Makes the first parts with these models wired in, the way a run does."""
        for index in range(count):
            row = self.rows(studio(setup=setup, **words))[index]
            if not row["ready"]:
                self.clock = getattr(self, "clock", 0) + 1
                save(self.folder, row, setup=setup, made=self.clock)

    def shown(self, project):
        return [(row["ready"], row["other"]) for row in self.rows(project)]

    def test_another_lora_leaves_the_finished_parts_alone(self):
        self.made_with("A", 2)
        self.assertEqual(self.shown(studio(setup="B")), [(True, True), (True, True), (False, False)])
        self.made_with("B")  # So only part 3 is made with it.
        self.assertEqual([len(row["takes"]) for row in self.rows(studio(setup="B"))], [1, 1, 1])
        self.assertEqual(self.shown(studio(setup="A")), [(True, False), (True, False), (True, True)])
        self.assertEqual(self.shown(studio(setup="C")), [(True, True)] * 3)

    def test_redo_makes_one_part_with_the_lora_of_now(self):
        self.made_with("A")
        words = json.loads(json.dumps([vars(part) for part in studio().parts]))
        words[1]["seed"] = 99  # What Redo does.
        rows = self.rows(studio(setup="B", parts=words))
        self.assertEqual([(row["ready"], row["why"]) for row in rows], [(True, ""), (False, "changed"), (False, "before")])
        save(self.folder, rows[1], setup="B", made=9)
        for setup in ("B", "A"):  # It stays with the old LoRA back in, and the part after it starts on it.
            rows = self.rows(studio(setup=setup, parts=words))
            self.assertEqual([(row["ready"], row["why"]) for row in rows], [(True, ""), (True, ""), (False, "before")])
            self.assertEqual((len(rows[1]["takes"]), rows[1]["other"]), (2, setup == "A"))
        self.assertEqual(self.shown(studio(setup="A")), [(True, False)] * 3)  # A workflow saved before the Redo.

    def test_a_take_of_the_lora_wired_in_goes_first(self):
        keys = {}
        for setup in ("A", "B"):  # Both made before this version, so neither says what it was made with.
            self.made(studio(setup=setup))
            keys[setup] = [row["key"] for row in self.rows(studio(setup=setup))]
        for setup in ("A", "B"):
            P.note_setups(self.folder, self.rows(studio(setup=setup)))
        self.assertEqual([len(row["takes"]) for row in self.rows(studio())], [2, 2, 2])
        for setup in ("A", "B"):
            self.assertEqual(self.shown(studio(setup=setup)), [(True, False)] * 3)
            self.assertEqual([row["key"] for row in self.rows(studio(setup=setup))], keys[setup])

    def test_any_other_change_still_makes_a_part_again(self):
        self.made_with("A")
        for change in ({"story": "A cat."}, {"look": "anime"}, {"speed": "pika 6"}, {"size": "draft"}, {"seed": 5}):
            self.assertFalse(self.rows(studio(setup="B", **change))[0]["ready"], change)
        project = studio(setup="B")
        project.parts[1].text = "It falls."
        self.assertEqual(self.states(project), [(True, ""), (False, "changed"), (False, "before")])

    def test_takes_from_before_learn_their_lora(self):
        self.made(studio(setup="A"))  # These do not say what they were made with.
        self.assertEqual(self.states(studio(setup="B"))[0], (False, "changed"))
        P.note_setups(self.folder, self.rows(studio(setup="B")))  # Nobody knows, so nothing is written down.
        self.assertEqual(self.states(studio(setup="B"))[0], (False, "changed"))
        P.note_setups(self.folder, self.rows(studio(setup="A")))
        self.assertEqual(self.shown(studio(setup="B")), [(True, True)] * 3)

    def test_a_name_in_one_part_leaves_the_finished_ones_alone(self):
        jobs = ("person", "person", "outfit", "place")
        pictures = [{"file": f"{number}.png", "job": job} for number, job in enumerate(jobs, 1)]

        def project(*lines, **words):
            return studio(mode="refs", pictures=pictures, parts=[{"id": name * 4, "text": text} for name, text in zip("abcd", lines)], **words)

        for first in ("A man walks.", "She walks.", "@1 walks."):
            for later in ("@1 sits.", "@2 waves.", "@1 in @4.", "@3 on a chair."):
                self.setUp()
                self.made(project(first))
                key = self.rows(project(first))[0]["key"]
                rows = self.rows(project(first, later))
                self.assertEqual((rows[0]["ready"], rows[0]["key"]), (True, key), (first, later))
                self.assertEqual(rows[0]["renamed"], P.part_pictures(project(first), 0) != P.part_pictures(project(first, later), 0))
                self.made(project(first, later))  # Part 2 is made on it, and a third part with other names changes neither.
                P.note_setups(self.folder, self.rows(project(first, later)))
                for third in ("", "@4 at night.", "@1 and @2 leave."):
                    self.assertEqual([row["ready"] for row in self.rows(project(first, later, third))], [True, True, False], (first, later, third))
                self.assertTrue(self.rows(project(first, "He sits."))[0]["ready"])  # The name taken out again.

    def test_other_pictures_still_make_a_part_again(self):
        pictures = [{"file": "1.png", "job": "person"}, {"file": "2.png", "job": "thing"}]
        parts = [{"id": "aaaa", "text": "A man walks."}, {"id": "bbbb", "text": "@1 sits."}]
        self.made(studio(mode="refs", pictures=pictures, parts=parts[:1]))
        self.assertTrue(self.rows(studio(mode="refs", pictures=pictures, parts=parts))[0]["ready"])
        for other in (pictures[:1], [*pictures, {"file": "3.png", "job": "person"}], [{"file": "new.png", "job": "person"}, pictures[1]], [pictures[0], {"file": "2.png", "job": "outfit"}]):
            self.assertEqual(self.states(studio(mode="refs", pictures=other, parts=parts))[0], (False, "changed"), other)
        again = [{**parts[0], "seed": 99}, parts[1]]  # Redo makes it with the pictures it uses now.
        row = self.rows(studio(mode="refs", pictures=pictures, parts=again))[0]
        self.assertEqual((row["ready"], row["renamed"]), (False, False))

    def refs(self, lines, pictures, **words):
        return studio(mode="refs", pictures=pictures, parts=[{"id": name * 4, "text": text} for name, text in zip("abcd", lines)], **words)

    def make(self, project, index=0, **more):
        row = self.rows(project)[index]
        self.clock = getattr(self, "clock", 0) + 1
        save(self.folder, row, **{"setup": project.setup, "shown": row["shown"], "had": row["had"], "made": self.clock, **more})
        return row["key"]

    def test_a_picture_added_later_counts_whatever_other_takes_named(self):
        one, two = {"file": "1.png", "job": "person"}, {"file": "2.png", "job": "person"}
        self.make(self.refs(["They walk.", "@1 sits."], [one]))
        self.make(self.refs(["They walk."], [one], seed=5))
        for seed in (1, 5):
            self.assertFalse(self.rows(self.refs(["They walk."], [one, two], seed=seed))[0]["ready"], seed)
        # But one that only another part names changes nothing here.
        self.setUp()
        self.make(self.refs(["They walk."], [one, two]))
        third = {"file": "3.png", "job": "person"}
        row = self.rows(self.refs(["They walk.", "@1 meets @3."], [one, two, third]))[0]
        self.assertEqual((row["ready"], row["renamed"]), (True, True))
        self.assertFalse(self.rows(self.refs(["They walk.", "@1 meets @3."], [one, {**two, "file": "new.png"}, third]))[0]["ready"])

    def test_a_part_that_was_the_last_one_ends_on_no_picture_any_more(self):
        pictures = [{"file": "1.png", "job": "person"}, {"file": "end.png", "job": "end on it"}]
        self.make(self.refs(["He walks."], pictures))
        self.assertFalse(self.rows(self.refs(["He walks.", "@1 sits."], pictures))[0]["ready"])

    def test_odd_notes_never_stop_the_plan(self):
        pictures = [{"file": "1.png", "job": "person"}, {"file": "2.png", "job": "thing"}]
        for odd in ([{}], [None, 1], "x", [["a", 1, 2]], {"a": 1}, None, 7):
            for name in ("shown", "had", "setup", "names"):
                self.setUp()
                self.make(self.refs(["He walks."], pictures), **{name: odd})
                self.assertEqual(len(self.rows(self.refs(["He walks.", "@1 sits."], pictures))), 2)

    def test_many_takes_look_at_each_file_once(self):
        pictures = [{"file": f"{n}.png", "job": "person"} for n in range(9)]
        for seed in range(40):
            self.make(self.refs(["They walk.", f"@{seed % 9 + 1} sits."], pictures, seed=seed, setup=str(seed % 7)))
        looked, digests, real = [], [], P.digest
        P.digest = lambda value: digests.append(1) or real(value)
        try:
            P.plan(self.refs(["They walk.", "@1 sits."], pictures), self.folder, lambda name: looked.append(name) or name)
        finally:
            P.digest = real
        self.assertEqual(len(looked), 9)
        self.assertLess(len(digests), 200)

    def test_up_to_one_part(self):
        self.assertEqual(len(P.wanted(self.rows(studio()), "bbbb")), 2)
        self.assertEqual(len(P.wanted(self.rows(studio()), "gone")), 3)

    def test_time_left(self):
        self.assertIsNone(P.minutes_left(self.rows(studio())))
        save(self.folder, self.rows(studio())[0], took=120)
        self.assertGreater(P.minutes_left(self.rows(studio())), 4)

    def test_odd_values_fall_back(self):
        project = P.read_studio(json.dumps({"project": "../../etc", "mode": "x", "parts": [
            {"id": "../a", "text": "x"}, {"id": "aaaa", "seconds": "NaN", "pick": "../../x", "seed": "x"}, {"id": "aaaa"}, 5]}))
        self.assertEqual((project.project, project.mode, [part.id for part in project.parts]), ("", "words", ["part1", "aaaa", "part3"]))
        self.assertEqual((project.parts[1].pick, project.parts[1].seconds, project.parts[1].seed), ("", 5.0, None))
        self.assertRaises(ValueError, P.read_studio, "{")

    def test_problems_in_plain_words(self):
        self.assertEqual(P.problem_in(studio()), "")
        self.assertIn("Add a part", P.problem_in(studio(parts=[])))
        self.assertIn("picture", P.problem_in(studio(mode="start")))
        self.assertIn("picture", P.problem_in(studio(mode="refs")))
        self.assertIn("part 1", P.problem_in(studio(story="", parts=[{"id": "aaaa", "text": ""}])))

    def test_own_shape(self):
        self.assertEqual(P.shape_of(studio(shape="own"), (1000, 1000))[0] % 32, 0)
        self.assertEqual(P.shape_of(studio(shape="own"), (1000, 1000)), (1024, 1024))
        self.assertEqual(P.shape_of(studio(shape="own")), (1344, 768))


class Lyrics(unittest.TestCase):
    words = "[ar: Somebody]\n[0:01.0] Lamps are low\n[Chorus]\n[00:04.60][0:12] Come on, come on home!\n[0:07]\nNo time here"

    def test_reading(self):
        self.assertEqual(L.read_lines(self.words), [(1.0, "Lamps are low"), (4.6, "Come on, come on home!"), (7.0, ""), (12.0, "Come on, come on home!"), (None, "No time here")])
        self.assertEqual(L.read_lines("[00:01.50]<00:01.50>One <00:02.10>two"), [(1.5, "One two")])

    def test_a_line_goes_to_the_part_it_is_mostly_sung_in(self):
        self.assertEqual(L.lines_between(self.words, [0, 5.2, 10, 15]), [["Lamps are low"], ["Come on, come on home!"], ["Come on, come on home!"]])
        self.assertEqual(L.lines_between("[0:01] Hey\n[0:30] Ho", [0, 5, 10]), [["Hey"], []])  # A break after it is not singing.

    def project(self, **words):
        song = {"file": "song.wav", "sing": True, "start": 1}
        parts = [{"id": "aaaa", "text": "@1 sings softly. She sways."}, {"id": "bbbb", "text": "A close-up."}, {"id": "cccc", "text": '@1 sings "Mine"'}]
        return studio(**{"mode": "refs", "song": song, "lyrics": self.words, "pictures": [{"file": "a.png", "job": "person"}], "parts": parts, **words})

    def test_each_part_sings_its_own_lines(self):
        project = self.project()
        rows = P.plan(project, "/nowhere")
        self.assertEqual([row["lyrics"] for row in rows], [["Lamps are low", "Come on, come on home!"], [], []])
        self.assertIn("(S1) sings softly, <d>[English] Lamps are low, Come on, come on home!</d> She sways.", W.part_prompt(project, rows[0]))
        self.assertIn("(S1) sings, <d>[English] Mine.</d>", W.part_prompt(project, rows[2]))
        later = self.project(song={"file": "song.wav", "sing": True, "start": 6.5})
        rows = P.plan(later, "/nowhere")
        self.assertEqual(rows[1]["lyrics"], ["Come on, come on home!"])
        self.assertIn("<Subject 1> (S1) sings the song, <d>[English] Come on, come on home!</d> A close-up.", W.part_prompt(later, rows[1]))

    def test_only_the_parts_that_sing_a_line_hang_on_it(self):
        keys = lambda project: [row["itself"] for row in P.plan(project, "/nowhere")]
        same = lambda one, two: [a == b for a, b in zip(keys(one), keys(two))]
        self.assertEqual(same(self.project(), self.project(lyrics=self.words.replace("low", "high"))), [False, True, True])
        self.assertEqual(same(self.project(), self.project(language="Spanish")), [False, True, False])
        self.assertEqual(keys(studio(lyrics=self.words, language="Spanish")), keys(studio()))  # Nobody sings or speaks.

    def test_lyrics_as_people_paste_them(self):
        self.assertEqual(L.read_lines("\ufeff[00:01.0000] [Softly] One\n[0:03,5] \u266a\n[Verse] Two"), [(1.0, "One"), (3.5, ""), (None, "Two")])
        self.assertEqual(L.lines_between("[0:04] \u4f60\u662f\u6211\u751f\u547d\u4e2d\u6700\u7f8e\u7684\u5149", [0, 5, 10])[0], [])  # Ten signs last longer than one word.
        self.assertEqual(W.with_lines("@1 sings on stage,", ["Say \u201chome\u201d", '""']), '@1 sings on stage, "Say home"')
        long = " ".join(["la"] * 16)
        project = self.project(lyrics=f"[0:03] {long}\n[0:15.5] end", song={"file": "song.wav", "sing": True, "start": 0}, parts=[{"id": f"par{n}", "text": "@1 sings"} for n in range(3)])
        self.assertEqual([len(row["lyrics"]) for row in P.plan(project, "/nowhere")], [0, 1, 0])  # Longer than a part, and still in one.

    def test_the_words_belong_to_who_sings_them(self):
        self.assertIn("a neon sign", W.with_lines("@1 sings with her eyes closed on the stage under a neon sign.", ["Home"]).partition('"Home"')[2])
        self.assertEqual(W.with_lines("A singing bird flies by. @1 smiles and sings.", ["Home"]), 'A singing bird flies by. @1 smiles and sings, "Home".')
        self.assertTrue(W.sung_words('A humming fan spins while she sings "Come on home"').startswith("A humming fan spins while she (S1) sings, <d>"))
        self.assertTrue(W.sung_words('She is starting to sing "Come on home"').startswith("She (S1) is starting to sing, <d>"))
        two = self.project(lyrics="", pictures=[{"file": "a.png", "job": "person"}, {"file": "b.png", "job": "person"}], parts=[{"id": "aaaa", "text": '@1 sings "Line one." @2 turns around, smiles, and starts to sing "Line two."'}])
        prompt = W.part_prompt(two, P.plan(two, "/nowhere")[0])
        self.assertIn("<Subject 2> (S2) turns around", prompt)

    def test_a_named_first_picture_brings_nobody_else(self):
        project = studio(mode="refs", pictures=[{"file": "a.png", "job": "start on it"}, {"file": "b.png", "job": "person"}], parts=[{"id": f"par{n}", "text": text} for n, text in enumerate(("A cafe.", "@1 walks in.", "@2 waves."))])
        self.assertEqual(list(P.part_pictures(project, 1)), [1])

    def test_language(self):
        project = self.project(song=None, language="Spanish", parts=[{"id": "aaaa", "text": '@1 says "Hola."'}])
        self.assertIn("<d>[Spanish] Hola.</d>", W.part_prompt(project, P.plan(project, "/nowhere")[0]))


class Prompt(unittest.TestCase):
    def prompts(self, project):
        return [W.part_prompt(project, row) for row in P.plan(project, "/nowhere")]

    def test_words(self):
        project = studio(sound="Rain", music="slow piano")
        project.parts[1].cut = True
        first, second, _ = self.prompts(project)
        self.assertTrue(first.startswith("integrated_multimodal_description: [Shot 1] A robot in a workshop. It wakes up.\n\n"))
        self.assertIn("overall_soundscape: Rain.\n\nnon_diegetic_music: slow piano.", first)
        self.assertIn("\n[Shot 2] At 00:00.208, the camera cuts to a new view. It climbs down", second)
        self.assertEqual(W.new_shot("The street, a bus passes"), "the camera cuts to the street, a bus passes.")
        self.assertEqual(W.new_shot("A close-up of its hand"), "the camera cuts to a close-up of its hand.")

    def test_a_part_with_its_own_sound(self):
        project = studio(sound="Rain")
        before = [row["key"] for row in P.plan(project, "/nowhere")]
        project.parts[1].sound = "Birds"
        project.parts[1].cut = True
        first, second, third = self.prompts(project)
        self.assertIn("overall_soundscape: Rain.", first)
        self.assertIn("overall_soundscape: Birds.", second)
        self.assertNotIn("Rain", second)
        self.assertIn("overall_soundscape: Rain.", third)
        self.assertEqual(P.plan(project, "/nowhere")[0]["key"], before[0])
        # Writing the shared sound out in a part changes nothing, so its take stays.
        project.parts[1].cut, project.parts[1].sound = False, "Rain"
        self.assertEqual([row["key"] for row in P.plan(project, "/nowhere")], before)

    def test_start_and_end_pictures(self):
        first, middle, last = self.prompts(studio(mode="start", pictures=[{"file": "a.png"}, {"file": "b.png"}]))
        self.assertTrue(first.startswith("For the target video, at 0.00 seconds"))
        self.assertTrue(middle.startswith("integrated"))
        self.assertTrue(last.startswith("How the reference pictures align with the target video \u2014 <Picture 1> (from [Shot 1])"))

    def test_nine_references(self):
        jobs = ("person", "place", "outfit", "thing", "style", "person", "thing", "thing", "character sheet")
        project = studio(mode="refs", story="", pictures=[{"file": f"{n}.png", "job": job} for n, job in enumerate(jobs)],
                         parts=[{"id": "aaaa", "text": "@1 in @3 gives @4, @7 and @8 to @9 and @6 in @2."}])
        prompt = self.prompts(project)[0]
        self.assertIn("<Picture 9>", prompt)
        self.assertNotIn("@", prompt)

    def test_any_number_of_people(self):
        for count in range(1, 10):
            for video in (None, {"file": "v.mp4", "job": "swap the person"}):
                pictures = [{"file": f"{n}.png", "job": "person"} for n in range(count)]
                words = " and ".join(f"@{n + 1}" for n in range(count)) + " wave."
                project = studio(mode="refs", story="", video=video, pictures=pictures, parts=[{"id": "aaaa", "text": "" if video else words}])
                self.assertIn(f"<Subject {count}>", self.prompts(project)[0])

    def test_the_picture_it_starts_on_can_be_named_later(self):
        project = studio(mode="refs", story="@1 in a street.", pictures=[{"file": "a.png", "job": "start on it"}, {"file": "b.png", "job": "end on it"}],
                         parts=[{"id": "aaaa", "text": "@1 waves."}, {"id": "bbbb", "text": "@1 runs."}, {"id": "cccc", "text": "@1 stops."}])
        self.assertEqual([[one["job"] for one in P.part_pictures(project, index).values()] for index in range(3)], [["start on it"], ["person"], ["person", "end on it"]])
        self.assertIn("<Subject 1> runs", self.prompts(project)[1])

    def test_words_on_a_sign_bring_no_voice(self):
        for text, brings in (('@1 walks past a sign that reads "OPEN".', False), ('@1 says "Hello."', True), ('@1 waves. "Hello," she says.', True)):
            project = studio(mode="refs", story="A street.", voice={"file": "v.wav"}, pictures=[{"file": "a.png", "job": "person"}], parts=[{"id": "aaaa", "text": text}])
            self.assertEqual(P.speaks(project, project.parts[0]), brings, text)
            self.assertEqual("<Audio 1>" in self.prompts(project)[0], brings, text)

    def test_a_part_only_gets_the_pictures_it_uses(self):
        jobs = ("person", "place", "thing", "end on it")
        project = studio(mode="refs", story="", pictures=[{"file": f"{n}.png", "job": job} for n, job in enumerate(jobs)], parts=[
            {"id": "aaaa", "text": "@1 walks in @2."}, {"id": "bbbb", "text": "@1 picks up @3."}, {"id": "cccc", "text": "She smiles."}])
        self.assertEqual([list(P.part_pictures(project, index)) for index in range(3)], [[1, 2], [1, 3], [1, 4]])
        first, second, last = self.prompts(project)
        self.assertNotIn("<Picture 3>", first)
        self.assertIn("the object in <Picture 2>", second)
        self.assertIn("final frame", last)

    def test_a_new_shot_of_something_else_leaves_the_people_out(self):
        project = studio(mode="refs", story="", pictures=[{"file": "a.png", "job": "person"}, {"file": "b.png", "job": "thing"}], parts=[
            {"id": "aaaa", "text": "@1 waves."}, {"id": "bbbb", "text": "The taxi races away.", "cut": True},
            {"id": "cccc", "text": "She looks at @2.", "cut": True}, {"id": "dddd", "text": "The door closes."}])
        self.assertEqual([list(P.part_pictures(project, index)) for index in range(4)], [[1], [], [1, 2], [1]])
        prompts = self.prompts(project)
        self.assertTrue(prompts[1].startswith("integrated_multimodal_description: [Shot 1] The taxi races away."))
        self.assertIn("<Picture 2>", prompts[2])

    def test_a_part_with_its_own_prompt(self):
        plain = P.plan(studio(), "/nowhere")
        parts = [{"id": "aaaa", "text": "It wakes up."}, {"id": "bbbb", "text": "It climbs down.", "raw": "  My own words.  "},
                 {"id": "cccc", "text": "It opens the door."}]
        project = studio(parts=parts)
        self.assertEqual(self.prompts(project)[1], "My own words.")
        self.assertIn("It climbs down.", W.written_prompt(project, P.plan(project, "/nowhere")[1]))
        rows = P.plan(project, "/nowhere")
        self.assertEqual(rows[0]["key"], plain[0]["key"])  # Takes made before this stay.
        self.assertNotEqual(rows[1]["key"], plain[1]["key"])
        # The words are not used then, so changing them makes only the other parts again.
        changed = P.plan(studio(parts=[parts[0], {**parts[1], "text": "Else.", "sound": "Rain"}, parts[2]], story="A cat.", music="Drums"), "/nowhere")
        self.assertEqual([a["itself"] == b["itself"] for a, b in zip(rows, changed)], [False, True, False])
        self.assertEqual(P.problem_in(studio(story="", parts=[{"id": "aaaa", "raw": "Mine."}])), "")

    def test_a_spoken_line_in_its_own_prompt_brings_the_voice(self):
        voice = {"file": "v.wav"}
        for raw, brings in (('She says: "Hi."', True), ("She waves.", False), ("<Subject 1> (S1) says, <d>[English] Hi.</d>", True), ('A sign reads "OPEN".', False)):
            project = studio(mode="refs", voice=voice, pictures=[{"file": "a.png", "job": "person"}],
                             parts=[{"id": "aaaa", "text": '@1 says "Hello."', "raw": raw}])
            self.assertEqual(P.speaks(project, project.parts[0]), brings)

    def test_the_models_lines(self):
        answer = "<think>hm</think>Here:\n1. **A robot wakes up** on the bench.\nPart 2 (5s): Cut to the yard, where it runs.\n- It looks at the sunset."
        self.assertEqual(W.read_parts(answer, 3), [
            {"text": "A robot wakes up on the bench.", "cut": False}, {"text": "The yard, where it runs.", "cut": True},
            {"text": "It looks at the sunset.", "cut": False}])


if __name__ == "__main__":
    unittest.main()
