// lbd-textdata's own page: it talks to LBD only through `lbd` (LBD's /plugin-ui/lbd-screen.js).
const answer = document.getElementById("answer");

async function paint() {
  const theme = await lbd.theme();               // {scheme: "light" | "dark", colors: {bg, panel, text, border, ...}}
  document.body.style.background = theme.colors.panel;
  document.body.style.color = theme.colors.text;
  document.body.style.setProperty("--border", theme.colors.border);
}

async function describe() {
  const { file } = await lbd.selection();        // the file open on this page (or null)
  if (!file || !file.toLowerCase().endsWith(".table.txt")) {
    answer.textContent = file ? "The open file isn't a text table." : "No table open.";
    return;
  }
  try {
    const r = await lbd.call("file_actions/describe", { path: file });   // one of this plugin's contributions
    answer.textContent = r.value;
  } catch (e) {
    answer.textContent = `Couldn't read it: ${e.message}`;
  }
}

document.getElementById("describe").addEventListener("click", describe);
lbd.on("theme", paint);
paint();
describe();
