# Kom igång steg för steg

Den här guiden tar dig från noll till en fungerande bevakare som skickar nya sommarjobb till dig.
Allt är gratis. Det tar ungefär 10 minuter. Du behöver bara ett GitHub-konto.

**Innehåll**

1. [Välj: fork eller privat kopia](#1-välj-fork-eller-privat-kopia)
2. [Skapa din kopia](#2-skapa-din-kopia)
3. [Töm den tidigare ägarens data](#3-töm-den-tidigare-ägarens-data)
4. [Slå på Actions och Issues](#4-slå-på-actions-och-issues)
5. [Fyll i din profil (config.yaml)](#5-fyll-i-din-profil-configyaml)
6. [Lägg till secrets (valfritt)](#6-lägg-till-secrets-valfritt)
7. [Provkör](#7-provkör)
8. [Köra på din egen dator (valfritt)](#8-köra-på-din-egen-dator-valfritt)
9. [Hämta uppdateringar](#9-hämta-uppdateringar)
10. [Felsökning](#10-felsökning)

---

## 1. Välj: fork eller privat kopia

| | Fork | Privat kopia |
|---|---|---|
| Hur | Ett klick | Klona och ladda upp, ett par kommandon |
| Vem ser din profil och dina jobb | **Alla** (forkar av publika repon är alltid publika) | Bara du |
| GitHub Actions | Gratis, obegränsat | Gratis upp till 2000 minuter i månaden (bevakaren använder högst ca 750) |
| Egen webbsida (GitHub Pages) | Ja | Nej på gratiskonto, men du kan använda [originalets webbsida](https://sweecode.github.io/sommarjobb-bevakare/) |
| Hämta uppdateringar | Knappen *Sync fork* | `git pull upstream main` |

Är du osäker, välj **privat kopia**. Då syns inte din linje, årskurs eller vilka jobb du får.

## 2. Skapa din kopia

### Alternativ A: Fork

1. Öppna <https://github.com/SweeCode/sommarjobb-bevakare>.
2. Klicka **Fork** uppe till höger och sedan **Create fork**.

### Alternativ B: Privat kopia (klona)

1. Skapa ett nytt, **tomt** repo på GitHub: <https://github.com/new>. Välj ett namn, t.ex.
   `sommarjobb-bevakare`, välj **Private** och kryssa **inte** i README, .gitignore eller licens.
2. Klona originalet och ladda upp det till ditt nya repo (byt `DITT-NAMN`):

   ```bash
   git clone https://github.com/SweeCode/sommarjobb-bevakare.git
   cd sommarjobb-bevakare
   git remote rename origin upstream
   git remote add origin https://github.com/DITT-NAMN/sommarjobb-bevakare.git
   git push -u origin main
   ```

   `upstream` pekar nu på originalet (för uppdateringar) och `origin` på din kopia.

   Saknar du git? Använd i stället **Import repository** på <https://github.com/new/import> med
   adressen `https://github.com/SweeCode/sommarjobb-bevakare` och välj *Private*.

## 3. Töm den tidigare ägarens data

Repot innehåller listan över annonser som den tidigare ägaren redan fått. Töm den, annars hoppar
din bevakare över de jobben och första körningen blir fel.

På GitHub (eller lokalt om du klonat):

1. Öppna `data/seen.json`, klicka på pennan, ersätt innehållet med `{}` och klicka **Commit changes**.
2. Ta bort `data/senaste_korning.json` och `data/serpapi_usage.json` om de finns
   (öppna filen → **…** uppe till höger → *Delete file*).
3. Ta bort filerna i `digests/` utom `.gitkeep`.

Lokalt motsvarar det:

```bash
echo '{}' > data/seen.json
rm -f data/senaste_korning.json data/serpapi_usage.json digests/*.md
git commit -am "Börja om med tom data" && git push
```

## 4. Slå på Actions och Issues

1. Gå till fliken **Actions** i ditt repo. I en fork står det att workflows är avstängda: klicka
   **I understand my workflows, go ahead and enable them**.
2. Gå till **Settings → General → Features** och kryssa i **Issues** (avstängt i forkar från början).
   Det är där listan med jobb hamnar.
3. Se till att du får mejl om nya issues: klicka **Watch** uppe till höger på repot och välj
   *All Activity* (eller *Participating and @mentions*, bevakaren gör dig till ansvarig för varje issue).

Behörigheterna (läsa/skriva repot och skapa issues) står redan i workflow-filen. Du behöver inte
ändra något under *Settings → Actions*.

## 5. Fyll i din profil (config.yaml)

**Enklast, med webbsidan:**

1. Fork: slå på din egen webbsida under **Settings → Pages → Build and deployment → Deploy from a branch**,
   välj `main` och `/docs`, klicka **Save**. Efter någon minut finns den på
   `https://DITT-NAMN.github.io/sommarjobb-bevakare/`.
   Privat kopia: använd [originalets webbsida](https://sweecode.github.io/sommarjobb-bevakare/).
   Allt sker i din webbläsare, inget skickas någonstans.
2. Fyll i formuläret, skriv ditt repo i rutan *Ditt repo* och klicka **Kopiera**.
3. Öppna `config.yaml` i ditt repo, klicka på pennan, ersätt allt med det du kopierade och klicka
   **Commit changes**.

**Eller direkt i filen:** öppna `config.yaml` och ändra. Varje inställning är förklarad i filen, och
[README](README.md) beskriver hur filtrering och poäng fungerar. Det viktigaste:

| Inställning | Exempel |
|---|---|
| `profil.linje` | `industriell ekonomi`, `datateknik`, `teknisk fysik` … |
| `profil.arskurs` | `2` |
| `plats.orter` | `[Stockholm, Solna, Kista]` |
| `jobbtyper` | `[sommarjobb, internship]` |
| `kategorier` | `[ingenjör, tech, finans]` |
| `uppdatering.intervall` | `dagligen` (eller `varje_timme`, `vardagar`, `veckovis` …) |
| `greenhouse`, `smartrecruiters` … | företag vars egna karriärsidor ska bevakas, se README |

## 6. Lägg till secrets (valfritt)

Utan secrets fungerar bevakaren direkt: den söker i Arbetsförmedlingen och företagens karriärsidor
och skapar en issue. Secrets behövs bara för de extra funktionerna nedan.

Lägg till dem under **Settings → Secrets and variables → Actions → New repository secret**.
Secrets är krypterade och syns aldrig, inte ens för dig efteråt.

| Funktion | Slå på i config.yaml | Secrets |
|---|---|---|
| Listan som eget mejl | `utskick.epost: true` | `SMTP_USER` (din Gmail), `SMTP_PASSWORD` (app-lösenord), `MAIL_TO` (mottagare) |
| Discord eller Slack | `utskick.webhook: true` | `WEBHOOK_URL` |
| LinkedIn via dina jobbaviseringar | `kallor.linkedin.mejl.pa: true` | `IMAP_USER` (din Gmail), `IMAP_PASSWORD` (app-lösenord) |
| Google Jobs | `kallor.google_jobs.pa: true` | `SERPAPI_KEY` |

**Gmail app-lösenord:** slå på tvåstegsverifiering på ditt Google-konto och skapa sedan ett
app-lösenord på <https://myaccount.google.com/apppasswords>. Använd det, aldrig ditt vanliga lösenord.
Samma app-lösenord kan användas för både `SMTP_PASSWORD` och `IMAP_PASSWORD`.

**LinkedIn-aviseringar:** sök på LinkedIn (t.ex. *summer internship*, Stockholm), slå på
*Jobbavisering*, välj *Dagligen* och *E-post*. Bevakaren läser bara mejl från
`jobalerts-noreply@linkedin.com` och ändrar inget i din inkorg.

**SerpApi (Google Jobs):** skapa ett gratiskonto på <https://serpapi.com>, kopiera API-nyckeln.
Bevakaren gör högst `sokningar_per_dag` sökningar per dag och stannar vid `max_sokningar_per_manad`,
så det blir aldrig en kostnad. Läs gärna SerpApis villkor för gratisnivån.

**Discord:** i din server, *Server Settings → Integrations → Webhooks → New Webhook → Copy Webhook URL*.
**Slack:** skapa en *Incoming Webhook* på <https://api.slack.com/messaging/webhooks>.

> Lägg aldrig lösenord eller nycklar i `config.yaml`. Den filen syns för alla i ett publikt repo.

## 7. Provkör

1. Gå till **Actions → Bevaka sommarjobb → Run workflow → Run workflow**.
2. Vänta någon minut och klicka på körningen. Alla steg ska ha en grön bock.
3. Öppna fliken **Issues**. Hittade den något finns en ny issue med etiketten `sommarjobb`.
   Hittade den inget skapas ingen issue (sätt `utskick.skicka_tomma: true` om du vill få en ändå).
   Listan finns också i mappen `digests/`.

Första körningen visar de bästa träffarna och markerar allt annat som sett. Därefter får du bara nya
annonser, så ofta du valt i `uppdatering`.

## 8. Köra på din egen dator (valfritt)

Bra för att prova filtren innan du ändrar på GitHub. Kräver Python 3.10 eller nyare.

```bash
cd sommarjobb-bevakare
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .

sommarjobb-bevakare --dry-run      # visar vad som skulle skickas, sparar och skickar inget
sommarjobb-bevakare --alternativ   # listar linjer, kategorier och jobbtyper
```

Vill du prova mejl eller LinkedIn lokalt, sätt samma namn som miljövariabler först, t.ex.
`export IMAP_USER=... IMAP_PASSWORD=...`. Utan `--dry-run` sparar den `data/seen.json` på din dator.
Committa inte den om bevakaren också körs på GitHub, så blandas de inte ihop.

## 9. Hämta uppdateringar

Originalets egen bevakare sparar sina data i `data/` och `digests/` varje dag, så de filerna skiljer
sig nästan alltid från dina. Behåll alltid **dina** versioner av dem och av `config.yaml`.

- **Fork:** klicka **Sync fork → Update branch** på repots startsida. Säger GitHub att det finns
  konflikter, klicka **inte** *Discard commits* (då försvinner din profil). Gör som för en privat kopia
  nedan i stället.
- **Privat kopia** (eller fork med konflikter), i din lokala kopia:

  ```bash
  git pull upstream main
  # vid konflikt: behåll dina egna filer
  git checkout --ours config.yaml data/ digests/
  git add config.yaml data/ digests/
  git commit --no-edit
  git push
  ```

  Säger git att en fil *does not have our version* (du har tagit bort den), ta bort den igen med
  `git rm <filen>` innan `git commit`.

  I en fork lägger du först till originalet: `git remote add upstream https://github.com/SweeCode/sommarjobb-bevakare.git`.

## 10. Felsökning

| Problem | Lösning |
|---|---|
| Ingen issue skapas | Kolla att Issues är påslaget (steg 4). Står det *Inga nya annonser* i loggen fanns inget nytt. |
| Issues skapas men inget mejl från GitHub | Klicka **Watch → All Activity**, och kolla *Settings → Notifications* på ditt GitHub-konto. |
| Körningen är röd i Actions | Öppna steget *Sök och skicka*. Felet står där (t.ex. fel app-lösenord). Lösenord och nycklar visas aldrig. |
| `Issues är avstängt i repot` | Slå på Issues under *Settings → General → Features*. |
| `uppdatering.intervall ... finns inte` | Stavfel i `config.yaml`. Felmeddelandet listar giltiga värden. |
| LinkedIn: `AUTHENTICATIONFAILED` | Använd ett app-lösenord, inte ditt vanliga lösenord. IMAP måste vara på i Gmail (*Inställningar → Vidarebefordran och POP/IMAP*). |
| Google Jobs söker inte | Dagens eller månadens sökningar är slut, det står i loggen. Det är meningen. |
| Bevakaren slutade köra | GitHub stänger av schemalagda körningar i repon utan aktivitet på 60 dagar. Klicka *Enable workflow* under Actions. |
| För få jobb | Lägg till orter, kategorier eller `extra_sokord`, eller prova `bred_sokning: true`. Lägg till företag du gillar under `greenhouse`, `smartrecruiters` m.fl. |
| För många irrelevanta jobb | Lägg till ord i `uteslut_ord`, eller ta bort kategorier. |

Hittar du ett fel? Skapa en issue i [originalrepot](https://github.com/SweeCode/sommarjobb-bevakare/issues).
