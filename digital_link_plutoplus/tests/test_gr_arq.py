"""Exercise scheduler feedback and file publication without any IIO device."""
import time
import numpy as np
import pytest


def test_scheduler_stops_retrying_when_all_data_attempts_are_lost(tmp_path):
    pytest.importorskip('gnuradio.gr')
    from gnuradio import gr,blocks
    from digital_link.gr_arq import Transmitter
    from digital_link.config import Config
    source_file=tmp_path/'source.bin';source_file.write_bytes(b'file')
    config=tmp_path/'config.json';Config().save(config)
    source=Transmitter(str(source_file),str(config),timeout=.02,max_attempts=1,drop_first_seq=0)
    tb=gr.top_block()
    tb.connect(source,blocks.throttle(gr.sizeof_gr_complex,24000),blocks.null_sink(gr.sizeof_gr_complex))
    tb.start()
    try:
        deadline=time.monotonic()+5
        while not source.sender.failed and time.monotonic()<deadline:time.sleep(.01)
        assert source.sender.failed
        assert not source.sender.complete
        assert source.sender.transmissions==1
    finally:
        tb.stop();tb.wait()


def test_final_duplicate_writes_file_once_and_ack_cannot_be_file_data(tmp_path):
    pytest.importorskip('gnuradio.gr')
    from digital_link import gr_arq
    from digital_link.arq import Sender
    from digital_link.config import Config
    c=Config();config=tmp_path/'config.json';c.save(config)
    output=tmp_path/'file.bin'
    sink=gr_arq.PacketReceiver(str(output),str(config))
    packet=Sender(b'file').packets[0]
    raw=np.frombuffer(packet.pack(),dtype=np.uint8)
    sink.work([np.array([raw])],[])
    stamp=output.stat().st_mtime_ns
    sink.work([np.array([raw])],[])
    assert output.read_bytes()==b'file'
    assert output.stat().st_mtime_ns==stamp
    assert sink.completed==1 and sink.receiver.duplicates==1
    response=gr_arq.Receiver().accept(packet)
    sink.work([np.array([np.frombuffer(response.pack(),dtype=np.uint8)])],[])
    assert sink.completed==1 and sink.valid==2
    assert not output.with_suffix('.bin.part').exists()
