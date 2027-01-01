// H3 Studio's panel: the whole project on one face.
//
// The project lives in the node's hidden `studio` widget as JSON
// (state.mjs), so it is saved, undone and copied with the workflow. The
// server says which parts are already made (/ausboss/h3_studio/plan); the
// panel only shows that and never guesses.

import { api } from "../../../scripts/api.js";
import { app } from "../../../scripts/app.js";
import { keepKeyInField } from "../shared/canvas_passthrough.mjs";
import { suppressCoreImagePreview, suppressCoreVideoPreview } from "../shared/core_preview.mjs";
import { executionIdOf } from "../shared/graph_ids.mjs";
import { chainCallback, keepDomWidgetWidthAuto, notifyAusbossChange, showToast } from "../shared/index.mjs";
import { compactAction, panelSwitch } from "../shared/panel_controls.mjs";
import { fillNodeHeight, WIDGET_FRAME } from "../shared/panel_layout.mjs";
import { makeScrubInput } from "../shared/scrub_input.mjs";
import { hideWidget } from "../shared/widget_visibility.mjs";
import { ensureStudioCss } from "./css.mjs";
import * as S from "./state.mjs";

const NODE_CLASS = "AUSBOSS_NODES_H3Studio";
const EVENT = "ausboss.h3_studio";
const OPENS_AT = [1240, 940];
const MIN_WIDTH = 460;
const MIN_HEIGHT = 560;
const PLAN_DELAY = 250;
const SETUP = { words: ["model", "clip", "vae", "audio_vae"], start: ["model", "clip", "vae", "audio_vae"], refs: ["ref_model", "clip", "vae", "audio_vae"] };
const WHY = {
  changed: "Will be made again: you changed it",
  before: "Will be made again: the part before it changed",
};
const OTHER = "Made with another LoRA or model. Redo makes a new take with what is wired in now.";
const RENAMED = "Made before you named pictures in another part. Redo makes a new take with only the pictures this part uses now.";
const RETRY = 3000;
const studios = new Set();
const small = new Map(); // Pictures at tile size, by address.

// A tile shows a small copy of a picture. The browser slows down when it keeps drawing a full photo in a tiny box.
function smallPicture(url) {
  const face = el("canvas");
  const draw = (bitmap) => {
    Object.assign(face, { width: bitmap.width, height: bitmap.height });
    face.getContext("2d").drawImage(bitmap, 0, 0);
  };
  if (!small.has(url)) {
    small.set(url, (async () => {
      const reply = await api.fetchApi(url);
      const whole = await createImageBitmap(await reply.blob());
      const scale = Math.min(1, 256 / Math.min(whole.width, whole.height));
      const size = { resizeWidth: Math.max(1, Math.round(whole.width * scale)), resizeHeight: Math.max(1, Math.round(whole.height * scale)), resizeQuality: "high" };
      const bitmap = await createImageBitmap(whole, size);
      whole.close();
      return bitmap;
    })());
  }
  small.get(url).then(draw).catch(() => {
    small.delete(url);
    const plain = el("img"); // One the browser can't make smaller is shown as it is.
    plain.src = api.apiURL(url);
    face.replaceWith(plain);
  });
  return face;
}

const el = (tag, className = "", text = "") => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
};
const viewUrl = (query) => api.apiURL(`/view?${query}`);
const kindOf = (file) => (file.type.split("/")[0] || (/\.(mp4|webm|mov|mkv)$/i.test(file.name) ? "video" : /\.(wav|mp3|flac|ogg|m4a)$/i.test(file.name) ? "audio" : "image"));

class Studio {
  constructor(node) {
    this.node = node;
    this.store = node.widgets.find((widget) => widget.name === "studio");
    this.fileName = node.widgets.find((widget) => widget.name === "filename_prefix");
    hideWidget(this.store);
    hideWidget(this.fileName);
    this.project = S.readProject(this.store.value);
    this.once = {}; // What one run is told besides the project: how far to go, or to write the parts.
    this.plan = null;
    this.shown = ""; // The part in the player, or "" for the finished video.
    this.all = Boolean(this.project.result?.whole); // Plays the parts one after the other instead of one of them again and again.
    this.making = null;
    this.busy = false;
    this.draft = null;
    this.more = false;
    this.rows = new Map();
    this.open = new Set(); // The parts whose prompt is on show.
    // ComfyUI's own Run makes the next part and stops, like the panel's big button. An exported workflow makes the whole video.
    this.store.beforeQueued = () => {
      if (this.asked) return;
      this.once = S.runTo(this.project.parts, this.standing());
      this.onePart = Boolean(this.once.until);
    };
    this.store.afterQueued = () => { if (!this.asked) this.once = {}; };
    this.store.serializeValue = () => S.forRun(this.project, { setup: this.setup(), ...this.once });
    this.build();
    if (!this.store.value) this.store.value = JSON.stringify(this.project);
    studios.add(this);
  }

  // ---- the project ----

  save({ plan = true } = {}) {
    this.store.value = JSON.stringify(this.project);
    notifyAusbossChange();
    if (plan) this.askPlan();
  }

  // A change that reaches every part.
  change(words, { release = true } = {}) {
    Object.assign(this.project, words);
    if (release && S.readAnywhere(this.project, Object.keys(words))) S.release(this.project);
    this.save();
  }

  restore() {
    const last = this.project.project;
    const named = /"project":"[^"]/.test(this.store.value ?? "");
    this.project = S.readProject(this.store.value);
    if (!named) { // A starter file has no project of its own yet.
      if (this.restored) this.project.project = last;
      this.store.value = JSON.stringify(this.project);
    }
    this.restored = true;
    this.draw();
    this.askPlan(0);
  }

  // The settings of everything wired in, so another LoRA is another video.
  setup() {
    const seen = new Set();
    const read = (node) => {
      if (!node || seen.has(node)) return null;
      seen.add(node);
      const values = (node.widgets ?? []).filter((widget) => widget.serialize !== false && !(widget.element instanceof Element && widget.value === undefined)).map((widget) => widget.value ?? null);
      return [node.type, node.mode ?? 0, values, (node.inputs ?? []).map((input, slot) => (input.link == null ? null : read(node.getInputNode?.(slot))))];
    };
    const wired = SETUP[this.project.mode].map((name) => {
      const slot = this.node.inputs?.findIndex((input) => input.name === name) ?? -1;
      seen.clear();
      return slot < 0 || this.node.inputs[slot].link == null ? null : read(this.node.getInputNode?.(slot));
    });
    try { return S.stamp(JSON.stringify(wired)); } catch { return ""; }
  }

  wired(name) {
    return this.node.inputs?.find((input) => input.name === name)?.link != null;
  }

  askPlan(delay = PLAN_DELAY) {
    clearTimeout(this.planTimer);
    const turn = (this.planTurn = (this.planTurn ?? 0) + 1); // An answer still on its way is about what was there before.
    this.planTimer = setTimeout(async () => {
      const setup = (this.planned = this.setup());
      try {
        const reply = await api.fetchApi("/ausboss/h3_studio/plan", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ studio: S.forRun(this.project, { setup }), name: this.fileName?.value }),
        });
        const plan = await reply.json();
        if (turn !== this.planTurn) return;
        const sang = this.sang;
        this.dragged = "";
        this.plan = plan.error ? { ...(this.plan ?? { parts: [], prompts: [] }), problem: plan.error } : plan;
        if (this.plan.width && this.plan.height) this.stage.style.setProperty("--h3s-shape", (this.plan.width / this.plan.height).toFixed(3));
        if (sang && !plan.error) { // Other words for a part let go of its kept take. The rest keep theirs.
          this.sang = null;
          const other = this.project.parts.filter((part) => part.pick && sang.get(part.id) && JSON.stringify(this.planOf(part.id)?.lyrics) !== sang.get(part.id));
          for (const part of other) part.pick = "";
          if (other.length) this.save();
        }
      } catch {
        if (turn !== this.planTurn) return;
        // The parts are still there, so what was on screen stays until the server answers again.
        this.plan = { ...(this.plan ?? { parts: [], prompts: [] }), problem: "The server did not answer. Is ComfyUI still running?" };
        if (studios.has(this)) this.askPlan(RETRY);
      }
      this.drawPlan();
    }, delay);
  }

  standing() {
    return S.standing(this.project.parts, (id) => Boolean(this.planOf(id)?.ready));
  }

  // Another take of a part that is made, or the video up to and with one that is not.
  redo(part) {
    if (this.planOf(part.id)?.ready) S.editPart(this.project, part.id, { seed: this.newSeed() });
    this.save();
    this.run({ until: part.id });
  }

  planOf(id) {
    return this.plan?.parts?.find((part) => part.id === id) ?? null;
  }

  takeUrl(name) {
    return viewUrl(new URLSearchParams({ filename: name, subfolder: this.plan.folder, type: "output" }));
  }

  // ---- running ----

  async run(once = {}, alone = true) {
    if (once.task !== "write" && this.plan?.problem) { this.say(this.plan.problem, true); return; }
    this.once = once;
    this.asked = true; // By a button of the panel, which says how far to go.
    this.onePart = Boolean(once.until);
    this.busy = true;
    this.error = "";
    this.drawFoot();
    try {
      // A part or a draft runs this node alone; the whole video runs the workflow, with whatever comes after it.
      const id = alone ? executionIdOf(app.rootGraph ?? app.graph, this.node) : null;
      const queued = await app.queuePrompt(0, 1, id ? [id] : undefined);
      if (queued === false) this.busy = false;
    } catch (error) {
      this.busy = false;
      this.say(`Could not start: ${error?.message ?? error}`, true);
    } finally {
      this.once = {};
      this.asked = false;
      this.drawFoot();
    }
  }

  onEvent(detail) {
    this.busy = true;
    this.runner = String(detail.node);
    if (detail.state === "made") {
      this.making = null;
      this.shown = detail.part;
      this.askPlan(0);
    } else {
      this.making = { ...detail, step: 0, steps: 0 };
    }
    this.drawPlan();
  }

  onStep(value, max) {
    if (!this.making || this.making.state !== "making") return;
    Object.assign(this.making, { step: value, steps: max });
    this.drawPlan();
  }

  onPreview(blob) {
    if (!this.making || !blob) return;
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.previewUrl = URL.createObjectURL(blob);
    this.drawStage();
  }

  ended(error = "") {
    if (!this.busy && !this.making && !error) return;
    this.busy = false;
    this.making = null;
    this.error = error;
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.previewUrl = "";
    this.askPlan(0);
    this.drawPlan();
  }

  onResult(output) {
    const made = output?.ausboss_h3_studio?.[0];
    if (made) {
      this.project.result = { filename: made.filename, subfolder: made.subfolder, type: made.type, whole: made.whole };
      // A part made on its own stays in the player, so it is what you judge. The finished video plays as a whole.
      if (made.whole && !this.onePart) { this.all = true; this.shown = ""; }
      if (made.saved) showToast({ detail: `Saved as ${[made.subfolder, made.filename].filter(Boolean).join("/")} in ComfyUI's output folder.`, life: 8000 });
      this.save();
    }
    if (output?.ausboss_h3_studio_draft) {
      this.draft = output.ausboss_h3_studio_draft;
      this.drawDraft();
    }
    this.drawPlan();
  }

  // ---- files ----

  async upload(file) {
    const body = new FormData();
    body.append("image", file);
    body.append("subfolder", "h3_studio");
    body.append("type", "input");
    const reply = await api.fetchApi("/upload/image", { method: "POST", body });
    if (reply.status !== 200) throw new Error(`${file.name} could not be saved (${reply.status}).`);
    const saved = await reply.json();
    return saved.subfolder ? `${saved.subfolder}/${saved.name}` : saved.name;
  }

  async take(files, slot = "") {
    const tile = slot;
    for (const [count, file] of [...files].entries()) {
      slot = count ? "" : tile; // Only the first file goes on the tile, or each one would replace the one before it.
      const kind = S.kindIn(slot, kindOf(file));
      try {
        const saved = { file: await this.upload(file), start: 0, end: 0, level: 0.5, keep_sound: false };
        const { project } = this;
        if (kind === "video") {
          if (project.mode === "refs") project.video = { ...saved, job: "copy its moves" };
          else project.video = { ...saved, job: "keep going" };
        } else if (kind === "audio") {
          if (slot === "voice" || (slot !== "song" && project.mode === "refs" && !project.voice)) project.voice = saved;
          else project.song = { ...saved, sing: Boolean(project.song?.sing) };
        } else if (kind === "image") {
          if (project.mode === "words") project.mode = "start";
          const most = project.mode === "start" ? 2 : S.MOST_PICTURES;
          const index = Number(slot);
          const picture = { ...saved, job: project.pictures[index]?.job ?? "person" };
          if (slot !== "" && Number.isInteger(index) && index < project.pictures.length) project.pictures[index] = picture;
          else if (project.pictures.length < most) project.pictures.push(picture);
          else { showToast({ severity: "warn", detail: `This mode takes ${most} pictures. Remove one first.` }); continue; }
        } else {
          showToast({ severity: "warn", detail: `${file.name} is not a picture, a video or a sound.` });
          continue;
        }
        if (kind !== "audio" || project.voice === saved || project.song?.sing) S.release(project);
        this.save();
        this.draw();
      } catch (error) {
        showToast({ severity: "error", detail: String(error?.message ?? error) });
      }
    }
  }

  pickFile(accept, slot = "", multiple = false) {
    const input = el("input");
    Object.assign(input, { type: "file", accept, multiple });
    input.addEventListener("change", () => this.take([...input.files], slot));
    input.click();
  }

  // ---- drawing: built once, then kept up to date ----

  pills(choices, get, set) {
    const root = el("div", "ausboss-h3s-pills");
    const buttons = choices.map((choice) => {
      const button = el("button", "", choice.label);
      button.type = "button";
      button.title = choice.hint ?? "";
      button.addEventListener("click", () => { if (get() !== choice.value) { set(choice.value); update(); } });
      root.append(button);
      return button;
    });
    const update = () => choices.forEach((choice, index) => buttons[index].setAttribute("aria-pressed", String(get() === choice.value)));
    update();
    return { root, update };
  }

  select(choices, value, title, onChange) {
    const select = el("select");
    select.title = title;
    for (const choice of choices) {
      const option = el("option", "", choice.label ?? choice);
      option.value = choice.value ?? choice;
      select.append(option);
    }
    select.value = value;
    select.addEventListener("change", () => onChange(select.value));
    return select;
  }

  area(placeholder, rows, onInput) {
    const area = el("textarea");
    Object.assign(area, { placeholder, rows, spellcheck: false });
    area.addEventListener("keydown", (event) => keepKeyInField(event));
    area.addEventListener("focus", () => { this.typing = area; });
    area.addEventListener("input", () => onInput(area.value));
    area.addEventListener("paste", (event) => this.onPasteText(event));
    return area;
  }

  field(placeholder, title, onInput) {
    const field = el("input", "ausboss-h3s-field");
    Object.assign(field, { type: "text", placeholder, title, spellcheck: false });
    field.addEventListener("keydown", (event) => keepKeyInField(event));
    field.addEventListener("input", () => onInput(field.value));
    return field;
  }

  // A pasted list of timed lines fills the parts, whichever box it lands in.
  onPasteText(event) {
    const read = S.readTimedLines(event.clipboardData?.getData("text/plain"));
    if (!read) return;
    event.preventDefault();
    this.project.parts = read.parts;
    if (read.story) this.project.story = read.story;
    this.save();
    this.draw();
    showToast({ detail: `Made ${read.parts.length} parts from your timed lines.` });
  }

  build() {
    ensureStudioCss();
    const { project } = this;
    this.root = el("div", "ausboss-h3s");

    const top = el("div", "ausboss-h3s-row");
    this.mode = this.pills(S.MODES, () => this.project.mode, (mode) => { this.change({ mode }); this.draw(); });
    this.shape = this.pills(S.SHAPES, () => this.project.shape, (shape) => this.change({ shape }));
    this.size = this.pills(S.SIZES, () => this.project.size, (size) => this.change({ size }));
    this.moreButton = compactAction("More", "Seed, look, speed and file name");
    this.moreButton.addEventListener("click", () => { this.more = !this.more; this.drawMore(); });
    this.moreButton.classList.add("ausboss-h3s-push");
    top.append(this.mode.root, this.shape.root, this.size.root, this.moreButton);

    this.moreBox = this.buildMore();
    const body = el("div", "ausboss-h3s-body");
    const left = el("div", "ausboss-h3s-col");
    const right = el("div", "ausboss-h3s-col");
    body.append(left, right);

    this.stage = el("div", "ausboss-h3s-stage");
    this.player = el("video");
    Object.assign(this.player, { controls: true, playsInline: true, preload: "metadata" });
    this.player.addEventListener("timeupdate", () => this.drawHead());
    this.player.addEventListener("ended", () => this.playOn());
    this.player.addEventListener("loadedmetadata", () => { if (this.seekTo) this.player.currentTime = this.seekTo; this.seekTo = 0; });
    this.ahead = el("video"); // Never shown: it fetches the part that plays next, so there is no wait between them.
    Object.assign(this.ahead, { muted: true, preload: "auto" });
    this.preview = el("img");
    this.empty = el("div", "ausboss-h3s-empty");
    this.badge = el("div", "ausboss-h3s-badge");
    this.plays = this.pills([
      { value: false, label: "This part", hint: "Plays one part again and again" },
      { value: true, label: "Play all", hint: "Plays every part you have made, in order" },
    ], () => this.all, (all) => this.playAll(all));
    this.stage.append(this.empty, this.player, this.preview, this.badge, this.plays.root);
    this.strip = el("div", "ausboss-h3s-strip");
    this.tiles = el("div", "ausboss-h3s-tiles");
    this.mediaSettings = el("div", "ausboss-h3s-row");
    this.mediaCap = el("div", "ausboss-h3s-cap");
    this.added = el("div", "ausboss-h3s-added");
    this.addedWords = el("span");
    const see = compactAction("See prompt", "Shows the exact prompt H3 gets. You can change it.");
    see.addEventListener("click", () => this.seePrompt());
    this.added.append(this.addedWords, see);
    left.append(this.stage, this.strip, this.mediaCap, this.tiles, this.added, this.mediaSettings);

    const storyCap = el("div", "ausboss-h3s-cap", "The whole video");
    this.writeButton = compactAction("Write the parts", "A small text model writes a line for each part from this idea. You read them before anything changes.");
    this.writeButton.addEventListener("click", () => {
      if (!this.wired("writer")) { showToast({ severity: "warn", detail: "Connect a small text model, such as Qwen3-VL 8B, to writer. Then it can write the parts for you.", life: 8000 }); return; }
      this.run({ task: "write" });
    });
    storyCap.append(this.writeButton);
    this.buildLyrics();
    this.story = this.area("Who or what is in it, where it is, what the light is like. Every part gets this.", 3, (story) => this.change({ story }));
    const heard = el("div", "ausboss-h3s-row");
    this.sound = this.field("Like rain on a window", "What you hear in every part. A part with its own sound uses that instead.", (sound) => this.change({ sound }));
    this.music = this.field("None. Like a slow piano", "The music H3 makes", (music) => this.change({ music }));
    for (const [name, field] of [["Sound", this.sound], ["Music", this.music]]) {
      const label = el("label", "ausboss-h3s-heard");
      label.append(el("span", "", name), field);
      heard.append(label);
    }
    this.draftBox = el("div", "ausboss-h3s-draft");
    this.draftBox.hidden = true;
    const partsCap = el("div", "ausboss-h3s-cap", "Parts");
    const add = compactAction("+ Add a part", "One more part at the end");
    add.addEventListener("click", () => {
      if (this.project.parts.length >= S.MOST_PARTS) return;
      this.project.parts.push(S.newPart());
      this.save();
      this.drawParts();
      this.list.scrollTop = this.list.scrollHeight;
    });
    partsCap.append(add);
    this.list = el("div", "ausboss-h3s-list");
    const story = el("div", "ausboss-h3s-col");
    this.heard = heard;
    story.append(storyCap, this.story, heard);
    const words = el("div", "ausboss-h3s-words");
    words.append(story, this.lyricsBox);
    left.append(words);
    right.append(partsCap, this.draftBox, this.list);

    const foot = el("div", "ausboss-h3s-foot");
    this.says = el("div", "ausboss-h3s-says");
    this.redoLast = compactAction("Redo", "Another take of this part. The old one stays on its arrows.");
    this.redoLast.addEventListener("click", () => { const { last } = this.standing(); if (last >= 0) this.redo(this.project.parts[last]); });
    this.rest = compactAction("Make the rest", "Makes every part that is left in one go, then joins them");
    this.rest.addEventListener("click", () => this.run({}, false));
    this.redoAll = compactAction("Redo all", "New takes of every part you have made. The old ones stay on each part's arrows.");
    this.redoAll.addEventListener("click", () => {
      const { made, missing } = this.standing();
      for (const part of this.project.parts.slice(0, made)) Object.assign(part, { seed: this.newSeed(), pick: "" });
      this.save();
      if (missing) this.run({ until: this.project.parts[made - 1].id });
      else this.run({}, false);
    });
    this.keep = compactAction("Save", "Saves the parts you have so far as one video in ComfyUI's output folder");
    this.keep.addEventListener("click", () => { const { made } = this.standing(); if (made) this.run({ until: this.project.parts[made - 1].id, save: true }); });
    this.go = el("button", "ausboss-h3s-go");
    this.go.type = "button";
    this.go.addEventListener("click", () => {
      if (this.busy) { api.interrupt?.(this.promptId ?? null); return; }
      const { next, missing } = this.standing();
      // The last part goes through the whole workflow: it finishes the video.
      if (missing > 1) this.run({ until: this.project.parts[next].id });
      else this.run({}, false);
    });
    foot.append(this.says, this.redoAll, this.keep, this.redoLast, this.rest, this.go);
    this.root.append(top, this.moreBox, body, foot);

    // Nobody tells this node that a LoRA changed in another one, so it looks when the mouse comes back to it.
    this.root.addEventListener("pointerenter", () => { if (this.setup() !== this.planned) this.askPlan(0); });
    this.root.addEventListener("dragover", (event) => {
      if (![...(event.dataTransfer?.types ?? [])].includes("Files")) return;
      event.preventDefault();
      event.stopPropagation();
      this.root.classList.add("dropping");
    });
    this.root.addEventListener("dragleave", (event) => { if (!this.root.contains(event.relatedTarget)) this.root.classList.remove("dropping"); });
    this.root.addEventListener("drop", (event) => {
      this.root.classList.remove("dropping");
      if (!event.dataTransfer?.files?.length) return;
      event.preventDefault();
      event.stopPropagation();
      this.take([...event.dataTransfer.files], event.target.closest?.("[data-slot]")?.dataset.slot ?? "");
    });

    const widget = this.node.addDOMWidget("studio_panel", "ausboss-h3-studio", this.root, { serialize: false, hideOnZoom: false });
    widget.serialize = false;
    keepDomWidgetWidthAuto(widget);
    fillNodeHeight(widget, { minWidth: MIN_WIDTH, minHeight: MIN_HEIGHT + WIDGET_FRAME, exactMinWidth: true });
    this.draw();
  }

  // The words of the song, all in one place. Each part gets the lines that are sung in it.
  buildLyrics() {
    this.lyricsBox = el("div", "ausboss-h3s-col");
    const cap = el("div", "ausboss-h3s-cap", "Lyrics");
    this.tap = compactAction("Tap along", "Plays the song. Tap at the start of every line, and it gets its time.");
    this.tap.addEventListener("click", () => (this.tapping ? this.endTap() : this.startTap()));
    this.language = this.select(S.LANGUAGES, this.project.language, "The language they sing in", (language) => this.setLanguage(language));
    cap.append(this.language, this.tap);
    this.lyrics = this.area("Paste the words of the song, a line each. Then press Tap along to give every line its time.\nWords with times, like [0:12.5] Come on home, work right away.", 4, (lyrics) => this.setLyrics(lyrics));
    this.lyricsNote = el("div", "ausboss-h3s-note");
    this.tapBox = el("div", "ausboss-h3s-tap");
    this.tapBox.hidden = true;
    this.singer = el("audio");
    Object.assign(this.singer, { controls: true, preload: "auto" });
    this.tapLines = el("div", "ausboss-h3s-lines");
    this.tapNow = el("button", "ausboss-h3s-go", "This line starts now");
    this.tapNow.type = "button";
    this.tapNow.title = "Or press Space";
    this.tapNow.addEventListener("pointerdown", (event) => { if (event.button === 0) this.tapLine(); });
    const again = compactAction("Back one line", "Takes the last time away and plays a little of the song again");
    again.addEventListener("click", () => this.untapLine());
    const row = el("div", "ausboss-h3s-row");
    row.append(this.tapNow, again);
    this.tapBox.append(this.singer, this.tapLines, row);
    this.tapBox.addEventListener("keydown", (event) => {
      if (event.key === "Escape") this.endTap();
      else if (event.key !== " ") return;
      else if (!event.repeat) this.tapLine(); // The moment the key goes down. A button's own click waits until it comes up.
      event.preventDefault();
      event.stopPropagation();
    }, true);
    this.lyricsBox.append(cap, this.lyrics, this.tapBox, this.lyricsNote);
  }

  setLyrics(lyrics) {
    this.sang ??= new Map(this.project.parts.map((part) => [part.id, JSON.stringify(this.planOf(part.id)?.lyrics)]));
    this.project.lyrics = lyrics;
    this.save();
    this.drawLyrics();
  }

  // Only the parts with words in them are made again in another language.
  setLanguage(language) {
    const { project } = this;
    project.language = language;
    const said = /["\u201c]/.test(project.story);
    for (const part of project.parts) if (!part.raw.trim() && (said || /["\u201c]/.test(part.text) || this.planOf(part.id)?.lyrics?.length)) part.pick = "";
    this.save();
    this.drawMore();
    this.drawLyrics();
  }

  startTap() {
    const each = S.oneTimeEach(this.project.lyrics);
    if (each !== this.project.lyrics) this.setLyrics(each);
    const lines = S.readLyrics(this.project.lyrics);
    const untimed = S.nextLine(lines, -1, true);
    this.line = untimed < 0 ? S.nextLine(lines) : untimed;
    if (this.line < 0) { showToast({ severity: "warn", detail: "Paste the words of the song first, a line each." }); this.lyrics.focus(); return; }
    this.player.pause();
    this.tapping = this.project.song.file;
    this.singer.src = viewUrl(S.viewQuery(this.project.song.file));
    const before = lines.slice(0, this.line).findLast((line) => line.time !== null);
    this.singer.currentTime = before ? Math.max(0, before.time - 1) : this.project.song.start;
    this.singer.play().catch(() => {});
    this.drawLyrics();
    this.tapNow.focus({ preventScroll: true });
  }

  tapLine() {
    if (!this.tapping || this.line < 0) return;
    const text = S.timeLine(this.project.lyrics, this.line, this.singer.currentTime);
    this.line = S.nextLine(S.readLyrics(text), this.line);
    this.setLyrics(text);
    if (this.line < 0) this.endTap();
  }

  untapLine() {
    const lines = S.readLyrics(this.project.lyrics);
    const last = lines.findLastIndex((line, index) => line.words && (this.line < 0 || index < this.line));
    if (last < 0) return;
    const before = lines.slice(0, last).findLast((line) => line.time !== null);
    this.singer.currentTime = Math.max(before?.time ?? this.project.song.start, (lines[last].time ?? 0) - 3);
    this.singer.play().catch(() => {});
    this.line = last;
    this.setLyrics(S.timeLine(this.project.lyrics, last, null));
    this.tapNow.focus({ preventScroll: true });
  }

  endTap() {
    this.tapping = false;
    this.singer.pause();
    this.singer.removeAttribute("src");
    this.drawLyrics();
  }

  drawLyrics() {
    const { project } = this;
    if (this.tapping && (!project.song?.sing || project.song.file !== this.tapping)) { this.endTap(); return; }
    this.lyricsBox.hidden = !project.song?.sing;
    this.heard.hidden = Boolean(project.song?.sing); // The song is all the finished video plays.
    if (document.activeElement !== this.lyrics) this.lyrics.value = project.lyrics;
    this.language.value = project.language;
    this.lyrics.hidden = Boolean(this.tapping);
    this.tapBox.hidden = !this.tapping;
    this.root.classList.toggle("tapping", Boolean(this.tapping)); // The lines take the room under the player meanwhile.
    this.tap.textContent = this.tapping ? "Done" : "Tap along";
    this.tap.classList.toggle("active", Boolean(this.tapping));
    const lines = S.readLyrics(project.lyrics);
    const sung = lines.filter((line) => line.words);
    const without = sung.filter((line) => line.time === null).length;
    this.lyricsNote.textContent = this.tapping ? "Press Space at the start of each line. Click a line to go to it."
      : !sung.length ? "" : without === sung.length ? "No line has a time yet, so no part gets its words." : without ? `${without} of ${sung.length} lines have no time yet. No part gets those.` : "Each part gets its own lines. A part with words in quotes keeps those.";
    if (!this.tapping) return;
    this.tapLines.replaceChildren(...lines.map((line, index) => {
      if (!line.words) return null;
      const row = el("button", "", line.words);
      row.type = "button";
      row.classList.toggle("on", index === this.line);
      row.prepend(el("span", "", line.time === null ? "–" : S.stampOf(line.time).slice(1, -1)));
      row.addEventListener("click", () => {
        this.line = index;
        if (line.time !== null) this.singer.currentTime = Math.max(0, line.time - 2);
        this.singer.play().catch(() => {});
        this.drawLyrics();
        this.tapNow.focus({ preventScroll: true });
      });
      return row;
    }).filter(Boolean));
    const on = this.tapLines.querySelector(".on");
    if (on) this.tapLines.scrollTop = on.offsetTop - this.tapLines.clientHeight / 2 + on.offsetHeight / 2;
  }

  buildMore() {
    const box = el("div", "ausboss-h3s-more");
    const line = (name, control) => { const label = el("label"); label.append(el("span", "", name), control); box.append(label); };
    this.look = this.select([{ value: "", label: "As it comes" }, ...S.LOOKS.slice(1)], this.project.look, "Draws the whole video in one style", (look) => this.change({ look }));
    this.seed = this.field("1", "The seed of the whole video. Part 1 uses it, part 2 the next number, and so on. A part with its own seed keeps that.", (value) => {
      const seed = S.readSeed(value);
      if (seed != null) this.change({ seed });
    });
    this.speed = this.select(S.SPEEDS, this.project.speed, "Has to match the speed LoRA on your model. Auto is Turbo for Words and Start picture, and Pika for References.", (speed) => this.change({ speed }));
    this.file = this.field("h3_studio", "What the finished video's file is called", (value) => { if (this.fileName) this.fileName.value = value || "h3_studio"; this.askPlan(); });
    this.tiled = panelSwitch("", "Turns the last step into small tiles. For cards that run out of memory at the end of a part.");
    this.tiled.addEventListener("click", () => { this.change({ tiled: !this.project.tiled }, { release: false }); this.drawMore(); });
    this.speaks = this.select(S.LANGUAGES, this.project.language, "The language of the words in quotes and of the lyrics", (language) => this.setLanguage(language));
    line("Look", this.look);
    line("Seed", this.seed);
    line("Speed", this.speed);
    line("Language", this.speaks);
    line("File name", this.file);
    line("Low memory", this.tiled);
    this.tiled.style.flex = "none";
    return box;
  }

  draw() {
    const { project } = this;
    this.mode.update();
    this.shape.update();
    this.size.update();
    this.story.value = project.story;
    this.sound.value = project.sound;
    this.music.value = project.music;
    this.drawMore();
    this.drawLyrics();
    this.drawMedia();
    this.drawParts();
    this.drawDraft();
    this.drawPlan();
  }

  drawMore() {
    const { project } = this;
    this.moreBox.hidden = !this.more;
    this.moreButton.classList.toggle("active", this.more);
    this.look.value = project.look;
    this.speed.value = project.speed;
    this.speaks.value = project.language;
    if (document.activeElement !== this.seed) this.seed.value = project.seed;
    if (document.activeElement !== this.file) this.file.value = this.fileName?.value ?? "";
    this.tiled.setAttribute("aria-checked", String(project.tiled));
  }

  tile(slot, words, saved, kind, { badge = "", under = null, onRemove = null, accept = `${kind}/*` } = {}) {
    const tile = el("div", "ausboss-h3s-tile");
    tile.dataset.slot = slot;
    const face = el("button", "ausboss-h3s-face");
    face.type = "button";
    face.title = saved ? `${S.fileLabel(saved.file)}. Click to change it.` : `${words}. Click, drop or paste.`;
    if (saved && kind !== "audio") {
      const query = S.viewQuery(saved.file);
      const media = kind === "video" ? el("video") : smallPicture(`/view?${query}`);
      if (kind === "video") Object.assign(media, { muted: true, preload: "metadata", src: viewUrl(query) });
      face.append(media);
    } else {
      face.append(el("b", "", saved ? `♪ ${S.fileLabel(saved.file)}` : `+ ${words}`));
    }
    face.addEventListener("click", () => this.pickFile(accept, slot, !saved && kind === "image" && this.project.mode === "refs"));
    tile.append(face);
    if (badge) {
      const at = el("button", "ausboss-h3s-at", badge);
      at.type = "button";
      at.title = `Click to type ${badge}. You only need it to say who does what`;
      at.addEventListener("pointerdown", (event) => event.preventDefault());
      at.addEventListener("click", () => this.name(badge));
      tile.append(at);
    }
    if (saved && onRemove) {
      const remove = el("button", "ausboss-h3s-x", "×");
      remove.type = "button";
      remove.title = "Take it out";
      remove.addEventListener("click", () => { onRemove(); S.release(this.project); this.save(); this.draw(); });
      tile.append(remove);
    }
    if (under) tile.append(under);
    return tile;
  }

  // Types @2 where the person is typing.
  name(badge) {
    const area = this.typing?.isConnected ? this.typing : this.story;
    const [from, to] = [area.selectionStart ?? area.value.length, area.selectionEnd ?? area.value.length];
    const before = area.value.slice(0, from);
    area.setRangeText(`${before && !/\s$/.test(before) ? " " : ""}${badge} `, from, to, "end");
    area.focus();
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }

  drawMedia() {
    const { project } = this;
    const { mode, pictures } = project;
    this.mediaCap.textContent = mode === "refs" ? "Who and what is in it" : mode === "start" ? "Pictures and sound" : "Extras";
    this.tiles.replaceChildren();
    if (mode === "start") {
      const drop = (index) => () => pictures.splice(index, 1);
      this.tiles.append(this.tile("0", "Opens on", pictures[0], "image", { onRemove: drop(0), under: pictures[0] ? el("div", "ausboss-h3s-note", "Opens on") : null }));
      if (pictures[0]) this.tiles.append(this.tile("1", "Ends on", pictures[1], "image", { onRemove: drop(1), under: pictures[1] ? el("div", "ausboss-h3s-note", "Ends on") : null }));
    }
    if (mode === "refs") {
      pictures.forEach((picture, index) => {
        const job = this.select(S.PICTURE_JOBS, picture.job, "What this picture is for", (value) => { picture.job = value; S.release(project); this.save(); });
        this.tiles.append(this.tile(String(index), "", picture, "image", { badge: `@${index + 1}`, under: job, onRemove: () => pictures.splice(index, 1) }));
      });
      if (pictures.length < S.MOST_PICTURES) this.tiles.append(this.tile(String(pictures.length), "Picture", null, "image"));
    }
    const job = mode === "refs" && project.video
      ? this.select(S.VIDEO_JOBS, project.video.job, "What the video is for", (value) => { project.video.job = value; S.release(project); this.save(); this.drawMedia(); })
      : project.video?.job === "keep going" ? el("div", "ausboss-h3s-note", "Keeps going") : null;
    const video = mode === "refs" || project.video?.job === "keep going" ? project.video : null;
    this.tiles.append(this.tile("video", mode === "refs" ? "Video" : "Keep going from a video", video, "video", { under: video ? job : null, onRemove: () => { project.video = null; } }));
    if (mode === "refs") this.tiles.append(this.tile("voice", "Voice to copy", project.voice, "audio", { accept: "audio/*,video/*", under: project.voice ? el("div", "ausboss-h3s-note", "Voice") : null, onRemove: () => { project.voice = null; } }));
    this.tiles.append(this.tile("song", "Song", project.song, "audio", { accept: "audio/*,video/*", under: project.song ? el("div", "ausboss-h3s-note", "Song") : null, onRemove: () => { project.song = null; } }));

    this.mediaSettings.replaceChildren();
    const time = (name, title, media, key, extra = {}) => {
      const set = el("label", "ausboss-h3s-set", name);
      const scrub = makeScrubInput({ value: media[key], min: 0, max: 3600, step: 0.5, fineStep: 0.1, decimals: 1, width: 84, unit: "s", title, onChange: (value) => { media[key] = value; }, onSettle: () => { if (media !== project.song || project.song.sing) S.release(project); this.save(); }, ...extra });
      set.append(scrub.root);
      this.mediaSettings.append(set);
    };
    if (video && video.job !== "keep going") {
      time("Video from", "The second of your video to start on.", video, "start");
      const sound = panelSwitch("Keep its sound", "The finished video plays your video's own sound, and the mouths follow it.");
      sound.style.marginLeft = "0";
      sound.setAttribute("aria-checked", String(video.keep_sound));
      sound.addEventListener("click", () => { video.keep_sound = !video.keep_sound; sound.setAttribute("aria-checked", String(video.keep_sound)); S.release(project); this.save(); });
      this.mediaSettings.append(sound);
    } else if (video) {
      time("Video ends at", "Keep going from this second. 0 is the video's own end.", video, "end");
    }
    if (mode === "refs" && project.voice) time("Voice from", "The second of the clip where the voice starts. 10 seconds are used.", project.voice, "start");
    if (project.song) {
      time("Song from", "The second of the song to start on.", project.song, "start");
      if (!project.song.sing) time("Loud", "How loud the song is under the video's own sound.", project.song, "level", { max: 1, step: 0.05, fineStep: 0.01, decimals: 2, unit: "" });
      const row = el("div", "ausboss-h3s-song");
      const sing = this.pills(S.SONG_JOBS, () => Boolean(project.song.sing), (value) => { project.song.sing = value; S.release(project); this.save(); this.draw(); });
      const fit = compactAction("As long as the song", "Adds empty parts until the video runs as long as your song. Parts with words stay as they are.");
      fit.addEventListener("click", () => this.fitSong());
      row.append(sing.root, fit);
      this.mediaSettings.append(row);
    }
    this.mediaSettings.hidden = !this.mediaSettings.childElementCount;
  }

  fitSong() {
    const seconds = this.plan?.song_seconds;
    if (!seconds) { showToast({ severity: "warn", detail: "The length of your song is not known yet. Try again in a moment." }); return; }
    const over = S.fitSong(this.project, seconds, (id) => Boolean(this.planOf(id)?.takes.length));
    if (over < -1.5) showToast({ severity: "warn", detail: `A video holds ${S.MOST_PARTS} parts. This one stops ${S.clock(-over)} before the song does. Make some parts longer.` });
    else if (over > 1.5) showToast({ severity: "warn", detail: `Your parts run ${S.clock(over)} longer than the song. Make some shorter, or take one out.` });
    this.save();
    this.drawParts();
  }

  newSeed() {
    return Math.floor(Math.random() * 2 ** 32); // Short enough to read, copy and type.
  }

  drawParts() {
    this.rows.clear();
    this.list.replaceChildren(...this.project.parts.map((part, index) => this.partRow(part, index)));
    this.drawPlan();
  }

  partRow(part, index) {
    const row = el("div", "ausboss-h3s-part");
    const thumb = el("button", "ausboss-h3s-thumb");
    thumb.type = "button";
    thumb.title = "Play this part";
    thumb.append(el("b", "", String(index + 1)));
    thumb.addEventListener("click", () => this.show(part.id, 0));
    const side = el("div");
    const tools = el("div", "ausboss-h3s-tools");
    const time = el("span", "ausboss-h3s-time");
    const seconds = makeScrubInput({
      value: part.seconds, min: S.SHORTEST, max: S.LONGEST, step: 0.5, fineStep: 0.1, decimals: 1, width: 74, unit: "s",
      title: "How long this part runs. H3 rounds it to its own steps of 0.7 seconds.",
      onChange: (value) => { S.editPart(this.project, part.id, { seconds: value }); this.drawStrip(); }, onSettle: () => this.save(),
    });
    const cut = panelSwitch("New shot", "On: this part cuts to a new place or angle. Off: it carries on from the last frame before it.");
    cut.style.marginLeft = "0";
    cut.setAttribute("aria-checked", String(part.cut));
    cut.hidden = index === 0;
    cut.addEventListener("click", () => { S.editPart(this.project, part.id, { cut: !part.cut }); cut.setAttribute("aria-checked", String(part.cut)); this.save(); });
    const sings = panelSwitch("Sings", "On: H3 hears the song here and the mouths follow it. Off: nobody sings in this part. The song still plays.");
    sings.style.marginLeft = "0";
    sings.setAttribute("aria-checked", String(part.sings));
    sings.addEventListener("click", () => { S.editPart(this.project, part.id, { sings: !part.sings }); sings.setAttribute("aria-checked", String(part.sings)); this.save(); this.drawPlan(); });
    const takes = el("span", "ausboss-h3s-takes");
    const back = compactAction("◀", "The take before");
    const on = compactAction("▶", "The next take");
    const place = el("span");
    for (const [button, step] of [[back, -1], [on, 1]]) {
      button.addEventListener("click", () => {
        const key = S.stepTake(this.planOf(part.id), step);
        if (!key) return;
        S.editPart(this.project, part.id, { pick: key });
        this.shown = part.id;
        this.save();
      });
    }
    takes.append(back, place, on);
    const redo = compactAction("Redo", "A new take of this part only. The old one stays on the arrows.");
    redo.addEventListener("click", () => this.redo(part));
    const up = compactAction("↑", "Move it earlier");
    const down = compactAction("↓", "Move it later");
    up.disabled = index === 0;
    down.disabled = index === this.project.parts.length - 1;
    for (const [button, step] of [[up, -1], [down, 1]]) button.addEventListener("click", () => { if (S.movePart(this.project, part.id, step)) { this.save(); this.drawParts(); } });
    const remove = compactAction("×", "Take this part out. Its takes stay in the output folder.");
    remove.addEventListener("click", () => {
      this.project.parts = this.project.parts.filter((one) => one !== part);
      if (this.shown === part.id) this.shown = "";
      this.save();
      this.drawParts();
    });
    const group = el("span", "ausboss-h3s-group");
    group.append(takes, redo, up, down, remove);
    tools.append(time, seconds.root, cut, sings, group);
    const area = this.area(index ? "What happens next" : "What happens first", 2, (text) => { S.editPart(this.project, part.id, { text }); this.save(); });
    area.value = part.text;
    const hears = el("label", "ausboss-h3s-hears", "Sound");
    const sound = this.field("", "What you hear in this part. Leave it empty for the sound of the whole video.", (words) => { S.editPart(this.project, part.id, { sound: words }); this.save(); });
    sound.value = part.sound ?? "";
    hears.append(sound);
    const seeded = el("label", "ausboss-h3s-hears seed", "Seed");
    const seed = this.field("", "The seed of this take. The same seed and words make the same take again. Type another number, or press Redo for a random one. Empty it to follow the seed under More.", (value) => {
      const typed = S.readSeed(value);
      if (typed === undefined) return;
      S.editPart(this.project, part.id, { seed: typed });
      this.save();
    });
    seed.inputMode = "numeric";
    seed.addEventListener("blur", () => this.drawPlan()); // Puts the number in use back over anything that is not one.
    seeded.append(seed);
    const under = el("div", "ausboss-h3s-under");
    const prompt = compactAction("Prompt", "Shows the exact prompt H3 gets for this part. You can change it.");
    under.append(hears, seeded, prompt);
    const raw = this.promptBox(part);
    prompt.addEventListener("click", () => {
      if (!this.open.delete(part.id)) this.open.add(part.id);
      this.drawPlan();
      if (this.open.has(part.id)) raw.box.scrollIntoView?.({ block: "nearest" });
    });
    const note = el("div", "ausboss-h3s-note");
    const lyrics = el("div", "ausboss-h3s-sung");
    side.append(tools, area, lyrics, under, raw.box, note);
    row.append(thumb, side);
    this.rows.set(part.id, { row, thumb, time, takes, place, back, on, redo, sound, seed, note, area, prompt, raw, sings, hears, lyrics });
    return row;
  }

  // The prompt H3 gets for a part, word for word. Changing it makes it the part's own; emptying it goes back.
  promptBox(part) {
    const box = el("div", "ausboss-h3s-raw");
    const area = el("textarea");
    Object.assign(area, { rows: 8, spellcheck: false, title: "The exact prompt H3 gets for this part" });
    area.addEventListener("keydown", (event) => keepKeyInField(event));
    area.addEventListener("input", () => {
      S.editPart(this.project, part.id, { raw: S.readPrompt(area.value, this.writtenFor(part.id)) });
      this.save();
      this.drawPlan();
    });
    area.addEventListener("blur", () => this.drawPlan());
    const back = compactAction("Back to my words", "Drops your changes. The prompt is written from this part's words again.");
    back.addEventListener("click", () => {
      S.editPart(this.project, part.id, { raw: "" });
      this.save();
      area.value = this.writtenFor(part.id);
      this.drawPlan();
    });
    const clock = el("div", "ausboss-h3s-note");
    const line = el("div", "ausboss-h3s-row");
    line.append(clock, back);
    box.append(area, line);
    return { box, area, back, clock };
  }

  // Opens the prompt of the part on screen, or of the first one.
  seePrompt() {
    const part = this.project.parts.find((one) => one.id === this.shown) ?? this.project.parts[0];
    if (!part) return;
    this.open.add(part.id);
    this.drawPlan();
    this.rows.get(part.id)?.raw.box.scrollIntoView?.({ block: "nearest" });
  }

  drawAdded() {
    const words = S.addedWords(this.project);
    this.added.hidden = !words;
    this.addedWords.textContent = this.addedWords.title = words;
  }

  writtenFor(id) {
    return this.plan?.written?.[this.plan.parts.findIndex((part) => part.id === id)] ?? "";
  }

  drawPrompt(part, refs, plan) {
    const open = this.open.has(part.id);
    const own = Boolean(part.raw.trim());
    refs.raw.box.hidden = !open;
    refs.prompt.classList.toggle("active", open || own);
    refs.prompt.textContent = own ? "Own prompt" : "Prompt";
    refs.raw.back.hidden = !own;
    refs.raw.clock.textContent = S.promptClock(plan);
    // The words above are not read then, so they step back.
    refs.row.classList.toggle("own", own);
    const used = this.plan?.prompts?.[this.plan.parts.indexOf(plan)] ?? "";
    // An older take on the arrows shows the prompt it was made with.
    if (document.activeElement !== refs.raw.area) refs.raw.area.value = (part.pick ? used : part.raw) || used;
  }

  drawDraft() {
    this.draftBox.hidden = !this.draft;
    if (!this.draft) return;
    const list = el("ol");
    for (const line of this.draft) list.append(el("li", "", `${line.cut ? "New shot: " : ""}${line.text}`));
    const buttons = el("div", "ausboss-h3s-row");
    const use = compactAction("Use these", "Puts each line in its part");
    use.classList.add("active");
    use.addEventListener("click", () => {
      this.draft.forEach((line, index) => { const part = this.project.parts[index]; if (part) S.editPart(this.project, part.id, { text: line.text, cut: index > 0 && line.cut }); });
      this.draft = null;
      this.save();
      this.draw();
    });
    const again = compactAction("Write others", "Asks again");
    again.addEventListener("click", () => this.run({ task: "write" }));
    const drop = compactAction("Drop them", "Keeps your parts as they are");
    drop.addEventListener("click", () => { this.draft = null; this.drawDraft(); });
    buttons.append(use, again, drop);
    this.draftBox.replaceChildren(list, buttons);
  }

  // Everything that follows from the server's answer and from a run.
  drawPlan() {
    this.drawAdded();
    let at = 0;
    const sung = Boolean(this.project.song?.sing);
    this.project.parts.forEach((part, index) => {
      const refs = this.rows.get(part.id);
      const plan = this.planOf(part.id);
      if (!refs) return;
      const seconds = plan?.seconds ?? part.seconds;
      const making = this.making?.part === part.id;
      refs.time.textContent = `${S.clock(at)} – ${S.clock(at + seconds)}`;
      at += seconds;
      refs.sings.hidden = !sung;
      refs.hears.hidden = sung; // The song is all the finished video plays.
      refs.lyrics.textContent = plan?.lyrics?.length && !part.raw.trim() ? `♪ ${plan.lyrics.join(" / ")}` : "";
      refs.area.placeholder = sung && part.sings && this.project.lyrics.trim() ? "Who sings and what they do. The words come from Lyrics" : sung && part.sings ? 'Who sings and what they do. Add the words if you know them: @1 sings "Come on home"' : index ? "What happens next" : "What happens first";
      refs.row.classList.toggle("ready", Boolean(plan?.ready) && !making);
      refs.row.classList.toggle("making", making);
      const take = plan?.takes.find((one) => one.key === plan.key) ?? null;
      refs.thumb.classList.toggle("blank", !take);
      refs.thumb.style.backgroundImage = take ? `url("${this.takeUrl(take.picture)}")` : "";
      const place = S.takePlace(plan);
      refs.takes.hidden = !place.of;
      refs.place.textContent = place.at ? `${place.at}/${place.of}` : `new/${place.of}`;
      refs.back.disabled = !S.stepTake(plan, -1);
      refs.on.disabled = !S.stepTake(plan, 1);
      refs.redo.textContent = plan?.ready ? "Redo" : "Make";
      refs.redo.title = plan?.ready ? "A new take of this part only. The old one stays on the arrows." : "Makes the video up to and with this part.";
      refs.redo.disabled = this.busy;
      refs.sound.placeholder = this.project.sound.trim() ? `Same: ${this.project.sound.trim()}` : "Its own sound, if it needs one";
      if (document.activeElement !== refs.seed) refs.seed.value = plan?.seed ?? "";
      this.drawPrompt(part, refs, plan);
      refs.note.classList.toggle("warn", Boolean(plan?.jumps));
      refs.note.textContent = making ? this.progress()
        : plan?.jumps ? "This take was made after another take of the part before, so the join may jump."
          : plan && !plan.ready && WHY[plan.why] ? (index === 0 && plan.why === "before" ? WHY.changed : WHY[plan.why])
            : plan?.renamed ? RENAMED : plan?.other ? OTHER
              : part.raw.trim() && !part.pick ? "Runs on its own prompt. The words and sounds you typed are not used here." : "";
    });
    this.total = at;
    this.drawStrip();
    this.drawStage();
    this.drawFoot();
  }

  progress() {
    const { state, step, steps } = this.making;
    if (state === "saving") return "Saving it";
    return steps ? `Making it, step ${step} of ${steps}` : "Making it, reading your words first";
  }

  drawStrip() {
    const { parts } = this.project;
    const lengths = parts.map((part) => this.planOf(part.id)?.ready && this.dragged !== part.id ? this.planOf(part.id).seconds : part.seconds);
    const total = lengths.reduce((sum, seconds) => sum + seconds, 0) || 1;
    this.lengths = lengths;
    if (this.dragging) { // Keep the elements: the pointer holds one of them.
      [...this.strip.querySelectorAll(".ausboss-h3s-seg")].forEach((segment, index) => { segment.style.flexGrow = lengths[index]; });
      return;
    }
    let at = 0;
    const items = [];
    parts.forEach((part, index) => {
      const plan = this.planOf(part.id);
      const segment = el("div", "ausboss-h3s-seg");
      const take = plan?.takes.find((one) => one.key === plan.key);
      segment.style.flexGrow = lengths[index];
      if (take) segment.style.backgroundImage = `url("${this.takeUrl(take.picture)}")`;
      segment.classList.toggle("ready", Boolean(plan?.ready));
      segment.classList.toggle("making", this.making?.part === part.id);
      segment.title = `${part.text || `Part ${index + 1}`}\nClick to play from here.`;
      segment.append(el("span", "", `${index + 1} · ${S.clock(at)}`), el("i"));
      segment.addEventListener("click", (event) => {
        const box = segment.getBoundingClientRect();
        this.show(part.id, ((event.clientX - box.left) / box.width) * lengths[index]);
      });
      items.push(segment);
      at += lengths[index];
      const grip = el("div", "ausboss-h3s-grip");
      grip.style.left = `${(at / total) * 100}%`;
      grip.title = "Drag to make this part longer or shorter";
      this.gripDrag(grip, part, total);
      items.push(grip);
    });
    this.head = el("div", "ausboss-h3s-head");
    items.push(this.head);
    this.strip.replaceChildren(...items);
    this.drawHead();
  }

  gripDrag(grip, part, total) {
    let from = null;
    grip.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.preventDefault();
      event.stopPropagation();
      grip.setPointerCapture(event.pointerId);
      from = { x: event.clientX, seconds: part.seconds, pick: part.pick, width: this.strip.getBoundingClientRect().width };
      this.dragging = true;
    });
    const follow = (event) => {
      if (!from) return;
      const moved = ((event.clientX - from.x) / from.width) * total;
      const seconds = Math.min(S.LONGEST, Math.max(S.SHORTEST, Math.round((from.seconds + moved) * 2) / 2));
      if (seconds === part.seconds) return;
      S.editPart(this.project, part.id, { seconds });
      const refs = this.rows.get(part.id);
      if (refs) refs.time.textContent = `${seconds} s`;
      this.dragged = part.id; // Shown at the length it is dragged to. Whether its take still fits is for the server to say.
      this.drawStrip();
    };
    grip.addEventListener("pointermove", follow);
    const end = () => {
      if (!from) return;
      const changed = from.seconds !== part.seconds;
      if (!changed) part.pick = from.pick; // Dragged back, so the take picked with the arrows is still the one.
      from = null;
      this.dragging = false;
      if (!changed) this.dragged = "";
      this.save(); // Also when it is back where it was: the server may have been asked halfway.
      if (changed) this.drawParts(); else this.drawStrip();
    };
    grip.addEventListener("pointerup", (event) => { follow(event); end(); }); // Where it is let go counts, also when the last move got lost.
    grip.addEventListener("pointercancel", end);
    grip.addEventListener("lostpointercapture", end);
  }

  // The finished video is what plays when it still holds the takes on screen.
  joined() {
    return (!this.standing().missing && this.plan?.joined) || null;
  }

  isReady(id) {
    return Boolean(this.planOf(id)?.ready);
  }

  // The part under the play head. The finished video runs through all of them.
  partNow() {
    if (this.shown) return this.shown;
    if (!this.playing) return "";
    return this.project.parts[S.momentAt(this.lengths, this.player.currentTime).index]?.id ?? "";
  }

  before(id) {
    const index = this.project.parts.findIndex((part) => part.id === id);
    return this.lengths.slice(0, Math.max(0, index)).reduce((sum, seconds) => sum + seconds, 0);
  }

  drawHead() {
    if (!this.head) return;
    const total = this.lengths.reduce((sum, seconds) => sum + seconds, 0) || 1;
    const now = this.partNow();
    this.head.hidden = this.player.hidden;
    this.head.style.left = `${Math.min(100, (((this.shown ? this.before(this.shown) : 0) + this.player.currentTime) / total) * 100)}%`;
    const segments = this.strip.querySelectorAll(".ausboss-h3s-seg");
    this.project.parts.forEach((part, index) => {
      segments[index]?.classList.toggle("on", part.id === now);
      this.rows.get(part.id)?.row.classList.toggle("on", part.id === now);
    });
    if (!this.making) this.badge.textContent = this.badgeText(now);
  }

  badgeText(now) {
    const number = this.project.parts.findIndex((part) => part.id === now) + 1;
    if (!number) return "The whole video";
    return this.all ? `Part ${number} of ${this.project.parts.length}` : `Part ${number}`;
  }

  // Puts a part in the player from a moment in it. With Play all on, the parts after it follow.
  show(id, seconds = 0) {
    const whole = this.all && this.joined();
    const start = whole ? this.before(id) + seconds : seconds;
    this.shown = whole ? "" : id;
    this.seekTo = start;
    const same = this.playing;
    this.drawPlan();
    if (this.playing === same && this.player.readyState) { this.player.currentTime = start; this.seekTo = 0; }
    if (!this.player.hidden) this.player.play().catch(() => {});
  }

  playAll(all) {
    const now = this.partNow();
    const seconds = this.shown ? this.player.currentTime : this.player.currentTime - this.before(now);
    this.all = all;
    const id = this.isReady(now) ? now : S.playsNext(this.project.parts, "", (one) => this.isReady(one));
    if (id) this.show(id, id === now ? Math.max(0, seconds) : 0);
  }

  // At the end of a clip: round again, or on to the next part that is made.
  playOn() {
    const next = this.all && this.shown ? S.playsNext(this.project.parts, this.shown, (id) => this.isReady(id)) : "";
    if (next && next !== this.shown) {
      this.holdPicture();
      this.show(next);
    } else {
      this.player.currentTime = 0;
      this.player.play().catch(() => {});
    }
  }

  // Keeps the last picture up while the next part opens, so the join does not blink.
  holdPicture() {
    try {
      const canvas = document.createElement("canvas");
      canvas.width = this.player.videoWidth;
      canvas.height = this.player.videoHeight;
      canvas.getContext("2d").drawImage(this.player, 0, 0);
      this.player.poster = canvas.toDataURL("image/jpeg", 0.9);
    } catch { this.player.removeAttribute("poster"); }
  }

  takeOf(id) {
    const plan = id ? this.planOf(id) : null;
    return plan?.takes.find((one) => one.key === plan.key) ?? null;
  }

  drawStage() {
    const { parts, result } = this.project;
    const joined = this.all ? this.joined() : null;
    const made = parts.filter((part) => this.isReady(part.id)).length;
    if (joined && this.shown) { this.seekTo = this.before(this.shown) + (this.playing ? this.player.currentTime : 0); this.shown = ""; }
    // A finished video whose parts were changed since plays from its parts.
    if (!joined && !this.shown && made) this.shown = S.playsNext(parts, "", (id) => this.isReady(id));
    const take = this.takeOf(this.shown);
    const file = joined ?? (!this.shown ? result : null);
    const url = take ? this.takeUrl(take.video) : file ? viewUrl(new URLSearchParams({ filename: file.filename, subfolder: file.subfolder ?? "", type: file.type ?? "output" })) : "";
    if (this.playing !== url) {
      const going = Boolean(this.playing) && !this.player.paused;
      this.playing = url;
      if (url) this.player.src = url;
      else this.player.removeAttribute("src");
      if (url && going) this.player.play().catch(() => {});
    }
    const previewing = Boolean(this.making && this.previewUrl);
    this.preview.hidden = !previewing;
    if (previewing) this.preview.src = this.previewUrl;
    this.player.hidden = !url || previewing;
    this.empty.hidden = Boolean(url) || previewing;
    const next = this.all && this.shown ? this.takeOf(S.playsNext(parts, this.shown, (id) => this.isReady(id))) : null;
    const coming = next && next !== take ? this.takeUrl(next.video) : "";
    if (this.coming !== coming) {
      this.coming = coming;
      if (coming) this.ahead.src = coming;
      else this.ahead.removeAttribute("src");
    }
    const number = parts.findIndex((part) => part.id === this.shown) + 1;
    this.empty.textContent = this.making ? this.progress() : number ? `Part ${number} is not made yet` : "Write a line for each part, then make the first one.\nIt plays here.";
    this.badge.textContent = this.making ? `Part ${parts.findIndex((part) => part.id === this.making.part) + 1 || ""} · ${this.progress()}` : this.badgeText(this.partNow());
    this.badge.hidden = !url && !previewing;
    this.plays.root.hidden = previewing || made < 2;
    this.plays.update();
    this.drawHead();
  }

  say(text, bad = false) {
    this.error = bad ? text : "";
    this.drawFoot();
  }

  drawFoot() {
    const { parts } = this.project;
    // The plan answers a moment after an edit, so a part it does not know yet counts as one to make.
    const { next, last, missing, made } = this.standing();
    const seconds = this.plan?.parts?.length === parts.length ? this.plan.seconds : parts.reduce((sum, part) => sum + part.seconds, 0);
    const done = !this.busy && Boolean(this.plan?.joined) && !missing;
    this.go.textContent = this.busy ? "Stop" : !parts.length ? "Make the video" : missing ? `Make part ${next + 1}` : done ? "Finished" : "Put it together";
    this.go.disabled = done;
    this.go.classList.toggle("stop", this.busy);
    this.go.title = this.busy ? "Stops here. The parts that are done stay saved." : done ? "The video is in ComfyUI's output folder. Change or redo a part to go on." : missing > 1 ? "Makes this part only, so you can look at it first" : missing ? "Makes this part, then joins the video" : "Every part is made. Joins them into one video";
    this.redoAll.hidden = this.keep.hidden = this.busy || !made;
    this.redoLast.hidden = this.busy || last < 0;
    this.redoLast.textContent = `Redo part ${last + 1}`;
    this.rest.hidden = this.busy || missing < 2;
    this.rest.textContent = last < 0 ? `Make all ${missing}` : "Make the rest";
    this.writeButton.disabled = this.busy;
    let text;
    if (this.error) text = this.error;
    else if (this.making?.state === "joining") text = "Joining the parts";
    else if (this.making) text = `Part ${this.making.number} of ${this.making.count} to make. ${this.progress()}.`;
    else if (this.busy) text = "Loading the models";
    else if (this.plan?.problem) text = this.plan.problem;
    else {
      const left = S.duration(this.plan?.minutes);
      const have = parts.length - missing;
      const go = missing ? `${missing} to make${left ? `, ${left}` : ""}.` : "";
      const others = this.plan?.parts?.slice(0, made).every((part) => part.other) && made;
      if (others) text = `Parts you made keep the LoRA they were made with. ${missing ? `Part ${next + 1} gets the new one, or ` : ""}${missing ? "p" : "P"}ress Redo all to use it everywhere.`;
      else text = last >= 0 ? `Part ${last + 1} is ready. Redo it, or go on to part ${next + 1}. ${go}` : `${Math.round(seconds)} seconds in ${parts.length} ${parts.length === 1 ? "part" : "parts"}. ${missing ? `${have ? `${have} ready, ` : ""}${missing} to make${left ? `, ${left}` : ""}.` : "All ready."}`;
    }
    this.says.textContent = text;
    this.says.title = text;
    this.says.classList.toggle("bad", Boolean(this.error));
  }

  gone() {
    clearTimeout(this.planTimer);
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.player.pause();
    this.ahead.removeAttribute("src");
    this.singer.pause();
    studios.delete(this);
  }
}

const running = (id) => [...studios].find((studio) => studio.making && studio.runner === String(id));

// The prompt is only whole in the queue call, so the call is wrapped. An exported workflow keeps every link.
function sendOnlyUsedModels() {
  const queue = api.queuePrompt;
  if (typeof queue !== "function") return;
  api.queuePrompt = function (number, data, ...rest) {
    S.dropUnusedModels(data?.output, NODE_CLASS);
    return queue.call(this, number, data, ...rest);
  };
}

app.registerExtension({
  name: "AusBossH3Studio.Panel",
  setup() {
    sendOnlyUsedModels();
    api.addEventListener(EVENT, ({ detail }) => {
      for (const studio of studios) if (studio.project.project === detail?.project) studio.onEvent(detail);
    });
    api.addEventListener("progress", ({ detail }) => running(detail?.node)?.onStep(detail.value, detail.max));
    api.addEventListener("b_preview_with_metadata", ({ detail }) => running(detail?.nodeId)?.onPreview(detail.blob));
    const end = (error) => { for (const studio of [...studios]) studio.ended(error); };
    api.addEventListener("execution_success", () => end());
    api.addEventListener("execution_interrupted", () => end("Stopped. The parts that were done are saved."));
    api.addEventListener("execution_error", ({ detail }) => {
      for (const studio of [...studios]) {
        const own = String(detail?.node_id) === String(executionIdOf(app.rootGraph ?? app.graph, studio.node));
        studio.ended(own || studio.busy ? String(detail?.exception_message ?? "The run stopped with an error.").trim() : "");
      }
    });
  },
  nodeCreated(node) {
    if (node.comfyClass !== NODE_CLASS) return;
    suppressCoreImagePreview(node);
    suppressCoreVideoPreview(node);
    node.ausbossH3Studio = new Studio(node);
    if (node.size[0] < OPENS_AT[0]) node.setSize?.([...OPENS_AT]);
    chainCallback(node, "onConfigure", function () { this.ausbossH3Studio?.restore(); });
    chainCallback(node, "onExecuted", function (output) { this.ausbossH3Studio?.onResult(output); });
    chainCallback(node, "onConnectionsChange", function () { this.ausbossH3Studio?.askPlan(); });
    chainCallback(node, "onRemoved", function () { this.ausbossH3Studio?.gone(); });
    // A picture pasted while the node is chosen goes into the project.
    chainCallback(node, "onAdded", function () { this.ausbossH3Studio?.askPlan(); });
    node.pasteFiles = (files) => { node.ausbossH3Studio.take([...files]); return true; };
  },
});
