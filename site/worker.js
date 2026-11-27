// Runs Pydurma (Python) in the browser with Pyodide, off the main thread so the
// page stays responsive. Messages:
//   in:  {type: "init"} | {type: "run", id, lang, texts, names, options}
//   out: {type: "status", text} | {type: "ready"} | {type: "result", id, result} | {type: "error", id, message}

// (a module worker: this Pyodide version loads its engine as an ES module)
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/";
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/pyodide.mjs";

let pyodideReady = null;

async function setup() {
  postMessage({ type: "status", text: "Loading Python (only the first time, about 10 MB)…" });
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  await pyodide.loadPackage(["regex"]);
  postMessage({ type: "status", text: "Loading Pydurma…" });
  const response = await fetch("pydurma.zip");
  if (!response.ok) throw new Error(`could not load pydurma.zip (${response.status})`);
  pyodide.unpackArchive(await response.arrayBuffer(), "zip", { extractDir: "/home/pyodide/app" });
  pyodide.runPython(`
import json, sys
sys.path.insert(0, "/home/pyodide/app")
import pydurma_web

def run_json(args_json):
    args = json.loads(args_json)
    return json.dumps(pydurma_web.run(args["lang"], args["texts"], args["names"], args["options"]),
                      ensure_ascii=False)
`);
  postMessage({ type: "ready" });
  return pyodide;
}

function ready() {
  pyodideReady ??= setup();
  return pyodideReady;
}

onmessage = async (event) => {
  const message = event.data;
  if (message.type === "init") {
    ready().catch((error) => postMessage({ type: "error", message: String(error) }));
    return;
  }
  if (message.type !== "run") return;
  try {
    const pyodide = await ready();
    postMessage({ type: "status", text: "Aligning and merging the editions…" });
    const runJson = pyodide.globals.get("run_json");
    const args = JSON.stringify({ lang: message.lang, texts: message.texts, names: message.names, options: message.options });
    const result = JSON.parse(runJson(args));
    runJson.destroy();
    postMessage({ type: "result", id: message.id, result });
  } catch (error) {
    // Python errors: keep the last line (the exception), the traceback is in the console
    console.error(error);
    const lines = String(error.message || error).trim().split("\n");
    postMessage({ type: "error", id: message.id, message: lines[lines.length - 1] });
  }
};
