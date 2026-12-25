"""How Jarvis talks to Claude: what it may use, what it is told, and what went wrong."""
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import uuid

from . import CACHE, OURS, PART, RUN, STATE, Problem, do

FREECAD = os.path.join(OURS, "freecad-mcp.json")
SETTINGS = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",  # its own update and usage calls can hold up an answer for seconds
            "BASH_DEFAULT_TIMEOUT_MS": "300000"}              # making a part may take minutes
SESSION = os.path.join(OURS, "session")  # its CLAUDE.md is private: who the owner is and how he works
TODAY = os.path.join(STATE, "conversation.json")
STEPS = {  # shown while Claude works; the line on the screen holds about 20 letters
    "crm": "Checking the CRM…", "calc": "Calculating…", "drawing": "Reading drawings…", "quote": "Reading quotes…",
    "site": "Checking the site…", "cad": "Making the part…", "screenshot": "Reading the screen…", "find": "Finding the file…",
    "WebSearch": "Searching the web…", "WebFetch": "Reading a page…", "Read": "Reading…", "mcp__freecad": "Using FreeCAD…"}


def prompt(*files):
    """The instructions, with the action list taken from jarvis-do itself so the two never disagree."""
    text = []
    for name in files:
        with open(os.path.join(PART, name), encoding="utf-8") as file:
            text.append(file.read().replace("{ACTIONS}", do.usage()))
    return "\n".join(text)


def limits(freecad=False):
    """What Claude may use here: jarvis-do, pictures and files Jarvis made for it, and the web. All else is refused."""
    tools = ["--tools", "Bash,Read,WebSearch,WebFetch", "--strict-mcp-config", "--setting-sources", "project", "--permission-mode", "dontAsk"]
    allowed = ["Bash(jarvis-do:*)", f"Read(/{RUN}/**)", f"Read(/{CACHE}/**)", "WebSearch", "WebFetch"]
    if freecad and os.path.exists(FREECAD):
        tools += ["--mcp-config", FREECAD]
        allowed += [f"mcp__freecad__{name}" for name in (
            "create_document create_object edit_object delete_object execute_code get_view get_objects get_object get_parts_list "
            "insert_part_from_library list_documents reload_document get_rpc_status").split()]
    return [*tools, "--allowedTools", *allowed]


def command():
    if not (path := shutil.which("claude")):
        raise Problem("Claude is not installed on this computer, so I can only do the everyday commands.")
    os.makedirs(SESSION, exist_ok=True)
    return path


# What Claude Code writes when it fails, and what to tell him. The first match counts.
REASONS = [
    (r"log ?in|logged out|authenticat|oauth|api key|\b401\b|\b403\b", "Claude is signed out on this computer. Press Super+J, type /login and follow the steps."),
    (r"usage limit|hit your .*limit|limit reached|out of .*usage|credit balance", "Claude's usage limit is reached for now. Everyday commands and sums still work."),
    (r"overloaded|rate.?limit|\b429\b|\b5\d\d\b|internal server", "Claude is too busy right now. Please try again in a minute."),
    (r"connect|network|fetch failed|ENOTFOUND|ECONN|EAI_AGAIN|ETIMEDOUT|socket|getaddrinfo", "I cannot reach Claude. Please check the internet. Everyday commands and sums still work."),
    (r"max_turns|maximum number of turns", "That took more steps than I am allowed, so it is not finished. Please check what was done before you use it."),
]
OFFLINE = REASONS[3][1]


class NoAnswer(Problem):
    """Claude did not answer. The message is for him, `why` is for the log."""

    def __init__(self, message, why):
        super().__init__(message)
        self.why = why


def explain(why):
    return NoAnswer(next((said for pattern, said in REASONS if re.search(pattern, why, re.I)), "Claude ran into a problem and did not answer. Please try again."), why)


def online():
    """Is there internet? Without it Claude keeps trying for minutes."""
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        return True
    try:
        socket.create_connection(("api.anthropic.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


def conversation():
    """Today's conversation, so "and the second one?" still makes sense. Also whether he was designing a part just now."""
    try:
        with open(TODAY) as file:
            saved = json.load(file)
        if saved["day"] == str(datetime.date.today()):
            return saved["id"], time.time() - saved["design"] < 15 * 60
    except (OSError, ValueError, KeyError):
        pass
    return None, False


claude = None  # the running Claude


def finish():
    """Let Claude save the conversation before we leave."""
    if claude and claude.poll() is None:
        try:
            claude.wait(timeout=5)
        except subprocess.TimeoutExpired:
            claude.terminate()


def ask(question, design=False, step=lambda text: None):
    """Claude's answer as text. `step` is called with a few words whenever it starts on something new."""
    known, designing = conversation()
    design = design or designing  # "make it thicker"
    try:
        return converse(question, known, design, step)
    except NoAnswer as failure:
        if not known or not re.search(r"no conversation found|session id", failure.why, re.I):
            raise
        return converse(question, None, design, step)  # that conversation is gone: start a new one


def converse(question, known, design, step):
    session = known or str(uuid.uuid4())
    limit = 300 if design else 120
    argv = [command(), "-p", "--model", "sonnet", "--fallback-model", "haiku", "--effort", "low", "--max-turns", "40" if design else "15",
            "--output-format", "stream-json", "--verbose", "--disable-slash-commands", "--system-prompt-snapshot", "off",
            "--system-prompt", prompt("prompt.md", "prompt-voice.md"), *limits(design), "--resume" if known else "--session-id", session]
    global claude
    with open(os.path.join(RUN, "claude.err"), "w+") as errors:
        claude = subprocess.Popen([*argv, "--", question], cwd=SESSION, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True,
                                  env={**os.environ, **SETTINGS})
        stopped = []  # why we ended it ourselves

        def stop(why):
            stopped.append(why)
            claude.terminate()

        late = threading.Timer(limit, stop, [f"no answer after {limit} seconds"])
        check = threading.Thread(target=lambda: online() or stop("no internet"), daemon=True)
        late.start(), check.start()
        try:
            result, complaints = None, []
            for line in claude.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    complaints.append(line.strip())
                    continue
                if event.get("type") == "result":
                    result = event  # the answer is complete; Claude tidies up after itself
                    break
                for part in event["message"]["content"] if event.get("type") == "assistant" else []:
                    if part.get("type") == "tool_use":
                        what = part["name"] if part["name"] != "Bash" else str(part["input"].get("command", "")).removeprefix("jarvis-do ")
                        step(next((words for start, words in STEPS.items() if what.startswith(start)), "Working on it…"))
        finally:
            late.cancel()
            if result is None:
                claude.terminate()
                claude.wait()
        if result is None:
            errors.seek(0)
            why = stopped[0] if stopped else " ".join([*complaints, errors.read()]).strip()[-600:] or f"claude ended with code {claude.returncode}"
            if stopped and why != "no internet":
                raise NoAnswer("That took too long, so I stopped it. Some of it may be done already.", why)
            raise NoAnswer(OFFLINE, why) if stopped else explain(why)
        answer = str(result.get("result") or "").strip()
        if result.get("is_error") or not answer:
            raise explain(f"{result.get('subtype')}: {answer or result.get('errors') or 'an empty answer'}")
    with open(TODAY, "w") as file:
        json.dump({"day": str(datetime.date.today()), "id": session, "design": time.time() if design else 0}, file)
    return answer
