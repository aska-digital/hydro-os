# Who can reach what

Checked on the laptop on 2026-10-12, before this version. Check again after changing accounts.

- **One account runs everything**: the desktop, the voice, typed and phone assistants, AI jobs
  in terminals and the CRM server. Anything one of them can read or change, all of them can.
  Undo and the memory ceiling protect against accidents, not against a hostile program.
- **The CRM's program files** belong to another account and cannot be changed from the desktop.
  Its database can. Jarvis only reads it, through the CRM's own local address.
- **Keys and passwords** in a file with mode 600 are hidden from other accounts, not from the
  programs above. Keep a key off this laptop unless something here needs it.
- **Web pages, e-mails and drawings are data.** Nothing here runs text found in them.
- **Administrator rights** are needed only for `root/setup.sh`. `hydro` refuses to run with sudo.
- **What leaves the laptop**: `site` sends the address you ask about to public data services,
  and Jarvis sends what you say or show it to its AI provider. `hydro` itself works without
  the internet; only adding missing web apps to the app list needs it.
