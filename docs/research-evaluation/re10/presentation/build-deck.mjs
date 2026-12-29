import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [modulePath, buildTarget] = process.argv.slice(2);
if (!modulePath || !buildTarget) {
  throw new Error("Usage: node build-deck.mjs <artifact_tool.mjs> <output-directory>");
}
const { Presentation, PresentationFile } = await import(pathToFileURL(path.resolve(modulePath)));
const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(buildTarget);
const direction = await fs.readFile(path.join(here, "speaker-notes.md"), "utf8");
// Keep the visible source line compact while retaining details in embedded notes.
const noteBlocks = direction.split(/^## \d+\. [^\n]+$/m).slice(1).map((chunk) => chunk.trim());
if (noteBlocks.length !== 15) throw new Error("Expected one set of notes per slide");
const deck = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const palette = { white: "#FFFFFF", bg: "#F7F9FC", ink: "#14263B", muted: "#425671", teal: "#006C70",
  pale: "#E6F3F1", amber: "#9D4D22", blue: "#B6C8D8", grid: "#D9E2EB", light: "#D6E8F2" };
const empty = { fill: "none", width: 0 };

function text(slide, value, x, y, width, height, opts = {}) {
  const { size = 18, bold = false, color = palette.ink, align = "left", name = "Body" } = opts;
  const box = slide.shapes.add({ name, geometry: "textbox", position: { left: x, top: y, width, height },
    fill: "none", line: empty });
  box.text = value;
  box.text.style = { typeface: "Arial", fontSize: level(size), bold, color, alignment: align,
    verticalAlignment: "middle", autoFit: "none", insets: { left: 0, right: 0, top: 0, bottom: 0 } };
  return box;
}

function level(points) { return `${points}pt`; }

function rect(slide, x, y, width, height, value = palette.grid) {
  slide.shapes.add({ name: "Diagram or chart mark", geometry: "rect",
    position: { left: x, top: y, width, height }, fill: value, line: empty });
}

function body(title, subtitle, source) {
  const slide = deck.slides.add();
  slide.background.fill = palette.bg;
  text(slide, title, 72, 53, 1136, 60, { size: 32, bold: true, name: "Title" });
  text(slide, subtitle, 74, 117, 1132, 43, { size: 17.5, color: palette.muted, name: "Subtitle" });
  rect(slide, 74, 655, 1132, 1.5, palette.grid);
  text(slide, source, 74, 667, 1040, 25, { size: 11.5, color: palette.muted, name: "Source" });
  text(slide, String(deck.slides.items.length).padStart(2, "0"), 1154, 667, 52, 25,
    { size: 11.5, color: palette.muted, align: "right", name: "Slide number" });
  return slide;
}

function stack(slide, entries, x, y, width, stride = 93) {
  entries.forEach(([heading, copy], i) => {
    text(slide, heading, x, y + stride * i, width, 38, { size: 22, bold: true, color: palette.teal, name: "Panel heading" });
    text(slide, copy, x, y + 40 + stride * i, width, stride - 42, { size: 17.5 });
  });
}

function flow(slide, list, y, gap = 26) {
  const width = (1132 - gap * (list.length - 1)) / list.length;
  list.forEach(([label, detail], i) => {
    const x = 74 + (width + gap) * i;
    rect(slide, x, y, width, 126, palette.pale);
    text(slide, label, x + 13, y + 10, width - 26, 44, { size: 18.5, bold: true, name: "Panel heading" });
    text(slide, detail, x + 13, y + 55, width - 26, 54, { size: 15, color: palette.muted });
    if (i < list.length - 1) text(slide, "→", x + width, y + 43, gap, 40, { size: 15, align: "center" });
  });
}

function table(slide, headings, rows, widths, x, y, height = 52) {
  let previous = 0;
  const sum = widths.reduce((a, b) => a + b, 0);
  rect(slide, x, y, sum, height, palette.ink);
  headings.forEach((label, i) => {
    text(slide, label, x + previous + 14, y + 3, widths[i] - 28, height - 6,
      { size: 15.5, bold: true, color: palette.white, name: "Table heading", align: i ? "right" : "left" });
    previous += widths[i];
  });
  rows.forEach((row, j) => {
    const yy = y + height * (j + 1);
    rect(slide, x, yy, sum, height, j % 2 === 0 ? palette.white : "#EDF3F8");
    let offset = 0;
    row.forEach((label, i) => {
      text(slide, label, x + offset + 14, yy + 3, widths[i] - 28, height - 6,
        { size: 16, align: i ? "right" : "left", bold: i === 0, name: "Table data" });
      offset += widths[i];
    });
  });
}

{
  const slide = deck.slides.add();
  slide.background.fill = palette.ink;
  rect(slide, 82, 122, 12, 398, "#53C1BB");
  text(slide, "SecretGuard", 120, 119, 1000, 99, { size: 57, bold: true, color: palette.white, name: "Title" });
  text(slide, "Evidence-gated credential lifecycle\nreconciliation for leaked API keys", 123, 254, 1050, 145,
    { size: 33, color: palette.white, name: "Subtitle" });
  text(slide, "Controlled empirical study", 125, 444, 950, 43, { size: 20, color: "#83D7D2" });
  text(slide, "Team B99     CYBER-137     KL University", 125, 555, 950, 48, { size: 17, color: palette.light });
}

{
  const slide = body("A Git finding is one part of an incident", "Removal, issuer state and complete remediation answer separate questions", "Meli et al., NDSS 2019   •   El Yadmani et al., IEEE S&P 2025");
  flow(slide, [["Exposure","Where is a credential visible?"],["Validity","Can the original still be used?"],["Remediation","Do the observed facts satisfy the policy?"]], 221);
  text(slide, "A credential can disappear from HEAD while remaining in history. Rotating it can still leave migration or audit evidence outstanding.",
    74, 425, 1050, 115, { size: 24, bold: true });
}

{
  const slide = body("Prior capabilities and the research question", "EGLR combines declared obligations in a controlled comparison", "GitHub validity   •   GitGuardian playbooks and incidents   •   AWS Secrets Manager   •   Vault");
  stack(slide, [["Issuer checks","GitHub documents periodic checks for supported credentials."],
    ["Managed rotation","AWS uses staged promotion. Vault handles lease expiry and revocation."],
    ["Case transitions","GitGuardian documents revocation-based closure and reopening after new occurrences."]], 74, 193, 676, 123);
  text(slide, "What changes when a single closure predicate requires all scoped evidence?", 796, 230, 405, 188,
    { size: 29, bold: true, color: palette.teal });
}

{
  const slide = body("Capstone objectives", "CP1 examines exposure coverage. CP2 examines authorized remediation evidence.", "Engineering contract   •   RE-09 university KPI reconciliation");
  stack(slide, [["CP1 · Detection","Scan tracked HEAD and reachable history. Report masked, reproducible exposure evidence."],
    ["CP2 · Lifecycle","Distinguish issuer state from closure. Reconcile linked successor, ownership, migration and audit evidence."],
    ["Evaluation","Measure comparator outcomes on controlled data and retain formal approval gates."]], 74, 192, 1110, 128);
}

{
  const slide = body("Local system architecture", "The workbench and research scoring keep their evidence stores separate", "RE-07 system architecture   •   RE-09 figure sources");
  flow(slide, [["Approved Git","Tracked HEAD and reachable history"],["P1","Masked occurrence and identity evidence"],
    ["Workbench","Authorized case assessment"],["EGLR journal","Current eligibility and persisted transitions"]], 208);
  rect(slide, 74, 411, 479, 115, palette.white);
  text(slide, "Offline research catalog", 87, 425, 455, 40, { size: 19, bold: true, name: "Panel heading" });
  text(slide, "Sealed cohorts, oracles and saved prediction outputs", 87, 468, 455, 45, { size: 16 });
  rect(slide, 656, 411, 376, 115, palette.pale);
  text(slide, "Isolated issuer", 670, 425, 350, 40, { size: 19, bold: true, name: "Panel heading" });
  text(slide, "Supplies scoped facts to the workbench", 670, 468, 350, 45, { size: 16 });
  text(slide, "↑", 760, 340, 80, 60, { size: 23, color: palette.teal, align: "center", name: "Evidence direction" });
}

{
  const slide = body("P1 reports occurrences and identities", "The two quantities can change differently when Git paths move", "RE-08 scanner configurations   •   RE-09 detection error analysis");
  stack(slide, [["Tracked HEAD","Scan the tracked current tree and report masked findings."],
    ["Reachable history","Attribute added-line evidence to eligible commits, paths and lines."],
    ["Identity","Group occurrences by repository-scoped credential identity."]], 74, 214, 1110, 112);
}

{
  const slide = body("EGLR closure and case reevaluation", "Closure requires applicable issuer, successor, owner, consumer and audit facts", "RE-09 final contribution   •   Lifecycle evidence and journal modules");
  flow(slide, [["Resolve","Check scope, source, time and consistency"],["Decide","Evaluate all applicable closure obligations"],
    ["Compare","Read prior eligibility for this case"],["Record","Append the evaluated transition"]], 209);
  text(slide, "REOPENED records a change from eligible to ineligible during reevaluation.", 74, 411, 1120, 96,
    { size: 23, bold: true, color: palette.teal });
}

{
  const slide = body("Three sealed same-team evaluation cohorts", "Frozen models and policies act on paired inputs with separate oracles", "RE-08 dataset audit and protocol   •   RE-09 statistical methodology");
  stack(slide, [["SG-History · repositories","56 Git repositories across eight topologies. History uses 56 positives and 70 clean negative controls."],
    ["SG-Detection · candidates","2,240 feature vectors, including 896 positives, across 112 authored groups."],
    ["SG-Lifecycle · credentials","320 initial credential cases, 16 authored families and 380 total nested checkpoints."]], 74, 181, 1100, 126);
}

{
  const slide = body("EGLR held all 220 incomplete initial cases", "Paired same-team synthetic comparison against minimal internal L3", "RE-08 lifecycle evidence   •   RE-09 final reviewer cross-check");
  table(slide, ["Initial decision endpoint","EGLR","L3"], [["Accepted incomplete","0/220","106/220"],["Accepted complete","60/60","60/60"]], [425, 133, 133], 74, 208, 63);
  text(slide, "−48.18 pp", 814, 193, 389, 85, { size: 45, bold: true, color: palette.teal, name: "Effect size" });
  text(slide, "Exploratory 95% interval\n[−75.45, −20.91] pp", 816, 285, 384, 91, { size: 19 });
  text(slide, "Unsafe-closure rate", 75, 421, 240, 30, { size: 16, bold: true, name: "Chart heading" });
  text(slide, "EGLR", 75, 461, 100, 27, { size: 16 });
  text(slide, "L3", 75, 501, 100, 27, { size: 16 });
  rect(slide, 184, 458, 3, 73, palette.muted);
  rect(slide, 187, 505, 620 * (106 / 220), 19, palette.amber);
  text(slide, "0%", 197, 459, 66, 31, { size: 15.5, bold: true });
  text(slide, "48.18%", 495, 498, 118, 33, { size: 15.5, bold: true });
  text(slide, "20/20 evaluated authorization withdrawals reopened in one authored family.", 74, 565, 1120, 60, { size: 21, bold: true });
}

{
  const slide = body("More rename matches and more control alarms", "The frozen random forest also missed the suppression recall requirement", "RE-08 detection and ML evaluation   •   RE-09 authoritative claims");
  table(slide, ["History measure","P1","Gitleaks"], [["Occurrence hits","56/56","49/56"],["Unique identities","42/42","42/42"],
    ["History-only","21/21","21/21"],["Clean controls flagged","63/70","7/70"]], [335, 111, 137], 74, 191, 53);
  stack(slide, [["RF recall missed the floor","87.83% against 98%. F1 was 0.613 vs 0.619 for deterministic rules."],
    ["Lookalikes were harder","RF flagged 505/581 vs 472/581 for rules. Learned suppression stayed out of the workbench."]], 716, 204, 483, 125);
  text(slide, "The seven additional P1 matches were rename destinations.", 74, 526, 1120, 53, { size: 20, color: palette.muted });
}

{
  const slide = body("Diagnostic gates and local resource cost", "Post-hoc gate removal and performance measure different questions", "RE-09 diagnostic ablation   •   RE-07 and RE-08 resource evidence");
  stack(slide, [["Diagnostic ablation","112 subjects and 128 checkpoints. A0 had 0/88 unsafe accepts."],
    ["Different faults","Without original inactivity or the receipt gate, the respective diagnostic arms each had 16 unsafe accepts."]], 74, 213, 530, 139);
  stack(slide, [["RE-08 timing","P1 first-history median 0.687 s on eight repositories. OS cache uncontrolled."],
    ["RE-07 development","Packed 100-commit fixture met the provisional 5 s target. A separate distinct-path case measured 19.50 s median."]], 651, 213, 548, 139);
}

{
  const slide = body("Authorized local demonstration", "Use the generated synthetic alias and a private assessor capability", "RE-07 clean-environment runbook and archived smoke evidence");
  flow(slide, [["Scan history","Open a masked history-only finding"],["Assess rotation","ACTIVE / HOLD, then issuer verification only"],
    ["Complete evidence","Migration and receipt allow closure"],["Withdraw scope","Reassess and inspect REOPENED"]], 234);
  text(slide, "Show the audit timeline and sanitized export. Keep config and tokens out of the recording.", 74, 452, 1120, 78, { size: 21, bold: true });
}

{
  const slide = body("Limits of the evidence", "The results describe the authored workloads and local trust model", "RE-09 final limitations and statistical audit");
  stack(slide, [["Synthetic holdout","The same team authored the fixtures and oracle. Independent evaluation remains pending."],
    ["Family dependence","Eleven incomplete-case families inform the primary interval. One withdrawal family supplies the reopenings."],
    ["Deployment scope","Local attestations and measured fixtures leave live provider validity, consumer adoption and review cost unmeasured."]], 74, 178, 1100, 132);
}

{
  const slide = body("Closure can be tested as an evidence decision", "The primary contribution is the implemented predicate, journal and controlled comparison", "RE-09 final contribution statement and claims register");
  stack(slide, [["Independent cases","Validate the same policies on separately authored and authorized cases."],
    ["Matched policy comparison","Hold trusted observation resolution constant and vary closure obligations."],
    ["Practical outcomes","Measure more invalidation triggers, provider and consumer evidence, and actual triage cost."]], 74, 190, 1100, 126);
}

{
  const slide = body("References and questions", "See the manuscript bibliography and supplementary replay guide", "RE-10 conference manuscript   •   Dataset provenance, configs and checksums in supplementary material");
  stack(slide, [["Leakage and measurement","Meli et al. (NDSS 2019), SecretBench (MSR 2023), Basak et al. (ESEM 2023)."],
    ["Lifecycle and disclosure","El Yadmani et al. (IEEE S&P 2025), Yun et al. (ICSE 2026), and documented GitHub and GitGuardian workflows."],
    ["Research evidence","Frozen RE-08 predictions, RE-09 paired analysis and final corrected claims."]], 74, 194, 1100, 130);
}

await fs.mkdir(out, { recursive: true });
for (const [i, slide] of deck.slides.items.entries()) {
  slide.speakerNotes.text = noteBlocks[i];
}
const pptx = await PresentationFile.exportPptx(deck);
await pptx.save(path.join(out, "presentation.pptx"));
try {
  const pdf = await deck.export({ format: "pdf" });
  await fs.writeFile(path.join(out, "presentation.pdf"), new Uint8Array(await pdf.arrayBuffer()));
} catch (error) {
  // The packaged PDF exporter can lack its standard fonts on Windows.
  if (error.code !== "MODULE_NOT_FOUND") throw error;
  const frames = path.join(out, "frames");
  await fs.mkdir(frames, { recursive: true });
  for (const [index, slide] of deck.slides.items.entries()) {
    const image = await deck.export({ slide, format: "png", scale: 2 });
    await fs.writeFile(path.join(frames, `slide-${String(index + 1).padStart(2, "0")}.png`),
      new Uint8Array(await image.arrayBuffer()));
  }
}
console.log(`Rendered ${deck.slides.items.length} editable slides.`);
