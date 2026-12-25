"""jarvis-say: speaks one answer. Runs in the voice's own Python, which install.sh makes.

  jarvis-say "text"            speak it
  jarvis-say                   load the voice, then speak what arrives on standard input
  jarvis-say --out FILE "text" write a sound file instead, with the voice on this computer
"""
import fcntl
import glob
import itertools
import json
import os
import re
import subprocess
import sys
import time
import wave

from . import OURS, QUIET, RUN, STATE, Problem, folders, recording

VOICES = {  # language: the online voice, the voice on this computer
    "en": ("en-GB-RyanNeural", "en_US-lessac-medium"),
    "ar": ("ar-SA-HamedNeural", "ar_JO-kareem-medium"),
    "ur": ("ur-PK-AsadNeural", "ur_PK-fasih-medium"),
}
NO_URDU = "The answer is on the screen, in Urdu. I have no Urdu voice yet."
ONLINE = os.path.join(STATE, "online-voice")  # "yes" or "no": did the online voice work when last tried
SPOKEN = [(r"\bpsi\b", "P S I"), (r"\bMPa\b", "megapascals"), (r"\bFreeCAD\b", "Free cad"), (r"https?://\S+", "the link"), (r"[*_#`|]", "")]


def language(text):
    if re.search("[ےٹڈڑںھہکگچپۓۂی]", text):
        return "ur"
    return "ar" if re.search("[؀-ۿ]", text) else "en"


def on_disk(name):
    path = os.path.join(OURS, "voices", name + ".onnx")
    return path if os.path.exists(path) else None


def load(name):
    """The Piper voice in half a second. Planning memory reuse alone takes two seconds, for nothing we would notice."""
    import onnxruntime
    from piper import PiperVoice
    from piper.config import PiperConfig
    if not (path := on_disk(name)):
        raise Problem("The voice is not installed. jarvis/install.sh downloads it.")
    options = onnxruntime.SessionOptions()
    options.enable_mem_reuse = False
    with open(path + ".json", encoding="utf-8") as file:
        config = PiperConfig.from_dict(json.load(file))
    return PiperVoice(config=config, session=onnxruntime.InferenceSession(path, options, providers=["CPUExecutionProvider"]))


def online_works():
    try:
        with open(ONLINE) as file:
            return file.read() == "yes"
    except OSError:
        return False


def online(text, voice):
    """One file from the online voice, or nothing. Remembers which."""
    path = os.path.join(RUN, f"say-{os.getpid()}.mp3")
    try:
        subprocess.run([os.path.join(OURS, "venv/bin/edge-tts"), "--voice", voice, f"--text={text}", "--write-media", path], timeout=10, check=True, **QUIET)
        works = os.path.getsize(path) > 0
    except (OSError, subprocess.SubprocessError):
        works = False
    with open(ONLINE, "w") as file:
        file.write("yes" if works else "no")
    return [path] if works else []


def offline(text, voice):
    """One file per sentence, and a long first sentence only up to a comma, so the first is heard while the next is made."""
    opening = re.match(r".{40,}?[,;:.?!](?=\s)", text, re.S)
    cut = opening.end() if opening else 0
    for number, sentence in enumerate(itertools.chain(voice.synthesize(text[:cut]), voice.synthesize(text[cut:]))):
        path = os.path.join(RUN, f"say-{os.getpid()}-{number}.wav")
        with wave.open(path, "wb") as file:
            file.setframerate(sentence.sample_rate)
            file.setsampwidth(sentence.sample_width)
            file.setnchannels(sentence.sample_channels)
            file.writeframes(sentence.audio_int16_bytes)
        yield path


def play(files):
    player = None
    for path in files:
        if player:
            player.wait()
        else:
            print("speaking", flush=True)  # jarvis-ask times this moment
        player = subprocess.Popen(["mpv", "--no-video", "--no-config", "--really-quiet", path] if path.endswith("mp3") else ["pw-play", path], **QUIET)
    if player:
        player.wait()


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    folders()
    out = argv[1] if argv[:1] == ["--out"] and len(argv) > 1 else None
    text = " ".join(argv[2:] if out else argv)
    if os.getpgrp() != os.getpid():
        os.setpgid(0, 0)  # so that Stop ends the voice and its player together
    warm = load(VOICES["en"][1]) if not text and not online_works() else None
    text = text or sys.stdin.read()
    for heard, said in SPOKEN:
        text = re.sub(heard, said, text)
    if not text.strip():
        return 0
    spoken = language(text)
    lock = open(os.path.join(RUN, "say.lock"), "a+")
    if not out:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one voice at a time
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        for old in glob.glob(os.path.join(RUN, "say-*")):
            os.unlink(old)
        if recording():  # he pressed the key again, and the microphone is open
            while recording():
                time.sleep(0.1)
            time.sleep(1)  # a new question ends this answer before it is heard; a slip of the finger does not
        if online_works() and (files := online(text, VOICES[spoken][0])):
            play(files)
            return 0
    if spoken == "ur" and not on_disk(VOICES["ur"][1]):
        text, spoken = NO_URDU, "en"  # better than Urdu read by the Arabic voice
    voice = warm if warm and spoken == "en" else load(VOICES[spoken][1])
    if out:
        with wave.open(out, "wb") as file:
            voice.synthesize_wav(text, file)
        return 0
    play(offline(text, voice))
    lock.close()
    if not os.path.exists(ONLINE) or time.time() - os.stat(ONLINE).st_mtime > 24 * 3600:
        online("Good morning.", VOICES["en"][0])  # once a day, after speaking, so nobody waits for a service that says no
    return 0
