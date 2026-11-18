"""Execute the actual GRC-generated Qt graph, optionally using Qt offscreen."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',default='examples/message.txt')
    ap.add_argument('--output',default='results/grc_received.bin')
    ap.add_argument('--headless',action='store_true')
    ap.add_argument('--keep-open',action='store_true',help='Keep the Qt result visible until the window is closed (ignored with --headless)')
    ap.add_argument('--noise',type=float,default=.18)
    ap.add_argument('--timeout',type=float,default=40)
    args=ap.parse_args()
    if not 0<=args.noise<=1:
        ap.error('--noise must be within the demonstration slider range [0, 1]')
    output=Path(args.output)
    report=output.with_suffix(output.suffix+'.json')
    if output.resolve()==Path(args.input).resolve() or report.resolve()==Path(args.input).resolve():
        ap.error('--output and its JSON report must differ from --input')
    report.unlink(missing_ok=True)
    if args.headless:
        os.environ['QT_QPA_PLATFORM']='offscreen'
    from PyQt5 import Qt
    from gnuradio import gr
    app=Qt.QApplication(sys.argv[:1])
    path=Path('grc/generated/link_simulation.py')
    spec=importlib.util.spec_from_file_location('link_simulation',path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    # Success uses the current sink's bytes, never an earlier file on disk.
    graph=mod.link_simulation(input_file=args.input,output_file=args.output)
    # Companion repeats for a live demonstration; acceptance runs remain finite.
    graph.packets.repeat=False
    graph._noise_voltage_win.d_widget.setValue(args.noise)
    if not args.headless:
        graph.show()
    done=threading.Event()
    graph.start()
    def wait():
        graph.wait();done.set()
    thread=threading.Thread(target=wait,daemon=True);thread.start()
    deadline=time.monotonic()+args.timeout
    while not done.is_set() and time.monotonic()<deadline:
        app.processEvents();time.sleep(.02)
    if not done.is_set():
        graph.stop();thread.join(timeout=5)
        raise TimeoutError('GNU Radio scheduler exceeded finite-run timeout')
    app.processEvents()
    graph.text_monitor.refresh()
    source=Path(args.input).read_bytes()
    sink=graph.recovered_file
    recovered=sink.last_data
    result={'status':'PASS' if recovered==source else 'FAIL', 'gnuradio':gr.version(),
            'python':sys.version,'input':args.input,'output':args.output,'noise_voltage':args.noise,
            'valid_packets':sink.valid,'crc_failed_at_packet_sink':sink.crc_failed,
            'tx_packets':len(graph.packets.frames),
            'lost_packets':len(graph.packets.frames)-sink.valid,
            'per':1-sink.valid/len(graph.packets.frames),
            'invalid_5b_frames':graph.inverse_block_code.rejected,
            'sync_rejected':graph.deframer.rejected,
            'acquired_frames':graph.receiver_sync.receiver.acquisitions,
            'source_sha256':hashlib.sha256(source).hexdigest(),
            'recovered_sha256':hashlib.sha256(recovered).hexdigest() if recovered is not None else None,
            'metrics':graph.metrics.rows,'headless':args.headless}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    if args.keep_open and not args.headless and graph.isVisible():
        app.exec_()
    graph.close()
    if recovered!=source:
        raise SystemExit(1)

if __name__=='__main__':main()
