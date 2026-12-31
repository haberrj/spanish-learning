"""Descriptive cues for one short, aligned, 16 kHz mono read-aloud clip.

Only return broad observations. Do not retain a pitch trace, label a dialect
correct or use any of these measurements to change a learner's level.
"""

import io
import sys
import wave
from array import array
from math import sqrt
from statistics import median


def bounds(item, length):
    # Speech alignment offsets count 100 ns ticks. One sample spans 625 ticks.
    offset, duration = item.get("Offset"), item.get("Duration")
    if type(offset) is not int or type(duration) is not int:
        return None
    start, end = offset // 625, (offset + duration) // 625
    if 0 <= start < end <= length:
        return start, end
    return None


def pitch(frame):
    # Compare normalized autocorrelation peaks within a 50 ms frame.
    # Average groups before decimating to 4 kHz. Skip quiet/unvoiced frames.
    if len(frame) != 800 or max(map(abs, frame)) >= 32760:
        return None
    mean = sum(frame) / 800
    x = [sum(frame[i : i + 4]) / 4 - mean for i in range(0, 800, 4)]
    if sum(t * t for t in x) / len(x) < 150**2:
        return None
    energy = [0]
    for v in x:
        energy.append(energy[-1] + v * v)
    correlations = []
    for lag in range(9, 60):
        norm = sqrt(energy[-lag - 1] * (energy[-1] - energy[lag]))
        if not norm:
            return None
        correlations.append(sum(a * b for a, b in zip(x, x[lag:])) / norm)
    cutoff = max(0.75, max(correlations) * 0.94)
    for i, value in enumerate(correlations[1:-1], 1):
        if value >= cutoff and correlations[i - 1] < value >= correlations[i + 1]:
            return 4000 / (i + 9)
    return None


def ending(samples, start, end):
    # Bounded work even for a minute-long file. Require several stable
    # periodic frames in each half of the final word.
    if end - start < 3200:
        return None
    start = max(start, end - 11200)
    mid = (start + end) // 2
    halves = []
    for a, b in ((start, mid), (mid, end)):
        frames = [pitch(samples[i : i + 800]) for i in range(a, b - 799, 400)]
        voiced = [v for v in frames if v is not None]
        if len(voiced) < max(2, len(frames) / 2) or max(voiced) > min(voiced) * 1.3:
            return None
        halves.append(median(voiced))
    ratio = halves[1] / halves[0]
    if 0.6 < ratio < 1.65:
        return "rising" if ratio > 1.10 else "falling" if ratio < 0.91 else "steady"
    return None


def emphasis(samples, word, start, end):
    syllables = word.get("Syllables")
    if not isinstance(syllables, list) or not 2 <= len(syllables) <= 8:
        return None
    energies = []
    previous = start
    for part in syllables:
        span = bounds(part, len(samples))
        if not span or not previous <= span[0] < span[1] <= end:
            return None
        clip = samples[span[0] : span[1]]
        if len(clip) < 640 or max(map(abs, clip)) >= 32760:
            return None
        energies.append(sum(v * v for v in clip) / len(clip))
        previous = span[1]
    first, second = sorted(energies, reverse=True)[:2]
    if first >= 2 * second and second > 150**2:
        return energies.index(first) + 1
    return None


def cues(content, words):
    with wave.open(io.BytesIO(content)) as w:
        samples = array("h", w.readframes(w.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    result = {}
    previous = 0
    longest = 0
    if not words or len(words) > 160:
        return result
    for word in words:
        span = bounds(word, len(samples))
        if not span or span[0] < previous:
            return {}
        start, end = span
        if previous and start - previous > longest:
            longest = start - previous
            if longest >= 4000:
                result["pause"] = dict(
                    before=str(word["Word"])[:80], ms=round(longest / 16)
                )
        previous = end
        if "emphasis" not in result:
            index = emphasis(samples, word, start, end)
            if index:
                result["emphasis"] = dict(word=str(word["Word"])[:80], syllable=index)
    trend = ending(samples, start, end)
    if trend:
        result["intonation"] = trend
    return result
