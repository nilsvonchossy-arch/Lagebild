"""Stimme der Folge mit VoxCPM2 (offenes Modell, Apache-2.0) auf der CPU, aufgerufen von pipeline/tts-voxcpm.ts.

  python pipeline/stimme_voxcpm.py auftrag.json ausgabe/

auftrag.json: {"lines": [{"i", "role", "say", "ref"}], "voices": {ROLLE: {"ref", "text"}}, "cfg", "steps",
               "attempts", "whisper", "seed", "dtype", "maxMinutes", "mode"}
  say  Sprechtext (Zahlen und Abkürzungen ausgeschrieben, src/shared/sprechtext.ts)
  ref  derselbe Text ohne buchstabierte Abkürzungen, zum Vergleich mit der Whisper-Mitschrift
  style  nur im Modus "steuerbar": Anweisung für den Ausdruck, z. B. "curious, lively"

Jede Rolle klont eine feste Referenzstimme (config/stimmen/voxcpm2); die Stimmprobe wird einmal kodiert.
Modus "fortsetzung" setzt die Stimmprobe samt Text fort (Klang am genauesten, Ausdruck so ruhig wie die
Probe); Modus "steuerbar" nimmt nur die Klangfarbe und steuert den Ausdruck je Zeile mit "(Anweisung)Text".
Gedächtnis ("memory"): "satz" lässt eine Zeile, die den Satz derselben Stimme fortsetzt, an deren Aufnahme
anknüpfen (kein Neuansatz mitten im Satz); "voll" knüpft jede Zeile an die vorige Zeile derselben Stimme
im selben Thema an, damit die Stimme nicht bei jeder Zeile wieder bei der Stimmprobe beginnt. Der letzte
Versuch einer Zeile läuft immer ohne Gedächtnis, falls die Anknüpfung selbst den Fehler auslöst.
Stimmungsproben ("moodPrompts"): je Rolle und Stimmung ein kurzer Satz, einmal in der geklonten Klangfarbe
mit einer Anweisung gesprochen; Zeilen dieser Stimmung setzen dann von dort aus fort (Klang aus der
Stimmprobe, Melodie aus der Stimmungsprobe).
Entwurf ("design"): neue Stimmproben aus einer Beschreibung (Voice Design) statt der Dateien in "voices";
von mehreren Zufallswerten gewinnt die Probe, die Whisper am genauesten versteht.
Whisper schreibt jede Zeile mit: Weicht sie ab (verschluckte Verneinung, wiederholte oder fehlende
Satzteile, zu viele falsche Zeichen), wird sie mit anderem Zufall neu erzeugt. Die Wortzeiten aus
Whisper ergeben die Untertitel-Zeitmarken.

Auf der CPU rechnet das Modell in float32 (Voreinstellung "dtype"): Das Checkpoint-Format bfloat16
können die meisten Server-CPUs nicht direkt und rechnen es um, das kostet ein Vielfaches an Zeit.

Nach "maxMinutes" Rechenzeit hört die Engine auf: Die restlichen Zeilen fehlen, die Folge kommt dann ohne
Audiodatei (die App spricht selbst), statt dass der ganze Lauf an der Zeitgrenze des Workflows scheitert.

Ergebnis: ausgabe/zeile-NNN.wav (16 Bit) und ausgabe/ergebnis.json mit Wortzeiten, Prüfung und Rechenzeiten;
dazu ausgabe/stimmen/ROLLE.wav (Entwurf) und ausgabe/proben/ROLLE-STIMMUNG.wav (Stimmungsproben).
"""
import json
import os
import sys
import time

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stimme_vergleich import judge  # noqa: E402

# Nach allen Versuchen sind diese Fehler nicht hinnehmbar: Sie würden etwas Falsches sagen
HARD = ("Verneinung fehlt", "zusätzlich")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def trim(wav, sr, db=-42.0, pad=0.03):
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    peak = float(np.max(np.abs(wav))) if len(wav) else 0.0
    if not peak:
        return wav
    idx = np.where(np.abs(wav) > peak * 10 ** (db / 20))[0]
    a = max(0, idx[0] - int(pad * sr))
    b = min(len(wav), idx[-1] + int(pad * sr))
    return wav[a:b]


def cpu_info():
    try:
        info = open("/proc/cpuinfo", encoding="utf-8").read()
    except OSError:
        return "unbekannt"
    name = next((l.split(":", 1)[1].strip() for l in info.splitlines() if l.startswith("model name")), "unbekannt")
    flags = next((l.split(":", 1)[1].split() for l in info.splitlines() if l.startswith("flags")), [])
    native = [f for f in ("avx512_bf16", "amx_bf16") if f in flags]
    return f"{name}, bfloat16 nativ: {', '.join(native) or 'nein'}"


def main():
    job = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    import torch
    from faster_whisper import WhisperModel
    import voxcpm.model.voxcpm2 as voxcpm2
    from voxcpm import VoxCPM

    dtype = job.get("dtype", "float32")
    pick = voxcpm2.pick_runtime_dtype
    voxcpm2.pick_runtime_dtype = lambda device, configured: dtype if device == "cpu" else pick(device, configured)
    torch.set_num_threads(os.cpu_count() or 2)
    log(f"CPU: {cpu_info()}, {torch.get_num_threads()} Threads, Rechenformat {dtype}")
    t0 = time.time()
    model = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)
    tts = model.tts_model
    sr = tts.sample_rate
    load_tts = time.time() - t0
    steer = job.get("mode") == "steuerbar"
    memory = job.get("memory", "aus")
    steps, cfg = int(job.get("steps", 10)), float(job.get("cfg", 2.0))
    t1 = time.time()
    whisper = WhisperModel(job.get("whisper", "large-v3-turbo"), device="cpu", compute_type="int8")
    load_whisper = time.time() - t1
    log(f"Modelle geladen: VoxCPM2 {load_tts:.0f} s, Whisper {load_whisper:.0f} s, Abtastrate {sr} Hz, Gedächtnis {memory}")

    def listen(path, ref):
        segs, _ = whisper.transcribe(path, language="de", beam_size=5, word_timestamps=True, vad_filter=False)
        segs = list(segs)
        check = judge(ref, " ".join(s.text.strip() for s in segs))
        bounds = [{"end": round(w.end, 2), "len": len(w.word.strip())} for s in segs for w in (s.words or []) if w.word.strip()]
        return check, bounds

    t_pre = time.time()
    extras = {}
    if job.get("design"):
        # Neue Stimmproben aus Beschreibungen; je Rolle gewinnt der Zufallswert mit den wenigsten Fehlern
        os.makedirs(os.path.join(out, "stimmen"), exist_ok=True)
        extras["design"] = {}
        for role, d in job["design"].items():
            best = None
            for sd in d.get("seeds", [7]):
                torch.manual_seed(int(sd))
                wav = model.generate(text=f"({d['beschreibung']}){d['probe']}", cfg_value=cfg, inference_timesteps=steps)
                audio = trim(np.asarray(wav, dtype=np.float32), sr)
                path = os.path.join(out, "stimmen", f"{role}-{sd}.wav")
                sf.write(path, audio, sr, subtype="PCM_16")
                check, _ = listen(path, d["probe"])
                score = (len(check["probleme"]), check["zeichenfehler_pct"])
                log(f"Entwurf {role} Zufall {sd}: {round(len(audio) / sr, 1)} s, {check['zeichenfehler_pct']} % {'; '.join(check['probleme']) or 'ok'}")
                if best is None or score < best[0]:
                    best = (score, sd, path)
            final = os.path.join(out, "stimmen", f"{role}.wav")
            os.replace(best[2], final)
            job["voices"][role] = {"ref": final, "text": d["probe"]}
            extras["design"][role] = {"seed": best[1], "cer": best[0][1]}

    caches = {}
    for role, v in job["voices"].items():
        if steer:
            caches[role] = tts.build_prompt_cache(reference_wav_path=v["ref"])
        else:
            caches[role] = tts.build_prompt_cache(prompt_text=v["text"], prompt_wav_path=v["ref"], reference_wav_path=v["ref"])

    mood_caches = {}
    if job.get("moodPrompts"):
        # Jede Stimmungsprobe einmal in der geklonten Klangfarbe mit Anweisung sprechen, dann als Fortsetzung nutzen
        os.makedirs(os.path.join(out, "proben"), exist_ok=True)
        extras["proben"] = {}
        for role, moods in job["moodPrompts"].items():
            ref_only = tts.build_prompt_cache(reference_wav_path=job["voices"][role]["ref"])
            for mood, p in moods.items():
                best = None
                for attempt in range(1, 3):
                    torch.manual_seed(int(job.get("seed", 7)) + 500 * attempt + len(mood_caches.get(role, {})))
                    wav, _, feat = tts.generate_with_prompt_cache(
                        target_text=f"({p['style']}){p['text']}", prompt_cache=ref_only,
                        inference_timesteps=steps, cfg_value=cfg, retry_badcase=True,
                    )
                    audio = trim(wav.squeeze(0).cpu().numpy().astype(np.float32), sr)
                    path = os.path.join(out, "proben", f"{role}-{mood}.wav")
                    sf.write(path, audio, sr, subtype="PCM_16")
                    check, _ = listen(path, p["text"])
                    score = (len(check["probleme"]), check["zeichenfehler_pct"])
                    if best is None or score < best[0]:
                        best = (score, feat, attempt)
                    log(f"Probe {role} {mood} Versuch {attempt}: {check['zeichenfehler_pct']} % {'; '.join(check['probleme']) or 'ok'}")
                    if check["ok"]:
                        break
                mood_caches.setdefault(role, {})[mood] = tts.merge_prompt_cache(caches[role], " " + p["text"] + " ", best[1])
                extras["proben"][f"{role}-{mood}"] = {"cer": best[0][1], "attempts": best[2]}
    prep = time.time() - t_pre
    if prep > 1:
        log(f"Vorbereitung (Entwurf, Stimmungsproben): {prep:.0f} s")

    results = []
    last = {}  # je Rolle die letzte brauchbare Zeile: Index, Thema, Sprechtext, Merkmale der Aufnahme
    t_gen = time.time()
    limit = float(job.get("maxMinutes", 0)) * 60 or float("inf")
    timed_out = False
    for n, line in enumerate(job["lines"]):
        if time.time() - t_gen > limit:
            timed_out = True
            log(f"Zeitlimit von {job['maxMinutes']} Minuten erreicht: {len(job['lines']) - n} Zeilen fehlen")
            results.extend({"i": l["i"], "ok": False, "dur": 0, "attempts": 0, "cer": 100, "problems": ["Zeitlimit"]} for l in job["lines"][n:])
            break
        role = line["role"]
        base = mood_caches.get(role, {}).get(line.get("prompt")) or caches[role]
        prev = last.get(role)
        use_mem = bool(prev) and (
            (memory == "voll" and prev["story"] == line.get("story"))
            or (memory in ("satz", "voll") and line.get("cont") and prev["i"] == line["i"] - 1)
        )
        linked = tts.merge_prompt_cache(base, " " + prev["say"] + " ", prev["feat"]) if use_mem else base
        attempts = int(job.get("attempts", 3))
        best = None
        for attempt in range(1, attempts + 1):
            if best and time.time() - t_gen > limit:
                break
            # Letzter Versuch ohne Gedächtnis: Stört die Anknüpfung selbst (seltsames Ende der vorigen Zeile),
            # scheitern sonst alle Versuche gleich und die ganze Folge kommt ohne Audiodatei
            mem = use_mem and not (attempts > 1 and attempt == attempts)
            cache = linked if mem else base
            torch.manual_seed(int(job.get("seed", 7)) + 1000 * attempt + n)
            ts = time.time()
            wav, _, feat = tts.generate_with_prompt_cache(
                target_text=f"({line['style']}){line['say']}" if steer and line.get("style") else line["say"],
                prompt_cache=cache,
                inference_timesteps=steps, cfg_value=cfg, retry_badcase=True,
            )
            audio = trim(wav.squeeze(0).cpu().numpy().astype(np.float32), sr)
            path = os.path.join(out, f"zeile-{line['i']:03d}.wav")
            tmp = path + f".{attempt}.wav"
            sf.write(tmp, audio, sr, subtype="PCM_16")
            check, bounds = listen(tmp, line["ref"])
            score = (len([p for p in check["probleme"] if p.startswith(HARD)]), len(check["probleme"]), check["zeichenfehler_pct"])
            cand = {"tmp": tmp, "check": check, "bounds": bounds, "dur": round(len(audio) / sr, 2), "attempt": attempt, "score": score, "sec": round(time.time() - ts, 1), "feat": feat, "mem": mem}
            if best is None or score < best["score"]:
                if best:
                    os.remove(best["tmp"])
                best = cand
            else:
                os.remove(tmp)
            log(f"{n + 1}/{len(job['lines'])} {role}{' (Gedächtnis)' if mem else ''}{' (Probe ' + line['prompt'] + ')' if line.get('prompt') else ''} Versuch {attempt}: {cand['sec']} s, {check['zeichenfehler_pct']} % {'; '.join(check['probleme']) or 'ok'}")
            if check["ok"]:
                break
        hard = [p for p in best["check"]["probleme"] if p.startswith(HARD)]
        os.replace(best["tmp"], path)
        # Nur saubere Zeilen dienen als Anknüpfung, damit sich ein Fehler nicht fortpflanzt
        if best["check"]["ok"]:
            last[role] = {"i": line["i"], "story": line.get("story"), "say": line["say"], "feat": best["feat"]}
        else:
            last.pop(role, None)
        results.append({
            "i": line["i"], "ok": not hard, "file": os.path.basename(path), "dur": best["dur"], "bounds": best["bounds"],
            "attempts": best["attempt"], "cer": best["check"]["zeichenfehler_pct"], "problems": best["check"]["probleme"],
            "transcript": best["check"]["mitschrift"], "memory": best["mem"], "prompt": line.get("prompt"),
        })
    calc = time.time() - t_gen
    audio_s = sum(r["dur"] for r in results)
    report = {
        "engine": "voxcpm2", "mode": job.get("mode", "fortsetzung"), "memory": memory, "sr": sr, "dtype": dtype, "cpu": cpu_info(), "load_tts_s": round(load_tts, 1), "load_whisper_s": round(load_whisper, 1),
        "prep_s": round(prep, 1), **extras,
        "calc_s": round(calc, 1), "audio_s": round(audio_s, 1), "rtf": round(calc / max(audio_s, 0.1), 2),
        "retried": sum(1 for r in results if r["attempts"] > 1), "failed": [r["i"] for r in results if not r["ok"]],
        "timeout": timed_out,
        "lines": results,
    }
    json.dump(report, open(os.path.join(out, "ergebnis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"Fertig: {len(results)} Zeilen, {audio_s:.0f} s Audio in {calc:.0f} s (Faktor {report['rtf']}), "
        f"{report['retried']} neu erzeugt, {len(report['failed'])} unbrauchbar")


if __name__ == "__main__":
    main()
