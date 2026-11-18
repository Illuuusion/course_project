"""Finite reproducible acceptance experiment. No SDR imports or RF access."""
import argparse
from dataclasses import asdict, replace
import csv
import hashlib
import json
from pathlib import Path
import platform
import sys
import time
import numpy as np
from .config import Config
from .packet import packetize, Assembler, HEADER
from .framing import encode_frame, encode_body, FrameParser, training
from .scrambler import Scrambler
from . import block_4b5b, convolutional, viterbi
from .bpsk import pulse_shape, channel, BurstReceiver, map_bits
from .metrics import ber, sigma_for_ebn0


def sha(data):
    return hashlib.sha256(data).hexdigest()


def transmit(data, c):
    packets = packetize(data,c.payload_bytes)
    frames = [encode_frame(p,c) for p in packets]
    waves = [pulse_shape(f,c) for f in frames]
    return packets, frames, np.concatenate(waves), len(waves[0])


def waveform_run(data, c, sigma=0, cfo=0, phase=0, timing=0):
    packets, frames, tx, stride = transmit(data,c)
    rx = np.r_[channel(tx,sigma,cfo,phase,timing,c.seed), np.zeros(300)]
    receiver, parser, assembler = BurstReceiver(c), FrameParser(c), Assembler()
    recovered = None
    errors_pre = errors_post = bits_pre = bits_post = 0
    detected, valid, bad, valid_bytes, indices = 0, 0, 0, 0, set()
    symbols, acquisition = [], []
    started = time.perf_counter()
    for i in range(0,len(rx),8192):
        for burst in receiver.feed(rx[i:i+8192]):
            detected += 1
            # The simulation knows sample positions. The receiver does NOT use
            # this reference for acquisition, decoding or packet recovery.
            index = int(round((burst.sample_start-c.guard_symbols*c.sps-timing)/stride))
            acquisition.append({'sample':burst.sample_start,'cfo':burst.cfo,'score':burst.score,'frame_index':index})
            if 0 <= index < len(frames) and index not in indices:
                indices.add(index)
                expected = frames[index][len(training(c)):]
                body = burst.bits[len(training(c)):]
                m = ber(expected,body)
                errors_pre += m['errors']; bits_pre += m['bits']
                original = Scrambler(c.lfsr_seed).process(block_4b5b.encode(packets[index].pack(c.payload_bytes)))
                decoded = viterbi.decode(body) if c.fec else body
                m = ber(original, decoded)
                errors_post += m['errors']; bits_post += m['bits']
            symbols.append(burst.symbols)
            found = parser.feed(burst.bits)
            if not found:
                bad += 1
            for p in found:
                valid += 1
                valid_bytes += len(p.payload)
                value = assembler.add(p)
                if value is not None:
                    recovered = value
    elapsed = time.perf_counter()-started
    missing = len(packets)-valid
    report = {'sigma_per_component':sigma,'cfo_cycles_per_sample':cfo,'phase_rad':phase,
              'timing_samples':timing,'tx_frames':len(packets),'detected_frames':detected,
              'valid_packets':valid,'failed_detected_frames':bad,'lost_packets':missing,
              'crc_failed':parser.crc_failed,'invalid_5b':parser.invalid_5b,
              'crc_failure_fraction':parser.crc_failed/(parser.crc_failed+valid) if parser.crc_failed+valid else None,
              'per':missing/len(packets),'compared_frame_indices':sorted(indices),
              'ber_pre': errors_pre/bits_pre if bits_pre else None,
              'ber_post':errors_post/bits_post if bits_post else None,
              'errors_pre':errors_pre,'bits_pre':bits_pre,'errors_post':errors_post,'bits_post':bits_post,
              'ber_excludes_undetected_frames':True,'simulation_processing_seconds':elapsed,
              'airtime_seconds':len(tx)/c.sample_rate,
              'goodput_bps':valid_bytes*8/(len(tx)/c.sample_rate),
              'source_sha256':sha(data),'recovered_sha256':sha(recovered) if recovered is not None else None,
              'complete':recovered == data,'acquisition':acquisition}
    return report, recovered, tx, rx, np.concatenate(symbols) if symbols else np.array([],dtype=complex)


def fec_comparison(c, count=60):
    """Coherent complex-AWGN BPSK with known alignment. Same input-bit energy,
    equal N information bits per arm; coded arm uses more channel symbols.
    RRC is unit energy: samples at an ideal matched filter have this variance.
    Synchronization/packet loss are measured separately by waveform_run.
    """
    rows=[]
    n=(HEADER.size+c.payload_bytes+4)*10
    for db in [-2,0,2,4,6,8]:
        accum={True:[0,0,0,0],False:[0,0,0,0]}
        for mode in [False,True]:
            rng=np.random.default_rng(c.seed+int(db+2)*71)
            rate=n/(2*(n+2)) if mode else 1.0
            sigma=sigma_for_ebn0(db,rate)
            for _ in range(count):
                source=rng.integers(0,2,n,dtype=np.uint8)
                coded=convolutional.encode(source) if mode else source
                iq=map_bits(coded)
                iq += sigma*(rng.standard_normal(len(iq))+1j*rng.standard_normal(len(iq)))
                decisions=(iq.real<0).astype(np.uint8)
                decoded=viterbi.decode(decisions) if mode else decisions
                pre,post=ber(coded,decisions),ber(source,decoded)
                a=accum[mode]
                a[0]+=pre['errors'];a[1]+=pre['bits'];a[2]+=post['errors'];a[3]+=post['bits']
            a=accum[mode]
            rows.append({'ebn0_db':db,'fec':mode,'effective_rate':rate,'sigma':sigma,
                         'frames':count,'pre_errors':a[0],'pre_bits':a[1], 'pre_ber':a[0]/a[1],
                         'post_errors':a[2],'post_bits':a[3],'post_ber':a[2]/a[3]})
    return rows


def plots(out, tx, rx, symbols, rows, rate):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy.signal import welch
    fig,ax=plt.subplots(1,2,figsize=(10,4))
    ax[0].scatter(rx[:6000].real,rx[:6000].imag,s=2,alpha=.2)
    ax[0].set_title('RX IQ before synchronization (4 sps)')
    ax[1].scatter(symbols.real,symbols.imag,s=3,alpha=.25)
    ax[1].set_title('RX BPSK after synchronization (1 sps)')
    for a in ax:
        a.set_xlabel('I');a.set_ylabel('Q');a.grid();a.set_aspect('equal','box')
    fig.tight_layout();fig.savefig(out/'constellation_bpsk.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4))
    for label,x in [('TX',tx),('RX',rx)]:
        f,p=welch(x,fs=rate,nperseg=1024,return_onesided=False)
        ax.plot(np.fft.fftshift(f),10*np.log10(np.maximum(np.fft.fftshift(p),1e-15)),label=label)
    ax.set(xlabel='Baseband frequency (Hz)',ylabel='PSD (dB/Hz)',title='RRC BPSK TX/RX spectrum')
    ax.grid();ax.legend();fig.tight_layout();fig.savefig(out/'spectrum_tx_rx.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4))
    for mode,label in [(False,'No FEC'),(True,'K=3 (7,5), hard Viterbi')]:
        r=[r for r in rows if r['fec']==mode]
        ax.semilogy([v['ebn0_db'] for v in r],[max(v['post_ber'],.5/v['post_bits']) for v in r],'o-',label=label)
        for v in r:
            if v['post_errors']==0:
                ax.annotate('0 errors', (v['ebn0_db'],.5/v['post_bits']),fontsize=8)
    ax.set(xlabel='Eb/N0 (dB), bit BEFORE FEC',ylabel='BER',title='Equal information-bit energy; zero-error points use 0.5/N')
    ax.grid(which='both');ax.legend();fig.tight_layout();fig.savefig(out/'ber_vs_ebn0.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,3))
    ax.plot(tx.real[:800],label='TX I');ax.plot(rx.real[:800],alpha=.6,label='RX I')
    ax.set(xlabel='Sample',ylabel='Amplitude',title='Packet acquisition waveform');ax.grid();ax.legend()
    fig.tight_layout();fig.savefig(out/'time_tx_rx.png',dpi=150);plt.close(fig)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--config',default='config/default.json')
    ap.add_argument('--out',default='results')
    ap.add_argument('--ber-frames',type=int,default=60)
    ap.add_argument('--input',help='Optional input file; default: both example files')
    ap.add_argument('--sigma',type=float,default=.18)
    ap.add_argument('--cfo',type=float,default=.0007,help='Cycles per input sample')
    ap.add_argument('--phase',type=float,default=2.4,help='Radians')
    ap.add_argument('--timing',type=float,default=.43,help='Fractional sample delay')
    ap.add_argument('--seed',type=int)
    args=ap.parse_args()
    c=Config.load(args.config)
    if args.seed is not None:
        c=replace(c,seed=args.seed)
    if args.ber_frames<1:
        ap.error('--ber-frames must be positive')
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    examples=Path('examples');examples.mkdir(exist_ok=True)
    if not examples.joinpath('message.txt').exists():
        examples.joinpath('message.txt').write_text('Цифровой радиоканал Pluto+: 4B/5B, скремблер, K=3 (7,5), BPSK.\n',encoding='utf8')
    if not examples.joinpath('payload.bin').exists():
        examples.joinpath('payload.bin').write_bytes(bytes(range(256))*2+bytes([0,255,0,255])+b'Pluto+\x00binary\xff')
    report={'config':asdict(c),'python':sys.version,'numpy':np.__version__,'platform':platform.platform(),
            'command':' '.join(sys.argv),'waveform':[],'bit_channel':[]}
    all_complete=True
    # Exact bit channel acceptance, including arbitrary chunk boundaries.
    files=[Path(args.input)] if args.input else [examples/'message.txt', examples/'payload.bin']
    for path in files:
        name=path.name
        data=path.read_bytes()
        parser,assembler=FrameParser(c),Assembler()
        values=np.concatenate([encode_frame(p,c) for p in packetize(data,c.payload_bytes)])
        output=None
        for i in range(0,len(values),37):
            for p in parser.feed(values[i:i+37]):
                output=assembler.add(p)
        assert output==data
        out.joinpath('bit_'+name).write_bytes(output)
        report['bit_channel'].append({'file':name,'status':'PASS','bytes':len(data),'source_sha256':sha(data),'recovered_sha256':sha(output)})
        # Full RRC waveform, unknown phase, noninteger timing and CFO.
        r,recovered,tx,rx,syms=waveform_run(data,c,args.sigma,args.cfo,args.phase,args.timing)
        r['file']=name
        report['waveform'].append(r)
        if recovered is not None:
            out.joinpath('received_'+name).write_bytes(recovered)
        else:
            out.joinpath('received_'+name).unlink(missing_ok=True)
        all_complete = all_complete and r['complete']
        print(name, json.dumps({k:v for k,v in r.items() if k!='acquisition'},ensure_ascii=False),flush=True)
    rows=fec_comparison(c,args.ber_frames)
    report['fec_comparison']=rows
    with out.joinpath('ber.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
    # Packet-level degradation: a failed transfer never gets a success file.
    for db in [0,3,6,9]:
        n=(HEADER.size+c.payload_bytes+4)*10
        rate=n/(2*(n+2)) if c.fec else 1.0
        r,_,_,_,_=waveform_run(examples.joinpath('message.txt').read_bytes(),c,
                              sigma_for_ebn0(db,rate),0,.9,.25)
        r['ebn0_db']=db;r['file']='AWGN packet sweep'
        report['waveform'].append(r)
        print('AWGN',db,'dB:',r['valid_packets'],'/',r['tx_frames'],'packets; PER',r['per'],flush=True)
    plots(out,tx,rx,syms,rows,c.sample_rate)
    report['status']='PASS' if all_complete else 'FAIL'
    out.joinpath('simulation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(f"Simulation: {report['status']}; Pluto RX: NOT TESTED; Pluto TX: NOT TESTED")
    if not all_complete:
        raise SystemExit(1)

if __name__=='__main__':
    main()
