"""Shared end-to-end question cases across all KG domains.

The dashboard and orchestrator smoke test share these expected epistemic
states. A blocked default or absent fact is unknown, not a negative answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TruthStatus = Literal["confirmed", "refuted", "unknown", "conflicted", "ungrounded"]


@dataclass(frozen=True)
class Case:
    question: str
    expected_truth_status: TruthStatus
    domain: str
    note: str = ""


CASES: list[Case] = [
    # --- Core: birds / mammals (the canonical Pinguin family) -------------
    Case("Can pingu fly?", "unknown", "animals", "explicit flightlessness is not mapped to can_fly"),
    Case("Kann pingu fliegen?", "unknown", "animals", "German form; blocked default is not a negative fact"),
    Case("Can tweety fly?", "confirmed", "animals", "sparrow -> default fires"),
    Case("Does perry live_birth?", "unknown", "animals", "platypus blocks the default; no negative live_birth assertion"),
    Case("Does rex live_birth?", "confirmed", "animals", "dog -> mammal default fires"),
    Case("Does rex flight_ability?", "unknown", "animals", "no positive or negative property assertion"),

    # --- Vehicles: wheels + fuel defaults ---------------------------------
    Case("Does corolla burns_fuel?", "confirmed", "vehicles", "petrol car -> default fires"),
    Case("Does model_s burns_fuel?", "unknown", "vehicles", "electric exception blocks the default"),
    Case("Does maglev burns_fuel?", "unknown", "vehicles", "electric maglev blocks the fuel default"),
    Case("Does prius burns_fuel?", "confirmed", "vehicles", "hybrid still burns fuel"),
    Case("Does pinta has_wheels?", "unknown", "vehicles", "sailboat exception blocks the default"),
    Case("Does cessna has_wheels?", "confirmed", "vehicles", "airplane has wheels -> default fires"),
    Case("Does rosebud has_wheels?", "unknown", "vehicles", "sled exception blocks the default"),
    Case("Does huey has_wheels?", "unknown", "vehicles", "helicopter exception blocks the default"),
    Case("Does m1_abrams has_wheels?", "unknown", "vehicles", "tracked vehicle blocks the default"),
    Case("Does maglev has_wheels?", "unknown", "vehicles", "maglev blocks both defaults"),

    # --- Materials: solid-at-room-temp + insulator defaults ---------------
    Case("Does mercury solid_at_room_temp?", "unknown", "materials", "liquid exception blocks the default"),
    Case("Does iron solid_at_room_temp?", "confirmed", "materials", "iron solid -> default fires"),
    Case("Does gold solid_at_room_temp?", "confirmed", "materials", "gold solid -> default fires"),
    Case("Does carbon insulates_electricity?", "unknown", "materials", "graphite exception blocks the default"),
    Case("Does silicon insulates_electricity?", "unknown", "materials", "semiconductor exception blocks the default"),
    Case("Does sulfur insulates_electricity?", "confirmed", "materials", "sulfur insulates -> default fires"),

    # --- Biology deepening: oviparity / gills / insect flight -------------
    Case("Does boa_constrictor oviparous?", "unknown", "biology", "viviparous snake blocks the default"),
    Case("Does ball_python oviparous?", "confirmed", "biology", "python lays eggs -> default fires"),
    Case("Does rattlesnake oviparous?", "unknown", "biology", "live-bearing snake blocks the default"),
    Case("Does african_lungfish breathes_water?", "unknown", "biology", "air-breather exception blocks the default"),
    Case("Does great_white breathes_water?", "confirmed", "biology", "shark -> default fires"),
    Case("Can fire_ant fly?", "unknown", "biology", "wingless worker ant blocks the default"),
    Case("Can honeybee fly?", "confirmed", "biology", "bee flies -> default fires"),
    Case("Can emu_bird fly?", "unknown", "biology", "flightless bird blocks the default"),
    Case("Can cassowary_bird fly?", "unknown", "biology", "flightless bird blocks the default"),
    Case("Can peregrine fly?", "confirmed", "biology", "falcon flies -> default fires"),

    # --- Robustness: must surface, not crash ------------------------------
    Case("Can flarfle fly?", "ungrounded", "edge", "unknown entity -> ungrounded"),
    Case("Tell me about pingu", "ungrounded", "edge", "not a yes/no question -> ungrounded"),
]
