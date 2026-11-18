"""K=3, R=1/2. state=(previous<<1)|older; register=(u<<2)|state.
Outputs parity(register&7), parity(register&5); next=(u<<1)|(state>>1).
"""
import numpy as np

def transition(state, bit):
    register = (bit << 2) | state
    return (bit << 1) | (state >> 1), ((register & 7).bit_count() & 1,
                                      (register & 5).bit_count() & 1)

def encode(values):
    state, result = 0, []
    for bit in list(values) + [0, 0]:
        if int(bit) not in (0, 1):
            raise ValueError('Expected bits')
        state, pair = transition(state, int(bit))
        result.extend(pair)
    assert state == 0
    return np.array(result, dtype=np.uint8)
