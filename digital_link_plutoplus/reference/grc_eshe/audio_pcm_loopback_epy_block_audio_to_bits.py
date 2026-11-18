import numpy as np
from gnuradio import gr

class blk(gr.interp_block):
    """Converts float32 audio samples to 16-bit PCM bits (interp=16)"""
    def __init__(self):
        gr.interp_block.__init__(
            self,
            name='Audio to Bits (PCM16)',
            in_sig=[np.float32],
            out_sig=[np.int8],
            interp=16
        )

    def work(self, input_items, output_items):
        in_s = input_items[0]
        out_b = output_items[0]
        pcm = np.clip(in_s * 32767.0, -32768, 32767).astype(np.int16)
        raw = np.frombuffer(pcm.tobytes(), dtype=np.uint8)
        bits = np.unpackbits(raw)
        out_b[:len(bits)] = bits
        return len(bits)
