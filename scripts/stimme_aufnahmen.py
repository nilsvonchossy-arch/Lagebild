"""Echte Stimmprobe aus einem frei lizenzierten Datensatz zusammenstellen (Stimmtest), läuft auf dem GitHub-Server.

  python scripts/stimme_aufnahmen.py <variante>

Liest "aufnahmen" der Variante aus config/stimmen/varianten.json, z. B.
  {"LEITUNG": {"dataset": "Thorsten-Voice/TV-44kHz-Full", "config": "TV-2021.06-Emotional",
               "rows": [1825, 1014, 194, 1408], "seconds": 11, "license": "CC0-1.0", "speaker": "Thorsten Müller"}}
Lädt nur die genannten Zeilen einzeln über die Datensatz-API von Hugging Face (nicht den ganzen Datensatz),
lässt Whisper jeden Satz mitschreiben (im Datensatz ist das Satzende manchmal abgeschnitten) und hängt die
sauberen Sätze mit kurzer Pause aneinander, bis "seconds" erreicht ist. Die Fortsetzung braucht den genauen
Text der Probe, deshalb zählen nur Sätze, die Whisper wörtlich so versteht.

Ergebnis: stimmen-aufnahmen/ROLLE.wav und config/stimmen/aufnahmen-<variante>.json mit Pfad, Text und Herkunft;
run.ts --variante legt das über die Stimmproben aus pipeline.json.
"""
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
from stimme_vergleich import judge  # noqa: E402

API = "https://datasets-server.huggingface.co/rows"
OUT = "stimmen-aufnahmen"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def fetch_row(dataset, config, idx):
    q = urllib.parse.urlencode({"dataset": dataset, "config": config, "split": "train", "offset": idx, "length": 1})
    for attempt in range(3):
        try:
            row = json.load(urllib.request.urlopen(f"{API}?{q}", timeout=60))["rows"][0]["row"]
            src = row["audio"][0]["src"]
            data = urllib.request.urlopen(src, timeout=60).read()
            wav, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
            if wav.ndim > 1:
                wav = wav.mean(axis=1)
            return row, wav, sr
        except Exception as e:  # Netz wackelt: kurz warten und noch einmal
            log(f"Zeile {idx}: {type(e).__name__}: {e}")
            time.sleep(3 * (attempt + 1))
    return None, None, None


def trim(wav, sr, db=-45.0, pad=0.05):
    peak = float(np.max(np.abs(wav))) if len(wav) else 0.0
    if not peak:
        return wav
    idx = np.where(np.abs(wav) > peak * 10 ** (db / 20))[0]
    return wav[max(0, idx[0] - int(pad * sr)): min(len(wav), idx[-1] + int(pad * sr))]


def main():
    name = sys.argv[1]
    var = json.load(open("config/stimmen/varianten.json", encoding="utf-8")).get(name, {})
    spec = var.get("aufnahmen")
    if not spec:
        log(f"Variante {name} ohne Aufnahmen, nichts zu tun")
        return
    from faster_whisper import WhisperModel
    whisper = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    os.makedirs(OUT, exist_ok=True)
    voices = {}
    for role, s in spec.items():
        parts, texts, used, sr0 = [], [], [], None
        for idx in s["rows"]:
            if sr0 and sum(len(p) for p in parts) / sr0 >= s.get("seconds", 11):
                break
            row, wav, sr = fetch_row(s["dataset"], s["config"], idx)
            if row is None:
                continue
            if sr0 and sr != sr0:
                log(f"Zeile {idx}: andere Abtastrate ({sr} statt {sr0}), übersprungen")
                continue
            wav = trim(wav, sr)
            tmp = os.path.join(OUT, f"{role}-{idx}.wav")
            sf.write(tmp, wav, sr, subtype="PCM_16")
            segs, _ = whisper.transcribe(tmp, language="de", beam_size=5, vad_filter=False)
            check = judge(row["text"], " ".join(x.text.strip() for x in segs))
            os.remove(tmp)
            log(f"{role} Zeile {idx} ({row['style']}, {len(wav) / sr:.1f} s): {check['zeichenfehler_pct']} % "
                f"{'; '.join(check['probleme']) or 'ok'} – {row['text']}")
            if not check["ok"]:
                continue
            sr0 = sr
            if parts:
                parts.append(np.zeros(int(0.45 * sr), dtype=np.float32))
            parts.append(wav.astype(np.float32))
            texts.append(row["text"].strip())
            used.append({"row": idx, "style": row["style"], "text": row["text"]})
        if not parts:
            raise SystemExit(f"Keine brauchbare Aufnahme für {role}")
        path = os.path.join(OUT, f"{role}.wav")
        audio = np.concatenate(parts)
        sf.write(path, audio, sr0, subtype="PCM_16")
        voices[role] = {"ref": path, "text": " ".join(texts), "source": {k: s.get(k) for k in ("dataset", "config", "license", "speaker")} | {"rows": used}}
        log(f"Stimmprobe {role}: {len(audio) / sr0:.1f} s aus {len(used)} Sätzen")
    json.dump(voices, open(f"config/stimmen/aufnahmen-{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
