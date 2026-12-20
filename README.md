# Sommarjobbsbevakare 🇸🇪☀️

Få en lista med **nya sommarjobb och internships för studenter** varje morgon, filtrerad på din
linje, ort, årskurs och vad du vill jobba med. Körs gratis på GitHub Actions, ingen server behövs.

## Kom igång (5 minuter)

1. **Forka** det här repot (knappen *Fork* uppe till höger).
2. Öppna `config.yaml` i din fork, klicka på pennan och fyll i:
   - `profil`: linje, universitet, årskurs
   - `plats`: orter och län du kan pendla till, om distans/utomlands är ok
   - `jobbtyper`: `sommarjobb`, `internship`, `trainee`, `exjobb`, `deltid`
   - `kategorier`: `ingenjör`, `tech`, `finans`, `konsult`, `ekonomi`, `industri`, `energi`, `life science`, `offentlig sektor`
   - `bred_sokning: true` om du vill se **alla** studentjobb på dina orter oavsett inriktning
3. Gå till fliken **Actions** och klicka *I understand my workflows, go ahead and enable them*.
4. Klicka på *Bevaka sommarjobb* → *Run workflow* för att testa direkt.

Varje morgon kl. 06 (eller så ofta du valt, se nedan) skapas en **issue** i ditt repo med dagens nya annonser. GitHub mejlar dig
automatiskt om nya issues i dina egna repon (kolla att *Watch* står på *All Activity* eller *Participating*).

Första körningen markerar allt den hittar som sett och visar de bästa träffarna. Därefter får du bara nya annonser.

## Hur det fungerar

```
källor ──► filtrering ──► rangordning ──► bara nya ──► issue / mejl / Discord
```

**Källor**

| Källa | Vad | Setup |
|---|---|---|
| Arbetsförmedlingen (JobTech) | Alla annonser i Platsbanken | Inget |
| Greenhouse, Lever, SmartRecruiters, Teamtailor, Workday | Företagens egna karriärsidor | Lägg till företagsnamn i `config.yaml` |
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
| `foretag.wd3.myworkdayjobs.com/Careers` | `workday: ["https://foretag.wd3.myworkdayjobs.com/Careers"]` |

**Filtrering.** En annons visas om den
1. är en studentroll (innehåller ord som *sommarjobb*, *summer internship*, *praktik*, *trainee* beroende på `jobbtyper`),
2. ligger på någon av dina orter/län (eller distans/utomlands om du tillåtit det),
3. matchar din linje, dina kategorier eller `extra_sokord` (hoppas över vid `bred_sokning: true`),
4. inte har passerat sista ansökningsdag och inte innehåller något av `uteslut_ord`.

**Rangordning.** Träffar i titeln väger tyngst. Annonser som nämner ditt universitet får extra poäng.
Om du går år 1–3 och annonsen verkar kräva masterstudenter eller "final year" får den en ⚠️-varning.

## Hur ofta den söker

Välj i `config.yaml`:

```yaml
uppdatering:
  intervall: dagligen    # varje_timme, var_3e_timme, var_6e_timme, var_12e_timme,
                         # två_gånger_per_dag, dagligen, vardagar, veckovis
  klockslag: "06:00"     # svensk tid
  veckodag: måndag       # bara för veckovis
```

GitHub startar bevakaren varje timme och den avgör själv om det är dags. *Run workflow* söker alltid direkt.

## LinkedIn

LinkedIn har inget öppet API för jobb, så bevakaren läser **dina egna jobbaviseringar**:

1. Sök på LinkedIn (t.ex. *summer internship*, Stockholm), slå på **Jobbavisering**, välj *Dagligen* och *E-post*.
   Gör gärna flera (finance intern, software intern, sommarjobb …).
2. Skapa ett [app-lösenord för Gmail](https://myaccount.google.com/apppasswords) (kräver tvåstegsverifiering).
3. Lägg till secrets `IMAP_USER` (din Gmail) och `IMAP_PASSWORD` (app-lösenordet).
4. Sätt `kallor.linkedin.mejl.pa: true`.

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

Bevakaren gör `sokningar_per_dag` sökningar (standard 1) och räknar dem i `data/serpapi_usage.json`.
När `max_sokningar_per_manad` (standard 90) är nådd hoppar den över Google resten av månaden, så du
håller dig alltid inom gratisnivån.

## Fler sätt att få listan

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

## Köra lokalt

```bash
pip install -r requirements.txt
python -m bevakare.main --dry-run          # visar resultatet, skickar och sparar inget
python -m bevakare.main --alternativ       # listar linjer, kategorier och jobbtyper
pytest -q
```

## Bra att veta

- GitHub stänger av schemalagda körningar i repon utan aktivitet på 60 dagar. Bevakaren committar
  `data/seen.json` varje dag, vilket brukar räcka, men får du ett mejl om det så klicka bara *Enable*.
- Ordlistorna för linjer och kategorier finns i [`bevakare/taxonomy.py`](bevakare/taxonomy.py).
  Saknas din linje? Lägg till den och skicka en pull request!
- Bevakaren hämtar bara offentliga annonser via öppna API:er och flöden, en gång per dag.

## Licens

MIT
