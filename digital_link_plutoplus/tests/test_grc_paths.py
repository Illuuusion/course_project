"""Companion must generate and run graphs outside the project directory."""
from pathlib import Path
import subprocess
import sys
import pytest


@pytest.mark.parametrize('filename',[
    '01_link_simulation.grc','02_pluto_tx.grc','03_pluto_rx.grc',
    '04_arq_simulation.grc','05_arq_pluto_tx.grc','06_arq_pluto_rx.grc'])
def test_grc_defaults_from_another_directory(filename,tmp_path,monkeypatch):
    gr=pytest.importorskip('gnuradio.gr')
    from gnuradio.grc.core.platform import Platform
    root=Path(__file__).resolve().parents[1]
    monkeypatch.setenv('GRC_BLOCKS_PATH',str(root/'grc/blocks'))
    monkeypatch.chdir(tmp_path)
    platform=Platform(version=gr.version(),
        version_parts=(gr.major_version(),gr.api_version(),gr.minor_version()),
        prefs=gr.prefs(),install_prefix=gr.prefix())
    platform.build_library()
    graph,generated=platform.load_and_generate_flow_graph(
        str(root/'grc'/filename),str(tmp_path))
    assert generated is not None
    assert graph.is_valid()
    assert not any(block.is_dummy_block for block in graph.blocks)
    # Saved Companion presets may select other example/output filenames.
    source=Path(graph.namespace['input_file'])
    assert source.is_absolute() and source.parent==root/'examples' and source.is_file()
    output_default=Path(graph.namespace['output_file'])
    assert output_default.is_absolute() and output_default.parent==root/'results'
    assert graph.namespace['config_path']==str(root/'config/default.json')
    if filename=='01_link_simulation.grc':
        # Execute only the software channel. Never construct the RF graphs.
        output=tmp_path/'received.bin'
        monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
        monkeypatch.setenv('PYTHONPATH',str(root/'src'))
        run=subprocess.run([sys.executable,'-c','''
import importlib.util
import sys
from PyQt5 import Qt
app=Qt.QApplication([])
spec=importlib.util.spec_from_file_location('link_simulation',sys.argv[1])
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
graph=module.link_simulation(output_file=sys.argv[2],input_file=sys.argv[3])
graph.packets.repeat=False
graph._noise_voltage_win.d_widget.setValue(0.10)
graph.run()
assert graph.recovered_file.last_data==graph.text_monitor.source
assert graph.recovered_file.valid==len(graph.packets.frames)
graph.close()
''',generated,str(output),str(root/'examples/message.txt')],capture_output=True,text=True,timeout=30)
        assert run.returncode==0,run.stdout+run.stderr
        assert output.read_bytes()==(root/'examples/message.txt').read_bytes()
    elif filename=='04_arq_simulation.grc':
        output=tmp_path/'arq_received.bin'
        monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
        monkeypatch.setenv('PYTHONPATH',str(root/'src'))
        run=subprocess.run([sys.executable,'-c','''
import importlib.util
import sys
import time
from pathlib import Path
from PyQt5 import Qt
app=Qt.QApplication([])
spec=importlib.util.spec_from_file_location('arq_simulation',sys.argv[1])
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
graph=module.arq_simulation(output_file=sys.argv[2],ack_timeout=3.0)
sender=graph.arq_sender.sender
graph.start()
try:
    deadline=time.monotonic()+30
    while not sender.complete and not sender.failed and time.monotonic()<deadline:
        app.processEvents();time.sleep(.02)
finally:
    graph.stop();graph.wait()
assert sender.complete
assert sender.retransmissions==2
assert graph.arq_sender.dropped==graph.ack_transmitter.dropped==1
assert graph.recovered_file.last_data==Path(graph.input_file).read_bytes()
assert graph.recovered_file.completed==1
assert graph.recovered_file.receiver.duplicates==1
graph.close()
''',generated,str(output)],capture_output=True,text=True,timeout=40)
        assert run.returncode==0,run.stdout+run.stderr
        assert output.read_bytes()==(root/'examples/message.txt').read_bytes()
    elif filename.startswith(('05','06')):
        # Constructors must refuse both ARQ endpoints before any device access.
        monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
        monkeypatch.setenv('PYTHONPATH',str(root/'src'))
        monkeypatch.delenv('DL_RF_TX_AUTHORIZED',raising=False)
        run=subprocess.run([sys.executable,'-c','''
import importlib.util
import os
import sys
from PyQt5 import Qt
from gnuradio import gr,blocks
from digital_link import pluto
app=Qt.QApplication([])
def forbidden(*args,**kwargs):
    raise AssertionError('IIO discovery before authorization')
pluto.resolve_uri=forbidden
spec=importlib.util.spec_from_file_location('generated_graph',sys.argv[1])
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
try:
    getattr(module,sys.argv[2])()
except PermissionError:
    pass
else:
    raise AssertionError('Missing RF guard')
calls={}
def memory_source(**kwargs):
    calls['rx']=kwargs['frequency']
    return blocks.vector_source_c([0j]*100,True)
def memory_sink(**kwargs):
    calls['tx']=kwargs['frequency']
    return blocks.null_sink(gr.sizeof_gr_complex)
pluto.make_source=memory_source
pluto.make_sink=memory_sink
os.environ.update(DL_RF_TX_AUTHORIZED='YES',DL_RF_FREQUENCY='915000000',
                  DL_RF_BANDWIDTH='1000000',DL_RF_ATTENUATION='60')
graph=getattr(module,sys.argv[2])()
assert calls==({'tx':915000000,'rx':916000000} if sys.argv[2]=='arq_pluto_tx'
               else {'tx':916000000,'rx':915000000})
graph.close()
''',generated,Path(generated).stem],capture_output=True,text=True,timeout=10)
        assert run.returncode==0,run.stdout+run.stderr
