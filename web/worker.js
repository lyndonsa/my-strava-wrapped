// Runs the strava_wrapped Python package inside the browser with Pyodide.
// Everything happens on the visitor's own computer: the export is never uploaded anywhere.
import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.mjs';
import { ZipReader, BlobReader, Uint8ArrayWriter, configure } from 'https://cdn.jsdelivr.net/npm/@zip.js/zip.js@2/index.js';

configure({ useWebWorkers: false });

const PY_FILES = [
  '__init__.py', '__main__.py', 'readers.py', 'geo.py', 'style.py', 'climbs.py', 'labels.py', 'fitness.py',
  'posters/__init__.py', 'posters/common.py', 'posters/rides.py', 'posters/runs.py', 'posters/virtual.py', 'posters/snow.py',
];
const FONTS = ['Regular', 'Italic', 'Medium', 'SemiBold', 'Bold'].map(
  (w) => `https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/firasans/FiraSans-${w}.ttf`);

const post = (type, data = {}) => self.postMessage({ type, ...data });
let pyodide = null;

async function setup() {
  post('status', { text: 'Loading Python in your browser (first time takes ~20 s)…' });
  pyodide = await loadPyodide();
  pyodide.setStdout({ batched: (line) => post('log', { line }) });
  pyodide.setStderr({ batched: (line) => post('log', { line }) });
  post('status', { text: 'Loading NumPy and Matplotlib…' });
  await pyodide.loadPackage(['numpy', 'matplotlib']);

  post('status', { text: 'Loading the poster code…' });
  const base = new URL('../strava_wrapped/', self.location.href);
  pyodide.FS.mkdirTree('/app/strava_wrapped/posters');
  await Promise.all(PY_FILES.map(async (f) => {
    const r = await fetch(new URL(f, base));
    if (!r.ok) throw new Error(`Could not load ${f} (${r.status})`);
    pyodide.FS.writeFile(`/app/strava_wrapped/${f}`, await r.text());
  }));

  // Fira Sans makes the posters look like the originals; fall back quietly if the font CDN is blocked.
  pyodide.FS.mkdirTree('/fonts');
  await Promise.all(FONTS.map(async (u) => {
    try {
      const r = await fetch(u);
      if (r.ok) pyodide.FS.writeFile('/fonts/' + u.split('/').pop(), new Uint8Array(await r.arrayBuffer()));
    } catch (e) { /* ignore */ }
  }));
  await pyodide.runPythonAsync(`
import sys, glob
sys.path.insert(0, '/app')
from matplotlib import font_manager
for f in glob.glob('/fonts/*.ttf'):
    font_manager.fontManager.addfont(f)
`);
}

// Pull only activities.csv and the activities/ folder out of the zip. Strava exports can be
// several GB because of photos, so entries are read one at a time straight from the File.
async function extract(file) {
  const reader = new ZipReader(new BlobReader(file));
  const entries = await reader.getEntries();
  const wanted = [];
  for (const e of entries) {
    if (e.directory) continue;
    const m = e.filename.match(/(activities\.csv|activities\/[^/]+)$/);
    if (m) wanted.push([e, m[1]]);
  }
  if (!wanted.some(([, rel]) => rel === 'activities.csv')) {
    await reader.close();
    throw new Error("This zip doesn't contain activities.csv. Is it the full Strava export?");
  }
  pyodide.FS.mkdirTree('/export/activities');
  let n = 0;
  for (const [e, rel] of wanted) {
    pyodide.FS.writeFile('/export/' + rel, await e.getData(new Uint8ArrayWriter()));
    if (++n % 25 === 0 || n === wanted.length) post('status', { text: `Unpacking activities… ${n} / ${wanted.length}` });
  }
  await reader.close();
}

function clearDir(path) {
  if (!pyodide.FS.analyzePath(path).exists) return;
  for (const f of pyodide.FS.readdir(path)) {
    if (f === '.' || f === '..') continue;
    const p = `${path}/${f}`;
    if (pyodide.FS.isDir(pyodide.FS.stat(p).mode)) { clearDir(p); pyodide.FS.rmdir(p); } else pyodide.FS.unlink(p);
  }
}

self.onmessage = async ({ data }) => {
  try {
    if (!pyodide) await setup();
    clearDir('/export'); clearDir('/out');
    await extract(data.file);

    const args = ['/export', '--out', '/out', '--days', String(data.days || 365)];
    if (data.end) args.push('--end', data.end);
    if (data.labels) {
      pyodide.FS.writeFile('/labels.json', data.labels);
      args.push('--labels', '/labels.json');
    }
    if (data.fitness) {
      args.push('--fitness', '--weight', String(data.fitness.weight), '--sex', data.fitness.sex);
      if (data.fitness.age) args.push('--age', String(data.fitness.age));
      args.push('--only', 'rides', 'runs', 'virtual', 'snow');
    }
    post('status', { text: 'Drawing your posters… (a minute or two)' });
    pyodide.globals.set('cli_args', pyodide.toPy(args));
    await pyodide.runPythonAsync(`
from strava_wrapped.__main__ import main
main(list(cli_args))
`);
    const out = pyodide.FS.analyzePath('/out').exists ? pyodide.FS.readdir('/out').filter((f) => f.endsWith('.png')) : [];
    for (const name of out) {
      const bytes = pyodide.FS.readFile('/out/' + name);
      self.postMessage({ type: 'image', name, bytes }, [bytes.buffer]);
    }
    post('done', { count: out.length });
  } catch (err) {
    post('error', { message: String(err && err.message ? err.message : err) });
  }
};
