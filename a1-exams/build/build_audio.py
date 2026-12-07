# -*- coding: utf-8 -*-
"""Build all exam audio (MP3) and the data.js file used by index.html.

Usage:  python3 build/build_audio.py
Needs:  pip install edge-tts ; ffmpeg on PATH ; network access.
"""
import asyncio, hashlib, json, os, re, subprocess, sys, math, struct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
AUDIO = os.path.join(ROOT, "audio")
CACHE = os.path.join(HERE, ".tts-cache")
os.makedirs(AUDIO, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

# The sandbox proxy re-signs TLS; let edge-tts trust the system bundle if set.
_ca = os.environ.get("TTS_CA_BUNDLE")
if _ca:
    import certifi
    certifi.where = lambda: _ca
import edge_tts  # noqa: E402

sys.path.insert(0, HERE)
from exams_data import EXAMS  # noqa: E402

SR = 24000
VOICES = {
    "N":  ("de-DE-ConradNeural", "-6%"),      # Sprecher / Prüfer
    "N2": ("de-DE-ChristophNeural", "-4%"),   # Bahnhofsdurchsagen
    "F1": ("de-DE-KatjaNeural", "-6%"),
    "F2": ("de-DE-AmalaNeural", "-6%"),
    "F3": ("de-DE-SeraphinaMultilingualNeural", "-8%"),
    "F4": ("de-DE-TanjaNeural", "-6%"),
    "F5": ("de-AT-IngridNeural", "-10%"),
    "M1": ("de-DE-KillianNeural", "-6%"),
    "M2": ("de-DE-FlorianMultilingualNeural", "-8%"),
    "M3": ("de-DE-ChristophNeural", "-6%"),
    "M4": ("de-AT-JonasNeural", "-6%"),
}

FX = {
    "clean": "highpass=f=70",
    "pa": "highpass=f=250,lowpass=f=6500,aecho=0.85:0.6:45|95:0.28|0.16,volume=1.1",
    "phone": "highpass=f=320,lowpass=f=3300,acompressor=threshold=0.1:ratio=3,volume=1.3",
}

SEM = asyncio.Semaphore(4)


def spoken(s):
    return s.split("|", 1)[0].strip()


def shown(s):
    return s.split("|", 1)[1].strip() if "|" in s else s.strip()


def parse_line(line):
    spk, text = line.split(":", 1)
    return spk.strip(), text.strip()


async def tts(voice_key, text):
    voice, rate = VOICES[voice_key]
    h = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    path = os.path.join(CACHE, h + ".mp3")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    async with SEM:
        for attempt in range(5):
            try:
                await edge_tts.Communicate(text, voice, rate=rate).save(path)
                if os.path.getsize(path) > 0:
                    return path
            except Exception as e:  # network hiccup: retry
                print("  retry", attempt, voice_key, type(e).__name__, flush=True)
                await asyncio.sleep(2 + attempt * 2)
        raise RuntimeError(f"TTS failed: {voice_key}: {text}")


def pcm(path, fx="clean"):
    """Decode an mp3 to 16-bit mono PCM at SR, trimming edge silence, with an effect."""
    flt = "silenceremove=start_periods=1:start_threshold=-50dB," \
          "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse," + FX[fx]
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-af", flt, "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return out


def silence(sec):
    return b"\x00\x00" * int(SR * sec)


def tone(freqs, sec, vol=0.25):
    n = int(SR * sec)
    buf = bytearray()
    for i in range(n):
        t = i / SR
        env = min(1, i / (SR * 0.01), (n - i) / (SR * 0.08))
        v = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
        buf += struct.pack("<h", int(32767 * vol * env * v))
    return bytes(buf)


CHIME = tone([659.25], 0.45, 0.22) + tone([523.25], 0.7, 0.22)   # ding-dong (PA)
BEEP = tone([1000], 0.35, 0.18)                                    # answering machine


def write_mp3(name, chunks):
    raw = b"".join(chunks)
    out = os.path.join(AUDIO, name)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-af", "loudnorm=I=-18:TP=-1.5:LRA=11", "-ar", str(SR),
                    "-c:a", "libmp3lame", "-b:a", "48k", out], input=raw, check=True)
    return "audio/" + name


async def seg(voice, text, fx="clean"):
    p = await tts(voice, text)
    return pcm(p, fx)


async def dialogue_pcm(lines, fx="clean", gap=0.45):
    parts = await asyncio.gather(*[seg(*parse_line_spoken(l), fx) for l in lines])
    out = []
    for i, p in enumerate(parts):
        out.append(p)
        if i < len(parts) - 1:
            out.append(silence(gap))
    return b"".join(out)


def parse_line_spoken(line):
    spk, text = parse_line(line)
    return spk, spoken(text)


INTROS = {
    "h1": "Hören, Teil eins. Sie hören sechs kurze Gespräche. Sie hören jeden Text zweimal. "
          "Lesen Sie zuerst die Aufgaben. Wählen Sie dann die richtige Lösung: a, b oder c.",
    "h2": "Teil zwei. Sie hören vier Durchsagen. Sie hören jeden Text einmal. "
          "Lesen Sie zuerst die Aussagen. Kreuzen Sie dann an: Richtig oder Falsch.",
    "h3": "Teil drei. Sie hören fünf Ansagen am Telefon. Sie hören jeden Text zweimal. "
          "Wählen Sie die richtige Lösung: a, b oder c.",
    "s1": "Sprechen, Teil eins. Bitte stellen Sie sich vor. Sagen Sie: Ihren Namen, Ihr Alter, "
          "Ihr Land, Ihren Wohnort, Ihre Sprachen, Ihren Beruf und Ihr Hobby.",
    "s2": "Sprechen, Teil zwei. Das Thema steht oben auf der Karte. "
          "Stellen Sie mit dem Wort auf Ihrer Karte eine Frage. Ihre Partnerin oder Ihr Partner antwortet.",
    "s3": "Sprechen, Teil drei. Formulieren Sie mit Ihrer Karte eine Bitte. "
          "Ihre Partnerin oder Ihr Partner reagiert darauf.",
    "end": "Ende des Hörverstehens.",
}

NUM = ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn",
       "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn"]


async def build_intros():
    res = {}
    for k, t in INTROS.items():
        p = await seg("N", t)
        res[k] = write_mp3(f"intro_{k}.mp3", [silence(0.3), p, silence(0.6)])
    return res


async def build_exam(ex):
    e = ex["id"]
    H = ex["hoeren"]
    n = 0
    # Teil 1: Nummer X, dialogue, pause, dialogue (twice)
    for i, it in enumerate(H["teil1"]):
        n += 1
        num = await seg("N", f"Nummer {NUM[n]}.")
        d = await dialogue_pcm(it["dialogue"])
        it["audio"] = write_mp3(f"e{e}_h1_{i+1}.mp3", [silence(0.3), num, silence(1.0), d, silence(3.0), d, silence(1.0)])
        it["transcript"] = [{"spk": parse_line(l)[0], "text": shown(parse_line(l)[1])} for l in it["dialogue"]]
        del it["dialogue"]
    # Teil 2: Nummer X, (chime), announcement once
    for i, it in enumerate(H["teil2"]):
        n += 1
        num = await seg("N", f"Nummer {NUM[n]}.")
        a = await dialogue_pcm(it["text"], fx="pa")
        chunks = [silence(0.3), num, silence(1.0)]
        if it["place"] in ("Am Bahnhof", "Am Flughafen", "Im Kaufhaus", "Im Supermarkt", "Im Museum", "Im Schwimmbad"):
            chunks += [CHIME, silence(0.4)]
        it["audio"] = write_mp3(f"e{e}_h2_{i+1}.mp3", chunks + [a, silence(1.0)])
        it["transcript"] = [{"spk": parse_line(l)[0], "text": shown(parse_line(l)[1])} for l in it["text"]]
        del it["text"]
    # Teil 3: Nummer X, beep + phone message, twice
    for i, it in enumerate(H["teil3"]):
        n += 1
        num = await seg("N", f"Nummer {NUM[n]}.")
        m = await dialogue_pcm(it["text"], fx="phone")
        it["audio"] = write_mp3(f"e{e}_h3_{i+1}.mp3", [silence(0.3), num, silence(0.8), BEEP, silence(0.5), m,
                                                       silence(3.0), BEEP, silence(0.5), m, silence(1.0)])
        it["transcript"] = [{"spk": parse_line(l)[0], "text": shown(parse_line(l)[1])} for l in it["text"]]
        del it["text"]

    S = ex["sprechen"]
    t1 = S["teil1"]
    fu = t1["followup"]
    t1["followup_audio"] = write_mp3(f"e{e}_s1_follow.mp3", [silence(0.2), await seg("N", fu["q"]), silence(0.3)])
    voice = t1["model_voice"]
    t1["model_audio"] = write_mp3(f"e{e}_s1_model.mp3", [silence(0.2), await seg(voice, t1["model"]), silence(0.8),
                                                        await seg("N", fu["q"]), silence(0.6),
                                                        await seg(voice, fu.get("spoken", fu["model"])), silence(0.4)])
    pairs = [("F2", "M1"), ("M2", "F1"), ("F3", "M4"), ("M3", "F4"), ("F1", "M2"), ("M1", "F3")]
    for i, c in enumerate(S["teil2"]["cards"]):
        qa, aa = pairs[i % len(pairs)]
        c["q_audio"] = write_mp3(f"e{e}_s2_{i+1}_q.mp3", [silence(0.2), await seg(qa, c["q"]), silence(0.3)])
        c["a_audio"] = write_mp3(f"e{e}_s2_{i+1}_a.mp3", [silence(0.2), await seg(aa, c["a"]), silence(0.3)])
    for i, c in enumerate(S["teil3"]["cards"]):
        qa, aa = pairs[(i + 3) % len(pairs)]
        c["req_audio"] = write_mp3(f"e{e}_s3_{i+1}_req.mp3", [silence(0.2), await seg(qa, c["req"]), silence(0.3)])
        c["resp_audio"] = write_mp3(f"e{e}_s3_{i+1}_resp.mp3", [silence(0.2), await seg(aa, c["resp"]), silence(0.3)])
    print("built exam", e, flush=True)


async def main():
    intros = await build_intros()
    for ex in EXAMS:
        await build_exam(ex)
    data = {"intros": intros, "exams": EXAMS}
    with open(os.path.join(ROOT, "data.js"), "w", encoding="utf-8") as f:
        f.write("// Generated by build/build_audio.py - do not edit by hand.\n")
        f.write("window.A1_DATA = ")
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write(";\n")
    print("done")


if __name__ == "__main__":
    asyncio.run(main())
