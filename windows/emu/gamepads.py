"""SDL gamepads and configurable DirectInput/USB joysticks.

All logical names refer to physical positions (a = bottom, b = right, x = left, y = top).
Unknown devices are calibrated once and stored by GUID, not connection index.
"""
from __future__ import annotations

import os

import pygame
from pygame._sdl2 import controller as sdl_ctrl

from .config import RES
from .i18n import t


def configure_sdl():
    # Must run before pygame.init()/SDL controller enumeration.
    os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"
    for hint in ("SDL_JOYSTICK_HIDAPI", "SDL_JOYSTICK_HIDAPI_PS4",
                 "SDL_JOYSTICK_HIDAPI_PS5", "SDL_JOYSTICK_HIDAPI_SWITCH",
                 "SDL_JOYSTICK_HIDAPI_JOY_CONS", "SDL_JOYSTICK_HIDAPI_COMBINE_JOY_CONS"):
        os.environ.setdefault(hint, "1")
    database = os.path.join(RES, "controllers", "gamecontrollerdb.txt")
    if os.path.isfile(database):
        os.environ.setdefault("SDL_GAMECONTROLLERCONFIG_FILE", database)


BUTTONS = dict(zip(
    ("a", "b", "x", "y", "back", "guide", "start", "leftstick", "rightstick",
     "leftshoulder", "rightshoulder", "dpup", "dpdown", "dpleft", "dpright"),
    range(15)))
AXES = dict(zip(("leftx", "lefty", "rightx", "righty", "triggerleft", "triggerright"), range(6)))
# English texts, translated where they are shown
LABELS = {
    "a": "Bottom button", "b": "Right button", "x": "Left button", "y": "Top button",
    "back": "− / Share / Back", "start": "+ / Options / Start", "guide": "Home button",
    "leftshoulder": "L / L1 / LB", "rightshoulder": "R / R1 / RB",
    "triggerleft": "ZL / L2 / LT", "triggerright": "ZR / R2 / RT",
    "leftstick": "L3", "rightstick": "R3",
    "dpup": "D-pad ↑", "dpdown": "D-pad ↓", "dpleft": "D-pad ←", "dpright": "D-pad →",
    "leftx-": "Left stick ←", "leftx+": "Left stick →", "lefty-": "Left stick ↑", "lefty+": "Left stick ↓",
    "rightx-": "Right stick ←", "rightx+": "Right stick →", "righty-": "Right stick ↑", "righty+": "Right stick ↓",
}
SETUP_STEPS = [
    ("dpup", "D-pad up"), ("dpdown", "D-pad down"), ("dpleft", "D-pad left"), ("dpright", "D-pad right"),
    ("b", "Right button"), ("a", "Bottom button"), ("y", "Top button"), ("x", "Left button"),
    ("start", "+ / Options / Start"), ("back", "− / Share / Back"),
    ("leftshoulder", "Left shoulder button (L / L1 / LB)"),
    ("rightshoulder", "Right shoulder button (R / R1 / RB)"),
    ("lefty-", "Left stick up"), ("lefty+", "Left stick down"),
    ("leftx-", "Left stick left"), ("leftx+", "Left stick right"),
    ("triggerleft", "Left trigger (ZL / L2 / LT)"),
    ("triggerright", "Right trigger (ZR / R2 / RT)"),
    ("leftstick", "Press the left stick (L3)"), ("rightstick", "Press the right stick (R3)"),
    ("guide", "Home button (optional)"),
]


class Device:
    def __init__(self, index, config):
        self.joystick = pygame.joystick.Joystick(index)
        self.instance_id = self.joystick.get_instance_id()
        self.guid = self.joystick.get_guid()
        self.name = self.joystick.get_name()
        self.controller = sdl_ctrl.Controller(index) if sdl_ctrl.is_controller(index) else None
        self.config = config
        self.neutral = self.calibrate()
        self.previous = set()

    @property
    def custom(self):
        return self.config.get("controller_mappings", {}).get(self.guid)

    @property
    def ready(self):
        return self.controller is not None or bool(self.custom)

    def calibrate(self):
        # Capture trigger rest (-1 or 0); suppress small stick drift around zero.
        return [v if abs(v) > 0.8 else 0.0
                for v in (self.joystick.get_axis(i) for i in range(self.joystick.get_numaxes()))]

    def raw(self, deadzone=0.5, neutral=None):
        joy = self.joystick
        rest = self.neutral if neutral is None else neutral
        names = {f"button{i}" for i in range(joy.get_numbuttons()) if joy.get_button(i)}
        for i in range(joy.get_numhats()):
            x, y = joy.get_hat(i)
            for direction, active in (("left", x < 0), ("right", x > 0),
                                      ("up", y > 0), ("down", y < 0)):
                if active:
                    names.add(f"hat{i}:{direction}")
        for i in range(joy.get_numaxes()):
            base = rest[i] if i < len(rest) else 0.0
            delta = joy.get_axis(i) - base
            # Normalize -1..1 triggers to 0..1, unlike centered sticks.
            if abs(base) > 0.8:
                delta /= 2
            if abs(delta) > deadzone:
                names.add(f"axis{i}{'+' if delta > 0 else '-'}")
        return names

    def poll(self, deadzone):
        if self.custom:
            raw = self.raw(deadzone, self.custom.get("neutral", self.neutral))
            return {name for name, binding in self.custom.get("bindings", {}).items() if binding in raw}
        if not self.controller:
            return set()
        ctrl = self.controller
        names = {name for name, button in BUTTONS.items() if ctrl.get_button(button)}
        for name, axis in AXES.items():
            value = ctrl.get_axis(axis) / 32768
            if name.startswith("trigger"):
                if value > 0.35:
                    names.add(name)
            else:
                token = name + ("+" if value > 0 else "-")
                # Hysteresis prevents stick jitter from repeatedly pressing keys.
                threshold = deadzone * 0.75 if token in self.previous else deadzone
                if abs(value) > threshold:
                    names.add(token)
        self.previous = names
        return names

    def close(self):
        if self.controller:
            self.controller.quit()
        self.joystick.quit()


class Gamepads:
    def __init__(self, config, notify):
        self.config, self.notify = config, notify
        self.devices = {}
        self.states = {}

    def scan(self):
        for index in range(pygame.joystick.get_count()):
            self.add(index)

    def add(self, index):
        try:
            instance = pygame.joystick.Joystick(index).get_instance_id()
            if instance in self.devices:
                return  # SDL emits both JOYDEVICEADDED and CONTROLLERDEVICEADDED.
            device = Device(index, self.config)
            self.devices[instance] = device
            if device.ready:
                self.notify(t("Controller connected: {name}", name=device.name))
            else:
                self.notify(t("Controller connected: {name} – please set it up in the controller menu", name=device.name))
        except pygame.error as exc:
            self.notify(t("Controller could not be opened: {error}", error=exc))

    def remove(self, instance):
        device = self.devices.pop(instance, None)
        self.states.pop(instance, None)
        if device:
            try:
                device.close()
            except pygame.error:
                pass
            self.notify(t("Controller disconnected: {name}", name=device.name))

    def poll(self):
        try:
            deadzone = max(0.15, min(0.8, float(self.config.get("controller_deadzone", 0.4))))
        except (ValueError, TypeError):
            deadzone = 0.4
        states = {}
        for instance, device in list(self.devices.items()):
            try:
                states[instance] = device.poll(deadzone)
            except pygame.error:
                self.remove(instance)
        self.states = states
        return set().union(*states.values()) if states else set()

    def menu_chord(self):
        # Never combine Start on one device with Back on another device.
        return any({"back", "start"} <= state for state in self.states.values())

    def close(self):
        for instance in list(self.devices):
            self.remove(instance)
