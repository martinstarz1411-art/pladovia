"""German texts. Key = English text."""

# the same in both languages
_SAME = ("A", "B", "X (NDS)", "Y (NDS)", "L", "R", "Start", "Select", "VSync", "Name", "10 bit", "16 bit", "Pause",
         "− / Share / Back", "+ / Options / Start", "L / L1 / LB", "R / R1 / RB", "ZL / L2 / LT", "ZR / R2 / RT",
         "L3", "R3", "Cheats", "Cheats …", "Controller", "Controller …", "Controller: {names}", "Slot {slot}",
         "Layout: {name}", "Screenshot", "Import", "Sensor", "Linear", "Enter", "Esc")

TEXTS = {k: k for k in _SAME}
TEXTS.update({
    # time and date
    "{h} h {m} min": "{h} Std. {m} Min.",
    "{m} min": "{m} Min.",
    "never": "nie",
    "%Y-%m-%d %H:%M": "%d.%m.%Y %H:%M",
    # messages in a game
    "Already running in another window – a second save file is used here":
        "Läuft schon in einem anderen Fenster – hier wird ein eigener 2. Spielstand benutzt",
    "{name} is already running in another window": "{name} läuft schon in einem anderen Fenster",
    "Starting {name} …": "{name} wird gestartet …",
    "The game could not be started: {error}": "Das Spiel konnte nicht gestartet werden: {error}",
    "This file is not a supported game: {name}": "Diese Datei ist kein unterstütztes Spiel: {name}",
    "Note: a replacement core is used": "Hinweis: Ein Ersatz-Kern wird verwendet",
    "Resumed where you left off": "Fortgesetzt, wo du aufgehört hast",
    "Could not resume: {error}": "Fortsetzen nicht möglich: {error}",
    "Speed {speed}": "Tempo {speed}",
    "Normal speed": "Normales Tempo",
    "Fast-forward on ({speed})": "Vorspulen an ({speed})",
    "Fast-forward {speed}": "Vorspulen {speed}",
    "Rewinding": "Zurückspulen",
    "Slow motion": "Zeitlupe",
    "Paused": "Pause",
    "Paused (window inactive)": "Pause (Fenster nicht aktiv)",
    "P = continue   O = single frame   Esc = menu": "P = weiter   O = Einzelbild   Esc = Menü",
    "Saved to slot {slot}": "In Slot {slot} gespeichert",
    "Saving is not possible right now": "Speichern ist gerade nicht möglich",
    "Saving failed: {error}": "Speichern fehlgeschlagen: {error}",
    "Slot {slot} is empty": "Slot {slot} ist leer",
    "Slot {slot} loaded": "Slot {slot} geladen",
    "Save state loaded": "Speicherstand geladen",
    "Loading failed: {error}": "Laden fehlgeschlagen: {error}",
    "Screenshot saved: {name}": "Screenshot gespeichert: {name}",
    "The program had to be closed because of an error. Details are in the file {path}":
        "Das Programm musste wegen eines Fehlers beendet werden. Einzelheiten stehen in der Datei {path}",
    "Emulation core not found: {name}": "Emulationskern nicht gefunden: {name}",
    "Incompatible emulation core": "Der Emulationskern passt nicht zu diesem Programm",
    "The core could not load this game.": "Der Kern konnte dieses Spiel nicht laden.",
    "No emulation core available": "Kein Emulationskern vorhanden",
    "This save state belongs to a different emulation core.":
        "Dieser Speicherstand gehört zu einem anderen Emulationskern.",
    # controllers
    "Controller connected: {name}": "Controller verbunden: {name}",
    "Controller connected: {name} – please set it up in the controller menu":
        "Controller verbunden: {name} – bitte im Controller-Menü einrichten",
    "Controller disconnected: {name}": "Controller getrennt: {name}",
    "Controller could not be opened: {error}": "Controller konnte nicht geöffnet werden: {error}",
    "Connected": "Verbunden",
    "none connected": "keiner verbunden",
    "own setup": "eigene Einrichtung",
    "recognised": "erkannt",
    "setup needed": "Einrichtung nötig",
    "No controller connected. Plug it in by USB or pair it in the Windows Bluetooth settings.":
        "Kein Controller verbunden. Per USB anschließen oder in den Bluetooth-Einstellungen von Windows koppeln.",
    "Search again": "Erneut suchen",
    "Menu control": "Bedienung der Menüs",
    "Confirm: right button · Back: bottom button": "Bestätigen: rechter Knopf · Zurück: unterer Knopf",
    "Confirm: bottom button · Back: right button": "Bestätigen: unterer Knopf · Zurück: rechter Knopf",
    "Menu: Home or Select + Start": "Menü: Home oder Select + Start",
    "Confirm button in menus": "Bestätigen-Knopf in Menüs",
    "Automatic follows the labels of the controller. Start always confirms.":
        "Automatisch richtet sich nach der Beschriftung des Controllers. Start bestätigt immer.",
    "Stick dead zone": "Stick-Totzone",
    "Buttons": "Knöpfe",
    "Bottom button": "Unterer Knopf",
    "Right button": "Rechter Knopf",
    "Left button": "Linker Knopf",
    "Top button": "Oberer Knopf",
    "Home button": "Home-Knopf",
    "Home button (optional)": "Home-Knopf (optional)",
    "D-pad ↑": "Steuerkreuz ↑", "D-pad ↓": "Steuerkreuz ↓", "D-pad ←": "Steuerkreuz ←", "D-pad →": "Steuerkreuz →",
    "Left stick ←": "Linker Stick ←", "Left stick →": "Linker Stick →",
    "Left stick ↑": "Linker Stick ↑", "Left stick ↓": "Linker Stick ↓",
    "Right stick ←": "Rechter Stick ←", "Right stick →": "Rechter Stick →",
    "Right stick ↑": "Rechter Stick ↑", "Right stick ↓": "Rechter Stick ↓",
    "Left shoulder button (L / L1 / LB)": "Linke Schultertaste (L / L1 / LB)",
    "Right shoulder button (R / R1 / RB)": "Rechte Schultertaste (R / R1 / RB)",
    "Left stick up": "Linker Stick hoch", "Left stick down": "Linker Stick runter",
    "Left stick left": "Linker Stick links", "Left stick right": "Linker Stick rechts",
    "Left trigger (ZL / L2 / LT)": "Linker Trigger (ZL / L2 / LT)",
    "Right trigger (ZR / R2 / RT)": "Rechter Trigger (ZR / R2 / RT)",
    "Press the left stick (L3)": "Linken Stick drücken (L3)",
    "Press the right stick (R3)": "Rechten Stick drücken (R3)",
    "Release sticks and triggers, then start the setup.": "Sticks und Trigger loslassen, dann die Einrichtung starten.",
    "Set up step by step": "Schritt für Schritt einrichten",
    "Reset the setup of this device": "Einrichtung dieses Geräts zurücksetzen",
    "Missing button: Del  ·  Cancel: Esc (the previous setup is kept)":
        "Fehlender Knopf: Entf  ·  Abbrechen: Esc (die bisherige Einrichtung bleibt)",
    "The controller is recognised automatically again": "Der Controller wird wieder automatisch erkannt",
    "Connect the controller first": "Controller zuerst verbinden",
    "This button is already assigned; press another one or Del":
        "Dieser Knopf ist schon zugeordnet; anderen Knopf oder Entf drücken",
    "Controller set up and saved": "Controller eingerichtet und gespeichert",
    "No buttons were set up; the previous setup is kept":
        "Keine Knöpfe eingerichtet; die bisherige Einrichtung bleibt",
    "Release between steps  ·  Del = skip  ·  Esc = cancel":
        "Zwischen den Schritten loslassen  ·  Entf = überspringen  ·  Esc = abbrechen",
    # library
    "Enter Play   Space Options   Tab Filter   Ctrl+F Search   F1 Settings   F11 Full screen":
        "Enter Spielen   Leertaste Optionen   Tab Filter   Strg+F Suchen   F1 Einstellungen   F11 Vollbild",
    "{n} games found": "{n} Spiele gefunden",
    "Choose the folder with your games": "Ordner mit deinen Spielen wählen",
    "Games folder: {path}  ·  {n} games found": "Spieleordner: {path}  ·  {n} Spiele gefunden",
    "No games yet": "Noch keine Spiele",
    "Choose the folder that contains your own games ({types}).":
        "Wähle den Ordner, in dem deine eigenen Spiele liegen ({types}).",
    "Choose a folder": "Ordner wählen",
    "Search games": "Spiele suchen",
    "Search results": "Suchergebnisse",
    "Nothing found for “{text}”": "Nichts gefunden für „{text}“",
    "No favourites yet – mark games with the heart": "Noch keine Favoriten – markiere Spiele mit dem Herz",
    "All": "Alle",
    "Favourites": "Favoriten",
    "Favourite": "Favorit",
    "{n} versions": "{n} Fassungen",
    "Choose a version": "Fassung wählen",
    "Continue playing": "Weiterspielen",
    "Last played": "Zuletzt gespielt",
    "Play time": "Spielzeit",
    "File size": "Dateigröße",
    "Play time: {time}": "Spielzeit: {time}",
    "Last played: {date}": "Zuletzt gespielt: {date}",
    "Save file available": "Spielstand vorhanden",
    "No save file yet": "Noch kein Spielstand",
    "Can be resumed": "Fortsetzen möglich",
    "Play": "Spielen",
    "Play …": "Spielen …",
    "Resume": "Fortsetzen",
    "Start normally": "Normal starten",
    "Second save file": "2. Spielstand",
    "Choose a cover picture": "Titelbild wählen",
    "Choose a cover picture …": "Titelbild wählen …",
    "Pictures": "Bilder",
    "This picture cannot be read": "Dieses Bild kann nicht gelesen werden",
    "Remove the cover picture": "Titelbild entfernen",
    "Show the file in its folder": "Datei im Ordner anzeigen",
    "Remove from the library (keeps the file)": "Aus der Bibliothek entfernen (Datei bleibt)",
    "Cancel": "Abbrechen",
    "Back": "Zurück",
    # menu in a game
    "Continue": "Weiterspielen",
    "Save to slot {slot}": "Speichern in Slot {slot}",
    "Load from slot {slot}": "Laden aus Slot {slot}",
    "empty": "leer",
    "Active slot": "Aktiver Slot",
    "All save states …": "Alle Speicherstände …",
    "Screen layout": "Bildschirm-Layout",
    "Settings …": "Einstellungen …",
    "Advanced core options …": "Kern-Optionen (Experten) …",
    "Reset the game …": "Spiel zurücksetzen …",
    "Back to the library": "Zurück zur Bibliothek",
    "Quit": "Beenden",
    "Rewind: {n} s available": "Zurückspulen: {n} s verfügbar",
    "Reset the game?": "Spiel zurücksetzen?",
    "Progress that is not saved gets lost. Progress saved inside the game is kept.":
        "Nicht gespeicherter Fortschritt geht verloren. Im Spiel Gespeichertes bleibt erhalten.",
    "No": "Nein",
    "Yes, reset": "Ja, zurücksetzen",
    "The game was reset": "Das Spiel wurde zurückgesetzt",
    "Save states": "Speicherstände",
    "Automatic": "Automatisch",
    "Load": "Laden",
    "Delete": "Löschen",
    "Save here": "Hier speichern",
    "Save here (overwrites)": "Hier speichern (überschreibt)",
    "Save state deleted": "Speicherstand gelöscht",
    "No preview picture": "Kein Vorschaubild",
    "Cheats can damage save files – save first!": "Cheats können Spielstände beschädigen – vorher speichern!",
    "Add a cheat code …": "Cheat-Code hinzufügen …",
    "No cheats yet": "Noch keine Cheats",
    "Del = delete": "Entf = löschen",
    "Enter the cheat code (separate several lines with +):": "Cheat-Code eingeben (mehrere Zeilen mit + trennen):",
    "Name of the cheat:": "Name des Cheats:",
    "Cheat added and switched on": "Cheat hinzugefügt und eingeschaltet",
    # settings
    "Settings": "Einstellungen",
    "Display": "Anzeige", "Display …": "Anzeige …",
    "Sound": "Ton", "Sound …": "Ton …",
    "Speed and saving": "Tempo und Speichern", "Speed and saving …": "Tempo und Speichern …",
    "Library and folders": "Bibliothek und Ordner", "Library and folders …": "Bibliothek und Ordner …",
    "Key bindings": "Tastenbelegung", "Key bindings …": "Tastenbelegung …",
    "Show all keys": "Tastenübersicht anzeigen",
    "Language": "Sprache",
    "System default": "Wie das System",
    "About and licences": "Über und Lizenzen", "About and licences …": "Über und Lizenzen …",
    "On": "An", "Off": "Aus",
    "Picture filter": "Bildfilter",
    "Sharp": "Scharf", "Soft": "Weich", "LCD grid": "LCD-Raster",
    "Whole-number scaling only": "Nur ganzzahlig vergrößern",
    "Full screen": "Vollbild",
    "Show frame rate": "Bildrate anzeigen",
    "GB colours": "Farben für GB-Spiele",
    "Colourised": "Farbig", "Classic green": "Klassisch grün", "Enhanced with border": "Erweitert mit Rahmen",
    "Applies when a game is started": "Wirkt beim nächsten Spielstart",
    "Colour correction (GBA/GBC)": "Farbkorrektur (GBA/GBC)",
    "Interface size": "Größe der Oberfläche",
    "Volume": "Lautstärke",
    "Audio buffer": "Ton-Puffer",
    "32 ms (very direct)": "32 ms (sehr direkt)",
    "64 ms (recommended)": "64 ms (empfohlen)",
    "128 ms (very stable)": "128 ms (sehr stabil)",
    "Fast-forward speed": "Vorspul-Tempo",
    "Unlimited": "Unbegrenzt",
    "Rewind (hold R)": "Zurückspulen (R halten)",
    "Remember the moment on exit": "Beim Beenden den Moment merken",
    "Pause when the window is inactive": "Pause, wenn das Fenster nicht aktiv ist",
    "Games folder": "Spieleordner",
    "Search for games again": "Spiele neu suchen",
    "Folders": "Ordner",
    "Open the games folder": "Spieleordner öffnen",
    "Open the saves folder": "Spielstände-Ordner öffnen",
    "Open the screenshots folder": "Screenshot-Ordner öffnen",
    "Import from another folder …": "Aus anderem Ordner importieren …",
    "Choose the data folder of an earlier version": "Datenordner einer früheren Version wählen",
    "Importing …": "Wird importiert …",
    "Import failed: {error}": "Import fehlgeschlagen: {error}",
    "No saves were found in this folder": "In diesem Ordner wurden keine Spielstände gefunden",
    "Imported: {copied} files, {kept} already up to date": "Importiert: {copied} Dateien, {kept} schon aktuell",
    "{n} failed": "{n} fehlgeschlagen",
    # about
    "Emulator for GB, GBC, GBA and NDS games": "Emulator für GB-, GBC-, GBA- und NDS-Spiele",
    "Free software": "Freie Software",
    "This program is free software under the GNU General Public License, version 3 or later. You may use, study, share "
    "and change it under its terms. It comes with ABSOLUTELY NO WARRANTY.":
        "Dieses Programm ist freie Software unter der GNU General Public License, Version 3 oder neuer. Du darfst es "
        "nach deren Bedingungen benutzen, untersuchen, weitergeben und verändern. Es gibt KEINERLEI GEWÄHRLEISTUNG.",
    "Show the licence": "Lizenz anzeigen",
    "Third-party components": "Komponenten Dritter", "Third-party components …": "Komponenten Dritter …",
    "Source code": "Quellcode",
    "The complete source code is offered together with this program, at the same place where you received it.":
        "Der vollständige Quellcode wird zusammen mit diesem Programm angeboten, an derselben Stelle, von der du es hast.",
    "The complete source code can be downloaded here:": "Den vollständigen Quellcode gibt es hier zum Herunterladen:",
    "Legal notice and contact": "Impressum und Kontakt",
    "Notice": "Hinweis",
    "This program contains no games and no system software. Use only games that you legally own.":
        "Dieses Programm enthält keine Spiele und keine Systemsoftware. Benutze nur Spiele, die du rechtmäßig besitzt.",
    "{name} is an independent project. It is not affiliated with, authorised or endorsed by any console manufacturer "
    "or game publisher. All trademarks belong to their respective owners; system names only describe compatibility.":
        "{name} ist ein unabhängiges Projekt. Es ist mit keinem Konsolenhersteller oder Spieleverlag verbunden und wird "
        "von keinem genehmigt oder unterstützt. Alle Marken gehören ihren jeweiligen Inhabern; Systemnamen beschreiben "
        "nur die Kompatibilität.",
    "Your data": "Deine Daten",
    "The program works offline and sends no data. Saves and settings are stored here:":
        "Das Programm arbeitet offline und sendet keine Daten. Spielstände und Einstellungen liegen hier:",
    "File not found: {name}": "Datei nicht gefunden: {name}",
    # keys
    "All keys": "Alle Tasten",
    "Mouse": "Maus",
    "Left button = touch screen (NDS)   ·   right button = menu":
        "Linke Taste = Touchscreen (NDS)   ·   rechte Taste = Menü",
    "1–9, 0 = save to slot 1–10   ·   Ctrl + digit = load": "1–9, 0 = in Slot 1–10 speichern   ·   Strg + Zahl = laden",
    "Game buttons": "Spieltasten", "Game buttons …": "Spieltasten …",
    "Program functions": "Programmfunktionen", "Program functions …": "Programmfunktionen …",
    "Keyboard": "Tastatur",
    "Default": "Standard",
    "Sets": "Belegungen",
    "Active set": "Aktive Belegung",
    "Set “{name}” is active": "Belegung „{name}“ ist aktiv",
    "Set “{name}” deleted": "Belegung „{name}“ gelöscht",
    "“{name}” already exists": "„{name}“ gibt es schon",
    "“{name}” reset to the defaults": "„{name}“ auf Standard zurückgesetzt",
    "The last set cannot be deleted": "Die letzte Belegung kann nicht gelöscht werden",
    "Name of the new set:": "Name der neuen Belegung:",
    "New name for “{name}”:": "Neuer Name für „{name}“:",
    "Save as a new set …": "Als neue Belegung speichern …",
    "Rename the active set …": "Aktive Belegung umbenennen …",
    "Delete the active set": "Aktive Belegung löschen",
    "Reset the active set": "Aktive Belegung zurücksetzen",
    "Detect or set up a controller …": "Controller erkennen oder einrichten …",
    "Press a key for “{name}” …": "Taste für „{name}“ drücken …",
    "Press a controller button for “{name}” …": "Controller-Knopf für „{name}“ drücken …",
    "Enter = new binding   Del = remove binding": "Enter = neu belegen   Entf = Belegung entfernen",
    "Add a second key": "Zweite Taste hinzufügen",
    "Esc = cancel   Del = remove binding": "Esc = abbrechen   Entf = Belegung entfernen",
    "Enter = OK   Esc = cancel   Ctrl+V = paste": "Enter = OK   Esc = abbrechen   Strg+V = einfügen",
    "↑↓ Select   ←→ Change   Enter OK   Esc Back": "↑↓ Auswahl   ←→ Ändern   Enter OK   Esc Zurück",
    "Del Delete": "Entf Löschen",
    "D-pad up": "Steuerkreuz hoch", "D-pad down": "Steuerkreuz runter",
    "D-pad left": "Steuerkreuz links", "D-pad right": "Steuerkreuz rechts",
    "Open menu": "Menü öffnen",
    "Fast-forward (hold)": "Vorspulen (halten)", "Fast-forward on/off": "Vorspulen an/aus",
    "Speed up": "Schneller", "Slow down": "Langsamer", "Rewind (hold)": "Zurückspulen (halten)",
    "Quick save": "Schnell speichern", "Quick load": "Schnell laden",
    "Previous slot": "Voriger Slot", "Next slot": "Nächster Slot",
    "Single frame (while paused)": "Einzelbild (bei Pause)",
    "NDS: screen layout": "NDS: Bildschirm-Layout", "NDS: swap screens": "NDS: Bildschirme tauschen",
    "NDS: blow into the microphone": "NDS: ins Mikrofon pusten",
    "Turbo A (hold)": "Turbo A (halten)", "Turbo B (hold)": "Turbo B (halten)",
    "Slow motion (hold)": "Zeitlupe (halten)",
    "Arrow ↑": "Pfeil ↑", "Arrow ↓": "Pfeil ↓", "Arrow ←": "Pfeil ←", "Arrow →": "Pfeil →",
    "Enter (number pad)": "Enter (Ziffernblock)", "Space": "Leertaste", "Backspace": "Rücktaste",
    "Left Shift": "Umschalt links", "Right Shift": "Umschalt rechts", "Left Ctrl": "Strg links",
    "Right Ctrl": "Strg rechts", "Left Alt": "Alt links", "Right Alt": "Alt Gr", "Page up": "Bild ↑",
    "Page down": "Bild ↓", "+ (number pad)": "+ (Ziffernblock)", "− (number pad)": "− (Ziffernblock)", "Home": "Pos1",
    "End": "Ende", "Ins": "Einfg", "Caps Lock": "Feststelltaste",
    # layouts
    "Stacked": "Übereinander", "Side by side": "Nebeneinander",
    "Large top + small": "Groß oben + klein", "Large bottom + small": "Groß unten + klein",
    "Hybrid (large top)": "Hybrid (oben groß)", "Hybrid (large bottom)": "Hybrid (unten groß)",
    "Top only": "Nur oberer", "Bottom only (touch)": "Nur unterer (Touch)",
    "Stacked, swapped": "Übereinander, getauscht", "Side by side, swapped": "Nebeneinander, getauscht",
    # core options
    "All other options": "Alle weiteren Optionen",
    "Advanced core options": "Kern-Optionen",
    "Reset all core options": "Alle Kern-Optionen zurücksetzen",
    "Core options reset": "Kern-Optionen zurückgesetzt",
    "Colour palette for GB games": "Farbpalette für GB-Spiele",
    "Palette {n}": "Palette {n}",
    "Greyscale": "Graustufen", "Silver": "Silber", "Turquoise": "Türkis",
    "Blend consecutive frames": "Aufeinanderfolgende Bilder mischen",
    "Simple": "Einfach", "Smart": "Intelligent",
    "LCD afterglow": "LCD-Nachleuchten", "LCD afterglow (fast)": "LCD-Nachleuchten (schnell)",
    "Soften the sound (low-pass filter)": "Ton weicher machen (Tiefpass)",
    "Strength of the low-pass filter": "Stärke des Tiefpasses",
    "Allow opposite directions at once": "Gegensätzliche Richtungen zugleich erlauben",
    "Light sensor level": "Lichtsensor-Stufe",
    "Skip frames": "Bilder überspringen", "Automatic (threshold)": "Automatisch (Schwelle)",
    "Fixed interval": "Fester Abstand", "Skipped frames (fixed interval)": "Übersprungene Bilder (fester Abstand)",
    "Sound interpolation": "Ton-Interpolation", "Cosine": "Kosinus", "Cubic": "Kubisch", "Gaussian": "Gauß",
    "Sound resolution": "Ton-Auflösung",
    "Gap between the screens": "Abstand der Bildschirme",
    "Size ratio of the large layouts": "Größenverhältnis der großen Layouts",
    "Small screens in the hybrid layout": "Kleine Bildschirme im Hybrid-Layout", "Both": "Beide", "One": "Einer",
    "Size of the second screen": "Größe des zweiten Bildschirms",
    "Touch cursor": "Touch-Zeiger", "Hide after a while": "Nach einer Weile ausblenden",
    "While touching": "Beim Berühren", "Always": "Immer",
    "Microphone key produces": "Mikrofon-Taste erzeugt", "Silence": "Stille", "Blowing": "Pusten", "Noise": "Rauschen",
    "Second cartridge slot": "Zweiter Modulschacht", "Rumble": "Vibration", "Memory expansion": "Speichererweiterung",
    "Light sensor 1": "Lichtsensor 1", "Light sensor 2": "Lichtsensor 2", "Light sensor 3": "Lichtsensor 3",
    "Motion sensor 1": "Bewegungssensor 1", "Motion sensor 2": "Bewegungssensor 2",
    "Fast processor emulation": "Schnelle Prozessor-Emulation",
    "Draw 3D graphics in parallel": "3D-Grafik parallel zeichnen",
    "Clock": "Uhr", "Real time": "Echtzeit", "Synchronised": "Synchronisiert", "Shifted": "Verschoben",
    "Fixed start": "Fester Beginn",
    # info bubbles
    "How the game picture is enlarged. Sharp: crisp pixels. Soft: smoothed, looks more blurry. "
    "LCD grid: fine lines like on a handheld display.":
        "Wie das Spielbild vergrößert wird. Scharf: klare Pixel. Weich: geglättet, wirkt unschärfer. "
        "LCD-Raster: feine Linien wie bei einem Handheld-Display.",
    "Enlarges by whole factors only (2×, 3×, …). All pixels then have the same size, but a black border may remain.":
        "Vergrößert nur um ganze Faktoren (2×, 3×, …). Alle Pixel sind dann gleich groß, dafür bleibt evtl. ein "
        "schwarzer Rand.",
    "Uses the whole screen. F11 or Alt+Enter switch as well.":
        "Benutzt den ganzen Bildschirm. Umschalten geht auch mit F11 oder Alt+Enter.",
    "Synchronises the picture with the monitor: smoother and without tearing. May add a very small input delay.":
        "Gleicht das Bild mit dem Monitor ab: flüssiger und ohne Zerreißen. Kann die Eingabe minimal verzögern.",
    "Shows the current frames per second at the top right, to check that a game runs smoothly.":
        "Zeigt oben rechts die Bilder pro Sekunde, um zu prüfen, ob ein Spiel flüssig läuft.",
    "Colours for GB games without colour support: colourised, classic green, or enhanced colours with a border if the "
    "game contains them. Applies when a game is started.":
        "Farben für GB-Spiele ohne Farbunterstützung: farbig, klassisch grün oder erweiterte Farben mit Rahmen, falls "
        "das Spiel sie enthält. Wirkt beim nächsten Spielstart.",
    "Adjusts the very strong colours of GBA/GBC games to the paler look of a handheld display. Applies when a game is "
    "started.":
        "Passt die sehr kräftigen Farben von GBA-/GBC-Spielen an das blassere Bild eines Handheld-Displays an. "
        "Wirkt beim nächsten Spielstart.",
    "Makes texts and buttons of the program larger or smaller.": "Macht Texte und Knöpfe des Programms größer oder kleiner.",
    "Language of the program. NDS games that contain several languages use it, too.":
        "Sprache des Programms. NDS-Spiele mit mehreren Sprachen richten sich auch danach.",
    "Overall volume of the program.": "Gesamtlautstärke des Programms.",
    "How much sound is buffered. Smaller = more direct, but may crackle. Larger = more stable. 64 ms is a good "
    "compromise.":
        "Wie viel Ton vorgepuffert wird. Kleiner = direkter, kann aber knacksen. Größer = stabiler. 64 ms ist ein guter "
        "Mittelweg.",
    "How fast the game runs while fast-forwarding. In a game: F switches it on and off, hold Tab for a short boost, "
    "+ / − change the speed.":
        "Wie schnell das Spiel beim Vorspulen läuft. Im Spiel: F schaltet es an und aus, Tab halten spult kurz vor, "
        "+ / − ändern das Tempo.",
    "Speed while slow motion is held, for example for difficult passages.":
        "Tempo, solange die Zeitlupe gehalten wird, z. B. für schwierige Stellen.",
    "Keeps the last moments in memory so that you can rewind while holding R. GB, GBC and GBA only.":
        "Hält die letzten Momente im Speicher, damit du mit gedrückter R-Taste zurückspulen kannst. Nur GB, GBC und GBA.",
    "Saves the exact moment when you leave a game. Next time you can go on from there with “Resume”.":
        "Sichert beim Verlassen eines Spiels den genauen Moment. Beim nächsten Mal geht es dort mit „Fortsetzen“ weiter.",
    "The game stops as soon as you switch to another window.":
        "Das Spiel hält an, sobald du in ein anderes Fenster wechselst.",
    "Also sets up unknown gamepads. Release sticks and triggers first. Press and release every button that is shown. "
    "Del skips a step, Esc cancels.":
        "Richtet auch unbekannte Gamepads ein. Sticks und Trigger zuerst loslassen. Jeden angezeigten Knopf drücken und "
        "wieder loslassen. Entf überspringt, Esc bricht ab.",
    "How far a stick has to move before a direction is recognised. Increase it if the character moves on its own.":
        "Wie weit ein Stick bewegt werden muss, bevor eine Richtung erkannt wird. Erhöhen, wenn sich die Figur von "
        "selbst bewegt.",
    "Removes only the manual setup of this controller model. Known controllers are then recognised automatically again.":
        "Entfernt nur die eigene Einrichtung dieses Controller-Modells. Bekannte Controller werden danach wieder "
        "automatisch erkannt.",
    "Keyboard and controller buttons for games and program functions. Several sets can be saved.":
        "Tasten und Controller-Knöpfe für Spiele und Programmfunktionen. Mehrere Belegungen lassen sich speichern.",
    "All keys and shortcuts at a glance.": "Alle Tasten und Kürzel auf einen Blick.",
    "The set of key bindings that is in use.": "Die Tastenbelegung, die gerade benutzt wird.",
    "Keys for A, B, D-pad, Start and so on.": "Tasten für A, B, Steuerkreuz, Start usw.",
    "Keys for saving, loading, fast-forward, screenshot, menu and so on.":
        "Tasten für Speichern, Laden, Vorspulen, Screenshot, Menü usw.",
    "Saves the current bindings as a copy with a new name.":
        "Speichert die aktuelle Belegung als Kopie unter neuem Namen.",
    "Gives the active set a new name.": "Gibt der aktiven Belegung einen neuen Namen.",
    "Deletes the active set (the last one always remains).":
        "Löscht die aktive Belegung (die letzte bleibt immer erhalten).",
    "Sets all keys of the active set back to the defaults.":
        "Setzt alle Tasten der aktiven Belegung auf die Standardwerte zurück.",
    "Opens the folder with your screenshots.": "Öffnet den Ordner mit deinen Screenshots.",
    "Opens the folder with the save files written by the games.":
        "Öffnet den Ordner mit den Spielständen, die im Spiel gespeichert wurden.",
    "The folder that is searched for your games, including its sub-folders.":
        "Der Ordner, in dem nach deinen Spielen gesucht wird, samt Unterordnern.",
    "Copies saves, save states, cheats and play times from the data folder of an earlier version. Newer files are never "
    "overwritten and the source stays unchanged.":
        "Kopiert Spielstände, Speicherstände, Cheats und Spielzeiten aus dem Datenordner einer früheren Version. Neuere "
        "Dateien werden nie überschrieben, die Quelle bleibt unverändert.",
    "Closes the menu and continues the game.": "Schließt das Menü und setzt das Spiel fort.",
    "Saves the exact moment to the active slot, independent of saving inside the game. Keys 1–9, 0 or F5 do the same.":
        "Speichert den genauen Moment im aktiven Slot, unabhängig vom Speichern im Spiel. Geht auch mit 1–9, 0 oder F5.",
    "Loads the moment from the active slot. Unsaved progress is lost. Ctrl + digit or F8 do the same.":
        "Lädt den Moment aus dem aktiven Slot. Nicht gespeicherter Fortschritt geht verloren. Geht auch mit "
        "Strg + Zahl oder F8.",
    "Which of the 10 slots is used for saving and loading.":
        "Welcher der 10 Speicherplätze zum Speichern und Laden benutzt wird.",
    "View, load, overwrite or delete all slots with preview picture and date.":
        "Alle Slots mit Vorschaubild und Datum ansehen, laden, überschreiben oder löschen.",
    "Arrangement of the two NDS screens. F3 switches, F4 swaps top and bottom.":
        "Anordnung der beiden NDS-Bildschirme. F3 wechselt, F4 tauscht oben und unten.",
    "Saves a picture of the game in the screenshots folder.": "Speichert ein Bild des Spiels im Screenshot-Ordner.",
    "Add cheat codes and switch them on or off.": "Cheat-Codes hinzufügen und an- oder ausschalten.",
    "Picture, sound, speed and controls.": "Bild, Ton, Tempo und Steuerung.",
    "Settings of the emulation core. Only change them if you know what they do.":
        "Einstellungen des Emulationskerns. Nur ändern, wenn du weißt, was sie bewirken.",
    "Restarts the game as if it had been switched off and on. Unsaved progress is lost.":
        "Startet das Spiel neu wie beim Aus- und Einschalten. Nicht gespeicherter Fortschritt geht verloren.",
    "Leaves the game. The current moment is saved so that you can resume.":
        "Verlässt das Spiel. Der aktuelle Moment wird zum Fortsetzen gesichert.",
    "Closes the program. The current moment is saved so that you can resume.":
        "Schließt das Programm. Der aktuelle Moment wird zum Fortsetzen gesichert.",
    "Go on exactly where you left the game.": "Genau dort weiterspielen, wo du das Spiel verlassen hast.",
    "Starts the game with its title screen. Progress saved inside the game is kept.":
        "Startet das Spiel mit dem Titelbildschirm. Im Spiel Gespeichertes bleibt erhalten.",
    "A separate save file of the same game. It is created when a game runs in two windows.":
        "Eigener Spielstand desselben Spiels. Er entsteht, wenn ein Spiel in zwei Fenstern läuft.",
    "Shows a picture of your choice in the library. The picture is copied.":
        "Zeigt ein Bild deiner Wahl in der Bibliothek. Das Bild wird kopiert.",
})
