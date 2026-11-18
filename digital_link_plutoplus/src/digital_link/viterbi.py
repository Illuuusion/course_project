"""Four-state hard decision Viterbi with start=0 and terminated end=0."""
import numpy as np
from .convolutional import transition

PREV = np.array([[0, 1], [2, 3], [0, 1], [2, 3]])
INPUT = np.array([0, 0, 1, 1], dtype=np.uint8)
EXPECTED = np.array([[transition(int(p), int(INPUT[s]))[1] for p in PREV[s]]
                     for s in range(4)], dtype=np.uint8)

def decode(values):
    a = np.asarray(values, dtype=np.uint8)
    if len(a) < 4 or len(a) % 2 or np.any(a > 1):
        raise ValueError('Expected even-length terminated codeword')
    pairs = a.reshape(-1, 2)
    metrics = np.array([0, 10**9, 10**9, 10**9], dtype=np.int64)
    survivors = np.empty((len(pairs), 4), dtype=np.uint8)
    for t, pair in enumerate(pairs):
        candidates = metrics[PREV] + np.sum(EXPECTED != pair, axis=2)
        choices = np.argmin(candidates, axis=1)
        survivors[t] = PREV[np.arange(4), choices]
        metrics = candidates[np.arange(4), choices]
    state = 0
    result = np.empty(len(pairs), dtype=np.uint8)
    for t in range(len(pairs)-1, -1, -1):
        result[t] = INPUT[state]
        state = int(survivors[t, state])
    if state != 0 or np.any(result[-2:]):
        raise ValueError('Invalid trellis termination')
    return result[:-2]
