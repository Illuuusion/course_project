"""Additive PN: y=b XOR s[6]; feedback=s[6] XOR s[3]; shift left.
Polynomial x^7+x^4+1, seed 0x7f, reset before EACH protected frame.
"""
import numpy as np

class Scrambler:
    def __init__(self, seed=0x7f):
        if not 0 < seed < 128:
            raise ValueError('Nonzero seven-bit seed required')
        self.seed = seed
        self.reset()

    def reset(self):
        self.state = self.seed

    def process(self, values):
        result = np.empty(len(values), dtype=np.uint8)
        for i, bit in enumerate(values):
            result[i] = int(bit) ^ ((self.state >> 6) & 1)
            feedback = ((self.state >> 6) ^ (self.state >> 3)) & 1
            self.state = ((self.state << 1) & 127) | feedback
        return result
