// Draws every page of assembly.html to a PNG and binds them into assembly.pdf (A4 landscape).
//   python docs/print/make_parts.py && python docs/print/make_assembly.py && node docs/print/assembly.js
// three.js comes from a local copy if there is one (THREE_DIR or docs/print/node_modules/three).
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const HERE = __dirname;
const OUT = path.join(HERE, "assembly");
const local = [path.join(HERE, "node_modules/three"), process.env.THREE_DIR].filter(Boolean).find((d) => fs.existsSync(d));
const steps = JSON.parse(fs.readFileSync(path.join(HERE, "assembly.json"))).steps.length;
const only = process.argv.slice(2).map(Number);

(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1131 } });
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.route("http://riley.local/**", (route) => {
    const file = path.join(HERE, new URL(route.request().url()).pathname);
    const type = file.endsWith(".html") ? "text/html" : file.endsWith(".json") ? "application/json" : file.endsWith(".png") ? "image/png" : "application/octet-stream";
    route.fulfill({ body: fs.readFileSync(file), contentType: type });
  });
  if (local) {
    await page.route("https://cdn.jsdelivr.net/npm/three@0.160.0/**", (route) => {
      const rel = new URL(route.request().url()).pathname.replace("/npm/three@0.160.0/", "");
      route.fulfill({ body: fs.readFileSync(path.join(local, rel)), contentType: "text/javascript" });
    });
  }
  fs.mkdirSync(OUT, { recursive: true });
  const files = [];
  for (let s = 0; s <= steps; s++) {
    const file = path.join(OUT, `page-${String(s).padStart(2, "0")}.png`);
    files.push(file);
    if (only.length && !only.includes(s)) continue;
    await page.goto(`http://riley.local/assembly.html?step=${s}`);
    await page.waitForFunction("window.done === true", null, { timeout: 300000 });
    await page.locator("#page").screenshot({ path: file });
    console.log("Wrote", file);
  }
  if (!only.length) {
    const book = await browser.newPage();
    const html = `<!doctype html><style>@page{size:A4 landscape;margin:0}body{margin:0}img{width:297mm;height:210mm;display:block;break-after:page;object-fit:contain}</style>` +
      files.map((f) => `<img src="data:image/png;base64,${fs.readFileSync(f).toString("base64")}">`).join("");
    await book.setContent(html);
    await book.pdf({ path: path.join(HERE, "assembly.pdf"), format: "A4", landscape: true, printBackground: true });
    console.log("Wrote", path.join(HERE, "assembly.pdf"));
  }
  await browser.close();
})();
