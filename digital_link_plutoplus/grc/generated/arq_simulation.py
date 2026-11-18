#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Stop-and-wait ARQ / simulation
# Author: Course project
# Description: DATA and ACK over BPSK; timeout retransmission
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from digital_link import gr_arq as arq
from digital_link import gr_blocks as dl
from digital_link.demo_view import ArqMonitor
from digital_link.paths import project_path
from gnuradio import blocks
from gnuradio import channels
from gnuradio.filter import firdes
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import threading



class arq_simulation(gr.top_block, Qt.QWidget):

    def __init__(self, input_file=project_path('examples/message.txt'), output_file=project_path('results/arq_received.bin'), config_path=project_path('config/default.json'), ack_timeout=5.0, max_attempts=5, noise_voltage=0.10, ack_noise_voltage=0.10, drop_data_seq=1, drop_ack_seq=0):
        gr.top_block.__init__(self, "Stop-and-wait ARQ / simulation", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Stop-and-wait ARQ / simulation")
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

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "arq_simulation")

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
        self.noise_voltage = noise_voltage
        self.ack_noise_voltage = ack_noise_voltage
        self.drop_data_seq = drop_data_seq
        self.drop_ack_seq = drop_ack_seq

        ##################################################
        # Blocks
        ##################################################

        self.recovered_file = arq.PacketReceiver(filename=output_file,config_path=config_path,acknowledgements_only=False)
        self.data_viterbi = dl.ViterbiDecode(config_path=config_path)
        self.data_throttle = blocks.throttle( gr.sizeof_gr_complex*1, 24000, True, 0 if "time" == "auto" else max( int(float(0.05) * 24000) if "time" == "time" else int(0.05), 1) )
        self.data_sync = dl.Synchronize(config_path=config_path)
        self.data_pn = dl.Scramble(config_path=config_path,inverse=True)
        self.data_discard_2 = blocks.null_sink(gr.sizeof_float*1)
        self.data_discard_1 = blocks.null_sink(gr.sizeof_gr_complex*1836)
        self.data_deframe = dl.RemoveTraining(config_path=config_path)
        self.data_channel = channels.channel_model(
            noise_voltage=noise_voltage,
            frequency_offset=0.0007,
            epsilon=1.0,
            taps=[1+0j],
            noise_seed=20261030,
            block_tags=False)
        self.data_4b = dl.BlockDecode(config_path=config_path)
        self.arq_sender = arq.Transmitter(filename=input_file,config_path=config_path,timeout=ack_timeout,max_attempts=max_attempts,pad_samples=0,drop_first_seq=drop_data_seq)
        self.arq_monitor = ArqMonitor(sender=lambda: getattr(self, 'arq_sender', None),receiver=lambda: getattr(self, 'recovered_file', None),parent=self)
        self.top_grid_layout.addWidget(self.arq_monitor, 0, 0, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.ack_viterbi = dl.ViterbiDecode(config_path=config_path)
        self.ack_transmitter = arq.AckTransmitter(config_path=config_path,pad_samples=0,drop_first_seq=drop_ack_seq)
        self.ack_throttle = blocks.throttle( gr.sizeof_gr_complex*1, 24000, True, 0 if "time" == "auto" else max( int(float(0.05) * 24000) if "time" == "time" else int(0.05), 1) )
        self.ack_sync = dl.Synchronize(config_path=config_path)
        self.ack_receiver = arq.PacketReceiver(filename=output_file,config_path=config_path,acknowledgements_only=True)
        self.ack_pn = dl.Scramble(config_path=config_path,inverse=True)
        self.ack_discard_2 = blocks.null_sink(gr.sizeof_float*1)
        self.ack_discard_1 = blocks.null_sink(gr.sizeof_gr_complex*1836)
        self.ack_deframe = dl.RemoveTraining(config_path=config_path)
        self.ack_channel = channels.channel_model(
            noise_voltage=ack_noise_voltage,
            frequency_offset=0.0007,
            epsilon=1.0,
            taps=[1+0j],
            noise_seed=20261031,
            block_tags=False)
        self.ack_4b = dl.BlockDecode(config_path=config_path)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.ack_receiver, 'ack'), (self.arq_sender, 'ack'))
        self.msg_connect((self.recovered_file, 'ack'), (self.ack_transmitter, 'ack'))
        self.connect((self.ack_4b, 0), (self.ack_receiver, 0))
        self.connect((self.ack_channel, 0), (self.ack_sync, 0))
        self.connect((self.ack_deframe, 0), (self.ack_viterbi, 0))
        self.connect((self.ack_pn, 0), (self.ack_4b, 0))
        self.connect((self.ack_sync, 0), (self.ack_deframe, 0))
        self.connect((self.ack_sync, 1), (self.ack_discard_1, 0))
        self.connect((self.ack_sync, 2), (self.ack_discard_2, 0))
        self.connect((self.ack_throttle, 0), (self.ack_channel, 0))
        self.connect((self.ack_transmitter, 0), (self.ack_throttle, 0))
        self.connect((self.ack_viterbi, 0), (self.ack_pn, 0))
        self.connect((self.arq_sender, 0), (self.data_throttle, 0))
        self.connect((self.data_4b, 0), (self.recovered_file, 0))
        self.connect((self.data_channel, 0), (self.data_sync, 0))
        self.connect((self.data_deframe, 0), (self.data_viterbi, 0))
        self.connect((self.data_pn, 0), (self.data_4b, 0))
        self.connect((self.data_sync, 0), (self.data_deframe, 0))
        self.connect((self.data_sync, 1), (self.data_discard_1, 0))
        self.connect((self.data_sync, 2), (self.data_discard_2, 0))
        self.connect((self.data_throttle, 0), (self.data_channel, 0))
        self.connect((self.data_viterbi, 0), (self.data_pn, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "arq_simulation")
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

    def get_noise_voltage(self):
        return self.noise_voltage

    def set_noise_voltage(self, noise_voltage):
        self.noise_voltage = noise_voltage
        self.data_channel.set_noise_voltage(self.noise_voltage)

    def get_ack_noise_voltage(self):
        return self.ack_noise_voltage

    def set_ack_noise_voltage(self, ack_noise_voltage):
        self.ack_noise_voltage = ack_noise_voltage
        self.ack_channel.set_noise_voltage(self.ack_noise_voltage)

    def get_drop_data_seq(self):
        return self.drop_data_seq

    def set_drop_data_seq(self, drop_data_seq):
        self.drop_data_seq = drop_data_seq

    def get_drop_ack_seq(self):
        return self.drop_ack_seq

    def set_drop_ack_seq(self, drop_ack_seq):
        self.drop_ack_seq = drop_ack_seq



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
        "--ack-timeout", dest="ack_timeout", type=eng_float, default=eng_notation.num_to_str(float(5.0)),
        help="Set ack_timeout [default=%(default)r]")
    parser.add_argument(
        "--noise-voltage", dest="noise_voltage", type=eng_float, default=eng_notation.num_to_str(float(0.10)),
        help="Set noise_voltage [default=%(default)r]")
    parser.add_argument(
        "--ack-noise-voltage", dest="ack_noise_voltage", type=eng_float, default=eng_notation.num_to_str(float(0.10)),
        help="Set ack_noise_voltage [default=%(default)r]")
    return parser


def main(top_block_cls=arq_simulation, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(input_file=options.input_file, output_file=options.output_file, config_path=options.config_path, ack_timeout=options.ack_timeout, noise_voltage=options.noise_voltage, ack_noise_voltage=options.ack_noise_voltage)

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
