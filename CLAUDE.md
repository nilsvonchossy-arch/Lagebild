# Lagebild – tägliches News-Update als TikTok-Ersatz

## Ziel
Ein persönliches tägliches News-Update als Ersatz für Nachrichtenclips auf TikTok: animierter Globus, Sprecherstimmen, Untertitel und frei wählbare Themen. Läuft vor allem auf dem iPad. Vorbild für den Stil sind zwei TikTok-Accounts (Conflictly und Netwatch Global), siehe `docs/stilanalyse.md`.

## Arbeitsweise
- Auf Deutsch kommunizieren, knapp und direkt. Fehler offen benennen.
- Meldungen dürfen nur Fakten aus der verlinkten Quelle enthalten. Nichts dazuerfinden und keine eigene Interpretation als Fakt ausgeben. Jede Meldung braucht Quelle, URL und Datum.
- Nur den Stil der Vorbilder übernehmen, nicht ihre Inhalte und nicht ihr Militär-Drama. Keine Videoclips aus unklarer Quelle.

## Stand
Aus dem Prototyp (`docs/prototyp.html`, eine Datei aus dem Claude-Chat) ist eine richtige App geworden. Seit Runde 2 (28.10.2026) läuft jede Folge als Gespräch dreier Stimmen nach dem Vorbild Conflictly, siehe `docs/video-analyse-conflictly.md` (Abschnitte 4, 5, 9, 10) und `docs/drehbuch-beispiel.md`.
- **App:** Vite + TypeScript ohne Framework, Module in `src/`: `player.ts` (Ablauf nach Audio-Zeit), `audio.ts` (Audiodatei der Folge, Systemstimme als Rückfall, Bass-Teppich ohne Datei), `globe.ts` (Kamerafahrt, Hervorhebung, Pins, weitere Orte, Linien), `earth.ts` (Satellitenbild per WebGL), `card.ts` (Karte, Details, Kursverlauf), `viz.ts` (Einblendungen), `icons.ts` (Symbole), `fx.ts` (Untertitel-Blöcke, Hochzählen), `topics.ts` (Themen-Editor), `github.ts`, `main.ts`. Gemeinsame Regeln für App und Pipeline in `src/shared/script.ts` (Pausen, Untertitel-Blöcke, Bild-Beats, Abschlussformeln) und `src/shared/symbols.ts`.
- **Ablauf einer Folge:** Im Ton „Assistent“ (Voreinstellung) begrüßt LEITUNG zuerst mit Wochentag, Datum und auf Wunsch Namen und nennt die drei wichtigsten Schlagworte; der Globus zeigt dabei die Übersicht. In den anderen Tönen kein Grußtext. Datum und „Folge N“ zusätzlich als Grafik. Erster Satz nach der Begrüßung = Kernaussage des Aufmachers. Die Kamera fliegt während der Frage von LEITUNG, die Karte erscheint mit der Antwort, Zahl und weitere Orte erscheinen beim Wort (Wortzeitmarken). Untertitel als Blöcke mit 6–10 Wörtern. Einblendungen erscheinen beim Wort, eine zugleich: Vergleich als Balken, Termin als Uhr oder Kalenderblatt, Archivbild mit Urheber und Lizenz; eine Meldung ohne solche Einblendung zeigt kurz ihr Symbol. Hochkant oben über dem Globus, quer in der rechten Spalte. Karte im Ablauf nur Flagge, Ort, eine Zeile; „Kurz gesagt“, Zahl und Quelle per Tippen auf die Karte und auf dem Endbildschirm. Am Ende Zusammenfassung mit drei Schlagworten und feste Abschlussformel.
- **Globus:** NASA Blue Marble (Dez. 2004), Black Marble 2016 (Stadtlichter) und Wolken in `public/earth/`, gemeinfrei, geladen mit dem Workflow „Texturen“. Darüber dünne Grenzen aus `world-atlas` (110m, 50m bei engem Ausschnitt). Ohne WebGL der alte Vektor-Globus.
- **PWA:** Manifest, Icon, Service Worker; offline nutzbar. Mit Audiodatei läuft die Folge bei gesperrtem iPad weiter (Sperrbildschirm-Steuerung über Media Session).
- **Themen:** `config/themen.json` (Version 2), bearbeitbar in der App. Gespeichert wird per GitHub-API mit einem Fine-grained Token, der nur auf dem iPad liegt.
- **Pipeline:** `pipeline/run.ts`, gestartet von `.github/workflows/update.yml` (ab 5:45 Uhr Berlin, eine 8-Minuten-Folge mit VoxCPM2 ab 4:45; Wiederholungen bis 8:45). Schritte: `sources.ts` (RSS + GDELT) → `editorial.ts` (Auswahl, Einzelfakten, Faktencheck je Fakt) → `plan.ts` (Format, Zeit, Route, ohne KI) → `bilder.ts` (Archivbilder, nur für eingeplante Meldungen) → `drehbuch.ts` (Dialog mit Claude, danach Prüfung jeder Zeile; einfache Fassung aus den Fakten als Rückfall) → `assemble.ts` (Märkte, Zusammenfassung, Abschlussformel) → Stimme: `tts-voxcpm.ts` + `stimme_voxcpm.py` (VoxCPM2, Voreinstellung) oder `tts.ts` (Azure) → `mix.ts` (Pausen, Lautheit, Musikbett, MP3 mit und ohne Musik) → `store.ts`. Einstellungen in `config/pipeline.json`.
- **Look:** „persönlicher Assistent“, clean und warm: abgerundete Glasflächen, eine Schrift (SF Pro auf Apple-Geräten, sonst Inter), normale Groß- und Kleinschreibung, warme Akzentfarbe (Korall), Rollen als kleine Namensschilder („Lagebild“, „Lage“, „Einordnung“), Startbildschirm als Karte mit Symbol je Meldung, Einstellungen als gruppierte Listen. Keine Sci-Fi-Versalien, kein Glitch, kein Entschlüsseln.
- **Querformat:** Ab 900 px Breite (iPad quer) steht der Globus links, Untertitel, Karte und Steuerung rechts.
- **Recherche:** 59 RSS-Feeds (`config/quellen.json`). Suchbegriffe aller Themen wirken auch auf alle Feed-Artikel. GDELT nur für Themen mit zu wenig Treffern.
- **Marktdaten:** `pipeline/markets.ts` holt Kurse (Yahoo Finance, ein Monat für den Kursverlauf) und baut die gesprochenen Sätze ohne KI aus den Zahlen; eigener Block vor der Zusammenfassung.
- **Einblendungen:** Claude liefert beim Faktenziehen Vergleichswerte, Termin, Symbol und bis zu zwei Bildmotive. Vergleich und Termin bewertet der Faktencheck mit; zusätzlich nimmt der Code sie nur, wenn jeder Wert (und seine Beschriftung) wörtlich in einem geprüften Fakt steht. Archivbilder: Wikidata-Eintrag, dessen deutscher oder englischer Hauptname genau dem Motiv entspricht (keine Aliase), Bild aus P18, nur freie Lizenzen (CC0, CC BY, CC BY-SA, gemeinfrei) mit Urheber; gespeichert in `bilder/<Datum>/` im Branch `daten`, nach 14 Tagen gelöscht. Beschriftung immer „Archivbild“. Demo-Bilder holt der Workflow „Archivbilder (Demo)“ (Motive in `scripts/demo-motive.json`).
- **Daten:** Branch `daten` mit `JJJJ-MM-TT.json`, `index.json`, `audio/` und `bilder/` (je 14 Tage) und `logs/` (Kosten, verworfene Meldungen, Prüfprotokoll von Faktencheck und Drehbuch). Der Branch wird bei jedem Lauf als einzelner Commit neu geschrieben. Ohne Daten zeigt die App die Demo-Folge `public/demo/2026-10-27.json`; vertonte Demo-Audios gehören nach `public/demo/audio/` mit Prüfsumme im Dateinamen, weil der Offline-Cache Audiodateien nie neu lädt.
- **Stimme VoxCPM2:** offenes Modell (Apache-2.0) auf der CPU des GitHub-Servers, drei Referenzstimmen in `config/stimmen/voxcpm2/` (seit 7.12., Stimmtest-Variante „echt“: LEITUNG aus Thorsten-Voice von Thorsten Müller, CC0, drei Sätze aus dem Teil „Emotional“; LAGE und EINORDNUNG mit Voice Design entworfen, frei erzählte Probe; Texte in `config/pipeline.json`; die alten Stimmen „ruhig“ liegen in der Git-Geschichte vor Commit 899dc7c), geklont für jede Zeile. Gedächtnis (`voxcpm2.memory`, Voreinstellung „voll“): Jede Zeile knüpft an die vorige saubere Zeile derselben Stimme im selben Thema an, statt bei der Stimmprobe neu zu beginnen; der letzte Versuch einer Zeile läuft ohne Gedächtnis, falls die Anknüpfung selbst stört. Sprechtext aus `src/shared/sprechtext.ts` (Zahlen, Datum, Uhrzeit, Jahre, Abkürzungen ausgeschrieben). Whisper prüft jede Zeile; bei Abweichung bis zu drei Versuche. Fehlt eine Verneinung oder kommt ein zusätzlicher Satzteil dazu, gibt es für den Tag keine Audiodatei (Systemstimme). Wortzeiten für die Untertitel aus Whisper. Umgebung: `.github/actions/stimme`; Messlauf: Workflow „Demo vertonen“ (`run.ts --vertonen`). Wahl VoxCPM2/Azure im Themen-Editor (`episode.voice`). Zwei Modi (`voxcpm2.mode`): „fortsetzung“ (Voreinstellung, seit 6.11. wieder: setzt die Stimmprobe fort, Klang am genauesten, Ausdruck so ruhig wie die Probe) und „steuerbar“ (nur Klangfarbe geklont, Ausdruck je Zeile aus `mood`; am 29.10. gehört, Faktor 15 statt 17, Ergebnis im Branch `folge-2026-10-29-steuerbar`). Mischung (`pipeline/mix.ts`): Atem und Ausklang am Rand jeder Zeile bleiben (Schwelle −50 dB, vorn 40 ms, hinten 120 ms, weiche Blenden), leiser Raumklang statt digitaler Stille, Musikbett −37 dBFS, MP3 mit 96 kbit/s. Tageslauf und Demo-Folge (seit 5.12.) nutzen beides.
- **Offene Stimmen im Test:** Workflow „Stimmtest“ vertont den Dialog aus 10.4 mit Modellen aus VoiceStudio auf der CPU: VoxCPM2 (Apache-2.0, Stimmen aus Beschreibung, auch ruhigere Variante), Supertonic-3 (OpenRAIL-M, fertige Sprecher, schnell), OmniVoice (Gewichte nur nichtkommerziell, CC-BY-NC). Ergebnis in den Branches `stimmtest-<modell>`; Workflow „Stimmprüfung“ lässt Whisper mitschreiben und vergleicht mit dem Sprechtext. Stimmtest „natürlich“ (4.12., Branch `stimmtest-natuerlich`): Varianten in `config/stimmen/varianten.json` (fluss = an vorige Zeile anknüpfen, ausdruck = Stimmungsproben, neu = alle Stimmen neu entworfen, echt = LEITUNG Thorsten-Voice), vertont mit „Demo vertonen“ und Eingabe `variante`, Ergebnisse in `stimmtest-ergebnis-<variante>`. Gewählt: echt.
- **Vorschau ohne Konten:** private claude.ai-Seite https://claude.ai/artifact/1f8cZC4BGbMBqFDg1Lq8XG mit der Demo-Folge (ohne Service Worker, Themen-Editor speichert nicht). Neu bauen mit `npm run vorschau`, dann `vorschau/lagebild.html` mit den Dateien aus `vorschau/files.json` an dieselbe Adresse veröffentlichen.
- **Befehle:** `npm run dev`, `npm run build`, `npm test`, `npm run test:engine` (Ablauf der VoxCPM2-Engine mit Attrappen, braucht nur numpy), `npm run typecheck`, `npm run update`, `npm run check-feeds`, `npm run vorschau`.

## Rollen, Formate, Gewichtung
- **Rollen:** LEITUNG fragt und leitet über (höchstens 6 Wörter, keine Tatsachen; spricht Zusammenfassung und Abschlussformel). LAGE berichtet, was passiert ist. EINORDNUNG bringt Zuschreibungen, Vorbehalte und Zusammenhang aus der Quelle und schließt meist ein Thema.
- **Faktenregel im Dialog:** Jede LAGE- und EINORDNUNG-Zeile nennt die IDs der geprüften Fakten (A1, A2 …), auf denen sie beruht, und wird nach dem Schreiben noch einmal dagegen geprüft. Fragen, Reaktionen und Überleitungen enthalten keine Tatsachen. Zusammenfassung aus den geprüften Schlagworten (`short`).
- **Briefing statt Schlagzeile:** Jede Meldung wie ein Lagebriefing für eine Regierungschefin, so knapp wie möglich: Kern → Problem (worum es eigentlich geht) → Positionen und Größenordnung → Ausblick (nächster Schritt) → offener Punkt. Fakten-Arten dafür: kern, problem, ausblick, zahl, vorbehalt u. a.; LEITUNG fragt gezielt („Wo liegt das Problem?“, „Wie geht's weiter?“). Höchstens zwei Zahlen pro Meldung im Ton.
- **Formate:** Aufmacher 30–45 s (einer pro Folge, mit Vertiefungsfrage), Meldung 15–25 s, Kurz notiert 5–10 s im Block nach „Was noch?“/„Und sonst?“. „Tiefe braucht Stoff“: Hat die Quelle wenig Fakten, wird die Meldung kürzer.
- **Gewichtung pro Thema:** Aus / Kurz / Normal / Mehr (intern aus, kurz, normal, ausfuehrlich). Format = Relevanz (1–5) + Gewichtung. Gesamtlänge 3, 5 oder 8 Minuten; der Plan verteilt die Zeit danach und lässt überzählige Meldungen weg.
- **Reihenfolge:** Aufmacher zuerst, dann eine Route ohne Sprünge über den Globus (wichtige Meldungen dürfen etwas weiter weg liegen), „Kurz notiert“ am Ende, dann Märkte.
- **Pausen** (`pauseBefore` in `src/shared/script.ts`, Stille zwischen den Aufnahmen, die selbst etwa 0,15 s Atem und Ausklang enthalten): Antwort auf Frage 0,14 s, Sprecherwechsel 0,3 s, nach „Ja, …“, „Genau.“, „Oha.“ oder einem Ausruf schneller (0,06 bzw. 0,16 s), bei ernster oder nachdenklicher Stimmung 0,08 s länger, gleiche Stimme nach Satzende 0,24 s, im laufenden Satz ohne Lücke, Themenwechsel 0,75 s, vor der Zusammenfassung 0,9 s; dazu eine kleine feste Schwankung aus dem Text. Die Systemstimme bekommt je Pause 0,15 s dazu.
- **Ton:** Assistent (Voreinstellung: LEITUNG ist „Lagebild“, ein persönlicher Assistent wie Jarvis ohne „Sir“, duzt, spricht in Ich-Form, warm und ruhig; Begrüßung und Vorschau statt Zusammenfassung; Abschluss „Das war's für heute[, Name]. Ich halt dich auf dem Laufenden.“ / „Bis morgen!“), Lagezentrum (knapp, Abschluss „Das ist die Lage.“ / „Wir bleiben dran.“) oder Podcast (lockerer, Abschluss „Das war es für heute.“ / „Bis morgen!“). Einstellbar im Themen-Editor, dort auch die Anrede (`episode.name`). Persönlich heißt Anrede und Ton, nicht Inhalt: keine Wertungen der Nachrichten, keine Vermutungen über den Zuhörer, bei ernsten Themen kein Augenzwinkern.
- **Gefühl:** Das Gespräch soll lebendig klingen. LEITUNG reagiert (Staunen „Oha.“, „Moment – so viele?“, Neugier „Und warum?“, Anteilnahme „Oh je.“), LAGE und EINORDNUNG gehen auf Fragen ein („Ja, wirklich:“). Keine Parteinahme, bei Toten, Krieg, Katastrophen nur Anteilnahme. Jede Zeile hat eine Stimmung (`mood`: neutral, neugierig, ueberrascht, warm, ernst, nachdenklich, heiter); im Stimm-Modus „steuerbar“ wird daraus eine Anweisung an VoxCPM2 (`config/pipeline.json`, `voxcpm2.moods`).

## Entscheidungen (27.10.2026)
- **Hosting:** Repo öffentlich, GitHub Pages, Deploy per GitHub Actions. Als PWA auf dem iPad-Homescreen.
- **Claude-Modell:** Erst Opus 5.5, Sonnet 5.5 und Haiku 5.5 auf denselben Artikeln vergleichen, dann fällt die Entscheidung. (Am 28.10. ohne Vergleich entschieden: Haiku 5.5, siehe unten.)
- **Uhrzeit:** Update um 8:00 Uhr fertig (Europe/Berlin).
- **Themen:** 5 Kategorien: Geopolitik & Sicherheit (USA-Politik, Nahost, Russland/Ukraine & NATO, China & Taiwan), Deutschland, Wirtschaft & Märkte (Wirtschaft, Marktanalyse), KI & Technologie (KI-Neuentwicklungen, KI & Arbeit, KI-Risiken & Regulierung, Cybersicherheit), Wissenschaft & Klima. Jede Meldung bekommt eine Relevanz 1–5. Eigene Themen lassen sich im Interface hinzufügen; sie steuern die Recherche.
- **Quellen:** deutsche und internationale Medien gemischt, nur frei lesbare Artikel (der Faktencheck braucht den Volltext).

## Entscheidungen (28.10.2026)
- **Gesprächsform:** drei Stimmen und Drehbuch nach `docs/video-analyse-conflictly.md`, ohne „Sir“, ohne Militärjargon, ohne Clips.
- **Stimme:** vorerst die Gratis-Stimmen von Azure (F0): LEITUNG Conrad, LAGE Seraphina (multilingual), EINORDNUNG Florian (multilingual), Feinheiten in `config/pipeline.json`. Später eventuell eine bessere bezahlte Stimme (ElevenLabs etwa 8–20 $/Monat, Azure HD etwa 2–6 $, Gemini TTS etwa 1–3 $). Offene Modelle aus VoiceStudio werden kostenlos getestet.
- **Ton:** Lagezentrum als Voreinstellung, Podcast umschaltbar. (Später am 28.10. geändert: Ton „Assistent“ mit Begrüßung als Voreinstellung, siehe oben.)
- **Gesamtlänge:** Voreinstellung 3 Minuten.
- **Daumen hoch/runter:** nur Vorschlag, noch nicht gebaut (Knöpfe auf dem Endbildschirm, Hinweis für die Auswahl, nie Filter für Fakten).
- **Einblendungen:** Grafiken aus geprüften Fakten (Vergleich, Termin, Kursverlauf, Symbol) und Archivbilder aus Wikimedia Commons (a + b). Keine Aufnahmen vom Ereignis selbst (Rechte bei Agenturen und Verlagen).
- **Stimme (Nachtrag):** Nach dem Hörvergleich ist VoxCPM2 „ruhig“ die Stimme (vorher Azure, dann OmniVoice erwogen). Azure bleibt im Themen-Editor wählbar.
- **Hosting (Nachtrag):** Repo seit 28.10. öffentlich (kostenlose Server mit 4 Kernen und 16 GB für die Stimme), GitHub Pages mit Source „GitHub Actions“ eingeschaltet. Persönliche Formulierungen in der Doku sind neutral gehalten; eine Anrede im Themen-Editor wäre öffentlich sichtbar.
- **Claude-Modell (Nachtrag):** Haiku 5.5 mit Effort „high“ für alle Schritte (`config/pipeline.json`). Geschätzt etwa 5–10 Cent pro Tag statt etwa 2 $ mit Opus 5.5. Kein serverseitiger Fallback bei Ablehnungen: Die Meldung fällt dann weg. Wird der Faktencheck zu lasch, als Erstes nur Faktenziehen und Faktencheck auf Sonnet 5.5 oder Opus 5.5 stellen.
- **Weiter offen:** Budget-Grenze in der Anthropic-Console.

## Nächste Schritte
1. Claude-Schlüssel als Secret eintragen (`docs/einrichtung.md`, Schritte 2 und 4), erster echter Lauf mit Haiku, Drehbuch und VoxCPM2 („steuerbar“); Prüfprotokoll in `logs/` auf verworfene oder korrigierte Fakten ansehen.
2. Rechenzeit der Stimme im echten Tageslauf beobachten. Richtwert aus dem Messlauf „Demo vertonen“: 97 s Sprache in 33 Minuten (Faktor 20). Wird es knapp: Vertonung auf mehrere parallele Jobs verteilen (öffentliche Server kostenlos, etwa Faktor 3–4 schneller).
3. Feinschliff nach dem ersten echten Lauf (Pausen, Lautstärke des Musikbetts, Globus-Look).

## Bekannte Probleme
- Claude- und Azure-Teil der Pipeline sind erst live getestet, wenn die Schlüssel eingetragen sind (`docs/einrichtung.md`). Bis dahin überspringt der tägliche Lauf das Update mit einer Warnung, und der Deploy überspringt sich, solange GitHub Pages aus ist.
- Times of Israel und AP sperren GitHub-Server (403), dafür Jerusalem Post. Feeds prüfen: Workflow „Tages-Update“ mit `check-feeds`, neue Adressen testen mit `probe`.
- Das Claude-SDK reicht Auswahlwerte (enum) nur als Beschreibung an das Modell weiter; Rollen, Fakten-Arten und Prüfergebnisse werden deshalb im Code normalisiert.
- Fehlt auch nur eine Zeile bei der Stimme, gibt es für den Tag keine Audiodatei; dann spricht die Systemstimme des Geräts (auch im Archiv nach 14 Tagen).
- VoxCPM2 rechnet auf der CPU etwa 20 Sekunden pro Sekunde Sprache (öffentlicher Server, float32; mit bfloat16 war es Faktor 48, weil die Server-CPU es nicht direkt kann): 3-Minuten-Folge knapp eine Stunde, 8 Minuten gut zwei Stunden. Nach 190 Minuten bricht die Stimme ab, die Folge kommt dann ohne Audiodatei. Speicher in float32 mit Whisper etwa 10 GB; auf privaten GitHub-Servern (7 GB) lagert es aus und die Rechenzeit schwankt stark.
- GitHub-Server für private Repos haben 2 Kerne und 7 GB Speicher; große Stimm-Modelle brauchen dort Auslagerungsspeicher.

## Datenschema (`src/shared/types.ts`, Version 2)
Ein Tag ist ein `Briefing`; Kategorien bringen ihre Farben mit, damit ältere Tage im Archiv gleich aussehen.
```js
{
  schema: 2, date: '2026-10-27', generated: '2026-10-27T07:12:00+01:00',
  episode: 1, tone: 'assistent',             // 'assistent' | 'lagezentrum' | 'podcast'
  categories: [{ id: 'geopolitik', name: 'Geopolitik & Sicherheit', color: '#ff7a3d' }],
  stories: [Story, …],                       // in Sendereihenfolge
  markets: { asOf, source, items: [{ id, name, value, dec, unit, changePct, date }] },   // optional
  script: [Line, …],                         // die ganze Folge als Dialog
  audio: { src: 'audio/2026-10-28/folge.mp3', voice: 'audio/2026-10-28/folge-stimme.mp3', dur: 182.4 },  // optional
  meta: { model, costUsd, script: 'claude' | 'einfach' }
}
// Line
{ role: 'LEITUNG' | 'LAGE' | 'EINORDNUNG', text: 'Untertitel', say: 'optional: abweichender Sprechtext',
  story: 'israel',                           // fehlt bei Zusammenfassung und Abschluss; 'maerkte' für Märkte
  kind: 'begruessung' | 'frage' | 'fakt' | 'zusammenfassung' | 'abschluss',   // Begrüßung ohne story
  facts: ['A1', 'A2'],                       // nur Faktzeilen
  mood: 'ueberrascht',                       // optional, Stimmung beim Sprechen (fehlt = neutral)
  audio: { at: 12.4, dur: 3.1, words: [[0.31, 0.12], …] } }   // Beginn in der Folge, [Sekunde, Anteil] am Wortende
// Story
{
  id: 'israel', category: 'geopolitik', topic: 'Nahost-Konflikt',
  relevance: 4,                              // 1–5, Einschätzung, kein Fakt
  format: 'aufmacher' | 'meldung' | 'kurz',
  country: 'ISR', label: 'ISRAEL', flag: '🇮🇱', lon: 35.21, lat: 31.77, zoom: 10,
  places: [{ label: 'Nordkorea', lon: 127.5, lat: 40.3, route: false }],   // optional, Pin beim Wort
  headline: '[Israel] wählt mit [Rekord]beteiligung',   // eine Zeile auf der Karte, [..] = Akzentfarbe
  brief: 'Kurz gesagt, 2–3 Sätze',
  figure: { value: 55.7, dec: 1, prefix: '', suffix: ' %', label: 'Wahlbeteiligung um 16 Uhr' },  // optional, erscheint beim Wort
  source: { name: 'Times of Israel', url: 'https://…', date: '2026-10-27' },
  short: 'Rekordbeteiligung in Israel',      // Schlagwort für die Zusammenfassung
  facts: [{ id: 'A1', text: 'Geprüfter Einzelfakt.' }, …],
  symbol: 'wahl',                            // optional, eines von SYMBOLS (types.ts)
  comparison: { label, unit: ' %', dec: 1, items: [{ label: '2022', value: 47.5 }, …], facts: ['A4'] },   // optional
  deadline: { time: '22:00', date: '2026-11-06', label, facts: ['A6'] },                                   // optional, time und/oder date
  images: [{ src: 'bilder/2026-10-28/ab12.jpg', w, h, motif: 'Gadi Eisenkot', match: 'Eisenkot', author, license, licenseUrl, page }]  // optional
}
// MarketItem bekommt optional series: [Schlusskurse der letzten Handelstage] für den Kursverlauf
```
