#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Digital Link / BPSK Simulation
# Author: Course project
# Description: 4B/5B -> PN -> K3 (7,5) -> BPSK/RRC; packet CRC32; project local blocks
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from digital_link import gr_blocks as dl
from digital_link.demo_view import TextMonitor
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
import sip
import threading



class link_simulation(gr.top_block, Qt.QWidget):

    def __init__(self, config_path=project_path('config/default.json'), input_file=project_path('examples/cat.jpg'), output_file=project_path('results/cat_received.jpg')):
        gr.top_block.__init__(self, "Digital Link / BPSK Simulation", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Digital Link / BPSK Simulation")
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

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "link_simulation")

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
        self.config_path = config_path
        self.input_file = input_file
        self.output_file = output_file

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 2000000
        self.noise_voltage = noise_voltage = 0.18
        self.frame_symbols = frame_symbols = 1836
        self.cfo = cfo = 0.0007

        ##################################################
        # Blocks
        ##################################################

        self.recovered_file = dl.PacketSink(filename=output_file,config_path=config_path)
        self._noise_voltage_range = qtgui.Range(0.0, 1.0, 0.01, 0.18, 200)
        self._noise_voltage_win = qtgui.RangeWidget(self._noise_voltage_range, self.set_noise_voltage, "Noise voltage (not Eb/N0): 0.10 low / 0.65 high", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._noise_voltage_win, 0, 0, 1, 2)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.viterbi = dl.ViterbiDecode(config_path=config_path)
        self.text_monitor = TextMonitor(input_file, lambda: self.recovered_file, parent=self)
        self.top_grid_layout.addWidget(self.text_monitor, 1, 0, 1, 2)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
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
        self.top_grid_layout.addWidget(self._spectrum_win, 5, 0, 1, 2)
        for r in range(5, 6):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.rx_time = qtgui.time_sink_c(
            1024, #size
            samp_rate, #samp_rate
            'RX IQ (4 sps)', #name
            1, #number of inputs
            None # parent
        )
        self.rx_time.set_update_time(0.10)
        self.rx_time.set_y_axis(-1, 1)

        self.rx_time.set_y_label('Amplitude', "")

        self.rx_time.enable_tags(True)
        self.rx_time.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, 0, "")
        self.rx_time.enable_autoscale(False)
        self.rx_time.enable_grid(False)
        self.rx_time.enable_axis_labels(True)
        self.rx_time.enable_control_panel(False)
        self.rx_time.enable_stem_plot(False)


        labels = ['Signal 1', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [-1, -1, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(2):
            if len(labels[i]) == 0:
                if (i % 2 == 0):
                    self.rx_time.set_line_label(i, "Re{{Data {0}}}".format(i/2))
                else:
                    self.rx_time.set_line_label(i, "Im{{Data {0}}}".format(i/2))
            else:
                self.rx_time.set_line_label(i, labels[i])
            self.rx_time.set_line_width(i, widths[i])
            self.rx_time.set_line_color(i, colors[i])
            self.rx_time.set_line_style(i, styles[i])
            self.rx_time.set_line_marker(i, markers[i])
            self.rx_time.set_line_alpha(i, alphas[i])

        self._rx_time_win = sip.wrapinstance(self.rx_time.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._rx_time_win, 2, 1, 1, 1)
        for r in range(2, 3):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(1, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.receiver_sync = dl.Synchronize(config_path=config_path)
        self.pn = dl.Scramble(config_path=config_path)
        self.packets = dl.PacketSource(filename=input_file,config_path=config_path,repeat=True)
        self.metrics = dl.SimulationMetrics(filename=input_file,config_path=config_path)
        self.inverse_pn = dl.Scramble(config_path=config_path,inverse=True)
        self.inverse_block_code = dl.BlockDecode(config_path=config_path)
        self.framer = dl.AddTraining(config_path=config_path)
        self.fec = dl.ConvolutionalEncode(config_path=config_path)
        self.demo_throttle = blocks.throttle( gr.sizeof_gr_complex*1, 24000, True, 0 if "time" == "auto" else max( int(float(0.05) * 24000) if "time" == "time" else int(0.05), 1) )
        self.deframer = dl.RemoveTraining(config_path=config_path)
        self.constellation = qtgui.const_sink_c(
            512, #size
            'Synchronized BPSK (detected frames)', #name
            1, #number of inputs
            None # parent
        )
        self.constellation.set_update_time(0.10)
        self.constellation.set_y_axis((-3), 3)
        self.constellation.set_x_axis((-3), 3)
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
        self.top_grid_layout.addWidget(self._constellation_win, 2, 0, 1, 1)
        for r in range(2, 3):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.channel = channels.channel_model(
            noise_voltage=noise_voltage,
            frequency_offset=cfo,
            epsilon=1.0,
            taps=[1+0j],
            noise_seed=20261030,
            block_tags=False)
        self.bpsk_rrc = dl.Modulate(config_path=config_path,pad_samples=0)
        self.block_code = dl.BlockEncode(config_path=config_path)
        self.ber_history = qtgui.time_sink_f(
            32, #size
            1, #samp_rate
            'BER history by acquired frame', #name
            2, #number of inputs
            None # parent
        )
        self.ber_history.set_update_time(0.10)
        self.ber_history.set_y_axis(0, 0.3)

        self.ber_history.set_y_label('Amplitude', "")

        self.ber_history.enable_tags(True)
        self.ber_history.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, 0, "")
        self.ber_history.enable_autoscale(False)
        self.ber_history.enable_grid(False)
        self.ber_history.enable_axis_labels(True)
        self.ber_history.enable_control_panel(False)
        self.ber_history.enable_stem_plot(False)


        labels = ['BER before FEC', 'BER after FEC', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [-1, -1, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(2):
            if len(labels[i]) == 0:
                self.ber_history.set_line_label(i, "Data {0}".format(i))
            else:
                self.ber_history.set_line_label(i, labels[i])
            self.ber_history.set_line_width(i, widths[i])
            self.ber_history.set_line_color(i, colors[i])
            self.ber_history.set_line_style(i, styles[i])
            self.ber_history.set_line_marker(i, markers[i])
            self.ber_history.set_line_alpha(i, alphas[i])

        self._ber_history_win = sip.wrapinstance(self.ber_history.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._ber_history_win, 4, 0, 1, 2)
        for r in range(4, 5):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.ber_display = qtgui.number_sink(
            gr.sizeof_float,
            0,
            qtgui.NUM_GRAPH_HORIZ,
            3,
            None # parent
        )
        self.ber_display.set_update_time(0.10)
        self.ber_display.set_title('Measured BER / PER')

        labels = ['BER before FEC', 'BER after FEC', 'PER through latest detected frame', '', '',
            '', '', '', '', '']
        units = ['', '', '', '', '',
            '', '', '', '', '']
        colors = [("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"),
            ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black")]
        factor = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]

        for i in range(3):
            self.ber_display.set_min(i, 0)
            self.ber_display.set_max(i, 1)
            self.ber_display.set_color(i, colors[i][0], colors[i][1])
            if len(labels[i]) == 0:
                self.ber_display.set_label(i, "Data {0}".format(i))
            else:
                self.ber_display.set_label(i, labels[i])
            self.ber_display.set_unit(i, units[i])
            self.ber_display.set_factor(i, factor[i])

        self.ber_display.enable_autoscale(False)
        self._ber_display_win = sip.wrapinstance(self.ber_display.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._ber_display_win, 3, 0, 1, 2)
        for r in range(3, 4):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.block_code, 0), (self.pn, 0))
        self.connect((self.bpsk_rrc, 0), (self.demo_throttle, 0))
        self.connect((self.channel, 0), (self.receiver_sync, 0))
        self.connect((self.channel, 0), (self.rx_time, 0))
        self.connect((self.channel, 0), (self.spectrum, 0))
        self.connect((self.deframer, 0), (self.viterbi, 0))
        self.connect((self.demo_throttle, 0), (self.channel, 0))
        self.connect((self.fec, 0), (self.framer, 0))
        self.connect((self.framer, 0), (self.bpsk_rrc, 0))
        self.connect((self.inverse_block_code, 0), (self.recovered_file, 0))
        self.connect((self.inverse_pn, 0), (self.inverse_block_code, 0))
        self.connect((self.metrics, 0), (self.ber_display, 0))
        self.connect((self.metrics, 1), (self.ber_display, 1))
        self.connect((self.metrics, 2), (self.ber_display, 2))
        self.connect((self.metrics, 1), (self.ber_history, 1))
        self.connect((self.metrics, 0), (self.ber_history, 0))
        self.connect((self.packets, 0), (self.block_code, 0))
        self.connect((self.pn, 0), (self.fec, 0))
        self.connect((self.receiver_sync, 0), (self.deframer, 0))
        self.connect((self.receiver_sync, 2), (self.metrics, 1))
        self.connect((self.receiver_sync, 0), (self.metrics, 0))
        self.connect((self.receiver_sync, 1), (self.symbol_stream, 0))
        self.connect((self.symbol_stream, 0), (self.constellation, 0))
        self.connect((self.viterbi, 0), (self.inverse_pn, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "link_simulation")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_config_path(self):
        return self.config_path

    def set_config_path(self, config_path):
        self.config_path = config_path

    def get_input_file(self):
        return self.input_file

    def set_input_file(self, input_file):
        self.input_file = input_file

    def get_output_file(self):
        return self.output_file

    def set_output_file(self, output_file):
        self.output_file = output_file

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.rx_time.set_samp_rate(self.samp_rate)
        self.spectrum.set_frequency_range(0, self.samp_rate)

    def get_noise_voltage(self):
        return self.noise_voltage

    def set_noise_voltage(self, noise_voltage):
        self.noise_voltage = noise_voltage
        self.channel.set_noise_voltage(self.noise_voltage)

    def get_frame_symbols(self):
        return self.frame_symbols

    def set_frame_symbols(self, frame_symbols):
        self.frame_symbols = frame_symbols

    def get_cfo(self):
        return self.cfo

    def set_cfo(self, cfo):
        self.cfo = cfo
        self.channel.set_frequency_offset(self.cfo)



def argument_parser():
    description = '4B/5B -> PN -> K3 (7,5) -> BPSK/RRC; packet CRC32; project local blocks'
    parser = ArgumentParser(description=description)
    parser.add_argument(
        "--config-path", dest="config_path", type=str, default=project_path('config/default.json'),
        help="Set config_path [default=%(default)r]")
    parser.add_argument(
        "--input-file", dest="input_file", type=str, default=project_path('examples/cat.jpg'),
        help="Set input_file [default=%(default)r]")
    parser.add_argument(
        "--output-file", dest="output_file", type=str, default=project_path('results/cat_received.jpg'),
        help="Set output_file [default=%(default)r]")
    return parser


def main(top_block_cls=link_simulation, options=None):
    if options is None:
        options = argument_parser().parse_args()

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls(config_path=options.config_path, input_file=options.input_file, output_file=options.output_file)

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
