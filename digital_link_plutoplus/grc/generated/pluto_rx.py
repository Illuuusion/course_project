#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Pluto+ RX
# Author: Course project
# Description: 4B/5B -> PN -> K3 (7,5) -> BPSK/RRC; packet CRC32; project local blocks
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from digital_link import gr_blocks as dl
from digital_link import pluto
from digital_link.paths import project_path
from gnuradio import blocks
from gnuradio import gr
from gnuradio.filter import firdes
from gnuradio.fft import window
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import sip
import threading



class pluto_rx(gr.top_block, Qt.QWidget):

    def __init__(self, input_file=project_path('examples/message.txt'), config_path=project_path('config/default.json'), output_file=project_path('results/grc_received.bin')):
        gr.top_block.__init__(self, "Pluto+ RX", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Pluto+ RX")
        qtgui.util.check_set_qss()
        try:
            self.setWindowIcon(Qt.QIcon.fromTheme('gnuradio-grc'))
        except BaseException as exc:
            print(f"Qt GUI: Could not set Icon: {str(exc)}", file=sys.stderr)
        self.top_scroll_layout = Qt.QVBoxLayout()
        self.setLayout(self.top_scroll_layout)
        self.top_scroll = Qt.QScrollArea()
        self.top_scroll.setFrameStyle(Qt.QFrame.NoFrame)
        self.top_scroll_layout.addWidget(self.top_scroll)
        self.top_scroll.setWidgetResizable(True)
        self.top_widget = Qt.QWidget()
        self.top_scroll.setWidget(self.top_widget)
        self.top_layout = Qt.QVBoxLayout(self.top_widget)
        self.top_grid_layout = Qt.QGridLayout()
        self.top_layout.addLayout(self.top_grid_layout)

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "pluto_rx")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Parameters
        ##################################################
        self.input_file = input_file
        self.config_path = config_path
        self.output_file = output_file

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 2000000
        self.rx_frequency = rx_frequency = 915000000
        self.rx_bandwidth = rx_bandwidth = 1000000
        self.frame_symbols = frame_symbols = 1836

        ##################################################
        # Blocks
        ##################################################

        self.viterbi = dl.ViterbiDecode(config_path=config_path)
        self.symbol_stream = blocks.vector_to_stream(gr.sizeof_gr_complex*1, frame_symbols)
        self.spectrum = qtgui.freq_sink_c(
            1024, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            0, #fc
            samp_rate, #bw
            'RX baseband', #name
            1,
            None # parent
        )
        self.spectrum.set_update_time(0.10)
        self.spectrum.set_y_axis((-140), 10)
        self.spectrum.set_y_label('Relative Gain', 'dB')
        self.spectrum.set_trigger_mode(qtgui.TRIG_MODE_FREE, 0.0, 0, "")
        self.spectrum.enable_autoscale(False)
        self.spectrum.enable_grid(False)
        self.spectrum.set_fft_average(1.0)
        self.spectrum.enable_axis_labels(True)
        self.spectrum.enable_control_panel(False)
        self.spectrum.set_fft_window_normalized(False)



        labels = ['', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.spectrum.set_line_label(i, "Data {0}".format(i))
            else:
                self.spectrum.set_line_label(i, labels[i])
            self.spectrum.set_line_width(i, widths[i])
            self.spectrum.set_line_color(i, colors[i])
            self.spectrum.set_line_alpha(i, alphas[i])

        self._spectrum_win = sip.wrapinstance(self.spectrum.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._spectrum_win, 0, 0, 1, 2)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.recovered_file = dl.PacketSink(filename=output_file,config_path=config_path)
        self.receiver_sync = dl.Synchronize(config_path=config_path)
        self.pluto_iio_source = pluto.make_source(uri='',sample_rate=samp_rate,frequency=rx_frequency,bandwidth=rx_bandwidth)
        self.inverse_pn = dl.Scramble(config_path=config_path,inverse=True)
        self.inverse_block_code = dl.BlockDecode(config_path=config_path)
        self.discard_positions = blocks.null_sink(gr.sizeof_float*1)
        self.deframer = dl.RemoveTraining(config_path=config_path)
        self.constellation = qtgui.const_sink_c(
            1024, #size
            'Synchronized BPSK', #name
            1, #number of inputs
            None # parent
        )
        self.constellation.set_update_time(0.10)
        self.constellation.set_y_axis((-2), 2)
        self.constellation.set_x_axis((-2), 2)
        self.constellation.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, "")
        self.constellation.enable_autoscale(False)
        self.constellation.enable_grid(True)
        self.constellation.enable_axis_labels(True)


        labels = ['', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        styles = [0, 0, 0, 0, 0,
            0, 0, 0, 0, 0]
        markers = [0, 0, 0, 0, 0,
            0, 0, 0, 0, 0]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.constellation.set_line_label(i, "Data {0}".format(i))
            else:
                self.constellation.set_line_label(i, labels[i])
            self.constellation.set_line_width(i, widths[i])
            self.constellation.set_line_color(i, colors[i])
            self.constellation.set_line_style(i, styles[i])
            self.constellation.set_line_marker(i, markers[i])
            self.constellation.set_line_alpha(i, alphas[i])

        self._constellation_win = sip.wrapinstance(self.constellation.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._constellation_win, 1, 0, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.deframer, 0), (self.viterbi, 0))
        self.connect((self.inverse_block_code, 0), (self.recovered_file, 0))
        self.connect((self.inverse_pn, 0), (self.inverse_block_code, 0))
        self.connect((self.pluto_iio_source, 0), (self.receiver_sync, 0))
        self.connect((self.pluto_iio_source, 0), (self.spectrum, 0))
        self.connect((self.receiver_sync, 0), (self.deframer, 0))
        self.connect((self.receiver_sync, 2), (self.discard_positions, 0))
        self.connect((self.receiver_sync, 1), (self.symbol_stream, 0))
        self.connect((self.symbol_stream, 0), (self.constellation, 0))
        self.connect((self.viterbi, 0), (self.inverse_pn, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "pluto_rx")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_input_file(self):
        return self.input_file

    def set_input_file(self, input_file):
        self.input_file = input_file

    def get_config_path(self):
        return self.config_path

    def set_config_path(self, config_path):
        self.config_path = config_path

    def get_output_file(self):
        return self.output_file

    def set_output_file(self, output_file):
        self.output_file = output_file

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.spectrum.set_frequency_range(0, self.samp_rate)

    def get_rx_frequency(self):
        return self.rx_frequency

    def set_rx_frequency(self, rx_frequency):
        self.rx_frequency = rx_frequency

    def get_rx_bandwidth(self):
        return self.rx_bandwidth

    def set_rx_bandwidth(self, rx_bandwidth):
        self.rx_bandwidth = rx_bandwidth

    def get_frame_symbols(self):
        return self.frame_symbols

    def set_frame_symbols(self, frame_symbols):
        self.frame_symbols = frame_symbols



def argument_parser():
    description = '4B/5B -> PN -> K3 (7,5) -> BPSK/RRC; packet CRC32; project local blocks'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--input-file", dest="input_file", type=str, default=project_path('examples/message.txt'),
        help="Set input_file [default=%(default)r]")
    parser.add_argument(
        "--config-path", dest="config_path", type=str, default=project_path('config/default.json'),
        help="Set config_path [default=%(default)r]")
    parser.add_argument(
        "--output-file", dest="output_file", type=str, default=project_path('results/grc_received.bin'),
        help="Set output_file [default=%(default)r]")
    return parser


def main(top_block_cls=pluto_rx, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(input_file=options.input_file, config_path=options.config_path, output_file=options.output_file)

    tb.start()
    tb.flowgraph_started.set()

    tb.show()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        Qt.QApplication.quit()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    timer = Qt.QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)

    qapp.exec_()

if __name__ == '__main__':
    main()
