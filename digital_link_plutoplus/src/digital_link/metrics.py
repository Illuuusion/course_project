import math
import numpy as np

def ber(reference, received):
    if len(reference) != len(received) or not len(reference):
        raise ValueError('BER requires equal nonempty aligned arrays')
    errors = int(np.count_nonzero(np.asarray(reference) != np.asarray(received)))
    return {'errors': errors, 'bits': len(reference), 'ber': errors/len(reference)}

def sigma_for_ebn0(ebn0_db, rate=1.0):
    """Es=1. Eb refers to one bit BEFORE convolutional FEC, including 4B/5B.
    sigma^2=N0/2=1/(2*rate*10^(Eb/N0/10)), each complex noise component.
    """
    return math.sqrt(1/(2*rate*10**(ebn0_db/10)))
