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
# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Render the desktop's default declarations and tile sounds as mono PCM."""

import wave
from pathlib import Path

import numpy as np
from scipy import signal as s

RATE = 48000
TAKES = 4
GAP_MS = 200
CONTACT_GAIN = 10 ** (-10 / 20)
SYNTH_GAIN = 5.4
GESTURES = ("discard", "draw", "deal", "call", "kan", "added", "kita", "riichi", "ron", "tsumo")
# The table's own notes have one take each: they are cues alone, with no tile in them.
NOTES = ("start", "prompt", "win", "yaku", "yakuman")


def samples(ms: float) -> int:
    return round(ms * RATE / 1000)


def mix(ms: int, *parts: tuple[float, np.ndarray]) -> np.ndarray:
    sound = np.zeros(samples(ms))
    for offset, part in parts:
        start = samples(offset)
        sound[start:start + len(part)] += part
    return sound


def normalized(signal: np.ndarray) -> np.ndarray:
    return signal / np.linalg.norm(signal)


def declaration(ms: int, start: float, stop: float, decay: float) -> np.ndarray:
    """A single short pitch sweep. Its leading edge never passes through the tile EQ."""
    time = np.arange(samples(ms)) / RATE
    phase = 2 * np.pi * (time * stop + (start - stop) * 0.011 * (1 - np.exp(-time / 0.011)))
    partials = [(1, 1, 1), (2, 0.31, 1.7), (3.03, 0.13, 2.1)]
    signal = sum(
        gain * np.sin(ratio * phase) * np.exp(-time * 1000 * speed / decay)
        for ratio, gain, speed in partials
    )
    signal *= 1 - np.exp(-time * 3000)
    signal[-48:] *= np.linspace(1, 0, 48)
    return normalized(signal)


def tap(seed: int) -> np.ndarray:
    """The short ring of hard tile edges over a lower, longer wooden contact."""
    rng = np.random.default_rng(673 + seed)
    time = np.arange(samples(39)) / RATE
    pitch = rng.uniform(0.97, 1.03)
    modes = [
        (310, 0.65, 6), (557, 0.27, 5), (1440, 0.22, 3.2),
        (2260, 0.46, 2.6), (3430, 0.46, 2.5), (5180, 0.28, 2),
    ]
    signal = sum(
        gain * np.exp(-time * 1000 / decay) * np.sin(2 * np.pi * freq * pitch * time)
        for freq, gain, decay in modes
    )
    grain = np.convolve(rng.standard_normal(len(time)), [0.2, 0.35, 0.15, -0.2, -0.36, -0.14], mode = "same")
    signal += grain * np.exp(-time * 600) * 0.95
    signal = np.tanh(1.2 * signal) * (1 - np.exp(-time * 24000))
    signal[-48:] *= np.linspace(1, 0, 48)
    return signal


def soften(contact: np.ndarray) -> np.ndarray:
    """Tame the hard edge while matching the unfiltered contact's K-weighted energy."""
    size = 8192
    freq = np.fft.rfftfreq(size, 1 / RATE)
    gain_db = np.interp(freq, [0, 1400, 2300, 3400, 5500, 10000, 24000], [0, 0, -2.5, -5, -9, -15, -21])
    spectrum = np.fft.rfft(normalized(contact), size)
    softer = np.fft.irfft(spectrum * 10 ** (gain_db / 20))[:len(contact)]
    softer[:24] *= np.sin(np.linspace(0, np.pi / 2, 24)) ** 2
    softer[-40:] *= np.linspace(1, 0, 40)
    # ITU-R BS.1770 K-weighting, at the renderer's fixed 48 kHz.
    z = np.exp(-2j * np.pi * freq / RATE)
    shelf = (1.53512486 - 2.69169619 * z + 1.19839281 * z**2) / (1 - 1.69065929 * z + 0.73248077 * z**2)
    high_pass = (1 - z)**2 / (1 - 1.99004745 * z + 0.99007225 * z**2)
    weight = abs(shelf * high_pass) ** 2
    ratio = np.sum(abs(spectrum) ** 2 * weight) / np.sum(abs(np.fft.rfft(softer, size)) ** 2 * weight)
    return softer * np.sqrt(ratio)


def band(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return s.sosfilt(s.butter(2, [lo, hi], btype = "bandpass", fs = RATE, output = "sos"), x)


def db(x: float) -> float:
    return 20 * np.log10(x + 1e-12)


def energy(x: np.ndarray) -> float:
    return db(np.linalg.norm(x) / np.sqrt(RATE))


def room() -> np.ndarray:
    rng = np.random.default_rng(184)
    ir = np.zeros(samples(142))
    for ms, amp in [
        (2.85, 0.078),
        (4.06, -0.06),
        (6.85, 0.075),
        (9.48, -0.054),
        (12.8, -0.044),
        (15.5, 0.029),
        (18.75, 0.023),
        (27, -0.017),
    ]:
        ir[samples(ms)] = amp
    t = np.arange(len(ir)) / 48
    ir += 0.015 * rng.standard_normal(len(t)) * np.minimum(t / 9, 1) ** 3 * np.exp(-t / 31)
    ir = band(ir, 220, 5240)
    ir[0] = 1
    return ir


IR = room()
# Each strike sends a different impulse into a common tabletop and a hard, dense tile.
board = [
    (124, 0.14, 25),
    (179, 0.196, 18),
    (273, 0.19, 16.5),
    (327, 0.15, 15.2),
    (443, 0.19, 10.4),
    (617, 0.123, 8.3),
    (729, 0.102, 6.5),
    (983, 0.07, 6.2),
    (1324, 0.066, 4.1),
    (1848, 0.031, 3.3),
]
tile = [
    (1120, 0.067, 4.1),
    (1632, 0.125, 4.6),
    (2356, 0.139, 5.2),
    (2684, 0.125, 4.1),
    (3535, 0.15, 3.8),
    (4279, 0.106, 3.5),
    (5030, 0.096, 2.7),
    (6410, 0.09, 2.4),
    (7840, 0.067, 1.4),
    (9338, 0.046, 1.1),
]


def wood(action: str, v: int) -> np.ndarray:
    rng = np.random.default_rng(717 + v * 29 + {"discard": 0, "call": 2, "kan": 5, "kita": 8, "added": 11, "draw": 14, "deal": 17}[action])
    u = rng.uniform
    y = np.zeros(samples({"discard": 190, "draw": 130, "deal": 90, "call": 330, "kan": 414, "kita": 364, "added": 317}[action]))

    def add(ms: float, x: np.ndarray) -> None:
        j = samples(ms)
        n = min(len(x), len(y) - j)
        y[j : j + n] += x[:n]

    def contact(ms: float, power: float, wood: float, rim: float) -> None:
        t = np.arange(samples(126)) / 48
        pitch = u(0.968, 1.032)
        for modes, gain, ratio, rise, delay in [
            (board, power * wood * 0.76, 1, 0.22, 0.19),
            (tile, 1.28 * power * rim, pitch, 0.043, 0),
        ]:
            x = np.zeros(len(t))
            for f, a, tau in modes:
                n = min(len(t), samples(7 * tau))
                q = t[:n]
                x[:n] += (
                    a
                    * u(0.61, 1.29)
                    * np.exp(-q / (u(0.83, 1.18) * tau * (1.21 if modes is board else 1.04)))
                    * np.sin(2 * np.pi * f * ratio * 0.001 * q + u(-1.4, 1.4))
                )
            add(ms + delay, gain * x * (1 - np.exp(-t / rise)))
        grain = rng.standard_normal(len(t))
        add(
            ms,
            power
            * (1 - np.exp(-t / 0.033))
            * (
                rim
                * (
                    0.47 * band(grain, 2100, 11400) * np.exp(-t / 1.06)
                    + 0.146 * band(grain, 1050, 5700) * np.exp(-t / 4.55)
                )
                + wood * 0.38 * band(grain, 325, 1850) * np.exp(-t / 5.4)
            ),
        )

    def slide(ms: float, dur: float, amount: float) -> None:
        t = np.arange(samples(dur)) / 48
        x = rng.standard_normal(len(t))
        env = np.sin(t * np.pi / dur) ** 1.15
        texture = s.sosfilt(s.butter(2, 128, fs = RATE, output = "sos"), rng.standard_normal(len(t)))
        add(ms, amount * (band(x, 440, 2110) + 0.38 * band(x, 2750, 5900)) * (1 + 6 * texture) * env)
        for start in sorted(u(0, dur, 9)):
            contact(ms + start, amount * u(0.1, 0.92) * np.sin(np.pi * start / dur), 0.42, 0.56)

    def place(ms: float, g: float) -> None:
        contact(ms, 0.73 * g, 0.56, 0.95)
        face = ms + u(4.1, 7.1)
        contact(face, g, 1.1, 0.62)
        contact(face + u(9, 13.2), 0.196 * g, 0.53, 0.82)

    def rail(ms: float, g: float) -> None:
        # A short, more solid wooden stop at the rim, followed by the edge settling against it.
        contact(ms, g, 0.97, 0.40)
        t = np.arange(samples(108)) / 48
        mode = np.zeros_like(t)
        for f, a, d in (
            (201, 0.18, 17),
            (371, 0.18, 14),
            (519, 0.19, 13),
            (790, 0.16, 8),
            (1206, 0.10, 6),
            (1910, 0.065, 5),
        ):
            mode += a * np.sin(t * 0.002 * np.pi * f + u(-0.9, 0.9)) * np.exp(-t / d)
        add(ms + 0.24, g * (1 - np.exp(-t / 0.21)) * mode)
        contact(ms + u(8, 13), g * 0.23, 0.47, 0.5)

    def push(ms: float, dur: float, g: float) -> None:
        # Pressure on wood builds as the hand pushes, and drops sharply at the stop.
        t = np.arange(samples(dur)) / 48
        x = rng.standard_normal(len(t))
        pressure = np.sin(t / dur * np.pi * 0.61) ** 0.8 * np.clip((dur - t) / 3, 0, 1)
        pulses = s.sosfilt(s.butter(2, 78, fs = RATE, output = "sos"), rng.standard_normal(len(t)))
        add(
            ms,
            g
            * pressure
            * (1 + 5 * pulses)
            * (0.76 * band(x, 430, 1980) + 0.35 * band(x, 1670, 4550) + 0.095 * band(x, 5100, 9060)),
        )
        for moment in u(5, dur - 2, 13):
            contact(ms + moment, u(0.018, 0.056), 0.62, 0.46)

    if action == "discard":
        place(1, 1.0)
        slide(6, u(50, 73), 0.071)
    elif action == "draw":
        # A tile lifted off the wall and set lightly against the hand.
        slide(1, u(26, 34), 0.12)
        contact(u(34, 40), 0.42, 0.30, 0.86)
    elif action == "deal":
        # Four tiles set down together, their edges not quite at once.
        for ms in (1, u(3, 6), u(7, 11)):
            contact(ms, u(0.34, 0.5), 0.42, 0.9)
    elif action in ("call", "kan"):
        # Pinched pair moving as a unit. Hard edges meet, then the group stops against wood.
        contact(2, 0.25, 0.09, 0.91)
        hit = u(83, 99)
        push(3, hit, 0.165)
        contact(hit, 0.77, 0.07, 1.05)
        contact(hit + u(5, 8), 0.54, 0.11, 1.04)
        stop = hit + u(14, 23)
        rail(stop, 1.02 if action == "call" else 0.94)
        contact(stop + u(3, 5), 0.33, 0.15, 0.8)
        if action == "kan":
            # The last tile slides into the row under the same hand.
            last = stop + u(72, 87)
            push(stop + 10, last - stop - 10, 0.095)
            contact(last, 0.66, 0.14, 1.08)
            rail(last + u(6, 11), 1.13)
    elif action == "added":
        # A tile is stacked over the sideways tile of an existing pon.
        slide(1, 48, 0.072)
        t = u(63, 77)
        contact(t, 0.70, 0.12, 0.90)
        contact(t + u(4, 8), 0.92, 0.36, 1.1)
        contact(t + u(13, 18), 0.39, 0.21, 0.86)
        contact(t + u(22, 26), 0.22, 0.20, 0.64)
    else:
        # Slip one tile out of the rack, turn it face up and set it down off to one side.
        contact(2, 0.13, 0.13, 0.59)
        contact(9, 0.09, 0.14, 0.53)
        slide(3, u(76, 94), 0.175)
        turn = u(140, 159)
        contact(turn, 0.46, 0.27, 0.82)
        contact(turn + u(4, 7), 0.69, 0.68, 0.49)
        slide(turn + 5, 37, 0.046)
    y = s.fftconvolve(y, IR)[: len(y)]
    y = band(y, 67, 12900)
    y += 0.2 * band(y, 2150, 7700)
    y += 0.24 * band(y, 325, 850)
    y = np.tanh(1.18 * y)
    y[-960:] *= np.linspace(1, 0, 960) ** 2
    target = {"discard": -31.4, "draw": -37.5, "deal": -37, "call": -28.7, "kan": -27.25, "kita": -30.4, "added": -29.5}[action] + [
        0,
        -0.72,
        0.31,
        -1.42,
    ][v]
    y *= min(0.81 / np.max(np.abs(y)), 10 ** ((target - energy(y)) / 20))

    return y


def note(action: str) -> np.ndarray:
    """A few struck tones: the game's opening, a call on offer, a win's settlement and the lines of it."""

    def tones(ms: int, gain: float, *struck: tuple[float, float, float]) -> np.ndarray:
        sound = gain * mix(ms, *[(offset, declaration(int(ms - offset), freq, freq, decay)) for offset, freq, decay in struck])
        fade = samples(ms / 4)
        sound[-fade:] *= np.cos(np.linspace(0, np.pi / 2, fade)) ** 2
        return sound

    if action == "start":
        return tones(700, 0.62, (0, 392, 120), (130, 587.3, 120), (260, 784, 170))
    if action == "prompt":
        return tones(190, 0.42, (0, 1174.7, 26), (75, 1568, 34))
    if action == "win":
        return tones(620, 0.55, (0, 523.3, 150), (55, 659.3, 150), (110, 784, 150), (165, 1046.5, 170))
    if action == "yaku":
        return tones(150, 0.4, (0, 880, 32))
    return tones(1700, 0.66, (0, 392, 260), (140, 523.3, 260), (280, 659.3, 260), (420, 784, 300), (640, 1046.5, 380), (640, 1318.5, 340))


def render(action: str, take: int) -> np.ndarray:
    if action in NOTES:
        return SYNTH_GAIN * note(action)
    if action in ("discard", "draw", "deal"):
        return CONTACT_GAIN * wood(action, take)

    if action == "riichi":
        cue = 0.80 * declaration(106, 690, 1318, 38)
        edge, face, rest = (tap(take * 2 + i) for i in (5, 6, 7))
        tile = soften(mix(50, (0, edge), (6, 0.74 * face)))
        stick = soften(mix(50, (0, rest), (9, 0.45 * face)))
        # The stick keeps its own level and lands 75 ms after the sideways discard.
        contact = SYNTH_GAIN * mix(125, (0, CONTACT_GAIN * tile), (75, 0.47 * stick))
    elif action in ("ron", "tsumo"):
        start, stop = (1090, 610) if action == "ron" else (610, 1090)
        cue = declaration(145, start, stop, 55)
        row = soften(mix(160, *[
            (offset, gain * tap(take * 2 + i))
            for i, (offset, gain) in enumerate([
                (0, 0.55), (11, 0.76), (17, 0.66), (32, 1), (40, 0.8),
                (54, 0.72), (66, 0.55), (81, 0.38), (104, 0.27),
            ])
        ]))
        contact = SYNTH_GAIN * CONTACT_GAIN * 1.39 * row
    else:
        start, stop = {
            "call": (798, 1240),
            "kan": (690, 1010),
            "added": (690, 1010),
            "kita": (1040, 820),
        }[action]
        cue = 0.65 * declaration(58, start, stop, 19)
        contact = CONTACT_GAIN * wood(action, take)
    return np.concatenate((SYNTH_GAIN * cue, np.zeros(samples(GAP_MS)), contact))


def main() -> None:
    directory = Path(__file__).resolve().parents[1] / "miai/riichi/frontend/generated-sounds"
    directory.mkdir(parents = True, exist_ok = True)
    for action in (*GESTURES, *NOTES):
        for take in range(1 if action in NOTES else TAKES):
            sound = render(action, take)
            assert np.max(np.abs(sound)) < 0.96
            with wave.open(str(directory / f"{action}-{take}.wav"), "wb") as stream:
                stream.setparams((1, 2, RATE, 0, "NONE", "NONE"))
                stream.writeframes(np.rint(sound * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main()
