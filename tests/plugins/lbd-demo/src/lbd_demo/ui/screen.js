// LBD's test plugin's own screen (plan 30e): it talks to LBD only through `lbd` (lbd-screen.js).
const answer = document.getElementById("answer");

function show(text) {
  answer.textContent = text;
}

async function paint() {
  const theme = await lbd.theme();               // {scheme: "light" | "dark", colors: {bg, text, accent, ...}}
  document.body.style.background = theme.colors.panel;
  document.body.style.color = theme.colors.text;
  document.body.dataset.scheme = theme.scheme;
}

document.getElementById("hello").addEventListener("click", async () => {
  try {
    const r = await lbd.call("commands/say_hello");   // one of this plugin's contributions
    show(r.value);
  } catch (e) {
    show(`failed: ${e.message}`);
  }
});
document.getElementById("selection").addEventListener("click", async () => {
  const s = await lbd.selection();                   // {files: [...], file: the file open on the page}
  show(`file: ${s.file ?? "none"}; selected: ${s.files.length}`);
});
document.getElementById("toast").addEventListener("click", () => lbd.toast("hello from the demo page"));
// a contribution that proposes metadata: LBD asks the user in its own dialog (never this screen),
// and writes only what they tick
document.getElementById("propose").addEventListener("click", async () => {
  const s = await lbd.selection();
  const file = s.file ?? s.files[0];
  if (!file) return show("select a file first");
  try {
    const r = await lbd.call("file_actions/propose_meta", { path: file });
    show(r.value === null ? "LBD asks before writing" : String(r.value));
  } catch (e) {
    show(`failed: ${e.message}`);
  }
});
// what this screen was opened for ({page, for, title, file}); in a window: another window, its title
document.getElementById("context").addEventListener("click", async () => {
  const c = await lbd.context();
  show(`page: ${c.page}; for: ${c.for ?? "nothing"}; title: ${c.title ?? "none"}`);
});
document.getElementById("open-b").addEventListener("click", async () => {
  try {
    const r = await lbd.openWindow("demo_window", { for: "B", title: "B" });  // again: that copy to the front
    show(`window: ${r.opened}`);
  } catch (e) {
    show(`failed: ${e.message}`);
  }
});
document.getElementById("rename").addEventListener("click", async () => {
  try {
    await lbd.setTitle("renamed");                    // only a window has a title of its own
    show("renamed");
  } catch (e) {
    show(`failed: ${e.message}`);
  }
});
lbd.on("theme", paint);
paint();
