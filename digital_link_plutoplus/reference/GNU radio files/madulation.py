#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Not titled yet
# GNU Radio version: 3.10.12.0

from gnuradio import analog
from gnuradio import blocks
from gnuradio import digital
from gnuradio import filter
from gnuradio.filter import firdes
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import madulation_epy_block_0 as epy_block_0  # embedded python block
import madulation_epy_block_1 as epy_block_1  # embedded python block
import threading




class madulation(gr.top_block):

    def __init__(self):
        gr.top_block.__init__(self, "Not titled yet", catch_exceptions=True)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Variables
        ##################################################
        self.variable_constellation_0 = variable_constellation_0 = digital.constellation_bpsk().base()
        self.variable_constellation_0.set_npwr(1.0)
        self.sps = sps = 4
        self.samp_rate = samp_rate = 2400000
        self.max_deviation = max_deviation = 0.01
        self.filename5 = filename5 = r"C:\Users\Kirill\Downloads\PlutoSDR-M2k-USB-Drivers.exe"
        self.filename4 = filename4 = r"C:\Users\Kirill\Downloads\ChromeSetup.exe"
        self.filename3 = filename3 = r"C:\Users\Kirill\Desktop\memnaya\lain.jpg"
        self.filename2 = filename2 = r'C:\Users\Kirill\Desktop\memnaya\kotik1.mp4'
        self.filename1 = filename1 = r"C:\\Users\\Kirill\\Desktop\\programms\\files(py)\\kursach_4_kurs\\snd\\sample-12s.wav"

        ##################################################
        # Blocks
        ##################################################

        self.root_raised_cosine_filter_0 = filter.fir_filter_ccf(
            1,
            firdes.root_raised_cosine(
                sps,
                samp_rate,
                (samp_rate/sps),
                0.35,
                (11*sps)))
        self.epy_block_1 = epy_block_1.blk(output_dir=r"C:\Users\Kirill\Desktop\new papka\7 sem\kursach\ress")
        self.epy_block_0 = epy_block_0.blk(filepath=filename3, payload_size=1024)
        self.digital_symbol_sync_xx_0 = digital.symbol_sync_cc(
            digital.TED_MUELLER_AND_MULLER,
            sps,
            0.045,
            1.0,
            1.0,
            0.01,
            1,
            digital.constellation_bpsk().base(),
            digital.IR_MMSE_8TAP,
            128,
            [])
        self.digital_diff_decoder_bb_0 = digital.diff_decoder_bb(2, digital.DIFF_DIFFERENTIAL)
        self.digital_costas_loop_cc_0 = digital.costas_loop_cc(0.0628, 2, False)
        self.digital_constellation_modulator_0 = digital.generic_mod(
            constellation=variable_constellation_0,
            differential=True,
            samples_per_symbol=sps,
            pre_diff_code=True,
            excess_bw=0.35,
            verbose=False,
            log=False,
            truncate=False)
        self.digital_constellation_decoder_cb_0 = digital.constellation_decoder_cb(variable_constellation_0)
        self.blocks_throttle2_0 = blocks.throttle( gr.sizeof_char*1, samp_rate, True, 0 if "auto" == "auto" else max( int(float(0.1) * samp_rate) if "auto" == "time" else int(0.1), 1) )
        self.blocks_repack_bits_bb_0 = blocks.repack_bits_bb(1, 8, "", False, gr.GR_LSB_FIRST)
        self.analog_pwr_squelch_xx_0 = analog.pwr_squelch_cc((-40), (1e-4), 0, True)
        self.analog_agc_xx_0 = analog.agc_cc((1e-4), 1.0, 1.0, 65536)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.analog_agc_xx_0, 0), (self.digital_symbol_sync_xx_0, 0))
        self.connect((self.analog_pwr_squelch_xx_0, 0), (self.root_raised_cosine_filter_0, 0))
        self.connect((self.blocks_repack_bits_bb_0, 0), (self.epy_block_1, 0))
        self.connect((self.blocks_throttle2_0, 0), (self.digital_constellation_modulator_0, 0))
        self.connect((self.digital_constellation_decoder_cb_0, 0), (self.digital_diff_decoder_bb_0, 0))
        self.connect((self.digital_constellation_modulator_0, 0), (self.analog_pwr_squelch_xx_0, 0))
        self.connect((self.digital_costas_loop_cc_0, 0), (self.digital_constellation_decoder_cb_0, 0))
        self.connect((self.digital_diff_decoder_bb_0, 0), (self.blocks_repack_bits_bb_0, 0))
        self.connect((self.digital_symbol_sync_xx_0, 0), (self.digital_costas_loop_cc_0, 0))
        self.connect((self.epy_block_0, 0), (self.blocks_throttle2_0, 0))
        self.connect((self.root_raised_cosine_filter_0, 0), (self.analog_agc_xx_0, 0))


    def get_variable_constellation_0(self):
        return self.variable_constellation_0

    def set_variable_constellation_0(self, variable_constellation_0):
        self.variable_constellation_0 = variable_constellation_0
        self.digital_constellation_decoder_cb_0.set_constellation(self.variable_constellation_0)

    def get_sps(self):
        return self.sps

    def set_sps(self, sps):
        self.sps = sps
        self.digital_symbol_sync_xx_0.set_sps(self.sps)
        self.root_raised_cosine_filter_0.set_taps(firdes.root_raised_cosine(self.sps, self.samp_rate, (self.samp_rate/self.sps), 0.35, (11*self.sps)))

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.blocks_throttle2_0.set_sample_rate(self.samp_rate)
        self.root_raised_cosine_filter_0.set_taps(firdes.root_raised_cosine(self.sps, self.samp_rate, (self.samp_rate/self.sps), 0.35, (11*self.sps)))

    def get_max_deviation(self):
        return self.max_deviation

    def set_max_deviation(self, max_deviation):
        self.max_deviation = max_deviation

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
        self.epy_block_0.filepath = self.filename3

    def get_filename2(self):
        return self.filename2

    def set_filename2(self, filename2):
        self.filename2 = filename2

    def get_filename1(self):
        return self.filename1

    def set_filename1(self, filename1):
        self.filename1 = filename1




def main(top_block_cls=madulation, options=None):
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
