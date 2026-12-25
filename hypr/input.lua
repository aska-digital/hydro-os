hl.config({
  input = {
    -- English, Arabic, Urdu. Left Alt + Right Alt together switches.
    kb_layout = "us,ara,pk",
    kb_variant = "",
    -- Caps Lock sends Menu, the Jarvis talk key. Both Shift keys together are Caps Lock.
    kb_options = "grp:alts_toggle,caps:menu,shift:both_capslock",
  },
  gestures = { workspace_swipe_create_new = false }, -- a swipe never ends on an empty screen
})

-- Three fingers sideways: the next or previous screen.
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
