"""Execute generated TX/RX graph wiring with in-memory IIO substitutes.
No native IIO source/sink is constructed. This is NOT a hardware test.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
os.environ['QT_QPA_PLATFORM']='offscreen'
from PyQt5 import Qt
from gnuradio import blocks
import numpy as np
from digital_link import pluto
from digital_link.config import Config
from digital_link.packet import packetize
from digital_link.framing import encode_frame
from digital_link.bpsk import pulse_shape


def load(name):
    spec=importlib.util.spec_from_file_location(name,Path('grc/generated')/(name+'.py'))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return getattr(mod,name)


def run(tb):
    done=threading.Event()
    tb.start()
    def wait():tb.wait();done.set()
    worker=threading.Thread(target=wait,daemon=True);worker.start()
    if not done.wait(30):
        tb.stop();worker.join(timeout=5)
        raise TimeoutError('Adapter graph mock test timed out')


def main():
    app=Qt.QApplication(sys.argv[:1])
    c=Config.load('config/default.json')
    data=Path('examples/payload.bin').read_bytes()
    expected=np.concatenate([pulse_shape(encode_frame(p,c),c) for p in packetize(data,c.payload_bytes)])
    original_sink,original_source=pluto.make_sink,pluto.make_source
    report={'test_type':'Generated graph wiring with memory substitutes; NO HARDWARE', 'rf_tx':'OFF'}
    # Check the actual generated TX constructor's default guard first.
    if os.environ.get('DL_RF_TX_AUTHORIZED')=='YES':
        raise RuntimeError('Run this verification without a TX authorization environment')
    try:
        load('pluto_tx')()
    except PermissionError:
        report['generated_tx_default_guard']='PASS: refused before IIO context creation'
    else:
        raise AssertionError('Generated TX graph did not enforce RF OFF')
    try:
        memory_sink=blocks.vector_sink_c()
        pluto.make_sink=lambda **kwargs:memory_sink
        tx=load('pluto_tx')(input_file='examples/payload.bin')
        run(tx)
        actual=np.asarray(memory_sink.data(),dtype=np.complex64)
        padded=np.concatenate([np.r_[pulse_shape(encode_frame(p,c),c),np.zeros(c.iio_buffer_size)]
                               for p in packetize(data,c.payload_bytes)])
        assert len(actual)==len(padded),(len(actual),len(padded))
        assert np.allclose(actual,.5*padded,atol=1e-7)
        report['tx']={'status':'PASS','samples':len(actual),'matches_core_waveform':True}
        tx.close()
        pluto.make_source=lambda **kwargs:blocks.vector_source_c(np.r_[expected,np.zeros(300)],False)
        rx=load('pluto_rx')(output_file='results/grc_rx_mock.bin')
        run(rx)
        assert rx.recovered_file.last_data==data
        report['rx']={'status':'PASS','valid_packets':rx.recovered_file.valid,
            'source_sha256':hashlib.sha256(data).hexdigest(),
            'recovered_sha256':hashlib.sha256(rx.recovered_file.last_data).hexdigest()}
        rx.close()
    finally:
        pluto.make_sink,pluto.make_source=original_sink,original_source
    Path('results/grc_hardware_graph_mocks.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
