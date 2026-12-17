# SPDX-License-Identifier: CPAL-1.0
#
# The contents of this file are subject to the Common Public Attribution License Version
# 1.0 (the “License”); you may not use this file except in compliance with the License.
# You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
# License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
# been added to cover use of software over a computer network and provide for limited
# attribution for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
# Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
# The Original Code is Miai Riichi Viewer.
# The Initial Developer of the Original Code is nanomena.
# All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
# Reserved.
"""MJAI event fields shared by tracker and model-free transport boundaries."""

from __future__ import annotations

import json
from riichi_runtime.rules.errors import MahjongInputError

from .table_rules import TABLES, YONMA, TableRules

SEATS = YONMA.players
EVENT_LIMIT = 4096
EVENT_BYTES = 512 * 1024

EVENT_FIELDS = {
    "start_game": (), "end_game": (), "end_kyoku": (), "ryukyoku": (),
    "start_kyoku": ("oya", "kyoku", "bakaze", "honba", "kyotaku", "scores", "tehais", "dora_marker"),
    "tsumo": ("actor", "pai"), "dahai": ("actor", "pai", "tsumogiri"), "reach": ("actor",),
    "reach_accepted": ("actor",),
    "chi": ("actor", "target", "pai", "consumed"), "pon": ("actor", "target", "pai", "consumed"),
    "daiminkan": ("actor", "target", "pai", "consumed"), "ankan": ("actor", "consumed"),
    "kakan": ("actor", "pai"), "dora": ("dora_marker",), "hora": ("actor", "target"),
    "restore_kyoku": ("snapshot",), "observed_decision": ("event", "legal"),
}
_STREAM_FIELDS = {**EVENT_FIELDS, "kita": ("actor", "pai")}
EXCERPT = 400  # characters of an event a problem quotes: a client may send an event of any size


def excerpt(event: object) -> str:
    """``event`` as a problem quotes it, cut to ``EXCERPT`` characters."""

    text = repr(event)
    return text if len(text) <= EXCERPT else f"{text[:EXCERPT]}... ({len(text)} characters)"


def check_fields(event: object, contract: dict[str, tuple[str, ...]], what: str, *, error_type: type[MahjongInputError] = MahjongInputError) -> str:
    """``event``'s kind, once it names every field its kind requires; an unknown kind or a missing field is refused."""

    return _check_event(event, contract, what, YONMA.seats, error_type)


def _check_event(event: object, contract: dict[str, tuple[str, ...]], what: str,
                 seats: range, error_type: type[MahjongInputError]) -> str:
    if not isinstance(event, dict) or event.get("type") not in contract:
        raise error_type(f"Not a known {what}: {excerpt(event)}.")
    kind = event["type"]
    missing = set(contract[kind]) - event.keys()
    if missing:
        raise error_type(f"{kind} lacks required fields: {', '.join(sorted(missing))}.")
    for field in ("actor", "target"):
        if field in event and (type(event[field]) is not int or event[field] not in seats):
            raise error_type(f"Invalid {field} seat.")
    if "tsumogiri" in event and type(event["tsumogiri"]) is not bool:
        raise error_type("A discard's tsumogiri must be a boolean.")
    return kind


def _opening_rules(events: list[dict]) -> TableRules | None:
    """A delta can begin mid-hand. Only the game's opening declares a variant."""
    if events and isinstance(events[0], dict) and events[0].get("type") == "start_game":
        players = events[0].get("num_players")
        if type(players) is int:
            return TABLES.get(players)
    return None


def check_table_events(events: list[dict], rules: TableRules) -> None:
    """Validate a hand or delta against its real game opening, independent of transport size."""
    fields = _STREAM_FIELDS if rules.kita else EVENT_FIELDS
    for event in events:
        kind = _check_event(event, fields, "stream event", rules.seats, MahjongInputError)
        if kind == "chi" and kind not in rules.calls:
            raise MahjongInputError("Three-player Mahjong has no chi.")
        if kind == "kita" and event["pai"] != "N":
            raise MahjongInputError("North extraction requires N.")


def check_stream(events: object) -> list[dict]:
    """Validate a bounded event delta without constructing rules or a model."""
    if type(events) is not list or len(events) > EVENT_LIMIT:
        raise MahjongInputError("A seat delta is a list of at most 4096 MJAI events.")
    rules = _opening_rules(events)
    fields = _STREAM_FIELDS if rules is None or rules.kita else EVENT_FIELDS
    seats = range(max(TABLES)) if rules is None else rules.seats
    for event in events:
        _check_event(event, fields, "stream event", seats, MahjongInputError)
    try:
        encoded = json.dumps(events, allow_nan = False, separators = (",", ":")).encode()
    except (ValueError, TypeError) as error:
        raise MahjongInputError("MJAI events must contain finite JSON data.") from error
    if len(encoded) > EVENT_BYTES:
        raise MahjongInputError("A seat delta exceeds 512 KiB of encoded events.")
    return events


def action_key(event: dict) -> str:
    """The source play and reaction identity; a reach's discard follows it."""
    if event.get("type") == "reach":
        return "reach"
    return json.dumps([event.get("type"), event.get("pai"), event.get("tsumogiri"), sorted(event.get("consumed", []))])


def follows_action(seat: int, answer: dict, events: list[dict]) -> bool:
    """Whether the next own recorded play follows the last selected reaction."""
    played = {"dahai", "reach", "chi", "pon", "daiminkan", "ankan", "kakan", "kita", "hora", "ryukyoku"}
    for event in events:
        if event.get("actor") == seat and event.get("type") in played:
            return action_key(event) == action_key(answer)
    return True  # A claim may be beaten by someone else's, with no own source play.


def check_view(events: list[dict], seat: int) -> None:
    """The complete-event seat protocol never sends another private source."""
    rules = _opening_rules(events)
    for index, event in enumerate(events):
        kind = event.get("type")
        if kind == "start_game" and index:
            raise MahjongInputError("One input holds one game.")
        if kind in ("restore_kyoku", "observed_decision"):
            raise MahjongInputError("A game is sent from its real event history.")
        if kind == "start_kyoku":
            hands = event.get("tehais")
            if (type(hands) is not list or len(hands) not in TABLES or rules is not None and len(hands) != rules.players
                    or any(type(hand) is not list or owner != seat and any(tile != "?" for tile in hand)
                           for owner, hand in enumerate(hands))):
                raise MahjongInputError('Other seats\' hands must be hidden as "?".')
        if kind == "tsumo" and event.get("actor") != seat and event.get("pai") != "?":
            raise MahjongInputError('Other seats\' draws must be hidden as "?".')


def private(event: dict, seat: int) -> dict:
    """``event`` as ``seat`` receives it: its own id, its own deal and draws; hand-end reveals are public."""

    if event["type"] == "start_game":
        return dict(event, id = seat)
    if event["type"] == "start_kyoku":
        return dict(event, tehais = [hand if owner == seat else ["?"] * len(hand)
                                     for owner, hand in enumerate(event["tehais"])])
    if event["type"] == "tsumo" and event["actor"] != seat:
        return dict(event, pai = "?")
    return event
