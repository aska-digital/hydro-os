"""Speech to text, on this computer. Nothing is sent anywhere."""
import array
import os
import re
import wave

from . import PART, Problem, run

LOG = re.compile(r"\s*(?:Loading audio file|Audio format:|Resampling from |Processing \d+ samples|VAD:|No speech detected|(?:\x1b\[\d*m)*\d{4}-\d\d-\d\dT)")
# What Whisper writes for a noise, a cough or a quiet room.
NOISE = re.compile(r"[\[(♪*].*[\])♪*]|\W*|you|thank you\.|thanks for watching\W*|bye\W*|\W*subtitles by .*", re.I)
BIG = r"(\d[\d,]*\d\d)[ -]+"  # a strength in psi has three digits or more
FIXES = [  # heard -> meant. Only what was seen in tests, or cannot mean anything else in his work.
    (BIG + r"(?:site|sight|sigh|cyo|psy)[ -]+(?=mega)", r"\1 psi in "),
    (BIG + r"(?:site|sight|sigh|cyo|psy|side)(?= (?:to|in|into) (?:mega|mpa|kpa|ksi)| concrete\b|[.?!]*$)", r"\1 psi"),
    (r"\b(\d[\d,.]*)[ -]*p\.? ?s\.? ?i\b\.?(?! ?i)", r"\1 psi"),
    (r"\b(\d[\d,.]*)[ -]*k\.? ?s\.? ?i\b\.?(?! ?i)", r"\1 ksi"),
    (r"\b(\d+)-3[ -]quarter[ -]inch\b", r"\1 three-quarter inch"),
    (r"\bmega pascals?\b", "megapascals"),
    (r"(\d [pk]si) and (?=megapascals\b|mpa\b)", r"\1 in "),
    (r"\b(?:softet|soffet|soffitt|sofit)\b", "soffit"),
    (r"\bre[- ]bar(s?)\b", r"rebar\1"),
    (r"\bcarbon fiver\b", "carbon fiber"),
    (r"\bc[. ]+f[. ]+r[. ]+p\b\.?", "CFRP"),
    (r"\bf[. ]+r[. ]+p\b\.?", "FRP"),
    (r"\bc[. ]+r[. ]+m\b\.?", "CRM"),
    (r"\bfree cad\b", "FreeCAD"),
    (r"\bremind b\b", "remind me"),
    (r"\bshot crete\b", "shotcrete"),
    (r"(\b\w[^.?!]{8,}[.?!])(?: \1)+", r"\1"),  # Whisper sometimes gets stuck and repeats a sentence
]
FIXES = [(re.compile(heard, re.I), meant) for heard, meant in FIXES]


def fix(text):
    for heard, meant in FIXES:
        text = heard.sub(meant, text)
    return text


def seconds(path):
    """How long a recording is, and whether there is any sound in it at all."""
    try:
        with wave.open(path, "rb") as file:
            samples = array.array("h", file.readframes(file.getnframes()))
            return len(samples) / file.getframerate(), any(samples)
    except (OSError, EOFError, wave.Error):
        return 0, False


def transcribe(path, language="en"):
    """(what was heard, what was meant), or two empty strings when nobody spoke."""
    done = run("voxtype", "-q", "-c", os.path.join(PART, "voxtype.toml"), "--language", language, "transcribe", path, timeout=120)
    if done.returncode:
        raise Problem("The speech recognition did not work.") from RuntimeError((done.stderr or done.stdout)[-300:])
    heard = " ".join(" ".join(line for line in done.stdout.splitlines() if not LOG.match(line)).split())
    return ("", "") if NOISE.fullmatch(heard) else (heard, fix(heard))
