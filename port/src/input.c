/* Pads and keyboard for player 1. Scripted test runs (RECOMP_PAD_SCRIPT,
 * RECOMP_PAD_PRESS or PORT_SHOT) leave this off: the toolkit's own path plays
 * the script, and a key pressed at the desk cannot disturb a test. */
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include "input_host.h"

static const struct { int control; const char *keys; } s_keys[] = {
    { INPUT_LSTICK_UP, "w" }, { INPUT_LSTICK_DOWN, "s" }, { INPUT_LSTICK_LEFT, "a" }, { INPUT_LSTICK_RIGHT, "d" },
    { INPUT_DPAD_UP, "up" }, { INPUT_DPAD_DOWN, "down" }, { INPUT_DPAD_LEFT, "left" }, { INPUT_DPAD_RIGHT, "right" },
    { INPUT_START, "enter" }, { INPUT_BACK, "backspace" },
    { INPUT_A, "space, k" }, { INPUT_B, "l" }, { INPUT_X, "j" }, { INPUT_Y, "i" },
    { INPUT_BLACK, "u" }, { INPUT_WHITE, "o" }, { INPUT_LEFT_TRIGGER, "q" }, { INPUT_RIGHT_TRIGGER, "e" },
    { INPUT_LEFT_THUMB, "z" }, { INPUT_RIGHT_THUMB, "c" },
    { INPUT_RSTICK_UP, "numpad8" }, { INPUT_RSTICK_DOWN, "numpad2" },
    { INPUT_RSTICK_LEFT, "numpad4" }, { INPUT_RSTICK_RIGHT, "numpad6" },
};

void host_input_start(void)
{
    InputHostConfig cfg;
    char count[8];
    int i;
    if (getenv("PORT_SHOT") || getenv("RECOMP_PAD_SCRIPT") || getenv("RECOMP_PAD_PRESS"))
        return;
    xbox_HostInputDefaults(&cfg);
    cfg.keyboard = INPUT_HOST_KEYBOARD_MERGE;
    for (i = 0; i < (int)(sizeof(s_keys) / sizeof(s_keys[0])); i++)
        if (input_bindings_parse(&cfg.keys, s_keys[i].control, s_keys[i].keys))
            fprintf(stderr, "[INPUT] unknown key in \"%s\"\n", s_keys[i].keys);
    xbox_HostInputStart(&cfg);
    if (!getenv("RECOMP_USB_PADS")) {
        snprintf(count, sizeof(count), "%d", xbox_HostInputPlayerCount());
        _putenv_s("RECOMP_USB_PADS", count);
    }
}

/* From the window's thread. */
void host_input_message(UINT m, WPARAM w, LPARAM l)
{
    if (!xbox_HostInputActive())
        return;
    if (m == WM_KEYDOWN && !(l & (1 << 30)))
        xbox_HostInputKey((int)w, 1);
    else if (m == WM_KEYUP)
        xbox_HostInputKey((int)w, 0);
    else if (m == WM_SETFOCUS || m == WM_KILLFOCUS)
        xbox_HostInputFocus(m == WM_SETFOCUS);
}
