// The project a studio node keeps, and every change to it. No page and no
// ComfyUI here, so tests/state.test.mjs runs it as it is.

export const MODES = [
  { value: "words", label: "Words", hint: "Only your words. H3 makes up who and what is in it." },
  { value: "start", label: "Start picture", hint: "The video opens on your picture. A second picture can be where it ends." },
  { value: "refs", label: "References", hint: "Up to 9 pictures, each with a job: a person, a place, an outfit, a thing. Just write what happens. Type @1 or @2 only to say who does what." },
];
export const SHAPES = [
  { value: "wide", label: "Wide", hint: "16:9" },
  { value: "tall", label: "Tall", hint: "9:16, for phones" },
  { value: "square", label: "Square", hint: "1:1" },
  { value: "own", label: "As picture", hint: "The shape of your first picture or your video" },
];
export const SIZES = [
  { value: "draft", label: "Small", hint: "Quicker, with less detail. 832 × 480 for a wide video. Pick a size before you start: changing it makes new takes." },
  { value: "full", label: "Large", hint: "The size H3 is best at. 1344 × 768 for a wide video. Pick a size before you start: changing it makes new takes." },
];
export const PICTURE_JOBS = ["person", "character sheet", "place", "outfit", "thing", "style", "start on it", "end on it"];
export const VIDEO_JOBS = ["copy its moves", "swap the person", "change something", "keep going"];
export const LOOKS = ["", "anime", "watercolor", "pencil sketch", "comic book"];
export const SPEEDS = [
  { value: "auto", label: "Auto" },
  { value: "turbo 8", label: "Turbo, 8 steps" },
  { value: "pika 6", label: "Pika, 6 steps" },
];
export const LANGUAGES = ["English", "Chinese", "Japanese", "Korean", "Spanish", "French", "German", "Italian", "Portuguese", "Russian"];
export const SONG_JOBS = [
  { value: false, label: "Play under it", hint: "The song plays quietly under the video's own sound." },
  { value: true, label: "They sing it", hint: "H3 hears the song and the mouths follow it. The finished video plays your song and nothing else." },
];
export const MOST_PICTURES = 9;
export const MOST_PARTS = 24;
export const SHORTEST = 3;
export const LONGEST = 15;

export function newId(random = Math.random) {
  let id = "";
  while (id.length < 8) id += Math.floor(random() * 36).toString(36);
  return id;
}

export const newPart = (words = {}) => ({ id: newId(), text: "", sound: "", raw: "", seconds: 5, cut: false, sings: true, seed: null, pick: "", ...words });

export function newProject() {
  return {
    v: 1, project: newId(), mode: "words", shape: "wide", size: "full", story: "", sound: "", music: "", look: "", lyrics: "", language: "English",
    seed: 1, speed: "auto", tiled: false, pictures: [], video: null, voice: null, song: null,
    parts: [newPart(), newPart(), newPart(), newPart()], result: null,
  };
}

const known = (value, choices, otherwise) => (choices.some((choice) => (choice?.value ?? choice) === value) ? value : otherwise);
const number = (value, low, high, otherwise) => {
  const given = value === null || value === "" ? NaN : Number(value);
  return Number.isFinite(given) ? Math.min(Math.max(given, low), high) : otherwise;
};
const media = (value, jobs, otherwise) => (value && typeof value === "object" && value.file
  ? { file: String(value.file), job: known(value.job, jobs, otherwise), start: number(value.start, 0, 86400, 0), end: number(value.end, 0, 86400, 0), level: number(value.level, 0, 1, 0.5), keep_sound: Boolean(value.keep_sound) }
  : null);

const song = (value) => {
  const saved = media(value, [], "");
  return saved && { ...saved, sing: Boolean(value.sing) };
};

// A saved project, with anything missing or odd at its default.
export function readProject(text) {
  let saved = null;
  try { saved = JSON.parse(text || "null"); } catch { saved = null; }
  const fresh = newProject();
  if (!saved || typeof saved !== "object") return fresh;
  const seen = new Set();
  const ownId = (id) => { const good = /^[a-z0-9]{4,24}$/.test(id) && !seen.has(id) ? id : newId(); seen.add(good); return good; };
  const parts = (Array.isArray(saved.parts) ? saved.parts : []).filter((part) => part && typeof part === "object").slice(0, MOST_PARTS).map((part) => newPart({
    id: ownId(String(part.id ?? "")), text: String(part.text ?? ""), sound: String(part.sound ?? ""), raw: String(part.raw ?? ""), seconds: number(part.seconds, SHORTEST, LONGEST, 5), cut: Boolean(part.cut), sings: part.sings !== false,
    seed: part.seed ?? null, pick: String(part.pick ?? ""),
  }));
  return {
    ...fresh,
    project: String(saved.project || fresh.project),
    mode: known(saved.mode, MODES, "words"), shape: known(saved.shape, SHAPES, "wide"), size: known(saved.size, SIZES, "full"),
    story: String(saved.story ?? ""), sound: String(saved.sound ?? ""), music: String(saved.music ?? ""),
    lyrics: String(saved.lyrics ?? ""), language: known(saved.language, LANGUAGES, "English"),
    look: known(saved.look, LOOKS, ""), speed: known(saved.speed, SPEEDS, "auto"), tiled: Boolean(saved.tiled),
    seed: Math.floor(number(saved.seed, 0, Number.MAX_SAFE_INTEGER, 1)),
    pictures: (Array.isArray(saved.pictures) ? saved.pictures : []).map((picture) => media(picture, PICTURE_JOBS, "person")).filter(Boolean).slice(0, MOST_PICTURES),
    video: media(saved.video, VIDEO_JOBS, VIDEO_JOBS[0]), voice: media(saved.voice, [], ""), song: song(saved.song),
    parts: Array.isArray(saved.parts) ? parts : fresh.parts,
    result: saved.result?.filename ? saved.result : null,
  };
}

// What a run gets: the project without what only the panel uses.
export function forRun(project, extra = {}) {
  const { result, ...rest } = project;
  return JSON.stringify({ ...rest, ...extra });
}

// The models a run uses. ComfyUI checks the file of every loader that is linked, also one this run never loads, so a
// run sends only these: References and Write the parts need no download until you use them.
const MODEL_INPUTS = ["model", "ref_model", "clip", "vae", "audio_vae", "writer"];

export function dropUnusedModels(output, nodeClass) {
  for (const node of Object.values(output ?? {})) {
    if (node?.class_type !== nodeClass || typeof node.inputs?.studio !== "string") continue;
    let sent;
    try { sent = JSON.parse(node.inputs.studio); } catch { continue; }
    const uses = sent.task === "write" ? ["writer"] : [sent.mode === "refs" ? "ref_model" : "model", "clip", "vae", "audio_vae"];
    for (const name of MODEL_INPUTS) if (!uses.includes(name)) delete node.inputs[name];
  }
}

// Where the project stands: the next part to make, the one before it to look at, and how many are left.
// Parts are made one at a time by default, so a bad take is caught before the next part starts on it.
export function standing(parts, isReady) {
  const next = parts.findIndex((part) => !isReady(part.id));
  const missing = parts.filter((part) => !isReady(part.id)).length;
  return { next, last: next > 0 ? next - 1 : -1, missing, made: next < 0 ? parts.length : next };
}

// How far ComfyUI's own Run goes: the next part, and to the end when one part or none is left.
export function runTo(parts, { next, missing }) {
  return missing > 1 ? { until: parts[next].id } : {};
}

// The part that plays after this one: the next that is made, and round to the first again.
export function playsNext(parts, id, isReady) {
  const at = parts.findIndex((part) => part.id === id);
  const order = [...parts.slice(at + 1), ...parts.slice(0, at + 1)];
  return order.find((part) => isReady(part.id))?.id ?? "";
}

// Which part a moment of the whole video falls in, and how far into it.
export function momentAt(lengths, seconds) {
  let left = Math.max(0, seconds);
  for (let index = 0; index < lengths.length; index += 1) {
    if (left < lengths[index] || index === lengths.length - 1) return { index, seconds: Math.min(left, lengths[index]) };
    left -= lengths[index];
  }
  return { index: -1, seconds: 0 };
}

// A change the parts hang on lets go of kept takes: a kept take would hide it.
export function release(project) {
  for (const part of project.parts) part.pick = "";
}

// Boxes that step back because nothing reads them: typing there keeps the takes.
const readIn = (project, part, name) => !(part.raw.trim() && ["text", "sound"].includes(name)) && !(project.song?.sing && name === "sound");
export const readAnywhere = (project, names) => names.some((name) => !(project.song?.sing && ["sound", "music"].includes(name)));

export function editPart(project, id, change) {
  const part = project.parts.find((one) => one.id === id);
  if (!part) return;
  const matters = Object.keys(change).some((name) => readIn(project, part, name));
  Object.assign(part, change);
  if (!("pick" in change) && matters) part.pick = "";
}

// What a file is, in the tile it lands in. A video put on a voice or a song is there for its sound.
export const kindIn = (slot, kind) => (kind === "video" && ["voice", "song"].includes(slot) ? "audio" : kind);

export function movePart(project, id, step) {
  const from = project.parts.findIndex((part) => part.id === id);
  const to = from + step;
  if (from < 0 || to < 0 || to >= project.parts.length) return false;
  project.parts.splice(to, 0, ...project.parts.splice(from, 1));
  return true;
}

// How long a part really runs: H3 makes 5 frames plus steps of 17, and what a part starts on counts too.
export function partSeconds(project, index, seconds = project.parts[index].seconds) {
  const part = project.parts[index];
  const follows = index > 0 && !(part.cut && project.mode === "refs");
  const keeps = index === 0 && project.video?.job === "keep going";
  const carry = follows && part.cut && (part.text.trim() || part.raw.trim()) ? 5 : follows || keeps ? 39 : 0;
  let frames = Math.max(1, Math.round((seconds * 24 + carry - 5) / 17)) * 17 + 5;
  while (frames - carry < 39) frames += 17;
  return (Math.min(frames, 362) - carry) / 24;
}

// Adds empty parts, or takes empty ones off the end, until the video runs as long as the song. Parts with words or a
// take stay as they are. Gives back how many seconds the video is over (+) or short (-) of it.
export function fitSong(project, seconds, hasTake = () => false) {
  const { parts } = project;
  const runs = () => parts.reduce((sum, part, index) => sum + partSeconds(project, index), 0);
  const empty = (part) => !part.text.trim() && !part.raw.trim() && !hasTake(part.id);
  while (parts.length > 1 && empty(parts.at(-1)) && runs() > seconds) parts.pop();
  while (parts.length > 1 && empty(parts.at(-1)) && seconds - runs() > (MOST_PARTS - parts.length) * 13) parts.pop(); // A long song needs long parts.
  const over = runs() - seconds;
  if (over > -SHORTEST / 2) return over;
  let more = Math.min(MOST_PARTS - parts.length, Math.max(1, Math.round(-over / 5)));
  for (; more > 0; more -= 1) {
    const left = seconds - runs();
    if (left < SHORTEST / 2) break;
    parts.push(newPart({ seconds: Math.round(Math.min(13, Math.max(SHORTEST, left / more)) * 10) / 10 }));
  }
  return runs() - seconds;
}

// ---- the words of the song: one line each, with the second it starts in front, "[0:12.5] Come on home" ----

const STAMPS = /^(?:\s*\[\d{1,3}:\d{1,2}(?:[.:,]\d+)?\])+/;

// Every line as typed: its first time in seconds, or null, and its words. A heading such as [Chorus] has no words.
export function readLyrics(text) {
  return String(text ?? "").split(/\r?\n/).map((line) => {
    const stamps = line.match(STAMPS)?.[0] ?? "";
    const first = stamps.match(/(\d+):(\d+(?:[.:,]\d+)?)/);
    const words = line.slice(stamps.length).replace(/<\d{1,3}:\d{1,2}(?:[.:,]\d+)?>|\[[^\]]*\]/g, "").trim();
    return { time: first ? Number(first[1]) * 60 + Number(first[2].replace(/[:,]/, ".")) : null, words: /[\p{L}\p{N}]/u.test(words) ? words : "" };
  });
}

export function stampOf(seconds) {
  const tenths = Math.max(0, Math.round(seconds * 10));
  return `[${Math.floor(tenths / 600)}:${((tenths % 600) / 10).toFixed(1).padStart(4, "0")}]`;
}

// A line with two times is sung twice. For tapping along it becomes two lines, in the order they are sung.
export function oneTimeEach(text) {
  const all = String(text ?? "").split(/\r?\n/);
  if (!all.some((line) => /^(?:\s*\[[\d:.,]+\]){2}/.test(line))) return all.join("\n");
  const lines = all.flatMap((line) => {
    const stamps = line.match(STAMPS)?.[0].match(/\[[^\]]*\]/g) ?? [];
    return stamps[1] ? stamps.map((stamp) => `${stamp} ${line.replace(STAMPS, "").trim()}`) : [line];
  });
  const time = (line) => readLyrics(line)[0].time;
  return lines.filter((line) => time(line) === null).concat(lines.filter((line) => time(line) !== null).sort((a, b) => time(a) - time(b))).join("\n");
}

// The words with one line's time written in front of it, or taken away with null.
export function timeLine(text, index, seconds) {
  const lines = String(text ?? "").split(/\r?\n/);
  if (lines[index] === undefined) return lines.join("\n");
  const words = lines[index].replace(STAMPS, "").trim();
  lines[index] = seconds === null ? words : `${stampOf(seconds)} ${words}`;
  return lines.join("\n");
}

// The next line with words after this one, or -1. With untimed, the next one that has no time yet.
export function nextLine(lines, after = -1, untimed = false) {
  return lines.findIndex((line, index) => index > after && line.words && (!untimed || line.time === null));
}

// A typed seed: a whole number, null for an empty box (the part counts on from the video's own seed), or undefined.
export function readSeed(text) {
  const words = String(text).trim();
  if (!words) return null;
  return /^\d{1,16}$/.test(words) && Number.isSafeInteger(Number(words)) ? Number(words) : undefined;
}

// A part's own prompt, or "" when the box is empty or says what the studio would write anyway.
export function readPrompt(text, written = "") {
  const words = String(text ?? "");
  return [String(written ?? "").trim(), ""].includes(words.trim()) ? "" : words;
}

// Where a part starts inside its prompt. H3 first replays the end of the part before it, and that counts too.
export function promptClock(plan) {
  if (!plan?.carry) return "Seconds in the prompt count from the start of this part.";
  return `Seconds in the prompt start ${plan.carry} s early: H3 first replays the end of the part before. This part begins at ${plan.carry} s.`;
}

// ◀ and ▶ on a part: the take to show next, or "" at the end. Takes come oldest first.
export function stepTake(plan, step) {
  const takes = (plan?.takes ?? []).filter((take) => take.fits);
  const at = takes.findIndex((take) => take.key === plan.key);
  const to = at < 0 ? takes.length - 1 : at + step;
  return takes[to] ? takes[to].key : "";
}

export function takePlace(plan) {
  const takes = (plan?.takes ?? []).filter((take) => take.fits);
  return { at: takes.findIndex((take) => take.key === plan?.key) + 1, of: takes.length };
}

export function clock(seconds) {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function duration(minutes) {
  if (minutes === null || minutes === undefined) return "";
  if (minutes < 1) return "under a minute";
  if (minutes < 90) return `about ${Math.round(minutes)} min`;
  return `about ${Math.round(minutes / 6) / 10} hours`;
}

const TIME = String.raw`(?:(\d+):)?(\d+(?:\.\d+)?)\s*(?:s|sec|secs|seconds)?`;
const TIMED = new RegExp(String.raw`^\s*[\[(]?\s*${TIME}\s*(?:-|–|—|to)\s*${TIME}\s*[\])]?\s*[:.,\-–—]?\s*(\S.*)$`, "i");
const CUT = /^(?:hard\s+)?cut\s+to\b\s*:?\s*/i;

// "0-5s a robot wakes up" lines, the way people already write them. Gives
// {story, parts}, or null when the text is not a timed list.
export function readTimedLines(text) {
  const story = [];
  const parts = [];
  for (const line of String(text ?? "").split(/\r?\n/)) {
    const match = line.match(TIMED);
    if (!match) { if (line.trim()) story.push(line.trim()); continue; }
    const at = Number(match[1] ?? 0) * 60 + Number(match[2]);
    const end = Number(match[3] ?? 0) * 60 + Number(match[4]);
    if (!(end > at)) return null;
    const words = match[5].trim();
    const cut = CUT.test(words);
    const said = words.replace(CUT, "");
    parts.push(newPart({ text: said.charAt(0).toUpperCase() + said.slice(1), cut, seconds: number(end - at, SHORTEST, LONGEST, 5) }));
  }
  return parts.length > 1 ? { story: story.join(" "), parts: parts.slice(0, MOST_PARTS) } : null;
}

// A short stamp for a long text (the loaders' settings), the same every time.
export function stamp(text) {
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 2654435761);
    b = Math.imul(b ^ code, 1597334677);
  }
  return `${(a >>> 0).toString(36)}${(b >>> 0).toString(36)}`;
}

// Where ComfyUI's viewer finds a file the project names ("sub/name.png [output]").
export function viewQuery(name) {
  const match = String(name).match(/^(.*?)(?:\s\[(input|output|temp)\])?$/);
  const path = match[1].split("/");
  const filename = path.pop();
  return new URLSearchParams({ filename, subfolder: path.join("/"), type: match[2] ?? "input" }).toString();
}

export const fileLabel = (name) => String(name).split("/").pop().replace(/\s\[(input|output|temp)\]$/, "");

// What the prompt says about each picture without anyone typing it, in short. JOB_WORDS in nodes/_h3_cast_helpers.py
// holds the full words; tests/test_plan.py checks that both say the same. A video or a look has words of its own.
export const ADDED = {
  person: "face, hair and clothes",
  "character sheet": "face, build, clothes and colours",
  place: "layout, light and colours",
  thing: "shape, colours and lettering",
};
export const DRESSED = "face and hair";

export function addedWords(project) {
  if (project.mode !== "refs" || project.video || project.look || project.parts.every((part) => part.raw.trim())) return "";
  const jobs = project.pictures.map((picture) => picture.job);
  const dressed = jobs.includes("outfit") ? jobs.indexOf("person") : -1;
  const said = new Map();
  jobs.forEach((job, index) => {
    const kept = index === dressed ? DRESSED : ADDED[job];
    if (kept) said.set(kept, [...(said.get(kept) ?? []), `@${index + 1}`]);
  });
  const list = [...said].map(([kept, names]) => `${names.join(", ")} same ${kept}`);
  return list.length ? `Added for you: ${list.join(" \u00b7 ")}` : "";
}
