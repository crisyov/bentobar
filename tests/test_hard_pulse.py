import unittest
from src.hard_pulse import HardPulse, PROFILES, REST

class PulseTests(unittest.TestCase):
    def test_above_display_ceiling(self):
        p = HardPulse()
        values = [.10] * 100
        for i in (8, 16, 24, 32, 40):
            values[i] = .21
        self.assertEqual({min(1., v/.08) for v in values}, {1.})
        self.assertEqual([i for i,v in enumerate(values) if p.feed(v,i*.04)], [8,16,24,32,40])

    def test_sustained_and_noise(self):
        for base in (0., .18):
            p = HardPulse()
            self.assertFalse(any(p.feed(base+.001*(i%2),i*.04) for i in range(180)))

    def test_limits(self):
        for name, profile in PROFILES.items():
            p = HardPulse(name)
            p.feed(.01,0)
            self.assertTrue(p.feed(.2,.04))
            self.assertAlmostEqual(p.frame(.04+profile.attack).scale,1+profile.expansion)
            for i in range(300):
                a=p.frame(.04+.001*i)
                self.assertTrue(1<=a.scale<=1+profile.expansion and 0<=a.glow<=profile.glow)
            self.assertEqual(p.frame(.4),REST)

    def test_double_and_gap(self):
        p=HardPulse()
        for i,v in enumerate([.01,.2,.01,.2]):
            self.assertEqual(p.feed(v,i*.04),i==1)
        self.assertFalse(p.feed(.4,.12))
        self.assertFalse(p.feed(.4,.5))
        self.assertEqual(p.frame(.51),REST)

    def test_clear(self):
        p=HardPulse()
        p.feed(0.,0.)
        p.feed(.2,.04)
        self.assertGreater(p.frame(.056).scale,1.)
        p.clear()
        self.assertEqual(p.frame(.056),REST)

    def test_invalid(self):
        p=HardPulse()
        for v in (float('nan'),float('inf'),-1.):
            self.assertFalse(p.feed(v,0))
            self.assertEqual(p.frame(.02),REST)

if __name__=='__main__':
    unittest.main()
