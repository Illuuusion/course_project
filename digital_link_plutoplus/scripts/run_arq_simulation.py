"""Run the GRC ARQ graph, with deterministic DATA/ACK loss and no SDR access."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import time


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',default='examples/message.txt')
    ap.add_argument('--output',default='results/arq_received.bin')
    ap.add_argument('--headless',action='store_true')
    ap.add_argument('--keep-open',action='store_true')
    ap.add_argument('--noise',type=float,default=.10)
    ap.add_argument('--ack-noise',type=float,default=.10)
    ap.add_argument('--ack-timeout',type=float,default=5.0)
    ap.add_argument('--max-attempts',type=int,default=5)
    ap.add_argument('--drop-data-seq',type=int,default=1)
    ap.add_argument('--drop-ack-seq',type=int,default=0)
    ap.add_argument('--timeout',type=float,default=40)
    args=ap.parse_args()
    if args.noise<0 or args.ack_noise<0 or args.timeout<=0:
        ap.error('Noise must be nonnegative and run timeout positive')
    output=Path(args.output);report=output.with_suffix(output.suffix+'.json')
    if Path(args.input).resolve() in (output.resolve(),report.resolve()):
        ap.error('Output and report must differ from the input')
    if args.headless:os.environ['QT_QPA_PLATFORM']='offscreen'
    from PyQt5 import Qt
    app=Qt.QApplication([])
    path=Path(__file__).resolve().parents[1]/'grc/generated/arq_simulation.py'
    spec=importlib.util.spec_from_file_location('arq_simulation',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    graph=module.arq_simulation(input_file=args.input,output_file=args.output,
        noise_voltage=args.noise,ack_noise_voltage=args.ack_noise,ack_timeout=args.ack_timeout,
        max_attempts=args.max_attempts,drop_data_seq=args.drop_data_seq,drop_ack_seq=args.drop_ack_seq)
    if not args.headless:graph.show()
    deadline=time.monotonic()+args.timeout
    graph.start()
    try:
        sender=graph.arq_sender.sender
        while not sender.complete and not sender.failed and time.monotonic()<deadline:
            app.processEvents();time.sleep(.02)
    finally:
        graph.stop();graph.wait()
    graph.arq_monitor.refresh()
    data=Path(args.input).read_bytes();sink=graph.recovered_file
    success=sender.complete and sink.last_data==data
    result={'status':'PASS' if success else 'FAIL','rf_tx':'OFF / software channels only',
        'complete':sender.complete,'retry_limit_reached':sender.failed,
        'acknowledged_packets':sender.index,'total_packets':len(sender.packets),
        'transmissions':sender.transmissions,'retransmissions':sender.retransmissions,
        'injected_data_losses':graph.arq_sender.dropped,
        'injected_ack_losses':graph.ack_transmitter.dropped,
        'duplicates':sink.receiver.duplicates,'files_written':sink.completed,
        'source_sha256':hashlib.sha256(data).hexdigest(),
        'recovered_sha256':hashlib.sha256(sink.last_data).hexdigest() if sink.last_data is not None else None}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    if args.keep_open and not args.headless and graph.isVisible():app.exec_()
    graph.close()
    if not success:raise SystemExit(1)


if __name__=='__main__':main()
