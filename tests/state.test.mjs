import assert from "node:assert/strict";
import test from "node:test";
import * as S from "../js/h3_studio/state.mjs";

test("a saved project comes back the same", () => {
  const project = S.newProject();
  project.parts[0].text = "A robot wakes up.";
  project.pictures.push({ file: "h3_studio/a.png", job: "place", start: 0, end: 0, level: 0.5, keep_sound: false });
  assert.deepEqual(S.readProject(JSON.stringify(project)), project);
  assert.equal(S.readProject("").parts.length, 4);
  assert.equal(S.readProject('{"parts":[]}').parts.length, 0);
  assert.equal(S.readProject('{"mode":"x","seed":null,"parts":[{"id":"aaaa","seconds":99}]}').parts[0].seconds, 15);
});

test("a run never sees the last result", () => {
  const sent = JSON.parse(S.forRun({ ...S.newProject(), result: { filename: "x.mp4" } }, { until: "aaaa" }));
  assert.equal("result" in sent, false);
  assert.equal(sent.until, "aaaa");
});

test("editing a part lets go of its kept take", () => {
  const project = S.newProject();
  const { id } = project.parts[0];
  S.editPart(project, id, { pick: "abc" });
  assert.equal(project.parts[0].pick, "abc");
  S.editPart(project, id, { text: "New words." });
  assert.equal(project.parts[0].pick, "");
});

test("timed lines become parts", () => {
  const read = S.readTimedLines("A robot in a workshop.\n0-5s it wakes up\n5-10s: it climbs down\n[0:10 - 0:18] Cut to the yard");
  assert.equal(read.story, "A robot in a workshop.");
  assert.deepEqual(read.parts.map(({ text, seconds, cut }) => [text, seconds, cut]), [["It wakes up", 5, false], ["It climbs down", 5, false], ["The yard", 8, true]]);
  assert.equal(S.readTimedLines("Just a story about 5 cats."), null);
  assert.equal(S.readTimedLines("0-5s only one"), null);
});

test("takes step from the shown one", () => {
  const plan = { key: "b", takes: [{ key: "a", fits: true }, { key: "x", fits: false }, { key: "b", fits: true }] };
  assert.equal(S.stepTake(plan, -1), "a");
  assert.equal(S.stepTake(plan, 1), "");
  assert.deepEqual(S.takePlace(plan), { at: 2, of: 2 });
  assert.equal(S.stepTake({ ...plan, key: "new" }, -1), "b");
});

test("small words", () => {
  assert.equal(S.clock(65.4), "1:05");
  assert.equal(S.duration(4.6), "about 5 min");
  assert.equal(S.viewQuery("h3_studio/a b.png [output]"), "filename=a+b.png&subfolder=h3_studio&type=output");
  assert.equal(S.stamp("abc"), S.stamp("abc"));
  assert.notEqual(S.stamp("abc"), S.stamp("abd"));
});

test("a part is never lost over its id", () => {
  const parts = S.readProject('{"parts":[{"id":"one","text":"a"},{"id":"same","text":"b"},{"id":"same","text":"c"},{"text":"d"}]}').parts;
  assert.deepEqual(parts.map((part) => part.text), ["a", "b", "c", "d"]);
  assert.equal(new Set(parts.map((part) => part.id)).size, 4);
  assert.ok(parts.every((part) => /^[a-z0-9]{4,24}$/.test(part.id)));
});

test("the next part waits for the one before it", () => {
  const parts = ["aaaa", "bbbb", "cccc", "dddd"].map((id) => ({ id }));
  const at = (...ready) => S.standing(parts, (id) => ready.includes(id));
  assert.deepEqual(at(), { next: 0, last: -1, missing: 4, made: 0 });
  assert.deepEqual(at("aaaa"), { next: 1, last: 0, missing: 3, made: 1 });
  assert.deepEqual(at("aaaa", "bbbb", "cccc"), { next: 3, last: 2, missing: 1, made: 3 });
  assert.deepEqual(at("aaaa", "cccc", "dddd"), { next: 1, last: 0, missing: 1, made: 1 });
  assert.deepEqual(at("aaaa", "bbbb", "cccc", "dddd"), { next: -1, last: -1, missing: 0, made: 4 });
});

test("Run makes one part and stops, and finishes with the last one", () => {
  const parts = ["aaaa", "bbbb", "cccc"].map((id) => ({ id }));
  const to = (...ready) => S.runTo(parts, S.standing(parts, (id) => ready.includes(id)));
  assert.deepEqual(to(), { until: "aaaa" });
  assert.deepEqual(to("aaaa"), { until: "bbbb" });
  assert.deepEqual(to("aaaa", "bbbb"), {});
  assert.deepEqual(to("aaaa", "bbbb", "cccc"), {});
});

test("Play all goes through the made parts and round again", () => {
  const parts = ["aaaa", "bbbb", "cccc", "dddd"].map((id) => ({ id }));
  const next = (id, ...ready) => S.playsNext(parts, id, (one) => ready.includes(one));
  assert.equal(next("aaaa", "aaaa", "bbbb"), "bbbb");
  assert.equal(next("aaaa", "aaaa", "cccc"), "cccc");
  assert.equal(next("cccc", "aaaa", "cccc"), "aaaa");
  assert.equal(next("", "bbbb"), "bbbb");
  assert.equal(next("aaaa", "aaaa"), "aaaa");
  assert.equal(next("aaaa"), "");
  assert.deepEqual(S.momentAt([5, 5, 5], 7), { index: 1, seconds: 2 });
  assert.deepEqual(S.momentAt([5, 5], 99), { index: 1, seconds: 5 });
});

test("a run asks only for the models it uses", () => {
  const all = ["model", "ref_model", "clip", "vae", "audio_vae", "writer"];
  const sent = (studio) => {
    const inputs = { studio: JSON.stringify(studio), ...Object.fromEntries(all.map((name, index) => [name, [String(index), 0]])) };
    const output = { 11: { class_type: "Mine", inputs }, 12: { class_type: "Other", inputs: { writer: ["5", 0] } } };
    S.dropUnusedModels(output, "Mine");
    assert.deepEqual(output[12].inputs, { writer: ["5", 0] });
    return all.filter((name) => name in output[11].inputs);
  };
  const model = { words: "model", start: "model", refs: "ref_model" };
  assert.deepEqual(S.MODES.map((mode) => mode.value), Object.keys(model));
  for (const mode in model) assert.deepEqual(sent({ mode }), [model[mode], "clip", "vae", "audio_vae"]);
  assert.deepEqual(sent({ mode: "refs", task: "write" }), ["writer"]);
  S.dropUnusedModels({ 1: { class_type: "Mine", inputs: { studio: "{" } } }, "Mine");
  S.dropUnusedModels(undefined, "Mine");
});

test("a typed seed is a whole number, or empty to follow the video's", () => {
  assert.equal(S.readSeed(" 42 "), 42);
  assert.equal(S.readSeed("0"), 0);
  assert.equal(S.readSeed(""), null);
  for (const words of ["-1", "1.5", "abc", "9999999999999999"]) assert.equal(S.readSeed(words), undefined);
});

test("a part's own prompt is kept only when it says something else", () => {
  assert.equal(S.readPrompt("  Mine ", "Written"), "  Mine ");
  assert.equal(S.readPrompt("Written\n", "Written"), "");
  assert.equal(S.readPrompt("  ", "Written"), "");
  const saved = S.readProject(JSON.stringify({ project: "abcd", parts: [{ id: "aaaa", raw: "Mine" }, { id: "bbbb" }] }));
  assert.deepEqual(saved.parts.map((part) => part.raw), ["Mine", ""]);
  assert.match(S.promptClock({ carry: 1.62 }), /begins at 1\.62 s/);
  assert.match(S.promptClock({ carry: 0 }), /from the start of this part/);
});

test("a song keeps whether they sing it, and a part whether it sings", () => {
  const project = S.newProject();
  assert.equal(project.parts[0].sings, true);
  project.song = { file: "song.wav", start: 2, sing: true };
  project.parts[1].sings = false;
  const back = S.readProject(JSON.stringify(project));
  assert.equal(back.song.sing, true);
  assert.deepEqual(back.parts.map((part) => part.sings), [true, false, true, true]);
  assert.equal(S.readProject('{"song":{"file":"a.wav"},"parts":[{"id":"aaaa"}]}').song.sing, false);
});

test("part lengths match the server's", () => {
  const project = S.newProject();
  assert.deepEqual([0, 1].map((index) => S.partSeconds(project, index)), [124 / 24, 119 / 24]);
  assert.equal(S.partSeconds(project, 1, 15), (362 - 39) / 24);
  Object.assign(project.parts[1], { cut: true, text: "The yard" });
  assert.equal(S.partSeconds(project, 1), 119 / 24);
});

test("the video can run as long as the song", () => {
  for (const seconds of [6, 21, 33.3, 40, 95, 190, 300]) {
    const project = S.newProject();
    project.parts[0].text = "She sings.";
    const over = S.fitSong(project, seconds);
    assert.ok(Math.abs(over) < 1.6, `${seconds}: ${over}`);
    assert.ok(project.parts.length <= S.MOST_PARTS);
    assert.equal(project.parts[0].text, "She sings.");
  }
  assert.ok(S.fitSong(S.newProject(), 600) < -100);
  const full = S.newProject();
  for (const part of full.parts) part.text = "Words.";
  assert.ok(S.fitSong(full, 10) > 9);
  assert.equal(full.parts.length, 4);
});

test("typing in a box that is not read keeps the take", () => {
  const project = { ...S.newProject(), song: { file: "a.wav", sing: true } };
  const [first, second] = project.parts;
  const typed = (part, change) => { part.pick = "abc"; S.editPart(project, part.id, change); return part.pick; };
  assert.equal(typed(first, { sound: "Rain" }), "abc");
  assert.equal(typed(first, { text: "Hi" }), "");
  second.raw = "Mine.";
  assert.equal(typed(second, { text: "Hi" }), "abc");
  assert.equal(typed(second, { raw: "Other." }), "");
  assert.equal(S.readAnywhere(project, ["music"]), false);
  project.song.sing = false;
  assert.equal(typed(first, { sound: "Wind" }), "");
  assert.equal(S.readAnywhere(project, ["music"]), true);
});

test("a video put on a sound tile is there for its sound", () => {
  assert.deepEqual([S.kindIn("voice", "video"), S.kindIn("song", "video"), S.kindIn("", "video"), S.kindIn("video", "video"), S.kindIn("voice", "image")], ["audio", "audio", "video", "video", "image"]);
});

test("lyrics keep their times in front of each line", () => {
  const text = "[Verse]\nLamps are low\n[00:04.60] [0:12]Come on home\n";
  const lines = S.readLyrics(text);
  assert.deepEqual(lines, [{ time: null, words: "" }, { time: null, words: "Lamps are low" }, { time: 4.6, words: "Come on home" }, { time: null, words: "" }]);
  assert.deepEqual([S.nextLine(lines), S.nextLine(lines, 1), S.nextLine(lines, 1, true), S.nextLine(lines, 2)], [1, 2, -1, -1]);
  assert.equal(S.timeLine(text, 1, 62.449), "[Verse]\n[1:02.4] Lamps are low\n[00:04.60] [0:12]Come on home\n");
  assert.equal(S.timeLine(text, 2, null).split("\n")[2], "Come on home");
  assert.equal(S.stampOf(59.97), "[1:00.0]");
});

test("a line that is sung twice becomes two lines to tap", () => {
  assert.equal(S.oneTimeEach("[0:12.5][1:05.0] Come on home\n[0:20] Snow"), "[0:12.5] Come on home\n[0:20] Snow\n[1:05.0] Come on home");
  assert.equal(S.oneTimeEach("[Chorus]\n[0:20] Snow"), "[Chorus]\n[0:20] Snow");
  assert.deepEqual(S.readLyrics("\ufeff[0:12,50] [Softly] Home\n[0:14] \u266a"), [{ time: 12.5, words: "Home" }, { time: 14, words: "" }]);
});

test("the line under the pictures says what is added, and only when it is", () => {
  const project = S.newProject();
  Object.assign(project, { mode: "refs", pictures: [{ file: "a.png", job: "person" }, { file: "b.png", job: "person" }] });
  assert.equal(S.addedWords(project), "Added for you: @1, @2 same face, hair and clothes");
  project.pictures[1].job = "outfit"; // The person changes clothes then.
  assert.equal(S.addedWords(project), "Added for you: @1 same face and hair");
  for (const change of [{ mode: "words" }, { look: "anime" }, { video: { file: "a.mp4", job: "copy its moves" } }, { pictures: [] }, { parts: [{ raw: "My own" }] }]) {
    assert.equal(S.addedWords({ ...project, ...change }), "", JSON.stringify(change));
  }
});
