#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Stop-and-wait ARQ / tx
# Author: Course project
# Description: DATA and ACK over BPSK; timeout retransmission
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from digital_link import gr_arq as arq
from digital_link import gr_blocks as dl
from digital_link import pluto
from digital_link.demo_view import ArqMonitor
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
import threading



class arq_pluto_tx(gr.top_block, Qt.QWidget):

    def __init__(self, input_file=project_path('examples/message.txt'), output_file=project_path('results/arq_received.bin'), config_path=project_path('config/default.json'), ack_timeout=2.0, max_attempts=5, data_frequency=915000000, ack_frequency=916000000, rx_bandwidth=1000000, uri=''):
        gr.top_block.__init__(self, "Stop-and-wait ARQ / tx", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Stop-and-wait ARQ / tx")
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

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "arq_pluto_tx")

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
        self.output_file = output_file
        self.config_path = config_path
        self.ack_timeout = ack_timeout
        self.max_attempts = max_attempts
        self.data_frequency = data_frequency
        self.ack_frequency = ack_frequency
        self.rx_bandwidth = rx_bandwidth
        self.uri = uri

        ##################################################
        # Blocks
        ##################################################

        self.rf_scale = blocks.multiply_const_cc(0.5)
        self.pluto_iio_source = pluto.make_arq_source(uri=uri,frequency=ack_frequency,bandwidth=rx_bandwidth,sample_rate=2000000)
        self.pluto_iio_sink = pluto.make_sink(uri=uri,frequency=data_frequency,sample_rate=2000000)
        self.arq_sender = arq.Transmitter(filename=input_file,config_path=config_path,timeout=ack_timeout,max_attempts=max_attempts,pad_samples=32768,drop_first_seq=(-1))
        self.arq_monitor = ArqMonitor(sender=lambda: getattr(self, 'arq_sender', None),receiver=lambda: getattr(self, '', None),parent=self)
        self.top_grid_layout.addWidget(self.arq_monitor, 0, 0, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.ack_viterbi = dl.ViterbiDecode(config_path=config_path)
        self.ack_sync = dl.Synchronize(config_path=config_path)
        self.ack_receiver = arq.PacketReceiver(filename=output_file,config_path=config_path,acknowledgements_only=True)
        self.ack_pn = dl.Scramble(config_path=config_path,inverse=True)
        self.ack_discard_2 = blocks.null_sink(gr.sizeof_float*1)
        self.ack_discard_1 = blocks.null_sink(gr.sizeof_gr_complex*1836)
        self.ack_deframe = dl.RemoveTraining(config_path=config_path)
        self.ack_4b = dl.BlockDecode(config_path=config_path)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.ack_receiver, 'ack'), (self.arq_sender, 'ack'))
        self.connect((self.ack_4b, 0), (self.ack_receiver, 0))
        self.connect((self.ack_deframe, 0), (self.ack_viterbi, 0))
        self.connect((self.ack_pn, 0), (self.ack_4b, 0))
        self.connect((self.ack_sync, 0), (self.ack_deframe, 0))
        self.connect((self.ack_sync, 1), (self.ack_discard_1, 0))
        self.connect((self.ack_sync, 2), (self.ack_discard_2, 0))
        self.connect((self.ack_viterbi, 0), (self.ack_pn, 0))
        self.connect((self.arq_sender, 0), (self.rf_scale, 0))
        self.connect((self.pluto_iio_source, 0), (self.ack_sync, 0))
        self.connect((self.rf_scale, 0), (self.pluto_iio_sink, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "arq_pluto_tx")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_input_file(self):
        return self.input_file

    def set_input_file(self, input_file):
        self.input_file = input_file

    def get_output_file(self):
        return self.output_file

    def set_output_file(self, output_file):
        self.output_file = output_file

    def get_config_path(self):
        return self.config_path

    def set_config_path(self, config_path):
        self.config_path = config_path

    def get_ack_timeout(self):
        return self.ack_timeout

    def set_ack_timeout(self, ack_timeout):
        self.ack_timeout = ack_timeout

    def get_max_attempts(self):
        return self.max_attempts

    def set_max_attempts(self, max_attempts):
        self.max_attempts = max_attempts

    def get_data_frequency(self):
        return self.data_frequency

    def set_data_frequency(self, data_frequency):
        self.data_frequency = data_frequency

    def get_ack_frequency(self):
        return self.ack_frequency

    def set_ack_frequency(self, ack_frequency):
        self.ack_frequency = ack_frequency

    def get_rx_bandwidth(self):
        return self.rx_bandwidth

    def set_rx_bandwidth(self, rx_bandwidth):
        self.rx_bandwidth = rx_bandwidth

    def get_uri(self):
        return self.uri

    def set_uri(self, uri):
        self.uri = uri



def argument_parser():
    description = 'DATA and ACK over BPSK; timeout retransmission'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--input-file", dest="input_file", type=str, default=project_path('examples/message.txt'),
        help="Set input_file [default=%(default)r]")
    parser.add_argument(
        "--output-file", dest="output_file", type=str, default=project_path('results/arq_received.bin'),
        help="Set output_file [default=%(default)r]")
    parser.add_argument(
        "--config-path", dest="config_path", type=str, default=project_path('config/default.json'),
        help="Set config_path [default=%(default)r]")
    parser.add_argument(
        "--ack-timeout", dest="ack_timeout", type=eng_float, default=eng_notation.num_to_str(float(2.0)),
        help="Set ack_timeout [default=%(default)r]")
    parser.add_argument(
        "--uri", dest="uri", type=str, default='',
        help="Set uri [default=%(default)r]")
    return parser


def main(top_block_cls=arq_pluto_tx, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(input_file=options.input_file, output_file=options.output_file, config_path=options.config_path, ack_timeout=options.ack_timeout, uri=options.uri)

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
