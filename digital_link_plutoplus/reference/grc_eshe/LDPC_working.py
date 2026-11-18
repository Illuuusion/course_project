#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Not titled yet
# GNU Radio version: 3.10.12.0

from gnuradio import blocks
from gnuradio import digital
from gnuradio import fec
from gnuradio import gr
from gnuradio.filter import firdes
from gnuradio.fft import window
import sys
import signal
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import LDPC_working_epy_block_0 as epy_block_0  # embedded python block
import LDPC_working_epy_block_0_0 as epy_block_0_0  # embedded python block
import LDPC_working_epy_block_1_0 as epy_block_1_0  # embedded python block
import threading




class LDPC_working(gr.top_block):

    def __init__(self):
        gr.top_block.__init__(self, "Not titled yet", catch_exceptions=True)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 3000000
        self.ldpc_enc = ldpc_enc = fec.ldpc_encoder_make(r"C:\ProgramData\radioconda\Library\share\gnuradio\fec\ldpc\n_0100_k_0042_gap_02.alist")
        self.ldpc_dec = ldpc_dec = fec.ldpc_decoder.make(r"C:\ProgramData\radioconda\Library\share\gnuradio\fec\ldpc\n_0100_k_0042_gap_02.alist", 20)
        self.filename5 = filename5 = r"C:\Users\Kirill\Downloads\PlutoSDR-M2k-USB-Drivers.exe"
        self.filename4 = filename4 = r"C:\Users\Kirill\Downloads\ChromeSetup.exe"
        self.filename3 = filename3 = r"C:\Users\Kirill\Desktop\memnaya\lain.jpg"
        self.filename2 = filename2 = r'C:\Users\Kirill\Desktop\memnaya\kotik1.mp4'
        self.filename1 = filename1 = r"C:\\Users\\Kirill\\Desktop\\programms\\files(py)\\kursach_4_kurs\\snd\\sample-12s.wav"

        ##################################################
        # Blocks
        ##################################################

        self.fec_extended_encoder_0 = fec.extended_encoder(encoder_obj_list=ldpc_enc, threading='ordinary', puncpat='11')
        self.fec_extended_decoder_0 = fec.extended_decoder(decoder_obj_list=ldpc_dec, threading='ordinary', ann=None, puncpat='11', integration_period=10000)
        self.epy_block_1_0 = epy_block_1_0.blk(output_dir=r"C:\Users\Kirill\Desktop\new papka\7 sem\kursach\ress")
        self.epy_block_0_0 = epy_block_0_0.blk(filepath=filename3, payload_size=1024)
        self.epy_block_0_0.set_block_alias("File Packet Source")
        self.epy_block_0 = epy_block_0.blk(sync_tag='sync_found', payload_len=2400)
        self.digital_scrambler_bb_0 = digital.scrambler_bb(0x8A, 0x7F, 7)
        self.digital_descrambler_bb_0 = digital.descrambler_bb(0x8A, 0x7F, 7)
        self.digital_correlate_access_code_tag_xx_0 = digital.correlate_access_code_tag_bb('11101011100100010011010111100001', 0, 'sync_found')
        self.blocks_vector_source_x_0 = blocks.vector_source_b((1, 1, 1, 0, 1, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 1, 0, 1, 1, 1, 1, 0, 0, 0, 0, 1), True, 1, [])
        self.blocks_throttle2_0 = blocks.throttle( gr.sizeof_char*1, samp_rate, True, 0 if "auto" == "auto" else max( int(float(0.1) * samp_rate) if "auto" == "time" else int(0.1), 1) )
        self.blocks_tagged_stream_mux_0 = blocks.tagged_stream_mux(gr.sizeof_char*1, 'packet_len', 0)
        self.blocks_stream_to_tagged_stream_0_1 = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 2400, "packet_len")
        self.blocks_stream_to_tagged_stream_0_0 = blocks.stream_to_tagged_stream(gr.sizeof_char, 1, 32, "packet_len")
        self.blocks_repack_bits_bb_0_0 = blocks.repack_bits_bb(1, 8, "", False, gr.GR_LSB_FIRST)
        self.blocks_repack_bits_bb_0 = blocks.repack_bits_bb(8, 1, "", False, gr.GR_LSB_FIRST)
        self.blocks_multiply_const_vxx_0 = blocks.multiply_const_ff(10.0)
        self.blocks_char_to_float_0 = blocks.char_to_float(1, 1)
        self.blocks_add_const_vxx_0 = blocks.add_const_ff((-0.5))


        ##################################################
        # Connections
        ##################################################
        self.connect((self.blocks_add_const_vxx_0, 0), (self.blocks_multiply_const_vxx_0, 0))
        self.connect((self.blocks_char_to_float_0, 0), (self.blocks_add_const_vxx_0, 0))
        self.connect((self.blocks_multiply_const_vxx_0, 0), (self.fec_extended_decoder_0, 0))
        self.connect((self.blocks_repack_bits_bb_0, 0), (self.digital_scrambler_bb_0, 0))
        self.connect((self.blocks_repack_bits_bb_0_0, 0), (self.epy_block_1_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_0_0, 0), (self.blocks_tagged_stream_mux_0, 0))
        self.connect((self.blocks_stream_to_tagged_stream_0_1, 0), (self.blocks_tagged_stream_mux_0, 1))
        self.connect((self.blocks_tagged_stream_mux_0, 0), (self.blocks_throttle2_0, 0))
        self.connect((self.blocks_throttle2_0, 0), (self.digital_correlate_access_code_tag_xx_0, 0))
        self.connect((self.blocks_vector_source_x_0, 0), (self.blocks_stream_to_tagged_stream_0_0, 0))
        self.connect((self.digital_correlate_access_code_tag_xx_0, 0), (self.epy_block_0, 0))
        self.connect((self.digital_descrambler_bb_0, 0), (self.blocks_repack_bits_bb_0_0, 0))
        self.connect((self.digital_scrambler_bb_0, 0), (self.fec_extended_encoder_0, 0))
        self.connect((self.epy_block_0, 0), (self.blocks_char_to_float_0, 0))
        self.connect((self.epy_block_0_0, 0), (self.blocks_repack_bits_bb_0, 0))
        self.connect((self.fec_extended_decoder_0, 0), (self.digital_descrambler_bb_0, 0))
        self.connect((self.fec_extended_encoder_0, 0), (self.blocks_stream_to_tagged_stream_0_1, 0))


    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.blocks_throttle2_0.set_sample_rate(self.samp_rate)

    def get_ldpc_enc(self):
        return self.ldpc_enc

    def set_ldpc_enc(self, ldpc_enc):
        self.ldpc_enc = ldpc_enc

    def get_ldpc_dec(self):
        return self.ldpc_dec

    def set_ldpc_dec(self, ldpc_dec):
        self.ldpc_dec = ldpc_dec

    def get_filename5(self):
        return self.filename5

    def set_filename5(self, filename5):
        self.filename5 = filename5

    def get_filename4(self):
        return self.filename4

    def set_filename4(self, filename4):
        self.filename4 = filename4

    def get_filename3(self):
        return self.filename3

    def set_filename3(self, filename3):
        self.filename3 = filename3
        self.epy_block_0_0.filepath = self.filename3

    def get_filename2(self):
        return self.filename2

    def set_filename2(self, filename2):
        self.filename2 = filename2

    def get_filename1(self):
        return self.filename1

    def set_filename1(self, filename1):
        self.filename1 = filename1




def main(top_block_cls=LDPC_working, options=None):
    tb = top_block_cls()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    tb.start()
    tb.flowgraph_started.set()

    tb.wait()


if __name__ == '__main__':
    main()
