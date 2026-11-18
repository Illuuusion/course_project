import numpy as np
from gnuradio import gr

class blk(gr.decim_block):
    """Converts 16-bit PCM bits back to float32 audio (decim=16)"""
    def __init__(self):
        gr.decim_block.__init__(
            self,
            name='Bits to Audio (PCM16)',
            in_sig=[np.int8],
            out_sig=[np.float32],
            decim=16
        )

    def work(self, input_items, output_items):
        in_b = input_items[0]
        out_s = output_items[0]
        n_out = len(out_s)
        bits = np.frombuffer(in_b[:n_out*16], dtype=np.uint8) & 1
        packed = np.packbits(bits)
        pcm = np.frombuffer(packed.tobytes(), dtype=np.int16)
        out_s[:n_out] = pcm.astype(np.float32) / 32767.0
        return n_out
