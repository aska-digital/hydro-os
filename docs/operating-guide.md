# Daily guide

## Finding your way
- **Super + Space** opens Home. Type a word or pick a row.
- Every app has its own full-size screen. The number keys jump to them: see `key-card.md`,
  or press **Super + K**.
- Documents and Files open on top of the app you are in. **Super + W** closes them and
  brings that app back.
- Hold **Caps Lock** and speak to ask Jarvis.

## A job from start to finish
1. **Home > Jobs > New job.** That job stays the open one: notes and new drawings go to it until you open another.
2. **Photos** from the phone: Home > Jobs > Add photos.
3. **Drawings**: in Files, right-click the PDF and choose **Open in Drawings**. A copy goes into the job.
4. **Quote**: tick the sheets in Drawings and press **Quote these sheets**, or right-click the PDF and choose
   **Quote this drawing**. A quote says DRAFT until your own prices are in it.
5. **Send it**: in the last step of a quote press **Save in the job**. A PDF and an Excel file go to the job's
   Quotes folder. While something is missing or made up, both say DRAFT and why.
6. **Letters**: Home > Jobs > New letter or form. It is saved in the job.

## If something looks wrong
1. Type "OK" in Home and pick **Is my computer OK?** It says what is wrong and what to do.
   `hydro check` in a terminal (**Super + Enter**) says the same.
2. If it began after a change to the desktop, run `hydro undo`.
3. If the keys stop working, Omarchy's own keys come on by themselves. **Super + Enter** still
   opens a terminal: run `hydro apply`.

## Updates
Every few weeks, when no call is coming up, save your work, type "update" in Home, pick **Update
this computer** and restart afterwards.
It brings the whole system up together, after a snapshot when it can make one. Do not install
single packages with `pacman -Sy`: half an update can stop programs from starting.

## Space
- `/tmp` is small and lives in memory. From the next login, programs use `~/.cache/tmp` instead;
  what nobody touched for a week is deleted there. Never keep work in it.
- Old package files: `paccache -r` removes them and keeps the last three versions.

## A runaway program
Each terminal window has a memory ceiling, so a job that grows too big ends by itself and the
desktop stays usable. If a big job needs more, start it as
`systemd-run --user --scope COMMAND`, which runs it outside that ceiling.

## The CRM
**Super + R** opens it. If it does not open, wait a few seconds and press again. Do not stop
its server or change its files: ask whoever looks after it.
