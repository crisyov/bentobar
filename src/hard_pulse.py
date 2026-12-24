"""Experimental visual envelope. Input is linear bass amplitude, time in seconds."""
from math import exp, isfinite, log1p, sin, pi
from typing import NamedTuple

class Profile(NamedTuple):
    expansion: float
    attack: float
    release: float
    glow: float

PROFILES = {
    "Soft": Profile(.03, .040, .190, 0.),
    "Balanced": Profile(.06, .025, .150, .12),
    "Hard": Profile(.09, .015, .115, .25),
}

class Impact(NamedTuple):
    scale: float
    glow: float
    opening: float

REST = Impact(1., 0., 0.)

class HardPulse:
    def __init__(self, profile="Hard"):
        self.set_profile(profile)

    def set_profile(self, name):
        self.profile = PROFILES[name]
        self.clear()

    def clear(self):
        self.last = self.onset = None
        self.prev = self.mean_flux = self.strength = self.threshold = self.flux = 0.

    def feed(self, bass, now):
        """Call once per accepted sample. Returns True on an onset."""
        if not isfinite(now) or not isfinite(bass) or bass < 0:
            self.clear()
            return False
        if self.last is not None and now <= self.last:
            return False
        x = log1p(bass / .006)
        if self.last is None or now - self.last > .20:
            self.clear()
            self.last, self.prev = now, x
            return False
        dt = now - self.last
        self.flux = max(0., x - self.prev)
        self.threshold = .09 + 1.7 * self.mean_flux
        hit = (bass >= .008 and self.flux > self.threshold
               and (self.onset is None or now - self.onset >= .135))
        if hit:
            self.onset = now
            self.strength = min(1., .30 + (self.flux - self.threshold) / .48)
        self.mean_flux += (1. - exp(-dt / .65)) * (min(1., self.flux) - self.mean_flux)
        self.last, self.prev = now, x
        return hit

    def frame(self, now):
        """Pure read. Both views must use the same monotonic clock."""
        if self.onset is None or not isfinite(now) or now < self.onset:
            return REST
        p = self.profile
        age = now - self.onset
        u = (age - p.attack) / p.release
        if u >= 1.:
            return REST
        if u < 0:
            env = sin(pi * .5 * age / p.attack)
        else:
            env = (1 - u)**2 * (1 + .12 * sin(3*pi*u)**2)
        amount = self.strength * max(0., min(1., env))
        return Impact(1. + p.expansion * amount, p.glow * amount, amount)
