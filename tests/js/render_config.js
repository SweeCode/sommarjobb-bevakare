// Kör docs/app.js toYaml() utan webbläsare och skriver resultatet till argv[2].
const fs = require("fs");
const path = require("path");

global.document = { getElementById: () => ({}), querySelectorAll: () => [], addEventListener() {} };
global.location = { hostname: "localhost", pathname: "/" };
global.fetch = () => new Promise(() => {});

const root = path.resolve(__dirname, "..", "..");
eval(fs.readFileSync(path.join(root, "docs", "app.js"), "utf8") + ";global.toYaml = toYaml;");
const opts = JSON.parse(fs.readFileSync(path.join(root, "docs", "options.json"), "utf8"));
const form = JSON.parse(process.argv[3]);
fs.writeFileSync(process.argv[2], global.toYaml(form, opts));
