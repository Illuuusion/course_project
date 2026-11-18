"""IEEE/FDDI data code groups, without control symbols; NOT error correction."""
import numpy as np
TABLE = (0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011,
         0b01110, 0b01111, 0b10010, 0b10011, 0b10110, 0b10111,
         0b11010, 0b11011, 0b11100, 0b11101)
INVERSE = {v: i for i, v in enumerate(TABLE)}

def bits(data):
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder='big')

def to_bytes(values):
    a = np.asarray(values, dtype=np.uint8)
    if len(a) % 8 or np.any(a > 1):
        raise ValueError('Expected whole bytes of bits')
    return np.packbits(a, bitorder='big').tobytes()

def encode(data):
    return np.array([(TABLE[n] >> k) & 1 for b in data for n in (b >> 4, b & 15)
                     for k in range(4, -1, -1)], dtype=np.uint8)

def decode(values):
    a = np.asarray(values, dtype=np.uint8)
    if len(a) % 10 or np.any(a > 1):
        raise ValueError('4B/5B length or bit value')
    nibbles = []
    for word in a.reshape(-1, 5):
        value = int(word @ np.array([16, 8, 4, 2, 1]))
        if value not in INVERSE:
            raise ValueError('Invalid 5B word: %05d' % int(f'{value:05b}'))
        nibbles.append(INVERSE[value])
    return bytes((nibbles[i] << 4) | nibbles[i+1] for i in range(0, len(nibbles), 2))
