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
"""Explicit history beliefs: the rest of a hand a rejoin could not watch.

A rejoining provider can state a public position without its ordered past:
every seat's river and calls, the viewer's hand, scores and indicators, but
not how the seats' actions interleave or which discards left the hand from
the draw. A belief completes that past as ordinary MJAI events, from the real
hand trace onwards. Its name travels with the reply, so a completed hand is
never reported as an observed one, and it is deterministic, so replaying the
same real prefix reaches the same stream.

``AllTedashiBelief`` fixes what the position cannot say:

- turn order decides the interleaving; a call lands as late as the rivers
  allow, because each seat's next river tile is tried before a called tile;
- a discard after a call comes from the hand and one after riichi is the
  draw, by the rules, and the viewer's own discards follow from its own hand;
- every other discard comes from the hand;
- with no trace of this hand, the viewer drew what it discarded, which leaves
  its current hand as the opening one.

A position it cannot extend, or one holding a draw it cannot place, is
answered with ``None``: the caller reports that and takes its explicit
unknown-history import.
"""

from __future__ import annotations

from collections import Counter
import copy
from dataclasses import dataclass, field
from typing import NamedTuple, Protocol

SEATS = 4
CALLS = ("chi", "pon", "daiminkan")
SELF_KANS = ("ankan", "kakan")
ENDINGS = ("hora", "ryukyoku", "end_kyoku")


class HistoryBelief(Protocol):
    """A named, replaceable completion of unobserved events, never an actor."""

    @property
    def name(self) -> str: ...

    def complete(self, trace: list[dict], snapshot: dict, seat: int) -> list[dict] | None: ...


class Draw(NamedTuple):
    actor: int


class Open(NamedTuple):
    """A discard the next step passes or, with ``called``, somebody calls."""

    actor: int
    tile: str
    called: bool


class Act(NamedTuple):
    """``actor`` holds its fourteenth tile and has yet to play."""

    actor: int
    declared: bool = False  # its riichi is announced, the tile still owed
    after_call: str | None = None  # the tile a chi or pon just took


class Replacement(NamedTuple):
    """A kan's replacement draw and the phase that follows it."""

    actor: int
    following: object


class Indicator(NamedTuple):
    """An indicator owed before the following phase can proceed."""

    following: object


def _build_kan_phase(actor: int, kind: str) -> object:
    """Closed kans name their indicator before drawing; open/added kans after."""

    action = Act(actor)
    return Indicator(Replacement(actor, action)) if kind == "ankan" else Replacement(actor, Indicator(action))


@dataclass(frozen = True)
class Meld:
    actor: int
    kind: str
    tiles: tuple[str, ...]
    target: int | None = None
    called: str | None = None
    added: str | None = field(default = None, compare = False)

    @classmethod
    def of_event(cls, event: dict) -> Meld:
        kind, actor = event["type"], event["actor"]
        if kind in CALLS:
            return cls(actor, kind, tuple(sorted([event["pai"], *event["consumed"]])), event["target"], event["pai"])
        if kind == "ankan":
            return cls(actor, kind, tuple(sorted(event["consumed"])))
        return cls(actor, kind, tuple(sorted([event["pai"], *event["consumed"]])), added = event["pai"])

    def event(self, target_tile: str | None = None) -> dict:
        if self.kind == "ankan":
            return dict(type = "ankan", actor = self.actor, consumed = list(self.tiles))
        rest = list(self.tiles)
        if self.kind == "kakan":
            rest.remove(self.added)
            return dict(type = "kakan", actor = self.actor, pai = self.added, consumed = rest)
        rest.remove(self.called)
        return dict(type = self.kind, actor = self.actor, target = self.target, pai = self.called, consumed = rest)


def shown_melds(snapshot: dict) -> list[Meld]:
    """Every meld the position shows, an added kan as its pon and its addition."""

    melds = []
    for actor, player in enumerate(snapshot["players"]):
        for meld in player["melds"]:
            tiles = tuple(sorted(meld["tiles"]))
            if meld["kind"] != "kakan":
                melds.append(Meld(actor, meld["kind"], tiles, meld["target"], meld["called"]))
                continue
            rest = list(tiles)
            rest.remove(meld["called"])
            added = rest.pop()
            melds.append(Meld(actor, "pon", tuple(sorted([meld["called"], *rest])), meld["target"], meld["called"]))
            melds.append(Meld(actor, "kakan", tiles, added = added))
    return melds


@dataclass
class Past:
    """What a hand's trace establishes; its hand is ``None`` with no trace."""

    phase: object
    hand: Counter | None = None
    rivers: list[list[str]] = field(default_factory = lambda: [[] for _ in range(SEATS)])
    melds: list[Meld] = field(default_factory = list)
    declared: set[int] = field(default_factory = set)
    doras: int = 1

    @classmethod
    def of_trace(cls, trace: list[dict], seat: int) -> Past | None:
        """Read a hand's events; ``None`` once the hand has ended."""

        opening = trace[0]
        past = cls(Draw(opening["oya"]), Counter(opening["tehais"][seat]))
        for event in trace[1:]:
            kind, actor = event["type"], event.get("actor")
            if kind in ENDINGS:
                return None
            if kind == "tsumo":
                if actor == seat:
                    past.hand[event["pai"]] += 1
                past.phase = past.phase.following if isinstance(past.phase, Replacement) else Act(actor)
            elif kind == "reach":
                past.declared.add(actor)
                past.phase = Act(actor, declared = True)
            elif kind == "dahai":
                if actor == seat:
                    past.hand[event["pai"]] -= 1
                past.rivers[actor].append(event["pai"])
                past.phase = Open(actor, event["pai"], called = False)
            elif kind in CALLS or kind in SELF_KANS:
                past.melds.append(Meld.of_event(event))
                if actor == seat:
                    past.hand.subtract(tiles_spent(event))
                if kind in CALLS:
                    past.rivers[event["target"]].pop()
                past.phase = (Act(actor, after_call = event["pai"]) if kind in ("chi", "pon")
                              else _build_kan_phase(actor, kind))
            elif kind == "dora":
                past.doras += 1
                if isinstance(past.phase, Indicator):
                    past.phase = past.phase.following
        return past


def tiles_spent(event: dict) -> list[str]:
    """The tiles an event takes out of its actor's concealed hand."""

    kind = event["type"]
    if kind in ("dahai", "kakan", "kita"):
        return [event["pai"]]
    return list(event["consumed"]) if kind in CALLS or kind == "ankan" else []


def same_kind(left: str, right: str) -> bool:
    return left[:2] == right[:2]


class GapSearch:
    """Depth-first over what is left, each seat's river tile before a call."""

    def __init__(self, snapshot: dict, seat: int, past: Past):
        self.seat = seat
        self.riichi = [player["riichi_at"] for player in snapshot["players"]]
        self.markers = snapshot["dora_markers"][past.doras:]
        self.past = past
        self.failed: set = set()
        self.owing = False

    def _align(self, snapshot: dict) -> tuple | None:
        """Each seat's unseen river, and the shown melds still to come."""

        pending = shown_melds(snapshot)
        for meld in self.past.melds:
            if meld not in pending:
                return None
            pending.remove(meld)
        phase = self.past.phase
        self.base, self.rest = [], []
        for actor, player in enumerate(snapshot["players"]):
            river, seen = player["river"], self.past.rivers[actor]
            if seen == river[:len(seen)]:
                self.base.append(len(seen))
            elif isinstance(phase, Open) and phase.actor == actor and seen[:-1] == river[:len(seen) - 1]:
                self.past.phase = phase._replace(called = True)
                self.base.append(len(seen) - 1)
            else:
                return None
            self.rest.append(river[self.base[actor]:])
        return tuple(pending)

    def extend(self, snapshot: dict) -> list[dict] | None:
        pending = self._align(snapshot)
        if pending is None:
            return None
        # Rejoins land after a discard: a history ending on a seat that still
        # owes one is tried only when no other reaches the position.
        for self.owing in (False, True):
            self.failed = set()
            found = self._from(self.past.phase, (0,) * SEATS, pending, frozenset(self.past.declared), 0)
            if found is not None:
                return found
        return None

    def _closes(self, phase, spent, pending) -> bool:
        """The position's own end: nothing left, and no draw the viewer would hold."""

        if pending or any(count != len(river) for count, river in zip(spent, self.rest, strict = True)):
            return False
        if isinstance(phase, Open):
            return not phase.called
        return isinstance(phase, Draw) or (self.owing and phase.actor != self.seat)

    def _from(self, phase, spent, pending, declared, turned) -> list[dict] | None:
        if isinstance(phase, Indicator):
            if turned >= len(self.markers):
                return None
            return self._continue([dict(type = "dora", dora_marker = self.markers[turned])],
                                  phase.following, spent, pending, declared, turned + 1)
        if self._closes(phase, spent, pending):
            return [] if turned == len(self.markers) else None
        state = (phase, spent, pending, declared, turned)
        if state in self.failed:
            return None
        found = self._step(*state)
        if found is None:
            self.failed.add(state)
        return found

    def _continue(self, events, phase, spent, pending, declared, turned) -> list[dict] | None:
        rest = self._from(phase, spent, pending, declared, turned)
        return None if rest is None else events + rest

    def _step(self, phase, spent, pending, declared, turned) -> list[dict] | None:
        if isinstance(phase, Open):
            if phase.called:
                return self._call(phase, spent, pending, declared, turned)
            return self._from(Draw((phase.actor + 1) % SEATS), spent, pending, declared, turned)
        if isinstance(phase, Draw):
            return self._continue([self._draw(phase.actor)], Act(phase.actor), spent, pending, declared, turned)
        if isinstance(phase, Replacement):
            return self._continue([self._draw(phase.actor)], phase.following, spent, pending, declared, turned)
        return (self._discard_river(phase, spent, pending, declared, turned)
                or self._discard_called(phase, spent, pending, declared, turned)
                or self._declare_kan(phase, spent, pending, declared, turned))

    def _draw(self, actor: int) -> dict:
        return dict(type = "tsumo", actor = actor, pai = None if actor == self.seat else "?")

    def _cut(self, phase: Act, tile: str, declared: frozenset) -> dict:
        """A discard; the viewer's own flag waits for its own hand's draws."""

        if phase.after_call is not None:
            tsumogiri = False
        elif phase.actor in declared and not phase.declared:
            tsumogiri = True
        elif phase.actor == self.seat:
            tsumogiri = None
        else:
            tsumogiri = False
        return dict(type = "dahai", actor = phase.actor, pai = tile, tsumogiri = tsumogiri)

    def _discard_river(self, phase: Act, spent, pending, declared, turned) -> list[dict] | None:
        actor, river = phase.actor, self.rest[phase.actor]
        if spent[actor] >= len(river):
            return None
        tile = river[spent[actor]]
        if phase.after_call is not None and same_kind(tile, phase.after_call):
            return None
        events, after = [], declared
        declares = (not phase.declared and phase.after_call is None and actor not in declared
                    and self.riichi[actor] == self.base[actor] + spent[actor])
        if declares:
            events.append(dict(type = "reach", actor = actor))
            after = declared | {actor}
            phase = phase._replace(declared = True)
        events.append(self._cut(phase, tile, after))
        moved = tuple(count + (seat == actor) for seat, count in enumerate(spent))
        return self._continue(events, Draw((actor + 1) % SEATS), moved, pending, after, turned)

    def _discard_called(self, phase: Act, spent, pending, declared, turned) -> list[dict] | None:
        actor = phase.actor
        for meld in dict.fromkeys(pending):
            if meld.kind not in CALLS or meld.target != actor or meld.actor in declared:
                continue
            if phase.after_call is not None and same_kind(meld.called, phase.after_call):
                continue
            found = self._continue([self._cut(phase, meld.called, declared)], Open(actor, meld.called, called = True),
                                   spent, pending, declared, turned)
            if found is not None:
                return found
        return None

    def _call(self, phase: Open, spent, pending, declared, turned) -> list[dict] | None:
        for meld in dict.fromkeys(pending):
            if meld.kind not in CALLS or meld.target != phase.actor or meld.called != phase.tile or meld.actor in declared:
                continue
            left = list(pending)
            left.remove(meld)
            next_phase = _build_kan_phase(meld.actor, meld.kind) if meld.kind == "daiminkan" else Act(meld.actor, after_call = phase.tile)
            found = self._continue([meld.event()], next_phase, spent, tuple(left), declared, turned)
            if found is not None:
                return found
        return None

    def _declare_kan(self, phase: Act, spent, pending, declared, turned) -> list[dict] | None:
        if phase.after_call is not None or phase.declared:
            return None
        for meld in dict.fromkeys(pending):
            if meld.actor != phase.actor or meld.kind not in SELF_KANS:
                continue
            if meld.kind == "kakan" and any(other.actor == meld.actor and other.kind == "pon"
                                            and same_kind(other.called, meld.tiles[0]) for other in pending):
                continue
            left = list(pending)
            left.remove(meld)
            found = self._continue([meld.event()], _build_kan_phase(meld.actor, meld.kind), spent, tuple(left), declared, turned)
            if found is not None:
                return found
        return None


class OwnDraws:
    """Constrain own concealed sources from the viewer's recorded hand."""

    def __init__(self, events: list[dict], seat: int, final: Counter, start: Counter | None):
        self.events = [dict(event) for event in events]
        self.own = [event for event in self.events if event.get("actor") == seat]
        self.final = final
        self.start = start

    name = "own_draws"

    def fill_ordered(self, seat: int) -> list[dict] | None:
        """Fill only unknown own tile sources in a fixed event history.

        Sources match the actual discards/calls and the final observed hand.
        A hand cut cannot consume its current draw; a drawn cut must consume it.
        Known values, public event order and cut flags are immutable.
        """

        from .mjai_tiles import tile_id
        from .host.tile import Tile

        events = copy.deepcopy(self.events)
        deal = events[1]
        sources = [(1, slot, tile, 1) for slot, tile in enumerate(deal["tehais"][seat])]
        targets = []
        pending = None
        for at, event in enumerate(events[2:], 2):
            if event.get("actor") != seat:
                continue
            if event["type"] == "tsumo":
                pending = len(sources)
                sources.append((at, None, event["pai"], at))
                continue
            for tile in tiles_spent(event):
                cut = event["type"] == "dahai"
                targets.append((tile, at, pending if cut and not event["tsumogiri"] else None,
                                pending if cut and event["tsumogiri"] else None))
                if cut and event["tsumogiri"] and pending is None:
                    return None
            if tiles_spent(event):
                pending = None
        # The final observation's drawn tile is the draw still pending, whatever follows it (a riichi declared on it).
        drawn = events[-1].get("tehai_drawn")
        if drawn is not None:
            if pending is None:
                return None
            at, slot, value, introduced = sources[pending]
            if value not in (drawn, "?"):
                return None
            sources[pending] = (at, slot, drawn, introduced)
        targets.extend((tile, len(events), None, None) for tile in sorted(self.final.elements()))
        if len(targets) != len(sources) or len(sources) > Tile.NUM_TILE_ID:
            return None
        for _, _, tile, _ in sources:
            if tile != "?":
                tile_id(tile)
        for tile, *_ in targets:
            tile_id(tile)
        candidates = []
        for tile, at, forbidden, fixed in targets:
            candidates.append([index for index, (_, _, value, introduced) in enumerate(sources)
                               if introduced < at and index != forbidden and (fixed is None or index == fixed)
                               and value in (tile, "?")])
        # Prefer known sources, preserving unknown slots for facts with no known source.
        for row in candidates:
            row.sort(key = lambda index: (sources[index][2] == "?", index))
        assigned = {}

        def assign(target: int, seen: set[int]) -> bool:
            for source in candidates[target]:
                if source in seen:
                    continue
                seen.add(source)
                if source not in assigned or assign(assigned[source], seen):
                    assigned[source] = target
                    return True
            return False

        for target in sorted(range(len(targets)), key = lambda index: len(candidates[index])):
            if not assign(target, set()):
                return None
        filled = []
        for source, target in sorted(assigned.items()):
            at, slot, _, _ = sources[source]
            if (events[at]["pai"] if slot is None else events[at]["tehais"][seat][slot]) != "?":
                continue
            tile = targets[target][0]
            if slot is None:
                events[at]["pai"] = tile
                filled.append(dict(at = at, field = "pai"))
            else:
                events[at]["tehais"][seat][slot] = tile
                filled.append(dict(at = at, field = "tehais", slot = slot))
        events[-1]["completion"] = dict(belief = self.name, fields = filled)
        return events

    def _next_spent(self, index: int) -> list[str]:
        for event in self.own[index + 1:]:
            tiles = tiles_spent(event)
            if tiles:
                return tiles
        return []

    def fill_known(self) -> list[dict] | None:
        """From a real starting hand: its discards are the draw where they can be."""

        draws = sum(event["type"] == "tsumo" for event in self.own)
        need = self.final + Counter(tile for event in self.own for tile in tiles_spent(event))
        need.subtract(self.start)
        if any(count < 0 for count in need.values()) or sum(need.values()) != draws:
            return None
        held, drawn = Counter(self.start), None
        for index, event in enumerate(self.own):
            if event["type"] == "tsumo":
                wanted = [tile for tile in self._next_spent(index) if need[tile] > 0]
                drawn = wanted[0] if wanted else min(tile for tile, count in need.items() if count > 0)
                need[drawn] -= 1
                held[drawn] += 1
                event["pai"] = drawn
                continue
            if event["type"] == "dahai" and event["tsumogiri"] is None:
                event["tsumogiri"] = event["pai"] == drawn
            for tile in tiles_spent(event):
                held[tile] -= 1
                if held[tile] < 0:
                    return None
        return self.events

    def fill_unknown(self) -> tuple[list[str], list[dict]] | None:
        """With no trace: it drew what it spent next; returns its opening hand too."""

        opening = Counter(self.final)
        for index, event in enumerate(self.own):
            if event["type"] == "tsumo":
                tiles = self._next_spent(index)
                if not tiles:
                    return None
                event["pai"] = tiles[0]
                opening[event["pai"]] -= 1
            else:
                if event["type"] == "dahai" and event["tsumogiri"] is None:
                    event["tsumogiri"] = True
                opening.update(tiles_spent(event))
        if any(count < 0 for count in opening.values()) or sum(opening.values()) != 13:
            return None
        return sorted(opening.elements()), self.events


def believed_deal(snapshot: dict, seat: int, hand: list[str]) -> dict:
    """The deal a whole believed hand starts from, before its riichi deposits."""

    players = snapshot["players"]
    scores = [score + 1000 * player["riichi"] for score, player in zip(snapshot["scores"], players, strict = True)]
    return dict(type = "start_kyoku", bakaze = snapshot["bakaze"], kyoku = snapshot["kyoku"], honba = snapshot["honba"],
                kyotaku = snapshot["kyotaku"] - sum(player["riichi"] for player in players), oya = snapshot["oya"],
                dora_marker = snapshot["dora_markers"][0], scores = scores,
                tehais = [hand if owner == seat else ["?"] * 13 for owner in range(SEATS)])


class AllTedashiBelief:
    """Discards the position cannot place come from the hand; see the module."""

    name = "all_tedashi"

    def complete(self, trace: list[dict], snapshot: dict, seat: int) -> list[dict] | None:
        hand = snapshot["hand"]
        if (len(hand) + 3 * len(snapshot["players"][seat]["melds"])) % 3 == 2:
            return None
        if not trace:
            return self._whole_hand(snapshot, seat)
        past = Past.of_trace(trace, seat)
        if past is None:
            return None
        events = GapSearch(snapshot, seat, past).extend(snapshot)
        return None if events is None else OwnDraws(events, seat, Counter(hand), past.hand).fill_known()

    def _whole_hand(self, snapshot: dict, seat: int) -> list[dict] | None:
        past = Past(Draw(snapshot["oya"]))
        events = GapSearch(snapshot, seat, past).extend(snapshot)
        filled = None if events is None else OwnDraws(events, seat, Counter(snapshot["hand"]), None).fill_unknown()
        if filled is None:
            return None
        opening, events = filled
        return [believed_deal(snapshot, seat, opening), *events]
