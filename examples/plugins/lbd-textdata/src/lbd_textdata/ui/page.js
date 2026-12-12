// lbd-textdata's own page: it talks to LBD only through `lbd` (LBD's /plugin-ui/lbd-screen.js).
const answer = document.getElementById("answer");

async function describe(file) {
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

lbd.on("file", describe);                        // another file opened on this page
lbd.selection().then((s) => describe(s.file));   // the one open now
