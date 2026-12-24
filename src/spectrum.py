"""Immutable local FFT metadata; no capture, storage or network operations."""
from dataclasses import dataclass
import math


def finite_unit(value):
    try:
        number = float(value)
        return min(1., max(0., number)) if math.isfinite(number) else 0.
    except (ValueError, TypeError, OverflowError):
        return 0.


def spectrum_edges(sample_rate, count=16):
    high = min(11000., sample_rate*.45)
    if count <= 0 or high <= 45:
        return ()
    return tuple(45.*(high/45.)**(i/count) for i in range(count+1))


def aggregate_three(amplitudes, edges):
    """Frequency-overlap-weighted RMS of linear band amplitudes, in full-scale units.

    Only measured coverage contributes. No invented 20–45 Hz or >11 kHz data.
    The producer's narrow-band nearest-bin approximation remains a limitation.
    """
    if len(edges) != len(amplitudes)+1:
        return (0.,)*3
    output = []
    for low, high in ((20., 250.), (250., 4000.), (4000., 20000.)):
        energy = weight = 0.
        for value, left, right in zip(amplitudes, edges, edges[1:]):
            if not (math.isfinite(left) and math.isfinite(right)) or right <= left:
                continue
            overlap = max(0., min(high, right)-max(low, left))
            weight += overlap
            energy += finite_unit(value)**2*overlap
        output.append(math.sqrt(energy/weight) if weight > 0 else 0.)
    return tuple(output)


@dataclass(frozen=True)
class SpectrumSample:
    timestamp: float
    sample_rate: int
    fft_size: int
    edges: tuple[float, ...]
    amplitudes: tuple[float, ...]
    display_bands: tuple[float, ...]
    three: tuple[float, float, float]
    rms: float
    device: str
    producer_hz: float = 0.


def make_sample(timestamp, sample_rate, fft_size, amplitudes, display_bands, rms, device, producer_hz=0.):
    amplitudes = tuple(finite_unit(x) for x in amplitudes)
    edges = spectrum_edges(sample_rate, len(amplitudes))
    return SpectrumSample(timestamp, sample_rate, fft_size, edges, amplitudes,
                          tuple(finite_unit(x) for x in display_bands),
                          aggregate_three(amplitudes, edges), finite_unit(rms), device, producer_hz)
