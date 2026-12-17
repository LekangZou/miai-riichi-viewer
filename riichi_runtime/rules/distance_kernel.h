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
// Game-owned structural-distance and completion kernels; no runtime dependency.
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>

namespace mahjong_distance {
constexpr int INF = 32;
constexpr int SUIT_CODES = 1953125;
constexpr std::array<int, 9> POW9 = {390625, 78125, 15625, 3125, 625, 125, 25, 5, 1};
constexpr std::array<int, 7> POW7 = {15625, 3125, 625, 125, 25, 5, 1};
constexpr std::array<int, 6> OUTSIDE_RANKS = {0, 1, 2, 6, 7, 8};

struct Rows {
    std::array<std::array<int, 2>, 5> cost{};
};

Rows combine(const Rows& a, const Rows& b) {
    Rows result;
    for (int k = 0; k <= 4; ++k) {
        result.cost[k] = {INF, INF};
        for (int i = 0; i <= k; ++i) {
            result.cost[k][0] = std::min(result.cost[k][0], a.cost[i][0] + b.cost[k - i][0]);
            result.cost[k][1] = std::min({result.cost[k][1], a.cost[i][0] + b.cost[k - i][1], a.cost[i][1] + b.cost[k - i][0]});
        }
    }
    return result;
}

int complete(const Rows& a, const Rows& b, int k) {
    int result = INF;
    for (int i = 0; i <= k; ++i) {
        result = std::min({result, a.cost[i][0] + b.cost[k - i][1], a.cost[i][1] + b.cost[k - i][0]});
    }
    return result;
}

std::array<Rows, 4> complements(const std::array<Rows, 4>& rows) {
    const Rows left = combine(rows[0], rows[1]), right = combine(rows[2], rows[3]);
    return {combine(rows[1], right), combine(rows[0], right), combine(left, rows[3]), combine(left, rows[2])};
}

int group_of(int tile) {
    return tile < 27 ? tile / 9 : 3;
}
int power_of(int tile) {
    return tile < 27 ? POW9[tile % 9] : POW7[tile - 27];
}
bool is_orphan(int tile) {
    return tile >= 27 || tile % 9 == 0 || tile % 9 == 8;
}

struct Tables {
    const uint16_t* without;
    const uint32_t* with_pair;
    const uint8_t* forced;
    const int8_t* tanyao;
    const int8_t* outside;

    Rows normal(int code) const {
        Rows rows;
        for (int k = 0; k <= 4; ++k) {
            rows.cost[k][0] = k == 0 ? 0 : ((without[code] >> (4 * (k - 1))) & 15);
            rows.cost[k][1] = (with_pair[code] >> (4 * k)) & 15;
        }
        return rows;
    }
    Rows restricted(const int8_t* table, int code) const {
        Rows rows;
        for (int k = 0; k <= 4; ++k) {
            rows.cost[k][0] = table[10 * code + 2 * k];
            rows.cost[k][1] = table[10 * code + 2 * k + 1];
        }
        return rows;
    }
    std::array<int, 3> fixed(int code) const {
        int packed = forced[code];
        return {packed & 3, (packed >> 2) & 3, (packed >> 4) & 7};
    }
};

struct Route {
    std::array<int, 34> need{};
    std::array<int, 4> code{};
    std::array<std::array<int, 3>, 4> other{};
    int missing = 0;
    int free_sets = 0;
};

struct HandCosts {
    const Tables& tables;
    const int32_t* hand;
    int k;
    std::array<int, 5> targets;
    bool outside_allowed = true, tanyao_allowed = true, toitoi_allowed = true;
    bool held_yakuhai = false;
    std::array<bool, 3> flush_allowed = {true, true, true};
    std::array<int, 4> code{};
    std::array<int, 3> tan_code{}, out_code{}, ge{};
    int orphan_kinds = 0, orphan_pairs = 0;
    std::array<Rows, 4> normal{}, outside{}, tanyao{}, outside_other{}, tanyao_other{}, normal_other{};
    std::array<Rows, 3> yaku_other{};
    Rows suited;
    int yaku_missing = 0;
    std::array<Route, 19> routes;

    HandCosts(const Tables& t, const int32_t* h, const uint16_t* melds, int count, int wind, int round) :
        tables(t), hand(h), k(4 - count), targets{31, 32, 33, 27 + wind, 27 + round} {
        std::array<int, 4> low = {-1, -1, -1, -1}, pung = {-1, -1, -1, -1};
        for (int i = 0; i < count; ++i) {
            if (melds[i] == 65535) continue;
            int action = melds[i] & 127, target = (melds[i] >> 7) & 63;
            int position = action == 78 || action == 79 ? 0 : action == 80 || action == 81 ? 1 : action == 82 || action == 83 ? 2 : -1;
            bool chi = position >= 0;
            int base = chi ? target - position : target;
            if (chi)
                low[i] = base;
            else
                pung[i] = base;
            bool edge = chi ? base % 9 == 0 || base % 9 == 6 : is_orphan(base);
            outside_allowed &= edge;
            tanyao_allowed &= !edge;
            toitoi_allowed &= !chi;
            for (int s = 0; s < 3; ++s)
                flush_allowed[s] = flush_allowed[s] && (base >= 27 || base / 9 == s);
            for (int tile : targets)
                held_yakuhai |= !chi && target == tile;
        }
        code[3] = SUIT_CODES;
        for (int tile = 0; tile < 34; ++tile) {
            code[group_of(tile)] += hand[tile] * power_of(tile);
            for (int threshold = 1; threshold <= 3; ++threshold)
                ge[threshold - 1] += hand[tile] >= threshold;
            if (is_orphan(tile)) {
                orphan_kinds += hand[tile] > 0;
                orphan_pairs += hand[tile] >= 2;
            }
        }
        for (int s = 0; s < 3; ++s) {
            for (int r = 1; r <= 7; ++r)
                tan_code[s] += hand[9 * s + r] * POW7[r - 1];
            for (int r = 0; r < 6; ++r)
                out_code[s] += hand[9 * s + OUTSIDE_RANKS[r]] * POW9[r + 3];
        }
        for (int s = 0; s < 4; ++s)
            normal[s] = tables.normal(code[s]);
        for (int s = 0; s < 3; ++s) {
            outside[s] = tables.restricted(tables.outside, out_code[s]);
            tanyao[s] = tables.restricted(tables.tanyao, tan_code[s]);
        }
        outside[3] = normal[3];
        for (auto& cost : tanyao[3].cost)
            cost = {INF, INF};
        tanyao[3].cost[0][0] = 0;
        outside_other = complements(outside);
        tanyao_other = complements(tanyao);
        if (held_yakuhai) normal_other = complements(normal);
        std::array<Rows, 3> other_suits = {combine(normal[1], normal[2]), combine(normal[0], normal[2]), combine(normal[0], normal[1])};
        suited = combine(normal[0], other_suits[0]);
        int target = targets[0];
        for (int tile : targets)
            if (hand[tile] > hand[target]) target = tile;
        yaku_missing = std::max(3 - hand[target], 0);
        Rows yaku_honors = tables.normal(code[3] - std::min(3, hand[target]) * power_of(target));
        for (int s = 0; s < 3; ++s)
            yaku_other[s] = combine(other_suits[s], yaku_honors);
        for (int r = 0; r < 19; ++r) {
            Route& route = routes[r];
            int done = 0;
            for (int block = 0; block < 3; ++block) {
                bool triple = r >= 7 && r < 16;
                int start = r < 7 ? 9 * block + r : triple ? 9 * block + r - 7 : 9 * (r - 16) + 3 * block;
                bool matched = false;
                for (int value : triple ? pung : low)
                    matched |= value == start;
                done += matched;
                if (!matched) {
                    if (triple)
                        route.need[start] += 3;
                    else
                        for (int offset = 0; offset < 3; ++offset)
                            ++route.need[start + offset];
                }
            }
            route.free_sets = k - (3 - done);
            route.code[3] = SUIT_CODES;
            for (int tile = 0; tile < 34; ++tile) {
                route.missing += std::max(route.need[tile] - hand[tile], 0);
                route.code[group_of(tile)] += std::max(hand[tile] - route.need[tile], 0) * power_of(tile);
            }
            std::array<std::array<int, 3>, 4> rows;
            for (int s = 0; s < 4; ++s)
                rows[s] = tables.fixed(route.code[s]);
            for (int g = 0; g < 4; ++g) {
                auto& other = route.other[g];
                other = {INF, INF, INF};
                for (int s = 0; s < 4; ++s)
                    if (s != g) {
                        for (int j = 0; j < 3; ++j)
                            other[j] = std::min(other[j], rows[s][j]);
                        for (int p = 0; p < 4; ++p)
                            if (p != g && p != s) other[2] = std::min(other[2], rows[s][0] + rows[p][1]);
                    }
            }
        }
    }

    void edited(int tile, int delta, int32_t* output, bool clipped = true) const {
        int old = hand[tile], next = old + delta, g = group_of(tile), power = power_of(tile);
        std::fill(output, output + 10, -1);
        std::array<int, 3> forced = {INF, INF, INF};
        for (int r = 0; r < 19; ++r) {
            const Route& route = routes[r];
            if (route.free_sets < 0 || route.free_sets > 1) continue;
            int need = route.need[tile];
            int missing = route.missing + std::max(need - next, 0) - std::max(need - old, 0);
            int key = route.code[g] + (std::max(next - need, 0) - std::max(old - need, 0)) * power;
            auto local = tables.fixed(key), other = route.other[g];
            int tail = route.free_sets == 0 ? std::min(local[0], other[0])
                                            : std::min({local[2], other[2], local[0] + other[1], local[1] + other[0]});
            int family = r < 7 ? 0 : r < 16 ? 1 : 2;
            forced[family] = std::min(forced[family], missing + tail);
        }
        for (int f = 0; f < 3; ++f)
            if (forced[f] < INF) output[f] = forced[f];
        Rows local = tables.normal(code[g] + delta * power);
        if (outside_allowed) {
            Rows out = local;
            if (g < 3) {
                int p = 0;
                for (int r = 0; r < 6; ++r)
                    if (OUTSIDE_RANKS[r] == tile % 9) p = POW9[r + 3];
                out = tables.restricted(tables.outside, out_code[g] + delta * p);
            }
            output[3] = complete(out, outside_other[g], k);
        }
        int flush = INF;
        for (int s = 0; s < 3; ++s)
            if (flush_allowed[s]) flush = std::min(flush, complete(g == s ? local : normal[s], g == 3 ? local : normal[3], k));
        if (flush < INF) output[4] = flush;
        std::array<int, 3> kinds = ge;
        for (int threshold = 1; threshold <= 3; ++threshold)
            kinds[threshold - 1] += (next >= threshold) - (old >= threshold);
        if (toitoi_allowed)
            output[5] = 3 * k + 2 - std::min(k, kinds[0]) - std::min(k, kinds[1]) - std::min(k, kinds[2]) - (kinds[0] > k) - (kinds[1] > k);
        if (k == 4) output[6] = 7 - kinds[1] + std::max(7 - kinds[0], 0);
        if (tanyao_allowed) {
            Rows tan = tanyao[3];
            if (g < 3) {
                int rank = tile % 9, p = rank >= 1 && rank <= 7 ? POW7[rank - 1] : 0;
                tan = tables.restricted(tables.tanyao, tan_code[g] + delta * p);
            }
            output[7] = complete(tan, tanyao_other[g], k);
        }
        if (k == 4) {
            int n_kind = orphan_kinds, n_pair = orphan_pairs;
            if (is_orphan(tile)) {
                n_kind += (next > 0) - (old > 0);
                n_pair += (next >= 2) - (old >= 2);
            }
            output[8] = 14 - n_kind - (n_pair > 0);
        }
        if (held_yakuhai)
            output[9] = complete(local, normal_other[g], k);
        else if (k > 0) {
            if (g < 3)
                output[9] = yaku_missing + complete(local, yaku_other[g], k - 1);
            else {
                int target = targets[0];
                auto count = [&](int value) { return hand[value] + (value == tile ? delta : 0); };
                for (int value : targets)
                    if (count(value) > count(target)) target = value;
                int held = count(target);
                Rows honors = tables.normal(code[3] + delta * power - std::min(3, held) * power_of(target));
                output[9] = std::max(3 - held, 0) + complete(suited, honors, k - 1);
            }
        }
        if (clipped)
            for (int f = 0; f < 10; ++f)
                output[f] = std::min(output[f], 9);
    }
};

struct YakuTables {
    const uint8_t *suits, *pungs, *duplicate, *gates;
    const int32_t *choose, *offsets, *powers;

    Rows row(const uint8_t* source) const {
        Rows result;
        for (int k = 0; k <= 4; ++k)
            result.cost[k] = {source[2 * k], source[2 * k + 1]};
        return result;
    }

    Rows pung(const int* hand, const int* capacity) const {
        std::array<int, 9> states;
        for (int r = 0; r < 9; ++r)
            states[r] = capacity[r] >= 3 ? 4 + std::min(hand[r], 3) : capacity[r] >= 2 ? 1 + std::min(hand[r], 2) : 0;
        std::sort(states.begin(), states.end());
        int code = 0;
        for (int r = 0; r < 9; ++r)
            code += choose[17 * r + states[r] + r];
        return row(pungs + 10 * code);
    }

    Rows sequence(const int* hand, const int* capacity, int start, int copies = 1) const {
        std::array<int, 9> held, available;
        int missing = 0;
        for (int r = 0; r < 9; ++r) {
            int need = start <= r && r < start + 3 ? copies : 0;
            if (need > capacity[r]) {
                Rows blocked;
                for (auto& cost : blocked.cost)
                    cost = {INF, INF};
                return blocked;
            }
            missing += std::max(need - hand[r], 0);
            held[r] = std::max(hand[r] - need, 0);
            available[r] = capacity[r] - need;
        }
        Rows result = pung(held.data(), available.data());
        for (auto& cost : result.cost)
            for (int& value : cost)
                value = std::min(value + missing, INF);
        return result;
    }

    Rows blocked_duplicate(const int* hand, const int* capacity) const {
        int mask = 0, code = 0;
        for (int r = 0; r < 9; ++r)
            mask |= (capacity[r] < 4) << r;
        for (int r = 0; r < 9; ++r)
            code += powers[9 * mask + r] * hand[r];
        code += offsets[mask];
        Rows result;
        for (auto& cost : result.cost)
            cost = {INF, INF};
        for (int k = 2; k < 4; ++k)
            result.cost[k] = {duplicate[4 * code + 2 * (k - 2)], duplicate[4 * code + 2 * (k - 2) + 1]};
        return result;
    }
};

struct YakuCosts {
    std::array<int, 34> exposed{}, capacity{};
    std::array<bool, 34> pungs{};
    std::array<int, 5> values{};

    YakuCosts(const YakuTables& table, const int32_t* hand, const uint16_t* melds, int count, int wind, int round) {
        int closed_kans = 0;
        bool closed = true, all_kans = true;
        for (int m = 0; m < count; ++m) {
            if (melds[m] == 65535) continue;
            int action = melds[m] & 127, target = (melds[m] >> 7) & 63, source = (melds[m] >> 13) & 3;
            bool chi = action >= 78 && action <= 83, kan = (action >= 37 && action < 71) || action == 77;
            bool closed_kan = action >= 37 && action < 71 && source == 0;
            closed &= closed_kan;
            closed_kans += closed_kan;
            all_kans &= kan;
            if (chi) {
                int low = target - (action - 78) / 2;
                for (int r = 0; r < 3; ++r)
                    ++exposed[low + r];
            } else {
                exposed[target] += 3 + kan;
                pungs[target] = true;
            }
        }
        for (int t = 0; t < 34; ++t)
            capacity[t] = 4 - exposed[t];
        int k = 4 - count;
        std::array<int, 3> codes{};
        std::array<Rows, 3> pure, runs, normal, sequence_only, duplicate, terminals;
        for (int s = 0; s < 3; ++s) {
            for (int r = 0; r < 9; ++r)
                codes[s] += hand[9 * s + r] * POW9[r];
            pure[s] = table.pung(hand + 9 * s, capacity.data() + 9 * s);
            for (auto& cost : runs[s].cost)
                cost = {INF, INF};
            for (int start = 0; start < 7; ++start) {
                Rows row = table.sequence(hand + 9 * s, capacity.data() + 9 * s, start);
                for (int n = 0; n <= 4; ++n)
                    for (int p = 0; p < 2; ++p)
                        runs[s].cost[n][p] = std::min(runs[s].cost[n][p], row.cost[n][p]);
            }
            bool blocked = false;
            std::array<int, 9> terminal_capacity{};
            for (int r = 0; r < 9; ++r) {
                blocked |= capacity[9 * s + r] < 4;
                if (r == 0 || r == 8) terminal_capacity[r] = capacity[9 * s + r];
            }
            terminals[s] = table.pung(hand + 9 * s, terminal_capacity.data());
            normal[s] = table.row(table.suits + 30 * codes[s]);
            if (blocked)
                for (int n = 0; n <= 4; ++n)
                    for (int p = 0; p < 2; ++p)
                        normal[s].cost[n][p] = std::min(pure[s].cost[n][p], n > 0 ? runs[s].cost[n - 1][p] : INF);
            sequence_only[s] = table.row(table.suits + 30 * codes[s] + 10);
            duplicate[s] =
                blocked ? table.blocked_duplicate(hand + 9 * s, capacity.data() + 9 * s) : table.row(table.suits + 30 * codes[s] + 20);
        }
        std::array<int, 9> honor_hand{}, honor_capacity{}, wind_hand{}, wind_capacity{}, dragon_hand{}, dragon_capacity{};
        for (int r = 0; r < 7; ++r) {
            honor_hand[r] = hand[27 + r];
            honor_capacity[r] = capacity[27 + r];
            if (r < 4) {
                wind_hand[r] = hand[27 + r];
                wind_capacity[r] = capacity[27 + r];
            } else {
                dragon_hand[r - 4] = hand[27 + r];
                dragon_capacity[r - 4] = capacity[27 + r];
            }
        }
        Rows honors = table.pung(honor_hand.data(), honor_capacity.data());
        Rows winds = table.pung(wind_hand.data(), wind_capacity.data());
        Rows dragons = table.pung(dragon_hand.data(), dragon_capacity.data());
        Rows suited = combine(combine(normal[0], normal[1]), normal[2]);
        auto others = complements({normal[0], normal[1], normal[2], honors});
        auto pure_others = complements({pure[0], pure[1], pure[2], honors});

        Rows pinfu_honors;
        for (auto& cost : pinfu_honors.cost)
            cost = {INF, INF};
        pinfu_honors.cost[0][0] = 0;
        for (int r = 0; r < 4; ++r)
            if (r != wind && r != round) pinfu_honors.cost[0][1] = std::min(pinfu_honors.cost[0][1], std::max(2 - hand[27 + r], 0));
        values[0] =
            count == 0 ? combine(combine(sequence_only[0], sequence_only[1]), combine(sequence_only[2], pinfu_honors)).cost[4][1] : INF;
        values[1] = INF;
        if (closed)
            for (int s = 0; s < 3; ++s)
                values[1] = std::min(values[1], complete(duplicate[s], others[s], k));
        values[2] = INF;
        if (k + closed_kans >= 3) values[2] = combine(combine(pure[0], pure[1]), combine(pure[2], honors)).cost[k][1];
        if (k - 1 + closed_kans >= 3)
            for (int s = 0; s < 3; ++s)
                values[2] = std::min(values[2], complete(runs[s], pure_others[s], k - 1));

        int dragon_pungs = 0, wind_pungs = 0;
        for (int t = 27; t < 34; ++t)
            if (t < 31)
                wind_pungs += pungs[t];
            else
                dragon_pungs += pungs[t];
        Rows dragon_yaku = dragons, wind_yaku = winds;
        for (int n = 0; n <= 4; ++n)
            for (int p = 0; p < 2; ++p) {
                if (!(n + dragon_pungs == 3 || (n + dragon_pungs == 2 && p == 1))) dragon_yaku.cost[n][p] = INF;
                if (!(n + wind_pungs == 4 || (n + wind_pungs == 3 && p == 1))) wind_yaku.cost[n][p] = INF;
            }
        values[3] = complete(suited, combine(winds, dragon_yaku), k);
        values[4] = complete(suited, combine(wind_yaku, dragons), k);
        std::array<bool, 3> allowed = {true, true, true};
        std::array<int, 9> green_capacity{}, green_honor_capacity{};
        for (int t = 0; t < 34; ++t) {
            bool green = t == 19 || t == 20 || t == 21 || t == 23 || t == 25 || t == 32;
            allowed[0] &= !exposed[t] || t >= 27;
            allowed[1] &= !exposed[t] || (t < 27 && (t % 9 == 0 || t % 9 == 8));
            allowed[2] &= !exposed[t] || green;
            if (green && t >= 18 && t < 27) green_capacity[t - 18] = capacity[t];
            if (green && t >= 27) green_honor_capacity[t - 27] = capacity[t];
        }
        if (allowed[0]) values[4] = std::min(values[4], honors.cost[k][1]);
        if (allowed[1]) values[4] = std::min(values[4], combine(combine(terminals[0], terminals[1]), terminals[2]).cost[k][1]);
        if (allowed[2]) {
            Rows green;
            for (auto& cost : green.cost)
                cost = {INF, INF};
            for (int r = 0; r <= 4; ++r) {
                Rows row = table.sequence(hand + 18, green_capacity.data(), 1, r);
                for (int n = r; n <= 4; ++n)
                    for (int p = 0; p < 2; ++p)
                        green.cost[n][p] = std::min(green.cost[n][p], row.cost[n - r][p]);
            }
            values[4] = std::min(values[4], complete(green, table.pung(honor_hand.data(), green_honor_capacity.data()), k));
        }
        if (count == 0) {
            int honor_pairs = 0;
            for (int t = 27; t < 34; ++t)
                honor_pairs += std::max(2 - hand[t], 0);
            values[4] = std::min(values[4], honor_pairs);
            for (int s = 0; s < 3; ++s)
                values[4] = std::min(values[4], int(table.gates[codes[s]]));
        }
        if (count == 4 && all_kans)
            for (int s = 0; s < 4; ++s)
                values[4] = std::min(values[4], s < 3 ? normal[s].cost[0][1] : honors.cost[0][1]);
        for (int& cost : values)
            if (cost >= INF) cost = -1;
    }
};

uint64_t wait_mask(const int32_t* hand, const uint32_t* cache) {
    std::array<int, 3> codes{}, sizes{};
    std::array<bool, 3> valid{};
    auto cached = [&](int code) { return ((cache[code >> 5] >> (code & 31)) & 1) != 0; };
    for (int s = 0; s < 3; ++s) {
        for (int r = 0; r < 9; ++r) {
            codes[s] += hand[9 * s + r] * POW9[r];
            sizes[s] += hand[9 * s + r];
        }
        valid[s] = cached(codes[s]);
    }
    int honor_bad = 0, honor_pairs = 0, suit_heads = 0, pairs = 0, missing = 0, orphan_tiles = 0;
    for (int s = 0; s < 3; ++s)
        suit_heads += sizes[s] % 3 == 2;
    for (int t = 0; t < 34; ++t) {
        pairs += hand[t] == 2;
        if (t >= 27) {
            honor_bad += hand[t] == 1 || hand[t] == 4;
            honor_pairs += hand[t] == 2;
        }
        if (is_orphan(t)) {
            missing += hand[t] == 0;
            orphan_tiles += hand[t];
        }
    }
    uint64_t result = 0;
    for (int t = 0; t < 34; ++t) {
        if (hand[t] >= 4) continue;
        bool normal;
        if (t < 27) {
            int s = t / 9;
            normal = cached(codes[s] + POW9[t % 9]) && valid[(s + 1) % 3] && valid[(s + 2) % 3] && honor_bad == 0 &&
                     suit_heads - (sizes[s] % 3 == 2) + ((sizes[s] + 1) % 3 == 2) + honor_pairs == 1;
        } else {
            int next = hand[t] + 1;
            normal = valid[0] && valid[1] && valid[2] && next != 1 && next != 4 && honor_bad - (hand[t] == 1 || hand[t] == 4) == 0 &&
                     suit_heads + honor_pairs - (hand[t] == 2) + (next == 2) == 1;
        }
        bool seven = pairs - (hand[t] == 2) + (hand[t] == 1) == 7;
        bool orphan = is_orphan(t) && orphan_tiles + 1 == 14 && missing - (hand[t] == 0) == 0;
        if (normal || seven || orphan) result |= uint64_t(1) << t;
    }
    return result;
}

// Compute the private features of one seat.
const char* private_observation(
    const int32_t* hand, const uint16_t* declared, int count, int wind, int round,
    const Tables& tables, const YakuTables& yaku_tables, const uint32_t* hand_cache,
    int8_t* cache, uint32_t* waits, int32_t* yaku, int32_t* families
) {
    if (count < 0 || count > 4 || wind < 0 || wind > 3 || round < 0 || round > 3)
        return ("Mahjong private-observation meld counts and winds are out of range.");
    for (int m = 0; m < count; ++m) {
        int action = declared[m] & 127, target = (declared[m] >> 7) & 63;
        if (declared[m] == 65535 || target >= 34 || !((action >= 37 && action < 71) || (action >= 75 && action <= 83)))
            return ("Mahjong private observations require valid active melds.");
        if (action >= 78 && (target >= 27 || target % 9 < (action - 78) / 2 || target % 9 - (action - 78) / 2 > 6))
            return ("Mahjong private-observation sequence crosses a suit boundary.");
    }
    int size = 0;
    for (int t = 0; t < 34; ++t) {
        if (hand[t] < 0 || hand[t] > 4) return ("Mahjong private-observation counts must be in 0..4.");
        size += hand[t];
    }
    HandCosts costs(tables, hand, declared, count, wind, round);
    YakuCosts extra(yaku_tables, hand, declared, count, wind, round);
    int kind = size % 3 == 2, k = 4 - count;
    auto other = complements(costs.normal);
    int standard = combine(combine(costs.normal[0], costs.normal[1]), combine(costs.normal[2], costs.normal[3])).cost[k][1];
    int8_t* output = cache;
    auto category = [&](int value) { return static_cast<int8_t>(value < 0 ? -1 : kind * 9 + std::min(value, 8)); };
    for (int t = 0; t < 34; ++t) {
        int8_t* row = output + 11 * t;
        bool possible = kind ? hand[t] > 0 : hand[t] + extra.exposed[t] < 4;
        if (!possible) {
            std::fill(row, row + 11, -1);
            continue;
        }
        int delta = kind ? -1 : 1;
        int group = group_of(t);
        Rows local = tables.normal(costs.code[group] + delta * power_of(t));
        row[0] = category(complete(local, other[group], k));
        std::array<int32_t, 10> edited;
        costs.edited(t, delta, edited.data());
        for (int f = 0; f < 10; ++f)
            row[1 + f] = category(edited[f]);
    }
    int32_t* current = families;
    costs.edited(0, 0, current, false);
    output[374] = category(standard);
    for (int f = 0; f < 10; ++f) {
        if (current[f] >= INF) current[f] = -1;
        output[375 + f] = category(current[f]);
    }
    for (int f = 0; f < 5; ++f) {
        yaku[f] = extra.values[f];
        output[385 + f] = category(extra.values[f]);
    }
    uint64_t current_waits = wait_mask(hand, hand_cache);
    for (int t = 0; t <= 34; ++t) {
        uint64_t bits = current_waits;
        if (t < 34 && hand[t] > 0) {
            std::array<int32_t, 34> candidate;
            std::copy(hand, hand + 34, candidate.begin());
            --candidate[t];
            bits = wait_mask(candidate.data(), hand_cache);
        }
        waits[2 * t] = uint32_t(bits);
        waits[2 * t + 1] = uint32_t(bits >> 32);
    }
    return nullptr;
}

}  // namespace mahjong_distance
