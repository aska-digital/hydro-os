"""Everyday commands that need no thinking, answered without asking Claude.

A command must be the whole sentence. Words like volume, screen, plate or shut down also
belong to his work ("increase the volume of the beam model"), so nothing is ever picked
out of the middle of a longer sentence. What does not match goes to Claude.
"""
import re

from .do import APPS

# One spelling for letters that keyboards and speech recognition write in several ways. Used on the patterns too.
FOLD = str.maketrans({**dict(zip("يىئكهةۂأإآٱؤ", "یییکہہہااااو")), **dict.fromkeys("ءًٌٍَُِّْٰـ\u200c\u200d")})

FIRST = (r"(?:(?:hey|hi|ok|okay|so|well|and|then|please|just|now|jarvis|can you|could you|would you|will you|go ahead and|let[’']?s|i want you to"
         r"|i want to|i(?: woul|[’' ])?d like (?:you )?to|ذرا|پلیز|من فضلك|لو سمحت)[\s,]+)*").translate(FOLD)
LAST = r"(?:[\s,]+(?:please|now|right now|for me|thanks|thank you|again|jarvis|پلیز|من فضلك|لو سمحت))*".translate(FOLD)

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "half": 50, "sixty": 60,
           "seventy": 70, "seventy five": 75, "eighty": 80, "ninety": 90, "a hundred": 100, "one hundred": 100, "full": 100, "maximum": 100}
N = r"(\d{1,3}|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + ")"  # longest first: "twenty five" before "twenty"
SOME = r"(?: a (?:little|bit|little bit|lot)(?: more)?| slightly| some more| more)?"
COMPUTER = r"(?:(?:the|my|this) )?(?:computer|laptop|pc|machine)"
SOUND = r"(?:the )?(?:volume|sound|speakers?|audio)"
LANGUAGE = r"(english|arabic|urdu)"
SHEET = r"([a-z]{1,3})[ -]?(\d{1,3}(?:[.-]\d{1,3})?[a-z]?)"
LATER = rf"(?:(half an hour)|(?:an?|{N}) (minute|min|hour)s?)"
# What comes right after a time. Not "at 5 to 4".
TO = rf",? (?:to(?! (?:\d|(?:{'|'.join(NUMBERS)})\b))|that|about) "
# With a clock time these may mean another day, or every day: "at 9 am to call Sam on Monday".
DAY = (r"\b(?:tomorrow|tonight|mornings?|afternoons?|evenings?|nights?|days?|weeks?|months?|every|each|daily|weekly|(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
       r"|\d+(?:st|nd|rd|th)|january|february|(?:march|may) \d+|\d+ (?:march|may)|april|june|july|august|september|october|november|december)\b")
# Words that say which job without naming it: "a new", "the last", "the next".
WHICH = {*"a an the any another new last latest next first previous current old other same this that right wrong my our his her list folder site".split()}


def value(text):
    return int(text) if text.isdigit() else NUMBERS[text.lower()]


def dial(name, it, setting, up, down):
    """Commands for something that goes up and down."""
    by = rf"{SOME}(?: by {N}(?: ?%| percent)?)?"
    return [
        (rf"(?:(?:turn|put) {it} up|(?:turn|put) up {it}|(?:raise|increase) {it}|{it} up|make {it} (?:{up}|higher)|(?:make it )?(?:{up})){by}",
         lambda n: (name, f"+{value(n)}" if n else "up")),
        (rf"(?:(?:turn|put) {it} down|(?:turn|put) down {it}|(?:lower|reduce|decrease) {it}|{it} down|make {it} (?:{down}|lower)|(?:make it )?(?:{down})){by}",
         lambda n: (name, f"-{value(n)}" if n else "down")),
        (rf"(?:set |put |turn )?(?:the )?{setting}(?: to| at)? {N}(?: ?%| percent)?", lambda n: (name, str(min(value(n), 100)))),
    ]


def minutes(half, n, unit):
    return "30" if half else str((value(n) if n else 1) * (60 if unit.lower() == "hour" else 1))


def job(name):
    """The job to open, or None when no job is named. Names are written with a capital, so "New Haven" is one and "a new" is not."""
    words = name.split()
    return None if words[0] in WHICH or {w.lower() for w in words} <= WHICH else ("job-open", name)


# Compared with the bare words: lower case, no punctuation.
PLAIN = [
    *dial("volume", SOUND, "(?:volume|sound)", "louder", "quieter|softer"),
    *dial("brightness", "(?:the )?(?:brightness|screen brightness|screen|display)", "(?:screen )?brightness", "brighter", "dimmer|darker"),
    (rf"(?:mute|silence)(?: {SOUND}| {COMPUTER})?|(?:turn |switch )?{SOUND} off|(?:turn|switch) off {SOUND}|no more sound", ("volume", "mute")),
    (rf"unmute(?: {SOUND}| {COMPUTER})?|(?:turn |switch )?{SOUND}(?: back)? on|(?:turn|switch) (?:back )?on {SOUND}", ("volume", "unmute")),
    (rf"how loud is (?:it|{SOUND})|no sound", ("volume",)),
    (r"dim (?:the )?(?:screen|display)|(?:(?:the )?screen is|it s) too bright", ("brightness", "down")),
    (r"(?:(?:the )?screen is|it s) too dark", ("brightness", "up")),
    (r"(?:(?:turn|switch) on (?:the )?|(?:turn |switch )?(?:the )?)night ?light(?: on)?", ("nightlight", "on")),
    (r"(?:turn|switch) off (?:the )?night ?light|(?:turn |switch )?(?:the )?night ?light off", ("nightlight", "off")),
    (r"(?:turn on )?do not disturb(?: on)?|turn off (?:the |my )?notifications", ("dnd", "on")),
    (r"turn off do not disturb|do not disturb off|turn on (?:the |my )?notifications", ("dnd", "off")),
    (r"(?:take a |take )?(?:screen ?shot|picture of (?:the|my) screen)", ("save-screenshot",)),
    (r"close(?: this| it| (?:the|this) (?:window|app))?", ("close-window",)),
    (rf"lock(?: it| (?:the |my )?screen| {COMPUTER})?", ("lock",)),
    (rf"(?:shut ?down|power off|turn off|switch off|restart|reboot|log ?out of|log off) {COMPUTER}|(?:turn|switch) {COMPUTER} off|shut {COMPUTER} down"
     r"|shut ?down|restart|reboot|log ?out|log off|sign out", ("system-menu",)),
    (r"(?:what time is it|(?:what s |what is )?(?:the )?time|what s (?:the|today s) date|what is (?:the|today s) date|what day is (?:it|today))(?: today)?", ("time",)),
    (r"(?:what s |what is |how s |how is )?(?:the |my )?battery(?: level)?|how much battery(?: is left| do i have| have i got)?", ("battery",)),
    (r"(?:what s |what is |how s |how is )?(?:the )?weather(?: like)?(?: today| here| outside)?", ("weather",)),
    (rf"{LANGUAGE}(?: keyboard)?|(?:switch|change)(?: the| my)?(?: keyboard| language)? to {LANGUAGE}|(?:type|write|speak|listen) (?:in )?{LANGUAGE}",
     lambda *found: ("keyboard", next(filter(None, found)))),
    (rf"(?:go to |switch to )?(?:screen|workspace)(?: number)? {N}", lambda n: ("workspace", str(value(n)))),
    (r"(?:show |show me |what are |list )?(?:any |my |the )?reminders", ("reminders",)),
    (r"(?:show |show me |list |what are )?(?:my |the |all my )?jobs|what jobs do i have", ("job-list",)),
    (r"(?:what|which) job (?:is open|am i (?:in|on)|is this)|(?:what is |what s )?(?:the )?current job", ("job-current",)),
    (r"who (?:do i need to|do i have to|should i|do i) call(?: today)?|(?:show |show me |what are )?(?:my |the )?(?:follow ?ups|call list)(?: for)?(?: today)?",
     ("crm-followups",)),
    (r"is (?:my|this|the) (?:computer|laptop) (?:ok|okay|all right|alright|healthy)|check (?:my|this|the) (?:computer|laptop)|health check", ("health",)),
    (r"help|what can (?:you|i) (?:do|say|ask)(?: you)?|how do i use (?:you|jarvis|this)|how can you help(?: me)?", ("examples",)),
    (r"(?:show |show me |what are )?(?:the |my |all the )?(?:keys|keyboard shortcuts|shortcuts)", ("show-keys",)),
    (r"stop(?: it| talking)?|cancel(?: that)?|never ?mind|forget (?:it|that)|be quiet|that s all|thank you|thanks", ("nothing",)),
    # Urdu, then Arabic.
    (r"(?:واٹس ?ایپ|واٹس ?اپ|واتس ?اپ)(?: کھولو| کھولیں| کھول دو)?|افتح (?:ال)?واتس ?اب", ("open", "whatsapp")),
    (r"(?:ای ?میل|جی ?میل)(?: کھولو| کھولیں| کھول دو)?|افتح (?:ال)?(?:بريد|جيميل|ايميل)", ("open", "gmail")),
    (r"آواز (?:بڑھاؤ|بڑھائیں|بڑھا دو|تیز کرو|تیز کریں|اونچی کرو|زیادہ کرو)|ارفع الصوت", ("volume", "up")),
    (r"آواز (?:کم کرو|کم کریں|کم کر دو|آہستہ کرو)|(?:اخفض|خفض) الصوت", ("volume", "down")),
    (r"آواز بند کر(?:و|یں| دو)|اكتم الصوت", ("volume", "mute")),
    (r"آواز (?:کھولو|کھول دو|چلاؤ)|شغل الصوت", ("volume", "unmute")),
    (r"روشنی (?:بڑھاؤ|بڑھا دو|تیز کرو|زیادہ کرو)", ("brightness", "up")),
    (r"روشنی (?:کم کرو|کم کریں|کم کر دو)", ("brightness", "down")),
    (r"(?:وقت|ٹائم) کیا ہوا ہے|کیا (?:وقت|ٹائم) (?:ہوا )?ہے|کتنے بجے ہیں|كم الساعة(?: الآن)?", ("time",)),
    (r"بیٹری(?: کتنی (?:ہے|باقی ہے))?|كم البطارية", ("battery",)),
    (r"(?:ا?سکرین (?:لاک|بند)|کمپیوٹر لاک) کر(?:و|یں| دو)|(?:اقفل|قفل) الشاشة", ("lock",)),
    (r"کمپیوٹر بند کر(?:و|یں| دو)", ("system-menu",)),
    (r"(?:انگریزی|انگلش)(?: کی ?بورڈ)?|(?:ال)?انجليزي(?:ة)?", ("keyboard", "en")),
    (r"اردو(?: کی ?بورڈ)?", ("keyboard", "ur")),
    (r"عربی(?: کی ?بورڈ)?|العربية", ("keyboard", "ar")),
    (r"رک جاؤ|رکو|بس|چپ|شکریہ|توقف|شكرا", ("nothing",)),
]

# Compared with the sentence as he said it, so names and notes keep their capitals and commas.
TOLD = [  # his own words to keep: all of them, so an "again" or "for now" at the end stays
    (rf"(?:remind me|set a reminder) (?:in|for) {LATER}(?: from now)?{TO}(.+)", lambda h, n, u, text: ("reminder", minutes(h, n, u), text)),
    (rf"remind me to (.+) in {LATER}", lambda text, h, n, u: ("reminder", minutes(h, n, u), text)),
    (rf"(?:set|start) (?:a |an )?(?:timer|alarm)(?: for| of)? {LATER}", lambda h, n, u: ("reminder", minutes(h, n, u), "Time is up")),
    (rf"(?!.*{DAY})(?:remind me|set a reminder) (?:at|for) (\d{{1,2}})(:\d\d)? ?([ap]\.?m\.?)?{TO}(.+)",
     lambda hour, rest, half, text: ("reminder", f"{hour}{rest or ':00'}{half or ''}", text)),
    (r"(?:make|take|add|write)(?: me)? a note(?: that|:|,) (.+)|note (?:that|down)(?: that)?,? (?!(?:that|this|it|down)?(?: ?for \w+)?$)(.+)|note[:,] ?(.+)",
     lambda *t: ("note", next(filter(None, t)))),
]
SAID = [
    (r"(?:open|go to|switch to) (?:the )?job (?:called |named )?(.+)|(?:open|go to|switch to) (?:the |my )?(.+) job", lambda a, b: job(a or b)),
    # Without "called", only a name with a capital: a "new job offer" is no job.
    (r"(?:(?:start|make|create|add|open)(?: me)? )?(?:a )?new job (?:called |named |(?:for )?(?-i:(?![a-z])))(.+)", lambda name: ("job-new", name)),
    (rf"(?:open|show|show me|pull up|bring up|go to) (?:the )?(?:drawing|sheet|plan)(?: number)? {SHEET}", lambda a, b: ("drawing-open", f"{a.upper()}-{b.upper()}")),
    (r"(?:google|search (?:google|the web|the internet|online) for) (?!it$|that$|this$)(.+)", lambda text: ("search", text)),
]
PLAIN = [(re.compile(pattern.translate(FOLD)), answer) for pattern, answer in PLAIN]
TOLD, SAID = ([(re.compile(pattern, re.I), answer) for pattern, answer in table] for table in (TOLD, SAID))
OPEN = re.compile(r"(?:open|launch|start|run|go to|switch to|take me to|bring up|pull up|show me|show)(?: up)?(?: the| my)? (.+?)(?: app| window)?")
OPENS = {*APPS, "files", "my files", "calculator", "the calculator"}


def match(text):
    """The jarvis-do action a sentence asks for, or None."""
    words = " ".join(text.split())
    said = re.sub(rf"^{FIRST}|{LAST}[\s.!?؟۔]*$", "", words, flags=re.I) or text
    whole = re.sub(rf"^{FIRST}|(?:[\s,]+please)?[\s.!?؟۔]*$", "", words, flags=re.I)
    plain = " ".join(re.sub(r"[^\w\s%]|_", " ", said.lower().translate(FOLD)).split())
    app = OPEN.fullmatch(plain)
    if plain in OPENS or app and app[1] in OPENS:
        return ("open", app[1] if app else plain)
    for table, sentence in ((PLAIN, plain), (TOLD, whole), (TOLD, said), (SAID, said)):
        for pattern, answer in table:
            if found := pattern.fullmatch(sentence):
                return answer(*found.groups()) if callable(answer) else answer
    return None
