// Uses H3 Studio the way a person does, with a real mouse and keyboard in a real browser, and makes real takes.
//   node tests/live/click_through.mjs <ComfyUI address> [--vue] [--mode refs|start|words] [--real workflow.json] [--pictures a.jpg,b.jpg] [--one] [--shots folder]
// --one picks the pictures one at a time. Without --real it needs the stand-in beside this file, and takes about a minute. PLAYWRIGHT is the folder Playwright is in.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const [address, ...rest] = process.argv.slice(2);
const option = (name) => { const at = rest.indexOf(`--${name}`); return at < 0 ? "" : rest[at + 1] ?? ""; };
const vue = rest.includes("--vue");
const real = option("real");
const shots = option("shots");
const mode = option("mode") || "refs"; // refs, start or words
const pictures = option("pictures").split(",").filter(Boolean).slice(0, { refs: 9, start: 1, words: 0 }[mode]);
const [second, tile] = mode === "refs" ? ["They stop. @1 points at the sky.", "+ Picture"] : ["They stop and look at the sky.", "+ Opens on"];
const LIMIT = real ? 900_000 : 30_000;
const { chromium } = createRequire(path.join(process.env.PLAYWRIGHT ?? process.cwd(), "x.js"))("playwright");

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined, headless: true });
const page = await browser.newPage({ viewport: { width: 1700, height: 1200 } });
page.setDefaultTimeout(5000);
const errors = [];
page.on("pageerror", (error) => errors.push(String(error)));
page.on("dialog", (dialog) => dialog.accept().catch(() => {}));
let failed = 0;
let shot = 0;
const began = Date.now();
async function step(name, work, vital = false) {
  const from = Date.now();
  let word = "ok  ";
  let more = "";
  try { more = (await work()) ?? ""; } catch (error) { failed += 1; word = "FAIL"; more = String(error.message).split("\n")[0]; }
  console.log(`${word} ${((Date.now() - from) / 1000).toFixed(1).padStart(6)} s  ${name}${more ? `: ${more}` : ""}`);
  if (shots) await page.screenshot({ path: path.join(shots, `${vue ? "vue" : "classic"}_${String(++shot).padStart(2, "0")}.png`) });
  if (word === "FAIL" && vital) { console.log("stopped, the rest needs this"); await browser.close(); process.exit(1); }
}
const same = (is, want, what = "") => { if (JSON.stringify(is) !== JSON.stringify(want)) throw new Error(`${what} is ${JSON.stringify(is)}, not ${JSON.stringify(want)}`); };
const pause = (ms) => page.waitForTimeout(ms);

const studio = page.locator(".ausboss-h3s").first();
const rows = studio.locator(".ausboss-h3s-part");
const button = (words, where = studio) => where.locator("button").filter({ hasText: new RegExp(`^${words}$`) }).first();
const buttons = () => rows.evaluateAll((all) => all.map((row) => [...row.querySelectorAll("button")].map((b) => b.textContent.trim()).find((t) => ["Make", "Redo"].includes(t)) ?? "?"));
const takes = () => rows.evaluateAll((all) => all.map((row) => row.querySelector(".ausboss-h3s-takes")?.textContent.match(/\d+\/\d+/)?.[0] ?? "-"));
const until = async (want, what, limit = 6000) => {
  const end = Date.now() + limit;
  let is;
  do { is = await buttons(); if (JSON.stringify(is) === JSON.stringify(want)) return; await pause(150); } while (Date.now() < end);
  const project = await page.evaluate(() => JSON.parse(window.app.graph._nodes.find((node) => /H3Studio/.test(node.type)).widgets.find((widget) => /"parts"/.test(widget.value)).value));
  const plan = await page.evaluate(() => { const studio = window.app.graph._nodes.find((node) => node.ausbossH3Studio).ausbossH3Studio; return [studio.says.textContent, studio.plan.parts.map((part) => [part.ready, part.why, part.takes?.length])]; });
  same(is, want, `${what} (${JSON.stringify([project.parts.map(({ text, seconds, pick, seed }) => [text, seconds, pick, seed]), plan])})`);
};
const write = async (index, words) => { const area = rows.nth(index).locator("textarea").first(); await area.click(); await page.keyboard.press("Control+A"); await page.keyboard.press("Delete"); await page.keyboard.type(words, { delay: 25 }); };
const show = () => page.evaluate(() => { const c = window.app.canvas; const n = window.app.graph._nodes.find((x) => /H3Studio/.test(x.type)); c.ds.scale = 0.95; c.ds.offset = [70 - n.pos[0], 90 - n.pos[1]]; c.setDirty(true, true); });

async function load() {
  await page.goto(address, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.app?.graph && window.app?.extensionManager);
  await pause(1500);
  await page.evaluate((on) => window.app.extensionManager.setting.set("Comfy.VueNodes.Enabled", on), vue);
}

// How long the page takes to answer a key press and to draw while the canvas is dragged.
async function feel() {
  await rows.first().locator("textarea").first().click();
  const keys = [];
  for (let i = 0; i < 6; i += 1) {
    const from = Date.now();
    await page.keyboard.press(i % 2 ? "Backspace" : "x");
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
    keys.push(Date.now() - from);
  }
  // A picture of the page waits for everything on it to be drawn, so it shows what a zoom really costs.
  const draws = [];
  for (let i = 0; i < 8; i += 1) {
    await page.evaluate((scale) => { const c = window.app.canvas; c.ds.scale = scale; c.setDirty(true, true); }, 0.5 + 0.07 * i);
    const from = Date.now();
    await page.screenshot({ type: "jpeg", quality: 30 });
    draws.push(Date.now() - from);
  }
  draws.sort((one, two) => one - two);
  await show();
  return { key: Math.max(...keys), draw: draws[4], slowest: draws[7] };
}

await load();
await step("the workflow opens", async () => {
  if (real) {
    const graph = JSON.parse(fs.readFileSync(real, "utf8"));
    await page.evaluate((file) => window.app.loadGraphData(file, true, true, null, { showMissingNodesDialog: false, showMissingModelsDialog: false }), graph);
  } else {
    await page.evaluate(() => {
      const { graph } = window.app;
      graph.clear();
      const type = Object.keys(window.LiteGraph.registered_node_types).find((name) => /H3Studio/.test(name));
      const [from, to] = [window.LiteGraph.createNode("H3StandIn"), window.LiteGraph.createNode(type)];
      from.pos = [-400, 0]; to.pos = [0, 0];
      graph.add(from); graph.add(to);
      const kinds = { MODEL: 0, CLIP: 1, VAE: 2 };
      to.inputs.forEach((input, slot) => { if (kinds[input.type] !== undefined && !input.widget && input.name !== "writer") from.connect(kinds[input.type], to, slot); });
    });
  }
  await pause(1200);
  await show();
  await pause(600);
  if (!(await studio.isVisible())) throw new Error("no face");
}, true);
let empty;
await step(`${mode}, with a line for part 1`, async () => {
  await button({ refs: "References", start: "Start picture", words: "Words" }[mode]).click();
  await button("Square").click();
  while ((await rows.count()) > 1) await button("×", rows.last()).click();
  const story = studio.locator(".ausboss-h3s-words textarea").first();
  await story.click(); await page.keyboard.press("Control+A"); await page.keyboard.type("A quiet street in the morning.");
  await write(0, "Two people walk down the street.");
  const box = rows.first().locator("input").first();
  await box.click(); await page.keyboard.press("Control+A"); await page.keyboard.type("3"); await page.keyboard.press("Enter");
  empty = await feel();
  return JSON.stringify(empty);
}, true);
if (pictures.length) await step(`${pictures.length} pictures go in through the file window`, async () => {
  for (const some of rest.includes("--one") ? pictures.map((picture) => [picture]) : [pictures]) {
    const [chooser] = await Promise.all([page.waitForEvent("filechooser"), studio.locator(".ausboss-h3s-face", { hasText: tile }).click()]);
    await chooser.setFiles(some);
    if (rest.includes("--one")) await pause(1500);
  }
  await studio.locator(`[data-slot="${pictures.length - 1}"] .ausboss-h3s-x`).waitFor({ timeout: 15_000 });
  await pause(2500);
}, true);
if (pictures.length) await step("the node stays as quick as without them", async () => {
  const now = await feel();
  const words = JSON.stringify(now);
  if (now.key > empty.key + 60 || now.draw > empty.draw + 60) throw new Error(`${words} against ${JSON.stringify(empty)}`);
  return words;
});
await step("part 1 is made", async () => { await button("Make", rows.first()).click(); await until(["Redo"], "part 1", LIMIT); }, true);
await step("part 2 is added and gets words with a name, part 1 stays", async () => {
  await studio.locator("button", { hasText: "+ Add a part" }).click();
  await until(["Redo", "Make"], "after adding");
  await write(1, second);
  const box = rows.nth(1).locator("input").first();
  await box.click(); await page.keyboard.press("Control+A"); await page.keyboard.type("3"); await page.keyboard.press("Enter");
  await pause(1500);
  await until(["Redo", "Make"], "after typing");
});
await step("part 2 is made", async () => { await button("Make", rows.nth(1)).click(); await until(["Redo", "Redo"], "both parts", LIMIT); });
await step("nothing is asked for again after that", async () => { await pause(2000); same(await buttons(), ["Redo", "Redo"], "both parts"); });
await step("part 2 is done again, and the arrow brings the first take back", async () => {
  await button("Redo", rows.nth(1)).click();
  const end = Date.now() + LIMIT;
  while ((await takes())[1] !== "2/2" && Date.now() < end) await pause(200);
  same((await takes())[1], "2/2", "the new take");
  await until(["Redo", "Redo"], "after the redo", LIMIT);
  await button("◀", rows.nth(1)).click();
  await pause(1200);
  same([(await takes())[1], await buttons()], ["1/2", ["Redo", "Redo"]], "the first take");
});
await step("a part dragged longer and back is still done", async () => {
  const drag = async (back, which = 0) => {
    const grip = await studio.locator(".ausboss-h3s-grip").nth(which).boundingBox();
    const [x, y] = [grip.x + grip.width / 2, grip.y + grip.height / 2];
    await page.mouse.move(x, y); await page.mouse.down(); await page.mouse.move(x + 60, y, { steps: 6 });
    // A part that finishes now makes the node ask the server in the middle of the drag.
    await page.evaluate(() => window.app.graph._nodes.find((node) => node.ausbossH3Studio).ausbossH3Studio.askPlan(0));
    if (back) { await pause(500); await page.mouse.move(x, y, { steps: 6 }); }
    await page.mouse.up();
  };
  await drag(true);
  await pause(600);
  await until(["Redo", "Redo"], "after the drag");
  await drag(true, 1);
  await pause(600);
  await until(["Redo", "Redo"], "after the other drag");
  same((await takes())[1], "1/2", "the take picked with the arrow");
  await drag(false);
  await until(["Make", "Redo"], "left longer"); // Part 2 stays: its take was picked with the arrow.
  const box = rows.first().locator("input").first();
  await box.click(); await page.keyboard.press("Control+A"); await page.keyboard.type("3"); await page.keyboard.press("Enter");
  await until(["Redo", "Redo"], "typed back");
});
await step("a server that is away for a moment takes nothing off the screen", async () => {
  await page.route("**/h3_studio/plan", (route) => route.abort());
  await write(1, `${second} `);
  await pause(1500);
  const away = await buttons();
  await page.unroute("**/h3_studio/plan"); // First, so the steps after this one have a server again.
  same(away, ["Redo", "Redo"], "while away");
  await pause(3800);
  await until(["Redo", "Redo"], "when back");
});
if (!real) await step("another LoRA leaves both parts", async () => {
  await page.evaluate(() => { window.app.graph._nodes.find((node) => node.type === "H3StandIn").widgets[0].value = "two"; });
  await page.mouse.move(1650, 1190); await studio.hover({ position: { x: 20, y: 20 } });
  await pause(1200);
  same(await buttons(), ["Redo", "Redo"], "after the change");
});
await step("the workflow saved and opened again has both parts", async () => {
  const file = await page.evaluate(() => JSON.parse(JSON.stringify(window.app.graph.serialize())));
  await load();
  await page.evaluate((graph) => window.app.loadGraphData(graph, true, true, null, { showMissingNodesDialog: false, showMissingModelsDialog: false }), file);
  await pause(1500); await show(); await pause(800);
  await until(["Redo", "Redo"], "after opening");
});
if (pictures.length) await step("a picture taken out asks only for the parts that show it", async () => {
  await studio.locator('[data-slot="0"] .ausboss-h3s-x').click();
  await pause(1500);
  const now = await buttons();
  same(now[0], "Make", "part 1, which showed it");
  return now.join(", ");
});
await step("no script error on the page", async () => { if (errors.length) throw new Error(errors.join(" | ").slice(0, 400)); });
console.log(`${failed ? `${failed} FAILED` : "all ok"}, ${Math.round((Date.now() - began) / 1000)} s`);
await browser.close();
process.exit(failed ? 1 : 0);
