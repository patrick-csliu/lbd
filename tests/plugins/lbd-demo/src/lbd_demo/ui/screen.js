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
lbd.on("theme", paint);
paint();
