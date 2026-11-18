"""Finite hardware runner. TX is OFF unless a complete explicit request is given.
No device constructor is invoked by --help or a missing/invalid TX request.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['rx','tx'])
    ap.add_argument('--uri',default='')
    ap.add_argument('--frequency',type=int,required=True)
    ap.add_argument('--bandwidth',type=int,required=True)
    ap.add_argument('--sample-rate',type=int,default=2_000_000)
    ap.add_argument('--seconds',type=float,default=3)
    ap.add_argument('--input',default='examples/message.txt')
    ap.add_argument('--output',default='results/pluto_received.bin')
    ap.add_argument('--enable-rf',action='store_true')
    ap.add_argument('--attenuation',type=float)
    ap.add_argument('--connection',choices=['attenuated-cable','shielded'])
    ap.add_argument('--arq',action='store_true',help='Stop-and-wait; both nodes transmit (DATA or ACK)')
    ap.add_argument('--ack-frequency',type=int,default=916_000_000)
    ap.add_argument('--ack-timeout',type=float,default=2.0)
    ap.add_argument('--max-attempts',type=int,default=5)
    args=ap.parse_args()
    if (args.mode=='tx' or args.arq) and (not args.enable_rf or args.attenuation is None or args.connection is None):
        ap.error('RF TX OFF: supply --enable-rf --attenuation and --connection after explicit permission')
    if args.seconds<=0 or args.seconds>60 or args.sample_rate<=0:
        ap.error('Positive sample rate and 0 < seconds <= 60 required')
    # No global authorization is ever saved to a file or login environment.
    if args.arq and (args.ack_frequency<=0 or args.ack_frequency==args.frequency or
                    not 0<args.ack_timeout<float('inf') or args.max_attempts<1):
        ap.error('ARQ needs distinct positive DATA/ACK frequencies, positive timeout and attempts')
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
        source=pluto.make_source(uri,args.sample_rate,args.frequency,args.bandwidth,c.iio_buffer_size)
        head=blocks.head(gr.sizeof_gr_complex,int(args.seconds*args.sample_rate))
        sync=dl.Synchronize(cfg)
        stages=[dl.RemoveTraining(cfg),dl.ViterbiDecode(cfg),dl.Scramble(cfg,inverse=True),dl.BlockDecode(cfg)]
        sink=dl.PacketSink(args.output,cfg)
        tb.connect(source,head,sync)
        tb.connect((sync,0),*stages,sink)
        tb.connect((sync,1),blocks.null_sink(gr.sizeof_gr_complex*dl.sizes(c)[3]))
        tb.connect((sync,2),blocks.null_sink(gr.sizeof_float))
    done=threading.Event()
    tb.start()
    def wait():tb.wait();done.set()
    worker=threading.Thread(target=wait,daemon=True);worker.start()
    if args.arq:
        deadline=time.monotonic()+args.seconds
        while not done.is_set() and time.monotonic()<deadline:
            if arq_sender is not None and (arq_sender.complete or arq_sender.failed):break
            done.wait(.02)
        tb.stop();worker.join(timeout=5)
    elif not done.wait(args.seconds+20):
        tb.stop();worker.join(timeout=5)
        raise TimeoutError('Hardware flowgraph timeout; inspect URI and USB/network connectivity')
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
    if args.arq and not report['complete']:raise SystemExit(1)

if __name__=='__main__':main()
