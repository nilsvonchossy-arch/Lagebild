// Stimme mit VoxCPM2 (offenes Modell): Sprechtext bauen (Zahlen und Abkürzungen ausgeschrieben),
// die Python-Engine pipeline/stimme_voxcpm.py aufrufen und ihre Zeilen als Clips an mix.ts geben.
// Die Engine prüft jede Zeile mit Whisper und erzeugt abweichende neu; Wortzeiten kommen aus Whisper.
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { endsSentence } from '../src/shared/script.ts';
import { sprechtext } from '../src/shared/sprechtext.ts';
import type { Line, Mood, Role } from '../src/shared/types.ts';
import { parseWav, type Clip } from './mix.ts';
import { wordMarks } from './tts.ts';
import { log } from './util.ts';

export interface VoxcpmConfig {
  /** Referenzstimme je Rolle: WAV und der Text, der darin gesprochen wird */
  voices: Record<Role, { ref: string; text: string }>;
  cfg: number;
  steps: number;
  attempts: number;
  whisper: string;
  seed?: number;
  /** Rechenformat auf der CPU; float32, weil die meisten Server-CPUs bfloat16 nur umgerechnet können */
  dtype?: 'float32' | 'bfloat16';
  /** Höchste Rechenzeit; danach fehlen die restlichen Zeilen und die Folge kommt ohne Audiodatei */
  maxMinutes?: number;
  /** fortsetzung: setzt die Stimmprobe fort (Klang am genauesten, Ausdruck wie in der Probe);
   *  steuerbar: klont nur die Klangfarbe, Ausdruck je Zeile über eine Anweisung aus "moods" */
  mode?: 'fortsetzung' | 'steuerbar';
  /** Anweisung an die Stimme je Stimmung, z. B. "curious, lively" (VoxCPM2 versteht Englisch am besten) */
  moods?: Partial<Record<Mood, string>>;
  /** Gedächtnis der Stimme: "satz" = eine Zeile, die den Satz derselben Stimme fortsetzt, knüpft an dessen
   *  Aufnahme an; "voll" = jede Zeile knüpft an die vorige Zeile derselben Stimme im selben Thema an;
   *  "aus" (Voreinstellung) = jede Zeile beginnt bei der Stimmprobe. */
  memory?: 'aus' | 'satz' | 'voll';
  /** Stimmungsproben je Rolle: Die Engine spricht jede Probe einmal in der geklonten Klangfarbe mit der
   *  Anweisung "style" und setzt danach Zeilen dieser Stimmung von dort aus fort. */
  moodPrompts?: Partial<Record<Role, Partial<Record<Mood, { text: string; style: string }>>>>;
  /** Ersatz, wenn es für eine Stimmung keine Probe gibt, z. B. warm → heiter */
  moodFallback?: Partial<Record<Mood, Mood>>;
  /** Neue Stimmproben aus einer Beschreibung entwerfen (VoxCPM2 Voice Design), statt "voices" zu nehmen */
  design?: Partial<Record<Role, { beschreibung: string; probe: string; seeds?: number[] }>>;
}

export interface JobLine { i: number; role: Role; say: string; ref: string; style?: string; story?: string; prompt?: Mood; cont?: boolean }

/** Probe, von der aus eine Zeile gesprochen wird: eigene Stimmung, sonst Ersatz, sonst keine (Stimmprobe). */
export function promptFor(l: Line, cfg: VoxcpmConfig): Mood | undefined {
  const own = cfg.moodPrompts?.[l.role];
  if (!own) return undefined;
  const m = l.mood ?? 'neutral';
  if (own[m]) return m;
  const f = cfg.moodFallback?.[m];
  return f && own[f] ? f : undefined;
}

/** Setzt die Zeile den Satz der vorigen Zeile derselben Stimme fort (vorige endet mit Komma o. Ä.)? Gleiche Regel wie pauseBefore (Untertiteltext). */
export function continues(prev: Line | undefined, cur: Line): boolean {
  return Boolean(prev && prev.role === cur.role && prev.story === cur.story && !endsSentence(prev.text));
}

/** Anweisung für die Stimme: nur im Modus „steuerbar“, neutral ohne eigene Anweisung fällt auf "neutral" zurück. */
export function styleFor(l: Line, cfg: VoxcpmConfig): string | undefined {
  if (cfg.mode !== 'steuerbar' || !cfg.moods) return undefined;
  return cfg.moods[l.mood ?? 'neutral'] ?? cfg.moods.neutral;
}

/** Frühester Start des Tageslaufs (Berlin), damit die Folge bis 8 Uhr fertig ist: Die Stimme rechnet
 *  auf dem öffentlichen GitHub-Server (4 Kerne, float32) etwa 20 Sekunden pro Sekunde Sprache,
 *  eine 8-Minuten-Folge also gut zwei Stunden. */
export function earliestStart(minutes: number, voice: string): string {
  return voice === 'voxcpm2' && minutes >= 8 ? '04:30' : '05:30';
}

/** Auftrag für die Engine: Sprechtext zum Sprechen, ohne Buchstabieren zum Vergleich mit Whisper. */
export function voxcpmJob(lines: Line[], cfg: VoxcpmConfig): { lines: JobLine[] } & VoxcpmConfig {
  return {
    ...cfg,
    lines: lines.map((l, i) => {
      const text = l.say ?? l.text;
      const style = styleFor(l, cfg);
      const prompt = promptFor(l, cfg);
      return {
        i, role: l.role, say: sprechtext(text), ref: sprechtext(text, { spell: false }), ...(style ? { style } : {}),
        ...(l.story ? { story: l.story } : {}), ...(prompt ? { prompt } : {}), ...(continues(lines[i - 1], l) ? { cont: true } : {})
      };
    })
  };
}

interface EngineLine { i: number; ok: boolean; file: string; bounds: { end: number; len: number }[]; problems: string[]; attempts: number; cer: number }
interface EngineResult { lines: EngineLine[]; failed: number[]; [k: string]: unknown }

/** Ergebnis der Engine lesen; unbrauchbare oder fehlende Zeilen sind null. */
export function readClips(dir: string, res: EngineResult, n: number): (Clip | null)[] {
  const clips: (Clip | null)[] = Array.from({ length: n }, () => null);
  for (const r of res.lines) {
    if (!r.ok || r.i < 0 || r.i >= n) continue;
    const { pcm, sr } = parseWav(new Uint8Array(readFileSync(join(dir, r.file))));
    clips[r.i] = { pcm, sr, words: wordMarks(r.bounds) };
  }
  return clips;
}

export function synthesizeVoxcpm(lines: Line[], cfg: VoxcpmConfig, workDir: string): { clips: (Clip | null)[]; report: Record<string, unknown> } {
  mkdirSync(workDir, { recursive: true });
  const jobPath = join(workDir, 'auftrag.json');
  writeFileSync(jobPath, JSON.stringify(voxcpmJob(lines, cfg), null, 1));
  const python = process.env.LAGEBILD_PYTHON ?? 'python3';
  log(`Stimme mit VoxCPM2 für ${lines.length} Zeilen …`);
  const run = spawnSync(python, ['pipeline/stimme_voxcpm.py', jobPath, workDir], { stdio: 'inherit' });
  if (run.status !== 0) {
    log(`VoxCPM2-Engine fehlgeschlagen (Status ${run.status ?? run.signal}), keine Audiodatei`);
    return { clips: lines.map(() => null), report: { engine: 'voxcpm2', error: `Status ${run.status ?? run.signal}` } };
  }
  const res = JSON.parse(readFileSync(join(workDir, 'ergebnis.json'), 'utf8')) as EngineResult;
  const clips = readClips(workDir, res, lines.length);
  const { lines: per, ...summary } = res;
  return {
    clips,
    report: { ...summary, problems: per.filter(l => l.problems.length).map(l => ({ line: l.i + 1, ok: l.ok, attempts: l.attempts, problems: l.problems })) }
  };
}
