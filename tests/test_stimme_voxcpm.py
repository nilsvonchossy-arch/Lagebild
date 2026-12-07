"""Ablauf der VoxCPM2-Engine (pipeline/stimme_voxcpm.py) mit Attrappen statt Modellen: prüft, welche
Stimmprobe jeder Versuch bekommt (Gedächtnis und Rückfall ohne Gedächtnis), ohne VoxCPM2 oder Whisper.

  python -m unittest discover -s tests -p "test_*.py"

Braucht nur numpy. torch, voxcpm, faster_whisper, soundfile und num2words werden durch kleine Attrappen ersetzt.
"""
import json
import os
import sys
import tempfile
import types
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SR = 16000


class Fake:
    """Gemeinsamer Zustand der Attrappen: welche Stimmprobe der letzte Versuch hatte, und welche Versuche scheitern."""

    def __init__(self):
        self.calls = []  # je Versuch: (Sprechtext, Stimmprobe)
        self.bad = lambda text, cache, n: False  # Versuch soll falsch verstanden werden?

    def last(self):
        return self.calls[-1]


def install_fakes(fake):
    """Attrappen für torch, voxcpm, faster_whisper und soundfile in sys.modules legen."""
    torch = types.ModuleType("torch")
    torch.manual_seed = lambda s: None
    torch.set_num_threads = lambda n: None
    torch.get_num_threads = lambda: 1

    class Tensor:
        def __init__(self, a):
            self.a = a

        def squeeze(self, _):
            return self

        def cpu(self):
            return self

        def numpy(self):
            return self.a

    class TTS:
        sample_rate = SR

        def build_prompt_cache(self, reference_wav_path, prompt_text=None, prompt_wav_path=None):
            return {"probe": reference_wav_path}

        def merge_prompt_cache(self, cache, text, feat):
            return {"probe": cache["probe"], "anknuepfung": text.strip()}

        def generate_with_prompt_cache(self, target_text, prompt_cache, **kw):
            fake.calls.append((target_text, prompt_cache))
            t = np.arange(int(0.4 * SR)) / SR
            return Tensor(0.3 * np.sin(2 * np.pi * 220 * t).astype(np.float32)), None, f"merkmale:{target_text}"

    class Model:
        tts_model = TTS()

    voxcpm = types.ModuleType("voxcpm")
    voxcpm.VoxCPM = type("VoxCPM", (), {"from_pretrained": staticmethod(lambda *a, **k: Model())})
    vmodel = types.ModuleType("voxcpm.model")
    v2 = types.ModuleType("voxcpm.model.voxcpm2")
    v2.pick_runtime_dtype = lambda device, configured: configured

    class Word:
        def __init__(self, w, end):
            self.word, self.end = w, end

    class Seg:
        def __init__(self, text):
            self.text = text
            self.words = [Word(w, 0.1 * (i + 1)) for i, w in enumerate(text.split())]

    class Whisper:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            text, cache = fake.last()
            n = sum(1 for t, _ in fake.calls if t == text)
            heard = "völlig andere Worte ohne jeden Zusammenhang hier" if fake.bad(text, cache, n) else text
            return [Seg(heard)], None

    fw = types.ModuleType("faster_whisper")
    fw.WhisperModel = Whisper

    sf = types.ModuleType("soundfile")

    def write(path, audio, sr, subtype=None):
        np.save(path + ".npy", audio)
        os.replace(path + ".npy", path)

    sf.write = write
    # Die Testsätze enthalten keine Ziffern, num2words wird also nie aufgerufen, nur importiert
    n2w = types.ModuleType("num2words")
    n2w.num2words = lambda *a, **k: (_ for _ in ()).throw(AssertionError("num2words im Test nicht vorgesehen"))
    sys.modules.update({"torch": torch, "voxcpm": voxcpm, "voxcpm.model": vmodel, "voxcpm.model.voxcpm2": v2,
                        "faster_whisper": fw, "soundfile": sf, "num2words": n2w})


def run_engine(fake, lines, memory="voll", attempts=3):
    """Engine mit einem kleinen Auftrag laufen lassen; gibt ergebnis.json zurück."""
    install_fakes(fake)
    sys.path.insert(0, os.path.join(ROOT, "pipeline"))
    sys.modules.pop("stimme_voxcpm", None)
    import stimme_voxcpm

    with tempfile.TemporaryDirectory() as d:
        job = {
            "mode": "fortsetzung", "memory": memory, "attempts": attempts, "seed": 7,
            "voices": {r: {"ref": f"{r}.wav", "text": "Probe."} for r in ("LEITUNG", "LAGE")},
            "lines": [{"i": i, "role": r, "say": t, "ref": t, "story": s} for i, (r, t, s) in enumerate(lines)],
        }
        path = os.path.join(d, "auftrag.json")
        json.dump(job, open(path, "w", encoding="utf-8"))
        argv, sys.argv = sys.argv, ["stimme_voxcpm.py", path, d]
        try:
            stimme_voxcpm.main()
        finally:
            sys.argv = argv
        return json.load(open(os.path.join(d, "ergebnis.json"), encoding="utf-8"))


LINES = [
    ("LAGE", "Die Gespräche sind heute Abend geplatzt", "a"),
    ("LEITUNG", "Und warum", "a"),
    ("LAGE", "Beide Seiten geben sich gegenseitig die Schuld", "a"),
]


class MemoryTest(unittest.TestCase):
    def test_line_continues_from_previous_line_of_same_voice(self):
        fake = Fake()
        res = run_engine(fake, LINES)
        self.assertEqual([l["ok"] for l in res["lines"]], [True, True, True])
        text, cache = fake.calls[-1]
        self.assertEqual(text, LINES[2][1])
        self.assertEqual(cache.get("anknuepfung"), LINES[0][1])
        self.assertTrue(res["lines"][2]["memory"])

    def test_last_attempt_falls_back_to_plain_probe(self):
        # Mit Gedächtnis scheitert die dritte Zeile immer; ohne Gedächtnis klappt sie
        fake = Fake()
        fake.bad = lambda text, cache, n: text == LINES[2][1] and "anknuepfung" in cache
        res = run_engine(fake, LINES)
        tries = [c for t, c in fake.calls if t == LINES[2][1]]
        self.assertEqual(len(tries), 3)
        self.assertEqual(["anknuepfung" in c for c in tries], [True, True, False])
        line = res["lines"][2]
        self.assertTrue(line["ok"])
        self.assertEqual(line["attempts"], 3)
        self.assertFalse(line["memory"])

    def test_without_memory_every_attempt_uses_plain_probe(self):
        fake = Fake()
        fake.bad = lambda text, cache, n: text == LINES[2][1] and n < 3
        res = run_engine(fake, LINES, memory="aus")
        self.assertTrue(all("anknuepfung" not in c for _, c in fake.calls))
        self.assertEqual(res["lines"][2]["attempts"], 3)

    def test_single_attempt_keeps_memory(self):
        fake = Fake()
        res = run_engine(fake, LINES, attempts=1)
        self.assertEqual(fake.calls[-1][1].get("anknuepfung"), LINES[0][1])
        self.assertTrue(res["lines"][2]["memory"])


if __name__ == "__main__":
    unittest.main()
