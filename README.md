# Persoonlijke nieuwsdigest

Om de dag om 07:00 (Amsterdamse tijd) een rustige nieuwsmail over de afgelopen twee
dagen: grotere verhalen, onderzoek en achtergrond in plaats van een nieuwsticker. Volledig geautomatiseerd met
GitHub Actions, de Claude API en Resend.

## Hoe het werkt

```
RSS-feeds ──> verzamelen ──> ontdubbelen ──> scoren ──> samenstellen ──> mail
(config/      (laatste 48u)  (zelfde verhaal  (Claude Haiku:  (Claude Sonnet:   (Resend,
 sources.yaml)                = één groep;     elke kop 0-10   8-14 items,       om 07:00)
                              al verstuurd     t.o.v. je       Nederlands,
                              = weg)           profiel)        met bronnen)
```

| Bestand | Wat het doet |
|---|---|
| `config/profile.md` | Jouw interesseprofiel en regels. Gaat letterlijk naar de AI. |
| `config/sources.yaml` | De lijst met feeds (naam, URL, categorie, betaalmuur ja/nee). |
| `config/settings.yaml` | Modelnamen, limieten, tijdvenster, e-mailadres, verzendritme en -tijd. |
| `newsdigest/collect.py` | Stap 1: feeds ophalen (een kapotte feed wordt overgeslagen). |
| `newsdigest/dedupe.py` | Stap 2: dubbele verhalen groeperen, al verstuurde verhalen weghalen. |
| `newsdigest/scoring.py` | Stap 3: goedkoop model scoort elke kop. |
| `newsdigest/compose.py` | Stap 4: sterker model schrijft de digest (mag een paar artikelen volledig lezen). |
| `newsdigest/render.py` | HTML-mail en platte-tekstversie. |
| `newsdigest/mailer.py` | Stap 5: versturen via Resend (of SMTP). |
| `newsdigest/state.py` | Onthoudt wat je al kreeg, in `state/state.json`. |
| `.github/workflows/digest.yml` | Het schema (draait dagelijks, het script beslist of er verstuurd wordt). |
| `.github/workflows/check-feeds.yml` | Controleert of alle feeds nog werken. |

**Kosten.** Het scoren van ~300 koppen met Claude Haiku kost minder dan een cent. Het
samenstellen met Claude Sonnet kost naar schatting 10 à 20 cent per digest (twee dagen aan
kandidaten, met artikeltekst), en er gaan ongeveer 15 digests per maand uit, dus **ongeveer €2-3 per maand**. Wil je betere teksten, zet dan in `settings.yaml` `compose: claude-opus-5-5`
(ongeveer twee keer zo duur). Harde limieten per run staan onder `limits:`.

---

## Stappenplan

### 1. Anthropic API-sleutel (alleen voor lokaal draaien)

*Voor de GitHub-workflow is dit niet meer nodig, zie "Anthropic zonder API-sleutel" bij stap 3.*

1. Ga naar <https://platform.claude.com> en maak een account aan (of log in).
2. **Billing**: koop een klein tegoed, bijvoorbeeld $5.
3. **Limits** (Settings → Limits): stel een **maandelijkse bestedingslimiet** in, bijvoorbeeld
   $10. Dan kan het nooit uit de hand lopen.
4. **API Keys** → *Create Key*, naam bijvoorbeeld `newsdigest`. Kopieer de sleutel
   (begint met `sk-ant-`); je ziet hem maar één keer.

### 2. E-mail via Resend

Resend is gratis tot 3.000 mails per maand en heeft geen wachtwoorden of 2FA-gedoe.

1. Maak een account op <https://resend.com> **met het adres waarop je de digest wilt
   ontvangen** (niek@blikslager.com). Zonder eigen domein mag Resend namelijk alleen naar
   dat adres mailen, vanaf `onboarding@resend.dev`. Voor één persoon is dat precies genoeg.
2. **API Keys** → *Create API Key* (rechten: *Sending access*). Kopieer de sleutel (`re_...`).
3. *Optioneel, later:* onder **Domains** `blikslager.com` verifiëren (een paar DNS-records),
   dan kun je in `settings.yaml` een eigen afzender zetten, zoals `digest@blikslager.com`.
   Dat helpt ook tegen de spammap.

<details><summary>Alternatief: Gmail met app-wachtwoord</summary>

1. Zet tweestapsverificatie aan op je Google-account.
2. Maak een app-wachtwoord: <https://myaccount.google.com/apppasswords>.
3. Zet in `config/settings.yaml` `provider: smtp`.
4. Voeg bij stap 3 de secrets `SMTP_USER` (je Gmail-adres) en `SMTP_PASSWORD` (het
   app-wachtwoord) toe in plaats van `RESEND_API_KEY`.
</details>

### 3. GitHub Secrets toevoegen

In deze repository: **Settings → Secrets and variables → Actions → New repository secret**.

| Naam | Waarde |
|---|---|
| ~~`ANTHROPIC_API_KEY`~~ | **niet meer nodig en niet meer instellen**: zie "Anthropic zonder API-sleutel" hieronder |
| `RESEND_API_KEY` | de sleutel uit stap 2 |
| `DIGEST_TO` | *optioneel*: ontvangstadres. Overschrijft `settings.yaml`, handig omdat deze repo openbaar is. |

Sleutels komen nooit in de code of in de repository.

#### Anthropic zonder API-sleutel (workload identity federation)

De workflow gebruikt geen API-sleutel meer, dus er is niets dat verloopt. Bij elke run vraagt
GitHub een kortlevend identiteitstoken aan (`permissions: id-token: write`), dat de Anthropic
SDK omwisselt voor een toegangstoken. Dat is ingesteld in de Anthropic Console
(*Federation* → regel voor `NiekBlikslager/newsdigest`, branch `refs/heads/main`, serviceaccount
`newsdigest`). De niet-geheime ID's staan in `.github/workflows/digest.yml`.

- **Zet nooit `ANTHROPIC_API_KEY` terug in de workflow of als secret**: een API-sleutel gaat
  voor op de federatie en een verlopen sleutel laat de digest dan mislukken.
- De regel geldt alleen voor runs vanaf `main`. Een dry-run vanaf een andere branch krijgt
  geen toegang; merge eerst.
- Lokaal draaien kan nog steeds met `ANTHROPIC_API_KEY` of `ant auth login`.

### 4. Testen en activeren

1. Ga naar het tabblad **Actions**. Klik zo nodig op *I understand my workflows, go ahead
   and enable them*.
2. Kies **Digest (every other day)** → **Run workflow** → mode **dry-run** → *Run workflow*.
   Na 1-3 minuten staat onderaan de run, onder *Artifacts*, `digest-preview`. Download het
   zip-bestand en open `digest.html` in je browser. Er wordt niets gemaild.
3. Tevreden? Draai hem nog een keer met mode **test**: je krijgt één echte mail met
   `[TEST]` in het onderwerp.
   *Gratis alternatief:* een dry-run bewaart ook `digest.json`. Zet dat bestand in de map
   `samples/` van de repo en kies mode **send-saved** met dat pad: dan wordt precies die
   digest gemaild, zonder nieuwe Claude-kosten. Handig om alleen de opmaak te testen.
4. Klaar. Vanaf nu draait het schema vanzelf, om de dag.

Werkt het opslaan van de status niet (fout bij *Save state*)? Zet dan onder
**Settings → Actions → General → Workflow permissions** *Read and write permissions* aan.

### Om de dag: hoe het script beslist

De workflow draait **elke dag**; het script beslist zelf of vandaag een verzenddag is. Het
telt het aantal dagen sinds een vaste startdatum (`schedule.anchor_date` in
`config/settings.yaml`, nu 16 december 2026) en verstuurt alleen als dat aantal even is.

Waarom zo, en niet anders:

- Een cron als `*/2` op de dag van de maand geeft bij de overgang van een maand met 31
  dagen twee digests achter elkaar (de 31e en de 1e). Tellen vanaf een vaste datum loopt
  gewoon door over maand- en jaargrenzen.
- De datum van de laatste digest in `state/state.json` bijhouden en pas na 2 dagen weer
  versturen klinkt ook goed, maar dan verschuift het ritme: valt een digest uit, dan komt
  hij een dag later en zit je voortaan op de andere dagen. Mislukt het terugschrijven van
  de status, dan krijg je twee dagen achter elkaar een mail. De vaste telling hangt van
  niets af en weet altijd welke dagen verzenddagen zijn.
- De status wordt nog wel gebruikt als extra rem: op één dag nooit twee keer versturen.

Wil je het ritme een dag opschuiven? Zet `anchor_date` een dag later of eerder.

Elke digest bekijkt de **afgelopen 48 uur** en selecteert over die twee dagen samen: een
verhaal dat zich in die twee dagen ontwikkeld heeft, wordt één item met de stand van nu.
De onderwerpregel noemt de twee dagen, bijvoorbeeld *Je digest, 14 en 15 december*.

### Over het tijdstip

GitHub rekent in UTC en kent geen zomer- of wintertijd, en **slaat geplande runs soms
helemaal over**. Daarom start de workflow elk half uur tussen 04:40 en 07:10 UTC. Het
script kijkt zelf hoe laat het in Amsterdam is:

- geen verzenddag → overslaan;
- vóór 06:35 → overslaan (in de wintertijd zijn de eerste runs een uur te vroeg);
- vanaf 06:35 → digest maken (een paar minuten) en **om 07:00 versturen**. Is hij later
  klaar, dan gaat hij meteen weg. Valt die run uit, dan pakt een volgende run het een
  half uur later op;
- al verstuurd vandaag → overslaan (geen dubbele mails);
- na 10:00 → niet meer versturen.

Een overgeslagen run kost alleen een paar seconden gratis GitHub-tijd. Is er op een
verzenddag toch niets gekomen? Start dan *Digest (every other day)* met mode **now**: dat
stuurt de echte digest van vandaag (alleen op een verzenddag, en niet nog een keer als hij
al verstuurd is). Valt een verzenddag helemaal uit, dan komt de volgende digest gewoon
twee dagen later; het ritme verschuift niet.

**Let op:** GitHub zet geplande workflows uit als een openbare repo 60 dagen geen activiteit
heeft. Omdat het script om de dag `state/state.json` terugschrijft, gebeurt dat hier niet.

### Betrouwbaar op tijd: externe wekker (aanbevolen)

De ingebouwde planner van GitHub is onbetrouwbaar: geplande runs komen soms uren te laat
of helemaal niet. Daarom start een gratis externe dienst de workflow elke ochtend precies
op tijd. De wekker mag gewoon elke dag afgaan: op dagen zonder digest stopt het script na
een paar seconden. De GitHub-schema's blijven als reserve staan.

**a. Token aanmaken bij GitHub** (alleen recht om workflows in deze repo te starten)

1. GitHub → je profielfoto → **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token**.
2. Naam: `newsdigest-wekker`. Expiration: zo lang mogelijk (zet een herinnering in je agenda).
3. Repository access: **Only select repositories** → `newsdigest`.
4. Permissions → Repository permissions → **Actions: Read and write**. Verder niets.
5. *Generate token* en kopieer hem (`github_pat_...`).

Met dit token kan iemand alleen workflows in deze repo starten of stoppen. Je secrets
kan hij niet lezen.

**b. Wekker instellen op <https://cron-job.org>** (gratis account)

1. *Create cronjob*.
2. URL: `https://api.github.com/repos/NiekBlikslager/newsdigest/actions/workflows/digest.yml/dispatches`
3. Execution schedule: elke dag om **06:40**, tijdzone **Europe/Amsterdam** (cron-job.org
   regelt zomer- en wintertijd zelf).
4. Tabblad *Advanced*:
   - Request method: **POST**
   - Headers:
     - `Authorization` = `Bearer github_pat_...` (je token)
     - `Accept` = `application/vnd.github+json`
     - `Content-Type` = `application/json`
   - Request body: `{"ref":"main","inputs":{"mode":"now"}}`
5. Opslaan en eventueel *Test run*: GitHub antwoordt met status **204** als het gelukt is.
   Let op: een test run verstuurt echt de digest van vandaag (als die nog niet verstuurd is).

Mode `now` maakt de digest direct, verstuurt hem om 07:00 en slaat over op dagen zonder
digest of als hij die dag al verstuurd is, dus de wekker en de reserve-runs van GitHub
zitten elkaar niet in de weg.

### Als er iets misgaat

- Een feed die faalt, wordt overgeslagen en onderaan de mail genoemd.
- Faalt de hele run, dan krijg je een korte foutmail.
- Is er in twee dagen echt niets relevants, dan krijg je een heel korte mail met die mededeling.
- Faalt meer dan de helft van de feeds, dan wordt dat als fout behandeld.

---

## Aanpassen

**Profiel.** Bewerk `config/profile.md` (kan direct op github.com met het potloodje). De
wijziging geldt vanaf de volgende run.

**Bronnen.** Bewerk `config/sources.yaml`. Na het opslaan draait vanzelf de workflow
**Check feeds**, die laat zien welke feeds werken. Losse URL's uitproberen kan via
*Actions → Check feeds → Run workflow* en de URL's in het veld te plakken.

**Instellingen.** In `config/settings.yaml`: modelnamen (actuele namen:
<https://docs.claude.com/en/docs/about-claude/models/overview>), aantal koppen en items,
minimale score, tijdvenster, verzendritme (`every_days`, `anchor_date`) en verzendtijd
(`send_at`).

**Lokaal draaien** (optioneel, Python 3.10+):

```bash
pip install -r requirements.txt
```

```bash
python -m newsdigest --collect-only
```

```bash
ANTHROPIC_API_KEY=sk-ant-... python -m newsdigest --dry-run
```

`--collect-only` haalt alleen feeds op en toont de gegroepeerde verhalen (geen API-sleutel
nodig). `--dry-run` maakt de volledige digest in `output/digest.html` zonder te mailen.
`--test` stuurt één echte testmail. `--send-saved output/digest.json` mailt een bewaarde
digest opnieuw, zonder API-kosten.

## Later uitbreiden: feedback

Nog niet gebouwd, wel voorbereid: elk verhaal heeft een vaste `id`, en `state/state.json`
bewaart per dag welke items (met hun ids) in de digest stonden. Een volgende stap kan zijn:
per item een 👍/👎-link in de mail die (bijvoorbeeld via een GitHub-issue of een klein
formulier) de id terugstuurt, en die voorkeuren als extra context aan `scoring.py` meegeven.
