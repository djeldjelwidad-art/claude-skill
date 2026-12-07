# Deutsch A1 – Prüfungstraining (4 Modelltests)

Four complete practice exams in the format of the A1 "Start Deutsch 1" exam:

| Teil | Inhalt |
|---|---|
| Hören | 3 Teile, 15 Aufgaben, mit Audio (Teil 1 + 3 zweimal, Teil 2 einmal) |
| Lesen | 3 Teile, 15 Aufgaben |
| Schreiben | Formular (5 Lücken, automatisch korrigiert) + kurze Nachricht (Selbstbewertung, Musterlösung) |
| Sprechen | Sich vorstellen, Fragen mit Wortkarten, Bitten mit Bildkarten – mit Prüfer-/Partner-Audio und Musterantworten |

Scoring: each section 25 points, 100 total, pass at 60.

## Use
Open `index.html` through a web server (e.g. `python3 -m http.server` in this folder, then http://localhost:8000).
Exam mode plays each recording once; practice mode allows replays and shows transcripts after submitting.

## Rebuild audio
Content lives in `build/exams_data.py`. `pip install edge-tts`, then `python3 build/build_audio.py`
(regenerates `audio/*.mp3` and `data.js`).

All texts and recordings are original, written for this practice set.
