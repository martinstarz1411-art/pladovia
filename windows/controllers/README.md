# Controller mappings

`gamecontrollerdb.txt` is an unmodified snapshot of the community SDL2 mapping database,
downloaded on 2026-12-21 from:

https://raw.githubusercontent.com/mdqinc/SDL_GameControllerDB/master/gamecontrollerdb.txt

Project: https://github.com/mdqinc/SDL_GameControllerDB

The upstream Zlib license is included in `LICENSE`.
SDL loads the file at application startup using `SDL_GAMECONTROLLERCONFIG_FILE`.
An explicit environment override is respected. No network request is made at runtime.

Buttons are mapped by position, not by label (`SDL_GAMECONTROLLER_USE_BUTTON_LABELS=0`).
Device-specific manual calibrations are stored in the application's `config.json`,
under `controller_mappings`, independently of keyboard/game action profiles.
