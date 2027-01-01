# Sommarjobbsbevakare 🇸🇪☀️

Få en lista med **nya sommarjobb och internships för studenter** varje morgon, filtrerad på din
linje, ort, årskurs och vad du vill jobba med. Körs gratis på GitHub Actions, ingen server behövs.

## Kom igång (5 minuter)

> **Ny här?** [KOM-IGANG.md](KOM-IGANG.md) går igenom allt steg för steg: fork eller privat kopia,
> secrets, provkörning, uppdateringar och felsökning. Nedan är kortversionen.

1. **Forka** det här repot (knappen *Fork* uppe till höger). Du börjar från noll, ingen annans data följer med.
2. Gå till **webbsidan** (`https://<ditt-användarnamn>.github.io/<repo>/`, se *Webbsidan* nedan),
   fyll i formuläret och klistra in resultatet i `config.yaml`. Eller öppna `config.yaml` direkt och fyll i:
   - `profil`: linje, universitet, årskurs
   - `plats`: orter och län du kan pendla till, om distans/utomlands är ok
   - `jobbtyper`: `sommarjobb`, `internship`, `trainee`, `exjobb`, `deltid`
   - `kategorier`: `ingenjör`, `tech`, `finans`, `konsult`, `ekonomi`, `industri`, `energi`, `life science`, `offentlig sektor`
   - `bred_sokning: true` om du vill se **alla** studentjobb på dina orter oavsett inriktning
3. Gå till fliken **Actions** och klicka *I understand my workflows, go ahead and enable them*.
4. Slå på **Issues** under *Settings → General → Features* (de är avstängda i forkar från början,
   och det är där listan hamnar).
5. Klicka på *Bevaka sommarjobb* → *Run workflow* för att testa direkt.

Varje morgon kl. 06 (eller så ofta du valt, se nedan) skapas en **issue** i ditt repo med dagens nya annonser. GitHub mejlar dig
automatiskt om nya issues i dina egna repon (kolla att *Watch* står på *All Activity* eller *Participating*).

Första körningen markerar allt den hittar som sett och visar de bästa träffarna. Därefter får du bara nya annonser.

## Var hittar jag jobben?

- **Issues-fliken** i ditt repo: varje sökning med nya träffar blir en issue med etiketten `sommarjobb`.
  Filtrera på `label:sommarjobb` för att se alla. Stäng gärna en issue när du gått igenom den.
- **Mappen `digests/` på grenen `bevakar-data`**: en fil per dag (`ÅÅÅÅ-MM-DD.md`) med samma lista,
  sparad för alltid. Välj grenen `bevakar-data` i grenväljaren på repots startsida.
- Mejl eller Discord/Slack om du slagit på det.

Allt bevakaren sparar (`data/seen.json` med annonser du redan fått, `digests/`) ligger på grenen
`bevakar-data`, som skapas automatiskt. `main` innehåller bara koden och din `config.yaml`, så den som
kopierar repot får aldrig med någon annans data.

Varje utskick visar högst `max_per_utskick` annonser (standard 40), bäst först. Resten kommer nästa gång.

## Hur det fungerar

```
källor ──► filtrering ──► rangordning ──► bara nya ──► issue / mejl / Discord
```

**Källor**

| Källa | Vad | Setup |
|---|---|---|
| Arbetsförmedlingen (JobTech) | Alla annonser i Platsbanken, sökt per län utifrån dina orter | Inget |
| Greenhouse, Lever, SmartRecruiters, Teamtailor, Recruitee, Workday, Ashby, Workable, Eightfold | Företagens egna karriärsidor | Lägg till företagsnamn i `config.yaml` |
| LinkedIn (via dina jobbaviseringar) | Jobben LinkedIn mejlar dig | Din Gmail + app-lösenord, se nedan |
| Google Jobs (via SerpApi) | Googles jobbsök | Gratis API-nyckel, se nedan |

Allt är gratis. GitHub Actions är gratis för publika repon (och 2000 minuter/månad för privata,
vilket räcker gott).

Många stora företag lägger sina internships bara på sin egen karriärsida, så lägg gärna till de du är
intresserad av. Namnet står i adressen till deras jobbsida:

| Om jobbsidan ligger på… | skriv i config |
|---|---|
| `boards.greenhouse.io/foretag` | `greenhouse: [foretag]` |
| `jobs.lever.co/foretag` | `lever: [foretag]` |
| `jobs.eu.lever.co/foretag` | `lever: ["eu:foretag"]` |
| `jobs.smartrecruiters.com/Foretag` | `smartrecruiters: [Foretag]` |
| `foretag.teamtailor.com` eller `karriar.foretag.se` (Teamtailor) | `teamtailor: [foretag]` / `teamtailor: [karriar.foretag.se]` |
| `foretag.recruitee.com` | `recruitee: [foretag]` |
| `foretag.wd3.myworkdayjobs.com/Careers` | `workday: ["https://foretag.wd3.myworkdayjobs.com/Careers"]` (experimentell) |
| `jobs.ashbyhq.com/foretag` | `ashby: [foretag]` |
| `apply.workable.com/foretag` | `workable: [foretag]` |
| `jobs.foretag.com/careers/job/…` (Eightfold, t.ex. Ericsson) | `eightfold: [jobs.foretag.com]` (experimentell) |

Vet du inte vilket system ett företag använder? Kör

```
sommarjobb-bevakare --hitta-foretag "Epidemic Sound" Klarna Netlight
```

så provas namnen mot alla system som går att gissa, och du får raden att klistra in i config.

**Varför kom inte annonsen med?** `sommarjobb-bevakare --dry-run --forklara` visar hur många annonser
varje källa gav, varför resten sållades bort och vilka studentroller som nästan kom med.

**Filtrering.** En annons visas om den
1. är en studentroll. Ord som *sommarjobb*, *summer internship* eller *sommarvikariat* (beroende på `jobbtyper`)
   ska stå i titeln, eller i texten så länge de inte står som merit ("erfarenhet från sommarjobb är
   meriterande" räknas inte). Platsbankens anställningsform *Sommarjobb / feriearbete* räknas alltid,
2. ligger på någon av dina orter/län (eller distans/utomlands om du tillåtit det),
3. matchar din linje, dina kategorier eller `extra_sokord` (hoppas över vid `bred_sokning: true`),
4. inte har passerat sista ansökningsdag och inte har något av `uteslut_ord` i titeln.

**Poängsättning.** Varje annons får poäng och visas med 1–3 ★, bäst först:

| | Poäng |
|---|---|
| Jobbtyp i titeln (t.ex. *Summer Intern*) | +3 per ord, max 2 |
| Jobbtyp bara i texten | +1 |
| Linje/kategori/egna sökord i titeln | +2 per ord |
| Linje/kategori/egna sökord i texten | +0,5 per ord, max 6 |
| Orten matchar / distans | +1,5 / +0,5 |
| Favoritföretag | +3 |
| Ditt universitet nämns | +2 |
| Sista ansökningsdag inom en vecka | +1 (och en ⚠️) |
| Verkar kräva masterstudent och du går år 1–3 | −2 (och en ⚠️) |

## Sök jobbet: CV och personligt brev

Repot innehåller en [skill för Claude Code](.claude/skills/ansokan/SKILL.md) som hjälper dig att anpassa CV och
brev till en annons. Öppna din kopia i Claude Code och skriv:

```
/ansokan https://länk-till-annonsen
```

Du får en genomgång av kraven, ett anpassat CV, tre förslag på inledning till brevet och frågor där dina egna
berättelser gör störst skillnad. Det som bara du kan skriva markeras som en lucka, och en färdig PDF skapas
först när alla luckor är ifyllda. Det finns mallar för industri och teknik, tech, finans och konsult,
och varje annons i listan får ett förslag på vilken som passar.

Berätta sedan när du har sökt och hur det gick ("jag gick vidare hos Acme"). Skillen för en logg över alla ansökningar
och visar vilka mallar och vinklar som har gått vidare.

Dina uppgifter sparas i mappen `ansokningar/`, som git ignorerar. De hamnar alltså inte på GitHub. PDF:erna görs med
Chrome, Edge eller Chromium på din dator.

## Hur ofta den söker

Välj i `config.yaml`:

```yaml
uppdatering:
  intervall: dagligen    # varje_timme, var_3e_timme, var_6e_timme, var_12e_timme,
                         # två_gånger_per_dag, dagligen, vardagar, veckovis
  klockslag: "06:00"     # svensk tid
  veckodag: måndag       # bara för veckovis
```

GitHub startar bevakaren varje timme, och oftare på morgonen, och den avgör själv om det är dags.
GitHub hoppar över en del starter, så listan kan komma någon eller några timmar efter valt klockslag. *Run workflow* söker alltid direkt.

## LinkedIn

LinkedIn har inget öppet API för jobb, så bevakaren läser **dina egna jobbaviseringar**:

1. Sök på LinkedIn (t.ex. *summer internship*, Stockholm), slå på **Jobbavisering**, välj *Dagligen* och *E-post*.
   Gör gärna flera (finance intern, software intern, sommarjobb …).
2. Skapa ett [app-lösenord för Gmail](https://myaccount.google.com/apppasswords) (kräver tvåstegsverifiering).
3. Lägg till secrets `IMAP_USER` (din Gmail-adress) och `IMAP_PASSWORD` (app-lösenordet, 16 tecken).

Med `kallor.linkedin.mejl.pa: auto` (standard) slås källan på av sig själv så snart båda secrets finns.
`true` = alltid på (fel i utskicket om secrets saknas), `false` = av.

Bevakaren läser bara mejl från `jobalerts-noreply@linkedin.com`, ändrar inget i din inkorg,
och kör jobben genom samma filter som allt annat.

Det finns också `kallor.linkedin.direkt`, som läser LinkedIns publika jobbsökning. Den är **avstängd som
standard**: automatisk hämtning bryter mot LinkedIns användarvillkor och blockeras ofta från GitHub.
Slå på den bara om du förstår det och tar risken själv.

## Google Jobs

Att skrapa Google direkt bryter mot deras villkor och blockeras, så bevakaren går via
[SerpApi](https://serpapi.com), som har en gratisnivå.

1. Skapa ett gratiskonto på serpapi.com och kopiera din API-nyckel.
2. Lägg den som secret `SERPAPI_KEY` och sätt `kallor.google_jobs.pa: true`.

Bevakaren gör högst `sokningar_per_dag` sökningar per dag, oavsett hur ofta den körs,
och räknar dem i `data/serpapi_usage.json` på grenen `bevakar-data`. Före sökningarna frågar den
SerpApi (gratis) hur många sökningar kontot har kvar och sprider dem jämnt över resten av månaden,
så kvoten räcker hela månaden oavsett om kontot har 100 eller 250 gratissökningar.
Sökfraserna roteras tillsammans med orterna i `google_jobs.orter` (annars första orten under `plats`),
och `sidor_per_sokning: 2` hämtar nästa sida när den första är full.
När `max_sokningar_per_manad` är nådd hoppar den över Google resten av månaden.

## Kända öppningsdatum

Många stora sommarprogram säger i förväg när ansökan öppnar och har kort ansökningstid. Lägg dem under
`kommande_oppningar` i config (datum, stanger, foretag, roll, url). Från den dagen och en vecka framåt
hamnar en påminnelse med länken överst i utskicket, en gång.

## Kommande jobb som inte öppnat än

Bevakaren håller en lista över roller som har en sida men där ansökan inte öppnat än
(`data/kommande.json` på grenen `bevakar-data`). Listan fylls på av sig själv:

- sidorna under `bevaka_sidor` och `kommande_oppningar` i config,
- annonser från källorna som skriver att ansökan öppnar senare ("ansökan öppnar 12 januari",
  "applications open in February"). De får en varning i utskicket om att de bevakas.

Vid varje körning läses sidorna. När en sida går från "inte öppen än" (eller stängd) till öppen,
eller när datumet som sidan själv angav har kommit, kommer en pling överst i utskicket:
**Nu går det att söka**. Längst ner i utskicket finns en hopfälld lista över allt som bevakas.

## Fler sätt att få listan

Secrets följer aldrig med när repot forkas eller kopieras. Alla skaffar sin egen gratis SerpApi-nyckel
och sitt eget Gmail-app-lösenord, se [KOM-IGANG.md](KOM-IGANG.md#5-lägg-till-secrets-valfritt).

### Mejl
Sätt `utskick.epost: true` och lägg till dessa under *Settings → Secrets and variables → Actions*:

| Secret | Exempel |
|---|---|
| `SMTP_USER` | `dittnamn@gmail.com` |
| `SMTP_PASSWORD` | ett [app-lösenord](https://myaccount.google.com/apppasswords) för Gmail |
| `MAIL_TO` | adressen listan ska till |
| `SMTP_HOST` / `SMTP_PORT` | valfritt, standard `smtp.gmail.com` / `465` |

### Discord eller Slack
Sätt `utskick.webhook: true` och lägg webhook-adressen i secret `WEBHOOK_URL`.

## Webbsidan

`docs/` innehåller ett formulär som skapar `config.yaml`. Slå på det under
*Settings → Pages → Build and deployment → Deploy from a branch → `main` / `/docs`*.
Sidan körs helt i webbläsaren och skickar ingenting någonstans.

## Utveckling

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install                        # ruff körs automatiskt vid varje commit

sommarjobb-bevakare --dry-run             # visar resultatet, skickar och sparar inget
sommarjobb-bevakare --alternativ          # listar linjer, kategorier och jobbtyper
pytest                                    # tester
ruff check . && ruff format --check .     # lint och formatering
mypy                                      # typkontroll
```

Projektstruktur:

```
src/bevakare/
  cli.py            kommandoraden
  pipeline.py       hämta → filtrera → rangordna → skicka → spara
  config.py         läser och validerar config.yaml
  matcher.py        filtrering och poängsättning
  taxonomy.py       ordlistor för linjer, kategorier och jobbtyper
  schedule.py       hur ofta den söker
  template.py       föreslår CV-mall för varje annons
  notify.py         GitHub-issue, e-post, webhook
  options.py        valen som webbsidan visar (docs/options.json byggs härifrån)
  sources/          en modul per källa, registry.py kopplar ihop dem med config
docs/               webbsidan (GitHub Pages)
.claude/skills/     skillen ansokan (CV och personligt brev)
tests/              pytest
```

Se [CONTRIBUTING.md](CONTRIBUTING.md) för hur du lägger till en källa eller en linje.

## Bra att veta

- GitHub stänger av schemalagda körningar i repon utan aktivitet på 60 dagar. Bevakaren committar
  till grenen `bevakar-data` efter varje sökning, vilket brukar räcka, men får du ett mejl om det så klicka bara *Enable*.
- Ordlistorna för linjer och kategorier finns i [`src/bevakare/taxonomy.py`](src/bevakare/taxonomy.py).
  Saknas din linje? Lägg till den och skicka en pull request!
- Bevakaren hämtar bara offentliga annonser via öppna API:er och flöden, så ofta du har valt
  (standard en gång per dag).
- **Ett publikt repo syns för alla**, även `config.yaml` (din linje och årskurs), issues och `digests/` på grenen `bevakar-data`.
  Vill du hålla det för dig själv: skapa ett nytt **privat** repo och importera det här
  (*New repository → Import a repository*). Privata repon har 2000 gratisminuter i månaden, vilket
  räcker till några sökningar om dagen, men inte till `varje_timme`. Webbsidan kan du fortsätta använda från det publika repot.
- Felmeddelanden rensas från API-nycklar och lösenord innan de hamnar i issues eller `digests/`.
- Går Platsbanken inte att läsa markeras körningen som misslyckad i Actions, även när inget nytt fanns att skicka.
- Skriv `ÅÅÅÅ` i en sökfras i `config.yaml` så byts det mot nästa sommars årtal.
- Om ett utskick (t.ex. mejl) misslyckas sparas ändå att körningen gjorts, så samma lista skickas
  inte om varje timme. Körningen markeras som misslyckad i Actions så att du ser det.

## Licens

MIT
