"""Longer explanations for the info bubble (mouse resting on a menu entry). Key = English label of the entry."""
from . import extensions
from .i18n import t

HINTS = {
    # display
    "Picture filter": "How the game picture is enlarged. Sharp: crisp pixels. Soft: smoothed, looks more blurry. "
                      "LCD grid: fine lines like on a handheld display.",
    "Whole-number scaling only": "Enlarges by whole factors only (2×, 3×, …). All pixels then have the same size, "
                                 "but a black border may remain.",
    "Full screen": "Uses the whole screen. F11 or Alt+Enter switch as well.",
    "VSync": "Synchronises the picture with the monitor: smoother and without tearing. "
             "May add a very small input delay.",
    "Show frame rate": "Shows the current frames per second at the top right, to check that a game runs smoothly.",
    "GB colours": "Colours for GB games without colour support: colourised, classic green, "
                  "or enhanced colours with a border if the game contains them. Applies when a game is started.",
    "Colour correction (GBA/GBC)": "Adjusts the very strong colours of GBA/GBC games to the paler look of a "
                                   "handheld display. Applies when a game is started.",
    "Interface size": "Makes texts and buttons of the program larger or smaller.",
    "Language": "Language of the program. NDS games that contain several languages use it, too.",
    # audio
    "Volume": "Overall volume of the program.",
    "Audio buffer": "How much sound is buffered. Smaller = more direct, but may crackle. Larger = more stable. "
                    "64 ms is a good compromise.",
    # gameplay
    "Fast-forward speed": "How fast the game runs while fast-forwarding. In a game: F switches it on and off, "
                          "hold Tab for a short boost, + / − change the speed.",
    "Slow motion": "Speed while slow motion is held, for example for difficult passages.",
    "Rewind (hold R)": "Keeps the last moments in memory so that you can rewind while holding R. GB, GBC and GBA only.",
    "Remember the moment on exit": "Saves the exact moment when you leave a game. "
                                   "Next time you can go on from there with “Resume”.",
    "Pause when the window is inactive": "The game stops as soon as you switch to another window.",
    # controls
    "Set up step by step": "Also sets up unknown gamepads. Release sticks and triggers first. Press and release every "
                           "button that is shown. Del skips a step, Esc cancels.",
    "Stick dead zone": "How far a stick has to move before a direction is recognised. Increase it if the "
                       "character moves on its own.",
    "Reset the setup of this device": "Removes only the manual setup of this controller model. "
                                      "Known controllers are then recognised automatically again.",
    "Key bindings …": "Keyboard and controller buttons for games and program functions. Several sets can be saved.",
    "Show all keys": "All keys and shortcuts at a glance.",
    "Active set": "The set of key bindings that is in use.",
    "Game buttons …": "Keys for A, B, D-pad, Start and so on.",
    "Program functions …": "Keys for saving, loading, fast-forward, screenshot, menu and so on.",
    "Save as a new set …": "Saves the current bindings as a copy with a new name.",
    "Rename the active set …": "Gives the active set a new name.",
    "Delete the active set": "Deletes the active set (the last one always remains).",
    "Reset the active set": "Sets all keys of the active set back to the defaults.",
    # folders
    "Open the screenshots folder": "Opens the folder with your screenshots.",
    "Open the saves folder": "Opens the folder with the save files written by the games.",
    "Games folder": "The folder that is searched for your games, including its sub-folders.",
    "Import from another folder …": "Copies saves, save states, cheats and play times from the data folder of an earlier "
                                    "version. Newer files are never overwritten and the source stays unchanged.",
    # in-game menu
    "Continue": "Closes the menu and continues the game.",
    "Save to slot {slot}": "Saves the exact moment to the active slot, independent of saving inside the game. "
                           "Keys 1–9, 0 or F5 do the same.",
    "Load from slot {slot}": "Loads the moment from the active slot. Unsaved progress is lost. "
                             "Ctrl + digit or F8 do the same.",
    "Active slot": "Which of the 10 slots is used for saving and loading.",
    "All save states …": "View, load, overwrite or delete all slots with preview picture and date.",
    "Screen layout": "Arrangement of the two NDS screens. F3 switches, F4 swaps top and bottom.",
    "Screenshot": "Saves a picture of the game in the screenshots folder.",
    "Cheats …": "Add cheat codes and switch them on or off.",
    "Settings …": "Picture, sound, speed and controls.",
    "Advanced core options …": "Settings of the emulation core. Only change them if you know what they do.",
    "Reset the game …": "Restarts the game as if it had been switched off and on. Unsaved progress is lost.",
    "Back to the library": "Leaves the game. The current moment is saved so that you can resume.",
    "Quit": "Closes the program. The current moment is saved so that you can resume.",
    "Resume": "Go on exactly where you left the game.",
    "Start normally": "Starts the game with its title screen. Progress saved inside the game is kept.",
    "Second save file": "A separate save file of the same game. It is created when a game runs in two windows.",
    "Choose a cover picture …": "Shows a picture of your choice in the library. The picture is copied.",
}


def hint_for(label, fallback="") -> str:
    key = getattr(label, "key", None)
    return t(HINTS[key]) if key in HINTS else str(fallback)


extensions.patch("hints", globals())
