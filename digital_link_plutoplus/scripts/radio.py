"""Finite hardware runner. TX is OFF unless a complete explicit request is given.
No device constructor is invoked by --help or a missing/invalid TX request.
"""
import argparse
from concurrent.futures import Future
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time


def run_bounded(tb, timeout, message=None):
    tb.start()
    result = Future()

    def wait():
        try:
            tb.wait()
        except Exception as exc:
            result.set_exception(exc)
        else:
            result.set_result(None)

    worker = threading.Thread(target=wait, daemon=True)
    worker.start()
    try:
        if message:
            print(message, file=sys.stderr, flush=True)
        result.result(timeout)
    except TimeoutError as exc:
        raise TimeoutError('Hardware flowgraph timeout; check the device and sample rate') from exc
    finally:
        if not result.done():
            tb.stop()
        worker.join(timeout=5)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['rx','tx'])
    ap.add_argument('--device',choices=['pluto','hackrf'],default='pluto')
    ap.add_argument('--uri',default='')
    ap.add_argument('--frequency',type=int,required=True)
    ap.add_argument('--bandwidth',type=int,help='Pluto RF bandwidth in Hz')
    ap.add_argument('--sample-rate',type=int,default=2_000_000,
                    help='Pluto sample rate in Hz. HackRF transmits at four times this rate.')
    ap.add_argument('--seconds',type=float,default=3,
                    help='RX capture duration, ARQ timeout, or maximum HackRF airtime')
    ap.add_argument('--input',default='examples/message.txt')
    ap.add_argument('--output',default='results/pluto_received.bin')
    ap.add_argument('--enable-rf',action='store_true')
    ap.add_argument('--attenuation',type=float,
                    help='Pluto TX setting, or physical attenuation in dB for the HackRF setup')
    ap.add_argument('--connection',choices=['attenuated-cable','shielded'])
    ap.add_argument('--serial',help='HackRF serial number reported by hackrf_info')
    ap.add_argument('--tx-gain',type=int,help='HackRF TX VGA gain, 0 to 47 dB (default 0)')
    ap.add_argument('--capture-first',action='store_true',
                    help='Record Pluto RX IQ before decoding, to avoid decoder backpressure')
    ap.add_argument('--max-cfo-hz',type=float,help='Pluto RX carrier offset search limit, in Hz')
    ap.add_argument('--arq',action='store_true',help='Stop-and-wait; both nodes transmit (DATA or ACK)')
    ap.add_argument('--ack-frequency',type=int,default=916_000_000)
    ap.add_argument('--ack-timeout',type=float,default=2.0)
    ap.add_argument('--max-attempts',type=int,default=5)
    args=ap.parse_args()
    hackrf_tx = args.device == 'hackrf'
    if hackrf_tx and (args.mode != 'tx' or args.arq):
        ap.error('HackRF supports one-way TX here')
    if hackrf_tx and (args.uri or args.bandwidth is not None):
        ap.error('--uri and --bandwidth are Pluto options. HackRF uses --serial and a fixed 1.75 MHz filter.')
    if not hackrf_tx and (args.serial is not None or args.tx_gain is not None):
        ap.error('--serial and --tx-gain require --device hackrf')
    if (args.capture_first or args.max_cfo_hz is not None) and (args.mode != 'rx' or args.arq):
        ap.error('--capture-first and --max-cfo-hz require one-way Pluto RX')
    if (args.mode=='tx' or args.arq) and (not args.enable_rf or args.attenuation is None or args.connection is None):
        ap.error('RF TX OFF: supply --enable-rf --attenuation and --connection after explicit permission')
    if not 0 < args.seconds <= 60 or args.sample_rate<=0:
        ap.error('Positive sample rate and 0 < seconds <= 60 required')
    if args.frequency <= 0 or (not hackrf_tx and (args.bandwidth is None or args.bandwidth <= 0)):
        ap.error('Use a positive frequency and, for Pluto, a positive --bandwidth')
    if args.max_cfo_hz is not None and not 0 < args.max_cfo_hz <= 0.02 * args.sample_rate:
        ap.error('--max-cfo-hz must be positive and no more than 2% of the sample rate')
    if args.attenuation is not None and (not math.isfinite(args.attenuation) or args.attenuation < 0):
        ap.error('--attenuation must be finite and nonnegative')
    # No global authorization is ever saved to a file or login environment.
    if args.arq and (args.ack_frequency<=0 or args.ack_frequency==args.frequency or
                    not 0<args.ack_timeout<float('inf') or args.max_attempts<1):
        ap.error('ARQ needs distinct positive DATA/ACK frequencies, positive timeout and attempts')
    if hackrf_tx:
        if not 1_000_000 <= args.frequency <= 6_000_000_000:
            ap.error('HackRF frequency must be within 1 MHz to 6 GHz')
        if not 2_000_000 <= args.sample_rate <= 5_000_000:
            ap.error('Pluto sample rate must be within 2 to 5 Msps for this HackRF path')
        args.tx_gain = args.tx_gain if args.tx_gain is not None else 0
        if not 0 <= args.tx_gain <= 47:
            ap.error('--tx-gain must be within 0 to 47 dB')
        if args.connection == 'attenuated-cable' and args.attenuation <= 0:
            ap.error('--attenuation must describe physical attenuation for a cable connection')
        from digital_link import hackrf
        from digital_link.config import Config
        config = replace(Config.load('config/default.json'), sample_rate=args.sample_rate)
        try:
            details = hackrf.transmit(args.input, config, frequency=args.frequency,
                                      seconds=args.seconds, gain=args.tx_gain, serial=args.serial)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            ap.exit(1, f'HackRF TX failed: {exc}\n')
        report = {'mode': 'tx', 'device': 'hackrf', 'settings': vars(args), **details}
        result = json.dumps(report, ensure_ascii=False, indent=2)
        Path('results/hackrf_tx_run.json').write_text(result)
        print(result)
        return
    if args.mode=='tx' or args.arq:
        os.environ['DL_RF_TX_AUTHORIZED']='YES'
        os.environ['DL_RF_FREQUENCY']=str(args.frequency)
        os.environ['DL_RF_BANDWIDTH']=str(args.bandwidth)
        os.environ['DL_RF_ATTENUATION']=str(args.attenuation)
    from digital_link import pluto, gr_blocks as dl
    from digital_link.config import Config
    from gnuradio import gr,blocks
    uri=pluto.resolve_uri(args.uri)
    device=pluto.inspect(uri)
    Path('results/pluto_capabilities.json').write_text(json.dumps(device,ensure_ascii=False,indent=2))
    c=replace(Config.load('config/default.json'),sample_rate=args.sample_rate)
    if args.max_cfo_hz is not None:
        c = replace(c, max_cfo=args.max_cfo_hz / args.sample_rate)
    c.save('results/hardware_config.json')
    cfg='results/hardware_config.json'
    tb=gr.top_block('Pluto+ '+args.mode)
    arq_sender=None
    if args.arq:
        from digital_link import gr_arq
        tx_frequency=args.frequency if args.mode=='tx' else args.ack_frequency
        rx_frequency=args.ack_frequency if args.mode=='tx' else args.frequency
        rf_sink=pluto.make_sink(uri,args.sample_rate,c.iio_buffer_size,frequency=tx_frequency)
        rf_source=pluto.make_arq_source(uri=uri,sample_rate=args.sample_rate,
            frequency=rx_frequency,bandwidth=args.bandwidth,buffer_size=c.iio_buffer_size)
        sync=dl.Synchronize(cfg)
        stages=[dl.RemoveTraining(cfg),dl.ViterbiDecode(cfg),dl.Scramble(cfg,inverse=True),dl.BlockDecode(cfg)]
        sink=gr_arq.PacketReceiver(args.output,cfg,acknowledgements_only=args.mode=='tx')
        source=(gr_arq.Transmitter(args.input,cfg,args.ack_timeout,args.max_attempts,c.iio_buffer_size)
                if args.mode=='tx' else gr_arq.AckTransmitter(cfg,c.iio_buffer_size))
        if args.mode=='tx':arq_sender=source.sender
        tb.connect(source,blocks.multiply_const_cc(.5),rf_sink)
        tb.connect(rf_source,sync)
        tb.connect((sync,0),*stages,sink)
        tb.connect((sync,1),blocks.null_sink(gr.sizeof_gr_complex*dl.sizes(c)[3]))
        tb.connect((sync,2),blocks.null_sink(gr.sizeof_float))
        tb.msg_connect(sink,'ack',source,'ack')
    elif args.mode=='tx':
        source=dl.PacketSource(args.input,cfg)
        stages=[dl.BlockEncode(cfg),dl.Scramble(cfg),dl.ConvolutionalEncode(cfg),dl.AddTraining(cfg),
                dl.Modulate(cfg,pad_samples=c.iio_buffer_size)]
        scale=blocks.multiply_const_cc(.5)
        sink=pluto.make_sink(uri,args.sample_rate,c.iio_buffer_size)
        tb.connect(source,*stages,scale,sink)
    else:
        sync=dl.Synchronize(cfg)
        stages=[dl.RemoveTraining(cfg),dl.ViterbiDecode(cfg),dl.Scramble(cfg,inverse=True),dl.BlockDecode(cfg)]
        sink=dl.PacketSink(args.output,cfg)
        tb.connect((sync,0),*stages,sink)
        tb.connect((sync,1),blocks.null_sink(gr.sizeof_gr_complex*dl.sizes(c)[3]))
        tb.connect((sync,2),blocks.null_sink(gr.sizeof_float))
        source=pluto.make_source(uri,args.sample_rate,args.frequency,args.bandwidth,c.iio_buffer_size)
        head=blocks.head(gr.sizeof_gr_complex,int(args.seconds*args.sample_rate))
        if args.capture_first:
            with TemporaryDirectory(prefix='dl-pluto-rx-') as directory:
                iq_path = str(Path(directory) / 'capture.c64')
                capture = gr.top_block('Pluto+ IQ capture')
                file_sink = blocks.file_sink(gr.sizeof_gr_complex, iq_path)
                capture.connect(source, head, file_sink)
                try:
                    run_bounded(capture, args.seconds + 20, 'Pluto RX1 is capturing. Start HackRF TX now.')
                finally:
                    file_sink.close()
                tb.connect(blocks.file_source(gr.sizeof_gr_complex, iq_path), sync)
                print('Decoding captured IQ...', file=sys.stderr, flush=True)
                run_bounded(tb, max(60, 10 * args.seconds))
        else:
            tb.connect(source,head,sync)
    if args.arq:
        done=threading.Event()
        tb.start()
        def wait():tb.wait();done.set()
        worker=threading.Thread(target=wait,daemon=True);worker.start()
        deadline=time.monotonic()+args.seconds
        while not done.is_set() and time.monotonic()<deadline:
            if arq_sender is not None and (arq_sender.complete or arq_sender.failed):break
            done.wait(.02)
        tb.stop();worker.join(timeout=5)
    elif not args.capture_first:
        run_bounded(tb, args.seconds + 20)
    report={'mode':args.mode,'uri':uri,'settings':vars(args),'gnuradio':gr.version(),
            'rf_tx':'ON (explicit request)' if args.mode=='tx' or args.arq else 'OFF'}
    if args.mode=='rx':
        report.update({'valid_packets':sink.valid,'crc_failed_at_packet_sink':sink.rejected if args.arq else sink.crc_failed,
                       'acquired_frames':sync.receiver.acquisitions,'complete':sink.last_data is not None,
                       'sha256':hashlib.sha256(sink.last_data).hexdigest() if sink.last_data is not None else None})
    if args.arq:
        if arq_sender is not None:
            report.update({'complete':arq_sender.complete,'retry_limit_reached':arq_sender.failed,
                           'acknowledged_packets':arq_sender.index,'total_packets':len(arq_sender.packets),
                           'transmissions':arq_sender.transmissions,'retransmissions':arq_sender.retransmissions})
        else:
            report['duplicates']=sink.receiver.duplicates
    Path('results/pluto_'+args.mode+'_run.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if (args.arq or args.capture_first) and not report['complete']:raise SystemExit(1)

if __name__=='__main__':main()
