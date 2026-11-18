import numpy as np
from gnuradio import gr
import pmt

class blk(gr.sync_block):
    """
    Tag-Based Frame Aligner
    Captures payload right after sync_found tag.
    """
    def __init__(self, tagname='sync_found', payload_len=128):
        gr.sync_block.__init__(
            self,
            name='Tag Frame Aligner',
            in_sig=[np.int8],
            out_sig=[np.int8]
        )
        self.tagname = pmt.intern(tagname)
        self.payload_len = payload_len
        self.sync_count = 0

    def work(self, input_items, output_items):
        in_data = input_items[0]
        out_data = output_items[0]
        nitems = len(in_data)

        # Find tags
        tags = self.get_tags_in_window(0, 0, nitems, self.tagname)
        if tags:
            self.sync_count += len(tags)

        # Pass bits through preserving all stream tags
        out_data[:nitems] = in_data[:nitems]
        return nitems
