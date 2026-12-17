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
"""Portable, model-independent inputs of a recorded Mahjong review.

The array mapping is suitable for ``np.savez`` and ``np.load(allow_pickle = False)``.
File ownership, integrity receipts and bounded storage belong to the caller.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Mapping, NamedTuple

import numpy as np

from .recording import UnjudgedSpan
from .table_rules import TABLES

SCHEMA = 'mahjong_prepared_review_bots_v1'


class Ahead(NamedTuple):
    """Unplayed call rows indexed by the leading policy ID."""

    rows: dict
    legal: np.ndarray

    def chosen(self, logits: np.ndarray) -> int | None:
        """The likeliest legal action's vocabulary id where a row is read ahead of it; equal logits keep native order."""
        likeliest = int(self.legal[np.argmax(np.asarray(logits)[self.legal])])
        return likeliest if likeliest in self.rows else None


def _check_actions(actions, vocabulary, events) -> None:
    if not len(actions) == len(vocabulary) == len(events):
        raise ValueError("A prepared decision needs one vocabulary id and event per native action.")
    if (any(type(value) is not int or value < 0 for value in (*actions, *vocabulary))
            or tuple(sorted(actions)) != actions or len(set(vocabulary)) != len(vocabulary)):
        raise ValueError("Prepared actions need ordered native ids and unique policy ids.")


@dataclass(frozen = True)
class PreparedAhead:
    """What a chi or pon at a decision would open: its row among the hand's ahead inputs, which are no
    part of the hand's stream, the discards legal in it, and the leading action's own vocabulary id at the decision."""

    step: int
    actions: tuple[int, ...]
    vocabulary: tuple[int, ...]
    events: tuple[dict, ...]
    lead: int

    def __post_init__(self) -> None:
        _check_actions(self.actions, self.vocabulary, self.events)
        if not self.actions or type(self.lead) is not int or self.lead < 0:
            raise ValueError("A prepared read-ahead needs a legal discard and its leading action's vocabulary id.")


@dataclass(frozen = True)
class PreparedDecision:
    at: int
    step: int | None
    actions: tuple[int, ...]
    vocabulary: tuple[int, ...]
    events: tuple[dict, ...]
    unjudged_reason: str | None
    ahead: tuple[PreparedAhead, ...]  # one per legal chi and pon the log did not take there

    def __post_init__(self) -> None:
        _check_actions(self.actions, self.vocabulary, self.events)
        if self.ahead and (self.step is None or any(item.lead not in self.vocabulary for item in self.ahead)
                           or len({item.lead for item in self.ahead}) != len(self.ahead)):
            raise ValueError("An action is read ahead of a decision that has an observation and offers it, once.")


@dataclass(frozen = True)
class PreparedHand:
    start: int
    stop: int
    index: int
    problem: str | None
    cells: np.ndarray | None
    masks: np.ndarray | None
    decisions: tuple[PreparedDecision, ...]
    frames: tuple[tuple[int, tuple[int, ...], int], ...]
    # The rows the decisions read ahead of the stream, one per ``PreparedAhead``, in order; None without any.
    ahead_cells: np.ndarray | None
    ahead_masks: np.ndarray | None

    def __post_init__(self) -> None:
        ahead = [item for decision in self.decisions for item in decision.ahead]
        if self.cells is None:
            if self.masks is not None or self.frames or any(
                    decision.step is not None for decision in self.decisions):
                raise ValueError("A prepared hand without inputs cannot reference observation steps.")
        else:
            self._check_inputs(self.cells, self.masks)
            steps = [decision.step for decision in self.decisions if decision.step is not None]
            steps.extend(step for _, _, step in self.frames)
            if any(type(step) is not int or not 0 <= step < len(self.cells) for step in steps):
                raise ValueError("A prepared decision or held-tile frame references no observation.")
            if any(action >= self.masks.shape[1] for decision in self.decisions for action in decision.vocabulary):
                raise ValueError("A prepared action lies outside the model vocabulary.")
        if not ahead:
            if self.ahead_cells is not None or self.ahead_masks is not None:
                raise ValueError("Ahead inputs need a decision that reads them.")
            return
        self._check_inputs(self.ahead_cells, self.ahead_masks)
        if [item.step for item in ahead] != list(range(len(self.ahead_cells))):
            raise ValueError("Each ahead row belongs to one read-ahead, in the decisions' order.")
        if (self.ahead_cells.shape[1:] != self.cells.shape[1:]
                or self.ahead_masks.shape[1:] != self.masks.shape[1:]):
            raise ValueError("Ahead inputs have the stream's observation shape.")
        if any(action >= self.ahead_masks.shape[1] for item in ahead for action in item.vocabulary):
            raise ValueError("A prepared action lies outside the model vocabulary.")

    @staticmethod
    def _check_inputs(cells, masks) -> None:
        arrays = (cells, masks)
        if any(not isinstance(array, np.ndarray) or array.dtype.kind not in 'biuf' for array in arrays):
            raise ValueError("Prepared inputs must be numeric arrays, never Python objects.")
        if tuple(array.ndim for array in arrays) != (3, 2) or any(len(array) != len(cells) for array in arrays):
            raise ValueError("Prepared input arrays need matching observation axes.")


@dataclass(frozen = True)
class PreparedReview:
    encoding: str
    seat: int
    players: int
    bot: str
    events: tuple[dict, ...]
    hands: tuple[PreparedHand, ...]
    issues: tuple[UnjudgedSpan, ...]
    refusals: tuple[UnjudgedSpan, ...]

    def __post_init__(self) -> None:
        rules = TABLES.get(self.players)
        if rules is None or self.encoding != rules.encoding or type(self.seat) is not int or self.seat not in rules.seats:
            raise ValueError("A prepared review needs a matching table encoding and seat.")
        if not isinstance(self.bot, str):
            raise ValueError("A prepared review needs a bot ID.")

    def arrays(self) -> dict[str, np.ndarray]:
        """Numeric inputs plus canonical UTF-8 metadata, with no object arrays."""

        arrays = {}
        hands = []
        for index, hand in enumerate(self.hands):
            hands.append(dict(start = hand.start, stop = hand.stop, index = hand.index, problem = hand.problem,
                inputs = hand.cells is not None, ahead_inputs = hand.ahead_cells is not None,
                decisions = [asdict(item) for item in hand.decisions], frames = hand.frames))
            if hand.cells is not None:
                for name, array in (('cells', hand.cells), ('masks', hand.masks)):
                    arrays[f'hand{index}.{name}'] = array
            if hand.ahead_cells is not None:
                for name, array in (('ahead_cells', hand.ahead_cells), ('ahead_masks', hand.ahead_masks)):
                    arrays[f'hand{index}.{name}'] = array
        metadata = dict(schema = SCHEMA, encoding = self.encoding, seat = self.seat,
            players = self.players, bot = self.bot, events = self.events, hands = hands,
            issues = [asdict(issue) for issue in self.issues], refusals = [asdict(issue) for issue in self.refusals])
        encoded = json.dumps(metadata, sort_keys = True, separators = (',', ':'), ensure_ascii = False, allow_nan = False).encode()
        return dict(metadata = np.frombuffer(encoded, dtype = np.uint8), **arrays)

    @classmethod
    def from_arrays(cls, arrays: Mapping[str, np.ndarray]) -> PreparedReview:
        """Read the one portable format; malformed fields or arrays raise ValueError."""

        try:
            encoded = arrays['metadata']
            if not isinstance(encoded, np.ndarray) or encoded.dtype != np.uint8 or encoded.ndim != 1:
                raise ValueError("Prepared metadata must be one UTF-8 byte array.")
            metadata = json.loads(encoded.tobytes())
            if (set(metadata) != {'schema', 'encoding', 'seat', 'players', 'bot', 'events', 'hands', 'issues', 'refusals'}
                    or metadata['schema'] != SCHEMA):
                raise ValueError("Unknown prepared review metadata.")
            expected = {'metadata'}
            hands = []
            for index, record in enumerate(metadata['hands']):
                if type(record['inputs']) is not bool or type(record['ahead_inputs']) is not bool:
                    raise ValueError("A prepared hand must declare whether it has observation inputs.")
                fields = {name: None for name in ('cells', 'masks', 'ahead_cells', 'ahead_masks')}
                for name in fields:
                    if record['ahead_inputs' if name.startswith('ahead_') else 'inputs']:
                        key = f'hand{index}.{name}'
                        expected.add(key)
                        fields[name] = arrays[key]
                decisions = []
                for item in record['decisions']:
                    if type(item) is not dict or set(item) != {'at', 'step', 'actions', 'vocabulary', 'events', 'unjudged_reason', 'ahead'}:
                        raise ValueError('Unknown prepared decision metadata.')
                    ahead = []
                    for read in item['ahead']:
                        if type(read) is not dict or set(read) != {'step', 'actions', 'vocabulary', 'events', 'lead'}:
                            raise ValueError('Unknown prepared read-ahead metadata.')
                        ahead.append(PreparedAhead(read['step'], tuple(read['actions']), tuple(read['vocabulary']),
                                                   tuple(read['events']), read['lead']))
                    decisions.append(PreparedDecision(**dict(item, actions = tuple(item['actions']),
                        vocabulary = tuple(item['vocabulary']), events = tuple(item['events']), ahead = tuple(ahead))))
                fields.update(start = record['start'], stop = record['stop'], index = record['index'], problem = record['problem'],
                              decisions = tuple(decisions),
                              frames = tuple((at, tuple(held), step) for at, held, step in record['frames']))
                if set(record) != {'start', 'stop', 'index', 'problem', 'inputs', 'ahead_inputs', 'decisions', 'frames'}:
                    raise ValueError("Unknown prepared hand metadata.")
                hands.append(PreparedHand(**fields))
            if set(arrays) != expected:
                raise ValueError("Prepared arrays do not match their declared hands.")
            return cls(metadata['encoding'], metadata['seat'], metadata['players'], metadata['bot'], tuple(metadata['events']), tuple(hands),
                       tuple(UnjudgedSpan(**issue) for issue in metadata['issues']),
                       tuple(UnjudgedSpan(**issue) for issue in metadata['refusals']))
        except (KeyError, TypeError, IndexError, AttributeError, UnicodeError) as error:
            raise ValueError('Malformed prepared review transport.') from error
