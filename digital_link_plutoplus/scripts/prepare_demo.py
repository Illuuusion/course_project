"""Reproduce five demonstration figures with existing GNU Radio and BER code.
The only executed graph is link_simulation; no SDR factories are called.
"""
import argparse
from dataclasses import asdict
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

from digital_link.config import Config
from digital_link.simulate import fec_comparison


def compare_ber(out, count):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy.special import erfc
    import numpy as np
    config=Config.load('config/default.json')
    rows=fec_comparison(config,count)
    with (out/'ber.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader();writer.writerows(rows)
    fig,ax=plt.subplots(figsize=(10,5.5))
    for mode,label in [(False,'No FEC'),(True,'K=3 (7,5), hard Viterbi')]:
        selected=[r for r in rows if r['fec']==mode]
        ax.semilogy([r['ebn0_db'] for r in selected],
                    [r['post_ber'] if r['post_errors'] else .5/r['post_bits'] for r in selected],
                    'o-',label=label)
        for r in selected:
            if not r['post_errors']:
                ax.annotate('0 errors; marker at 0.5/N',
                            (r['ebn0_db'],.5/r['post_bits']),xytext=(-150,12),textcoords='offset points',fontsize=9)
    db=np.linspace(-2,8,101)
    ax.semilogy(db,.5*erfc(np.sqrt(10**(db/10))),':',label='Uncoded coherent BPSK theory')
    ax.set(xlabel='Eb/N0 (dB), information bit at FEC input',ylabel='BER after decoding',
           title=f'Equal information-bit energy / AWGN / known synchronization\n'
                 f'{rows[0]["post_bits"]:,} information bits per point per arm; seed={config.seed}')
    ax.grid(which='both',alpha=.35);ax.legend();fig.tight_layout()
    fig.savefig(out/'05_ber.png',dpi=170);plt.close(fig)
    return {'config':asdict(config),'frames_per_point':count,'rows':rows,
            'conditions':'Es=1, complex AWGN; sigma²=1/(2 R Eb/N0); R=N/[2(N+2)] with FEC, R=1 without; '
                         'information bit is after 4B/5B, before FEC; no preamble or packet loss; ideal synchronization. '
                         'Both arms use equal counts of IID equiprobable information bits, not paired noise samples. '
                         'Zero-error points use an illustrative 0.5/N plotting floor, not an estimate or confidence bound.'}


def capture_radio(out):
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from PyQt5 import Qt
    from gnuradio import gr
    app=Qt.QApplication(sys.argv[:1])
    spec=importlib.util.spec_from_file_location('link_simulation','grc/generated/link_simulation.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    output=out/'received_message.txt'
    output.unlink(missing_ok=True)
    graph=mod.link_simulation(output_file=str(output))
    graph.resize(1280,1100)
    def set_noise(value):
        # Exercise the actual RangeWidget, including its displayed counter.
        graph._noise_voltage_win.d_widget.setValue(value)
        assert abs(graph.noise_voltage-value)<1e-6
        graph.constellation.set_title(f'Synchronized BPSK | noise voltage = {value:.2f}')

    set_noise(.10)
    graph.show()

    def pump_until(predicate, timeout=25):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            app.processEvents();time.sleep(.02)
            if predicate():return
        raise TimeoutError('Live GNU Radio demonstration timed out')

    def settle(seconds):
        deadline=time.monotonic()+seconds
        pump_until(lambda:time.monotonic()>=deadline,seconds+2)

    def snapshot(name, widget):
        if not widget.grab().save(str(out/name)):
            raise RuntimeError('Could not save '+name)

    phases=[]
    graph.start()
    try:
        pump_until(lambda:len(graph.metrics.rows)>=12 and graph.recovered_file.last_data is not None)
        settle(.4)
        graph.text_monitor.refresh()
        source=Path('examples/message.txt').read_bytes()
        recovered=graph.recovered_file.last_data
        assert source==recovered and output.read_bytes()==source
        assert 'PASS' in graph.text_monitor.status.text()
        snapshot('02_text_transfer.png',graph)
        snapshot('03_constellation_low.png',graph._constellation_win)
        phases.append({'noise_voltage':.10,'acquired':graph.receiver_sync.receiver.acquisitions,
                       'valid_packets':graph.recovered_file.valid,'metrics':list(graph.metrics.rows)})
        # Change the running Channel Model through the same callback as the slider.
        start=len(graph.metrics.rows)
        set_noise(.65)
        pump_until(lambda:len(graph.metrics.rows)>=start+16)
        settle(.5)
        snapshot('04_constellation_high.png',graph._constellation_win)
        phases.append({'noise_voltage':.65,'acquired':graph.receiver_sync.receiver.acquisitions,
                       'valid_packets':graph.recovered_file.valid,'metrics':list(graph.metrics.rows[start:])})
        valid=graph.recovered_file.valid
        set_noise(.10)
        pump_until(lambda:graph.recovered_file.valid>=valid+4)
        phases.append({'noise_voltage':.10,'valid_packets':graph.recovered_file.valid,'recovery_after_noise':True})
        return {'status':'PASS','gnuradio':gr.version(),'python':sys.version,
                'source_text':source.decode('utf8'),'recovered_text':recovered.decode('utf8'),
                'source_sha256':hashlib.sha256(source).hexdigest(),
                'recovered_sha256':hashlib.sha256(recovered).hexdigest(),
                'phases':phases,'cfo_cycles_per_sample':graph.cfo,
                'wall_clock_throttle_sps':24000,'physical_sample_rate':graph.samp_rate,
                'constellation':'Actual QT GUI Constellation Sink, synchronized symbols from detected frames only. '
                                'Same fixed axes [-3,3] for both screenshots; the widget may retain its last '
                                'points when acquisition fails. Text is the last complete CRC-checked file.',
                'schema':'01_flowgraph.png exported with installed Companion GTK renderer; no RF graph executed.'}
    finally:
        graph.stop();graph.wait();graph.close();app.processEvents()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--ber-frames',type=int,default=120)
    args=ap.parse_args()
    if args.ber_frames<1:ap.error('--ber-frames must be positive')
    out=Path('results/demo');out.mkdir(parents=True,exist_ok=True)
    # Remove the manifest first: stale figures never imply a successful fresh run.
    (out/'manifest.json').unlink(missing_ok=True)
    report={'ber':compare_ber(out,args.ber_frames),'gnu_radio':capture_radio(out)}
    report['images']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob('0*.png'))}
    assert len(report['images'])==5
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print('PASS: five real-result figures, byte-exact UTF-8, live noise change and recovery; results/demo/manifest.json')


if __name__=='__main__':main()
