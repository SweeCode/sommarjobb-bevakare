// Formulär som bygger config.yaml för sommarjobbsbevakaren. Körs helt i webbläsaren.
"use strict";

const $ = (id) => document.getElementById(id);
const STORAGE_KEY = "sommarjobb-bevakare:form";
const OTHER = "__annan__";

const LABELS = {
  intervall: {
    varje_timme: "Varje timme",
    var_3e_timme: "Var 3:e timme",
    var_6e_timme: "Var 6:e timme",
    var_12e_timme: "Var 12:e timme",
    "två_gånger_per_dag": "Två gånger per dag",
    dagligen: "En gång per dag",
    vardagar: "Vardagar",
    veckovis: "En gång i veckan",
  },
  jobbtyper: {
    sommarjobb: "Sommarjobb",
    internship: "Internship / praktik",
    trainee: "Trainee",
    exjobb: "Exjobb",
    deltid: "Extrajobb under terminen",
  },
};

const capitalize = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const splitList = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
const unique = (xs) => [...new Set(xs)];
// JSON är giltig YAML, så strängar och listor skrivs som JSON för korrekt citering.
const y = (v) => JSON.stringify(v);

function chip(container, name, value, label, checked) {
  const wrap = document.createElement("label");
  wrap.className = "chip";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.name = name;
  input.value = value;
  input.checked = checked;
  wrap.append(input, document.createTextNode(label));
  container.append(wrap);
}

function option(select, value, label) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = label;
  select.append(o);
}

function checkedValues(name) {
  return [...document.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);
}

function buildForm(opts) {
  for (const l of opts.linjer) option($("linje"), l, capitalize(l));
  option($("linje"), OTHER, "Annan…");
  $("linje").value = "industriell ekonomi";

  for (const u of opts.universitet) option($("universitet-lista"), u, u);

  for (const r of Object.keys(opts.regioner)) chip($("regioner"), "region", r, r, r === "Stockholm");
  for (const t of opts.jobbtyper) {
    chip($("jobbtyper"), "jobbtyp", t, LABELS.jobbtyper[t] || t, t === "sommarjobb" || t === "internship");
  }
  for (const k of opts.kategorier) chip($("kategorier"), "kategori", k, capitalize(k), false);

  for (const i of opts.intervall) option($("intervall"), i, LABELS.intervall[i] || i);
  $("intervall").value = "dagligen";
  for (const d of opts.veckodagar) option($("veckodag"), d, capitalize(d));

  $("uteslut").value = opts.standard_uteslut.join(", ");
}

function readForm(opts) {
  const linje = $("linje").value === OTHER ? $("linje-annan").value.trim().toLowerCase() : $("linje").value;
  const regions = checkedValues("region").map((r) => opts.regioner[r]);
  return {
    linje,
    universitet: $("universitet").value.trim(),
    arskurs: Number($("arskurs").value),
    orter: unique([...regions.flatMap((r) => r.orter), ...splitList($("extra-orter").value)]),
    lan: unique(regions.flatMap((r) => r.lan)),
    distans: $("distans").checked,
    utomlands: $("utomlands").checked,
    jobbtyper: checkedValues("jobbtyp"),
    kategorier: checkedValues("kategori"),
    bred: $("bred").checked,
    extraOrd: splitList($("extra-ord").value.toLowerCase()),
    favoriter: splitList($("favoriter").value),
    uteslut: splitList($("uteslut").value.toLowerCase()),
    max: Math.max(5, Math.min(200, Number($("max").value) || 40)),
    intervall: $("intervall").value,
    klockslag: $("klockslag").value || "06:00",
    veckodag: $("veckodag").value,
    issue: $("issue").checked,
    epost: $("epost").checked,
    webhook: $("webhook").checked,
    linkedin: $("linkedin").checked,
    google: $("google").checked,
  };
}

function toYaml(f, opts) {
  const c = opts.standard_foretag;
  return `# Skapad med sommarjobbsbevakarens webbsida ${new Date().toISOString().slice(0, 10)}.
# Ändra fritt. Förklaringar finns i README.

profil:
  linje: ${y(f.linje)}
  universitet: ${y(f.universitet)}
  arskurs: ${f.arskurs}

plats:
  orter: ${y(f.orter)}
  lan: ${y(f.lan)}
  distans: ${f.distans}
  utomlands: ${f.utomlands}

jobbtyper: ${y(f.jobbtyper.length ? f.jobbtyper : ["sommarjobb", "internship"])}
kategorier: ${y(f.kategorier)}
bred_sokning: ${f.bred}

extra_sokord: ${y(f.extraOrd)}
uteslut_ord: ${y(f.uteslut)}
favoritforetag: ${y(f.favoriter)}

max_per_utskick: ${f.max}

uppdatering:
  intervall: ${y(f.intervall)}
  klockslag: ${y(f.klockslag)}
  veckodag: ${y(f.veckodag)}

kallor:
  jobtech:
    dagar_bakat: 120
    extra_fragor: []
  greenhouse: ${y(c.greenhouse)}
  lever: ${y(c.lever)}
  smartrecruiters: ${y(c.smartrecruiters)}
  teamtailor: ${y(c.teamtailor)}
  recruitee: ${y(c.recruitee)}
  workday: ${y(c.workday)}
  ashby: ${y(c.ashby)}
  workable: ${y(c.workable)}
  eightfold: ${y(c.eightfold)}
  linkedin:
    mejl:
      pa: ${f.linkedin ? "auto" : "false"}
      dagar_bakat: 3
    direkt:
      pa: false
  google_jobs:
    pa: ${f.google}
    sokningar: ["summer internship", "sommarjobb student", "summer analyst ÅÅÅÅ", "sommarjobb ÅÅÅÅ"]
    sokningar_per_dag: 1
    max_sokningar_per_manad: 90

utskick:
  github_issue: ${f.issue}
  epost: ${f.epost}
  webhook: ${f.webhook}
  skicka_tomma: false
`;
}

function detectRepo() {
  const m = location.hostname.match(/^([^.]+)\.github\.io$/);
  const repo = location.pathname.split("/").filter(Boolean)[0];
  return m && repo ? `${m[1]}/${repo}` : "";
}

function saveState() {
  const state = {};
  for (const el of document.querySelectorAll("input, select, textarea")) {
    if (!el.id && !el.name) continue;
    const key = el.id || `${el.name}:${el.value}`;
    state[key] = el.type === "checkbox" ? el.checked : el.value;
  }
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    /* privat läge: strunta i att spara */
  }
}

function restoreState() {
  let state;
  try {
    state = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
  } catch {
    state = null;
  }
  if (!state) return;
  for (const el of document.querySelectorAll("input, select, textarea")) {
    const key = el.id || `${el.name}:${el.value}`;
    if (!(key in state)) continue;
    if (el.type === "checkbox") el.checked = state[key];
    else el.value = state[key];
  }
}

async function main() {
  const opts = await fetch("options.json").then((r) => r.json());
  buildForm(opts);
  restoreState();
  if (!$("repo").value) $("repo").value = detectRepo();

  const render = () => {
    $("linje-annan-wrap").hidden = $("linje").value !== OTHER;
    const iv = $("intervall").value;
    $("klockslag-wrap").hidden = iv.startsWith("var") || iv === "varje_timme";
    $("veckodag-wrap").hidden = iv !== "veckovis";

    const repo = $("repo").value.trim().replace(/^https:\/\/github\.com\//, "").replace(/\/$/, "");
    const link = $("edit-link");
    link.hidden = !/^[\w.-]+\/[\w.-]+$/.test(repo);
    link.href = `https://github.com/${repo}/edit/main/config.yaml`;
    $("readme-link").href = repo ? `https://github.com/${repo}#readme` : "#";
    $("secrets-link").href = !link.hidden
      ? `https://github.com/${repo}/settings/secrets/actions`
      : "https://docs.github.com/actions/security-guides/using-secrets-in-github-actions";

    $("output").textContent = toYaml(readForm(opts), opts);
    saveState();
  };

  document.addEventListener("input", render);
  document.addEventListener("change", render);
  // Visa LinkedIn-guiden när man kryssar i LinkedIn.
  $("linkedin").addEventListener("change", (e) => {
    if (e.target.checked) $("linkedin-guide").open = true;
  });

  $("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("output").textContent);
      $("status").textContent = "Kopierat!";
    } catch {
      $("status").textContent = "Kunde inte kopiera, markera texten och kopiera själv.";
    }
    setTimeout(() => ($("status").textContent = ""), 2500);
  });

  $("download").addEventListener("click", () => {
    const blob = new Blob([$("output").textContent], { type: "text/yaml" });
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(blob),
      download: "config.yaml",
    });
    a.click();
    URL.revokeObjectURL(a.href);
  });

  render();
}

main().catch((e) => {
  $("output").textContent = `Kunde inte ladda formuläret: ${e}`;
});
