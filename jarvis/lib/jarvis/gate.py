"""Claude Code asks this before every shell command it wants to run (see limits() in brain.py).

Only one plain jarvis-do command passes. Claude Code's own rules also let through what they
take for harmless, such as "jarvis-do time; id" or "ps aux". Runs on its own, and must stay quick.
"""
import json
import re
import sys

# What the shell takes as it stands: "..." without a bare $ or `, '...', an escaped quotation mark or dollar sign, plain characters.
WORD = r"""(?:"(?:[^"$`\\]|\\["$`\\])*"|'[^']*'|\\['"$]|[\w.,:/=@%+-])+"""
ONE = re.compile(rf"\s*jarvis-do(?:[ \t]+{WORD})*\s*")

if not ONE.fullmatch(json.load(sys.stdin.buffer)["tool_input"]["command"]):
    print("Refused: run one jarvis-do action and nothing else, every argument in double quotes. Inside the quotes write \\$ for a dollar sign, "
          "\\\" for a quotation mark, and a real line break for a new line. Then try again.", file=sys.stderr)
    sys.exit(2)  # Claude Code: refuse, and tell the model why
