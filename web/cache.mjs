import { readdirSync, readFileSync, writeFileSync } from "node:fs";

const assets = readdirSync("dist/assets").map((name) => "./assets/" + name);
const worker = readFileSync("dist/sw.js", "utf8");
writeFileSync(
  "dist/sw.js",
  worker
    .replace("const assets = []", "const assets = " + JSON.stringify(assets))
    .replace("'-v1'", JSON.stringify("-" + assets.join("|"))),
);
