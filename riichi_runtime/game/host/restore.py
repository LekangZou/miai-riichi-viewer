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
"""Import public position registers, with explicit unknown observation fields.

No hypothetical deal, interleaved move sequence, hidden hand or wall is made.
The caller starts a new temporal stream at the first real post-import step.
"""
from __future__ import annotations
from riichi_runtime.rules.errors import MahjongInputError
import numpy as np
from riichi_runtime.fields import ABSENT_ID
from . import state as mj, meld_counts as tokenizer
from riichi_runtime.mahjax.red_mahjong.action import Action
from .hand import Hand
from .meld import Meld
from .tile import River, Tile
from . import records as rules
from riichi_runtime.rules.observation_contract import HOST, HOST_SEAT_FIELDS, HOST_TILE_FIELDS
from .seat import MahjongSeatState, _replace_registers, _waits
from .updates import set_at, add_at
from ..mjai_tiles import WINDS, tile_id, tile_type, call_action, kan_action
HOST_TURN_KIND_REGISTER = 8


class SnapshotContext:
    """History uncertainty owned by the imported position, never a policy."""

    def __init__(self, snapshot: dict, seat: int, table):
        required = {'seat', 'bakaze', 'kyoku', 'honba', 'kyotaku', 'oya', 'scores', 'hand', 'dora_markers', 'players'}
        if not isinstance(snapshot, dict) or set(snapshot) != required or snapshot['seat'] != seat:
            raise MahjongInputError('A restore requires the exact public-position contract and viewer.')
        if not isinstance(snapshot['bakaze'], str) or snapshot['bakaze'] not in WINDS or type(snapshot['kyoku']) is not int or (not 1 <= snapshot['kyoku'] <= 4) or (type(snapshot['oya']) is not int) or (not 0 <= snapshot['oya'] < 4) or any(
            (
                type(snapshot[k]) is not int or not 0 <= snapshot[k] <= 255 for k in ('honba', 'kyotaku')
            )
        ):
            raise MahjongInputError('Invalid restored round metadata.')
        if any(
            (
                not isinstance(snapshot[key], list) for key in ('players', 'scores', 'hand', 'dora_markers')
            )
        ) or len(snapshot['players']) != 4 or len(snapshot['scores']) != 4 or (not 1 <= len(snapshot['dora_markers']) <= 5):
            raise MahjongInputError('A restore requires four players/scores and real indicators.')
        if any((type(v) is not int or v % 100 for v in snapshot['scores'])):
            raise MahjongInputError('Restored scores must be integer point totals divisible by 100.')
        self.seat = seat
        self.version = table.version
        self.unknown_cuts = np.zeros((4, 34), dtype = bool)
        self.unknown_after = np.zeros((4, 34), dtype = bool)
        self.unknown_ippatsu = np.zeros(4, dtype = bool)
        self.unknown_furiten = True
        self.unknown_pass = True
        self.unknown_turn = True
        self.unknown_since = np.ones(4, dtype = bool)
        self.unknown_passed = True
        self.allowed_reach: list[dict] = []
        self.believed: str | None = None
        rivers = [[] for _ in range(4)]
        claims = [[] for _ in range(4)]
        unclaimed = [[] for _ in range(4)]
        unclaimed_drawn = [[] for _ in range(4)]
        melds = np.full((4, 4), int(Meld.empty()), dtype = np.uint16)
        pon = np.zeros((4, 34), dtype = np.int32)
        kan_red = np.zeros((4, 4), dtype = bool)
        counts = np.zeros(4, dtype = np.int8)
        kans = np.zeros(4, dtype = np.int8)
        riichi = np.zeros(4, dtype = bool)
        concealed = np.ones(4, dtype = bool)
        visible = np.zeros(37, dtype = np.int32)
        taken = 0
        for actor, player in enumerate(snapshot['players']):
            if not isinstance(player, dict) or not {'river', 'melds', 'riichi', 'riichi_at'} <= player.keys() or (not isinstance(player['river'], list)) or (not isinstance(player['melds'], list)):
                raise MahjongInputError('Invalid restored player.')
            keys = set(player) - {'tsumogiri'}
            drawn = player.get('tsumogiri')
            if keys != {'river', 'melds', 'riichi', 'riichi_at'} or type(player['riichi']) is not bool or (player['riichi_at'] is None) == player['riichi'] or (len(player['melds']) > 4) or (
                drawn is not None and (
                    not isinstance(drawn, list) or len(drawn) != len(player['river']) or any((type(flag) is not bool for flag in drawn))
                )
            ):
                raise MahjongInputError('Invalid restored player.')
            riichi[actor] = player['riichi']
            self.unknown_after[actor] = player['riichi']
            self.unknown_ippatsu[actor] = player['riichi']
            for index, name in enumerate(player['river']):
                t = tile_id(name)
                unclaimed[actor].append(t)
                unclaimed_drawn[actor].append(False if drawn is None else drawn[index])
                visible[t] += 1
                if drawn is None:
                    self.unknown_cuts[actor, tile_type(t)] = True
            taken += len(player['river'])
            counts[actor] = len(player['melds'])
            for index, meld in enumerate(player['melds']):
                if not isinstance(meld, dict) or set(meld) != {'kind', 'tiles', 'target', 'called'} or (not isinstance(meld['tiles'], list)):
                    raise MahjongInputError('Invalid restored meld contract.', reason = 'call')
                kind = meld['kind']
                ts = [tile_id(t) for t in meld['tiles']]
                closed = kind == 'ankan'
                if kind not in ('chi', 'pon', 'daiminkan', 'ankan', 'kakan') or len(ts) != (3 if kind in ('chi', 'pon') else 4):
                    raise MahjongInputError('Invalid restored meld tiles.', reason = 'call')
                if closed:
                    if meld['target'] is not None or meld['called'] is not None:
                        raise MahjongInputError('A closed kan has no claim source.', reason = 'call')
                    target, source = (tile_type(ts[0]), 0)
                else:
                    target, source = (tile_id(meld['called']), meld['target'])
                    if type(source) is not int or not 0 <= source < 4 or source == actor or (target not in ts):
                        raise MahjongInputError('Invalid restored claim source.', reason = 'call')
                    rivers[source].append(target)
                    self.unknown_cuts[source, tile_type(target)] = True
                    source = (source - actor) % 4
                    concealed[actor] = False
                hand_tiles = ts.copy()
                if not closed:
                    hand_tiles.remove(target)
                action = kan_action(ts[0]) if kind in ('ankan', 'kakan') else call_action(kind, target, hand_tiles)
                if not closed:
                    claims[(actor + source) % 4].append((Action.PON if kind == 'kakan' else action, source))
                packed_target = tile_type(ts[0]) if closed else target
                melds[actor, index] = int(Meld.init(np.int32(action), np.int32(packed_target), np.int32(source)))
                if kind == 'pon':
                    pon[actor, tile_type(target)] = source << 2 | index
                if kind == 'kakan':
                    kan_red[actor, index] = any((t >= 34 for t in hand_tiles))
                _, contribution = tokenizer._meld_counts37(np.uint16(melds[actor, index]), np.bool_(kan_red[actor, index]), np.bool_(True))
                if not np.array_equal(np.bincount(hand_tiles, minlength = 37), np.asarray(contribution)):
                    raise MahjongInputError('Restored consumed tiles contradict their native meld.', reason = 'call')
                if len(ts) == 4:
                    kans[actor] += 1
                visible += np.bincount(ts, minlength = 37)
                taken += len(ts) - 3
        hand = [tile_id(t) for t in snapshot['hand']]
        pending = len(hand) + 3 * int(counts[seat]) - 13
        if pending not in (0, 1):
            raise MahjongInputError('Restored own hand has an impossible tile count.', reason = 'count')
        taken += pending
        self.doras = [tile_id(t) for t in snapshot['dora_markers']]
        visible += np.bincount(hand + self.doras, minlength = 37)
        limits = np.full(37, 4)
        limits[[4, 13, 22]], limits[34:] = (3, 1)
        if (visible > limits).any() or not 0 <= taken <= 70 or kans.sum() > 4:
            raise MahjongInputError('Restored public tiles exceed one real deck.', reason = 'copies')
        own = np.bincount(hand, minlength = 37).astype(np.int8)
        river = mj._make_state().players.river
        flags = [[False] * len(claimed) + row for claimed, row in zip(rivers, unclaimed_drawn, strict = True)]
        rivers = [claimed + row for claimed, row in zip(rivers, unclaimed, strict = True)]
        for actor, row in enumerate(rivers):
            riichi_at = snapshot['players'][actor]['riichi_at']
            declared_at = None if riichi_at is None else len(row) - len(unclaimed[actor]) + riichi_at
            if len(row) > river.shape[1]:
                raise MahjongInputError('Restored river exceeds native capacity.')
            for index, t in enumerate(row):
                river = River.add_discard(river, np.int32(t), np.int32(actor), np.int32(index),
                                          flags[actor][index], index == declared_at)
            for index, (action, source) in enumerate(claims[actor]):
                river = River.add_meld(river, np.int32(action), np.int32(actor), np.int32(index), np.int32(source))
        dealer = snapshot['oya']
        hand_counts = 13 - 3 * counts
        hand_counts[seat] = len(hand)
        game = mj._make_state(
            current_player = np.int8(dealer),
            dealer = np.int8(dealer),
            seat_wind = mj._calc_wind(np.int8(dealer)),
            init_wind = mj._calc_wind(np.int8((dealer - snapshot['kyoku'] + 1) % 4)),
            round = np.int8(4 * WINDS.index(snapshot['bakaze']) + snapshot['kyoku'] - 1),
            round_limit = np.int8(3 if table.east else 7),
            honba = np.int32(snapshot['honba']),
            kyotaku = np.int8(snapshot['kyotaku']),
            score = np.asarray(snapshot['scores'], dtype = np.float32) / 100,
            deck = np.full(136, -1, dtype = np.int8),
            hand = set_at(np.full((4, 34), -1, dtype = np.int8), seat, Hand.to_34(np.asarray(own))),
            hand_with_red = set_at(np.full((4, 37), -1, dtype = np.int8), seat, np.asarray(own)),
            hand_counts = np.asarray(hand_counts),
            melds = np.asarray(melds),
            meld_counts = np.asarray(counts),
            pon = np.asarray(pon),
            river = river,
            discard_counts = np.asarray([len(r) for r in rivers], dtype = np.int8),
            riichi = np.asarray(riichi),
            is_hand_concealed = np.asarray(concealed),
            n_kan = np.asarray(kans),
            has_nagashi_mangan = np.asarray([not claims[actor] and all(bool(Tile.is_yaochu(t)) for t in row)
                                             for actor, row in enumerate(rivers)]),
            next_deck_ix = np.int32(83 - taken + int(kans.sum())),
            last_deck_ix = np.int8(14 + int(kans.sum())),
            n_kan_doras = np.int8(len(self.doras) - 1),
            dora_indicators = np.asarray(self.doras + [-1] * (5 - len(self.doras)), dtype = np.int8)
        )
        game = _waits(game, np.int32(seat))
        self.lane = MahjongSeatState(
            viewer = seat,
            game = game,
            phase = np.int32(rules.TURN),
            focus = np.int32(dealer),
            claim_tile = np.int32(-1),
            turn_kind = np.int32(rules.TURN_NONE),
            passed = np.zeros(4, dtype = bool),
            passed_tile = np.int32(-1),
            ended = np.int32(rules.END_NONE),
            shown = np.zeros(4, dtype = bool),
            won_tile = np.int32(-1),
            tracker = rules.empty_tracker()._replace(kan_hand_red = np.asarray(kan_red)),
            reward = np.broadcast_to(np.asarray(table.reward, dtype = np.int32), (4, 4)),
            unknown_held = np.int32(0), host_tracker = rules.empty_host_tracker()
        )

    def anchor(self, event: dict):
        """Identify the live phase from the first actual post-import event."""
        kind, actor = (event['type'], event.get('actor'))
        if kind not in ('tsumo', 'dahai', 'reach', 'chi', 'pon', 'daiminkan', 'ankan', 'kakan'):
            raise MahjongInputError(f'Restore still awaits a real phase-bearing event, got {kind}.')
        if type(actor) is not int or not 0 <= actor < 4:
            raise MahjongInputError('Invalid restored live actor.')
        lane, game = (self.lane, self.lane.game)
        counts = game.players.hand_counts
        if kind != 'tsumo':
            pending = 14 - 3 * int(game.players.meld_counts[actor])
            if actor != self.seat and kind not in ('chi', 'pon', 'daiminkan'):
                counts = set_at(counts, actor, pending)
                game = _replace_registers(game, next_deck_ix = game.round_state.next_deck_ix - 1)
            if actor == self.seat and kind not in ('chi', 'pon', 'daiminkan') and (int(counts[actor]) != pending):
                raise MahjongInputError('The first restored own action contradicts its concealed count.', reason = 'count')
        elif int(counts[self.seat]) != 13 - 3 * int(game.players.meld_counts[self.seat]):
            if actor != self.seat:
                raise MahjongInputError("Another seat's draw contradicts a restored pending own tile.")
            t = tile_id(event['pai'])
            if int(game.players.hand_with_red[self.seat, t]) < 1:
                raise MahjongInputError("The server's live draw is absent from its restored pending hand.", reason = 'hand')
            own = add_at(game.players.hand_with_red[self.seat], t, -1)
            game = _replace_registers(
                game,
                hand_with_red = set_at(game.players.hand_with_red, self.seat, own),
                hand = set_at(game.players.hand, self.seat, Hand.to_34(own)),
                next_deck_ix = game.round_state.next_deck_ix + 1
            )
            counts = add_at(counts, self.seat, -1)
            game = _waits(game, np.int32(self.seat))
        mask = game.players.legal_action_mask
        if kind == 'dahai':
            if actor == self.seat and (not bool(game.players.riichi[self.seat])):
                self.unknown_cuts[actor, tile_type(tile_id(event['pai']))] = True
            action = Action.TSUMOGIRI if event['tsumogiri'] else tile_id(event['pai'])
            mask = set_at(mask, (self.seat, action), actor == self.seat)
            game = _replace_registers(game, last_draw = tile_id(event['pai']) if event['tsumogiri'] else -1)
        elif kind == 'reach':
            mask = set_at(mask, (self.seat, Action.RIICHI), actor == self.seat)
        elif kind in ('ankan', 'kakan'):
            tile = event['pai'] if kind == 'kakan' else event['consumed'][0]
            mask = set_at(mask, (self.seat, kan_action(tile_id(tile))), actor == self.seat)
        game = _replace_registers(game, current_player = actor, hand_counts = counts, legal_action_mask = mask)
        lane = lane._replace(game = game, focus = np.int32(actor))
        if kind in ('chi', 'pon', 'daiminkan'):
            target, source = (tile_id(event['pai']), event['target'])
            if type(source) is not int or not 0 <= source < 4 or source == actor:
                raise MahjongInputError('Invalid first restored call source.', reason = 'call')
            river = np.asarray(River.decode_tile(game.players.river[source]))
            if not len(river[river >= 0]) or int(river[river >= 0][-1]) != target:
                raise MahjongInputError('The first restored call does not match its source river.')
            action = call_action(kind, target, [tile_id(t) for t in event['consumed']])
            game = _replace_registers(
                game,
                current_player = source,
                target = target,
                last_player = source,
                legal_action_mask = set_at(mask, (self.seat, action), actor == self.seat)
            )
            lane = lane._replace(
                game = game,
                phase = np.int32(rules.CLAIM_AFTER_DISCARD),
                focus = np.int32(source),
                claim_tile = np.int32(target)
            )
        return lane

    def adopt_belief(self, name: str) -> None:
        """A named belief completed the hand: the stream has no absent history left."""
        self.believed = name
        for register in (self.unknown_cuts, self.unknown_after, self.unknown_ippatsu, self.unknown_since):
            register[:] = False
        self.unknown_furiten = self.unknown_pass = self.unknown_turn = self.unknown_passed = False

    def mask_observation(self, cells, globals_):
        return (self._mask_host_observation(cells), globals_)

    def _mask_host_observation(self, cells):
        """The observation cells (34 tile rows, four relative seat rows, the register row) with the history the snapshot lacks marked absent."""
        cells = np.array(cells, copy = True)
        tile, seat_row = (HOST_TILE_FIELDS, 34)
        for relative in range(4):
            actor = (self.seat + relative) % 4
            cuts = np.flatnonzero(self.unknown_cuts[actor])
            cells[cuts, tile['tedashi'].start + relative] = ABSENT_ID
            cells[cuts, tile['tsumogiri'].start + relative] = ABSENT_ID
            cells[np.flatnonzero(self.unknown_after[actor]), tile['after_riichi'].start + relative] = ABSENT_ID
            if self.unknown_since[actor]:
                cells[:34, tile['since_discard'].start + relative] = ABSENT_ID
            if self.unknown_ippatsu[actor]:
                cells[seat_row + relative, HOST_SEAT_FIELDS['ippatsu']] = ABSENT_ID
        if self.unknown_passed:
            cells[:34, tile['passed'].start] = ABSENT_ID
        if self.unknown_furiten:
            cells[:34, tile['furiten'].start] = ABSENT_ID
            cells[seat_row, HOST_SEAT_FIELDS['furiten']] = ABSENT_ID
        if self.unknown_turn:
            cells[38, HOST_TURN_KIND_REGISTER] = ABSENT_ID
        return cells

    def note(self, event: dict, lane) -> None:
        kind, actor = (event['type'], event.get('actor'))
        if kind != 'tsumo':
            self.unknown_turn = False
        if kind == 'tsumo' and actor == self.seat and (
            not bool(lane.game.players.riichi[self.seat] | lane.game.players.riichi_declared[self.seat])
        ):
            self.unknown_furiten = False
        if kind == 'tsumo' and actor == self.seat:
            self.unknown_passed = False
        if kind == 'dahai':
            t = tile_type(tile_id(event['pai']))
            riichi = np.asarray(lane.game.players.riichi | lane.game.players.riichi_declared)
            self.unknown_after[riichi, t] = False
            self.unknown_ippatsu[actor] = False
            self.unknown_pass = False
            self.unknown_since[actor] = False
        if kind in ('chi', 'pon', 'daiminkan', 'ankan', 'kakan'):
            self.unknown_ippatsu[:] = False
            self.unknown_pass = False
        if kind == 'reach_accepted':
            self.unknown_ippatsu[actor] = False
