// SPDX-License-Identifier: CPAL-1.0
//
// The contents of this file are subject to the Common Public Attribution License Version
// 1.0 (the “License”); you may not use this file except in compliance with the License.
// You may obtain a copy of the License at https://opensource.org/license/CPAL-1.0. The
// License is based on the Mozilla Public License Version 1.1 but Sections 14 and 15 have
// been added to cover use of software over a computer network and provide for limited
// attribution for the Original Developer. In addition, Exhibit A has been modified to be
// consistent with Exhibit B.
// Software distributed under the License is distributed on an “AS IS” basis, WITHOUT
// WARRANTY OF ANY KIND, either express or implied. See the License for the specific
// language governing rights and limitations under the License.
// The Original Code is Miai Riichi Viewer.
// The Initial Developer of the Original Code is nanomena.
// All portions of the code written by nanomena are Copyright (c) 2026 nanomena. All Rights
// Reserved.
#include "../../rules/distance_kernel.h"

// The Python boundary validates array geometry/dtypes and owns every operand.
extern "C" const char* MahjongPrivateObservationHost(
    const int32_t* hand, const uint16_t* melds, int count, int wind, int round,
    const uint16_t* without, const uint32_t* paired, const uint8_t* forced,
    const int8_t* tanyao, const int8_t* outside, const uint8_t* suits,
    const uint8_t* pungs, const int32_t* choose, const uint8_t* duplicate,
    const int32_t* offsets, const int32_t* powers, const uint8_t* gates,
    const uint32_t* hand_cache, int8_t* cache, uint32_t* waits,
    int32_t* yaku, int32_t* families
) {
    mahjong_distance::Tables tables{without, paired, forced, tanyao, outside};
    mahjong_distance::YakuTables yaku_tables{suits, pungs, duplicate, gates, choose, offsets, powers};
    return mahjong_distance::private_observation(
        hand, melds, count, wind, round, tables, yaku_tables, hand_cache, cache, waits, yaku, families);
}

extern "C" uint64_t MahjongWaitsHost(const int32_t* hand, const uint32_t* cache) {
    return mahjong_distance::wait_mask(hand, cache);
}
