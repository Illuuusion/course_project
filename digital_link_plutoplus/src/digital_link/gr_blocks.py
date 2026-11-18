"""GNU Radio vector-frame adapters. No GNU Radio dependency in core modules.
One vector item = one frame at each coding stage. General blocks explicitly
consume input; queues are bounded by one scheduler batch. No ambiguous tags.
"""
from collections import deque
import json
from pathlib import Path
import numpy as np
from gnuradio import gr
from .config import Config
from .packet import HEADER, packetize, Packet, Assembler
from . import block_4b5b, convolutional, viterbi
from .scrambler import Scrambler
from .framing import training, body_length, encode_body, sync_bits
from .bpsk import pulse_shape, BurstReceiver
from .metrics import ber


def sizes(c):
    raw=HEADER.size+c.payload_bytes+4
    info=raw*10
    body=body_length(c)
    return raw,info,body,body+len(training(c))


class PacketSource(gr.sync_block):
    def __init__(self, filename='examples/message.txt', config_path='config/default.json', repeat=False):
        self.c=Config.load(config_path)
        raw,_,_,_=sizes(self.c)
        gr.sync_block.__init__(self,'Packetize + CRC32 + padding',in_sig=None,out_sig=[(np.uint8,raw)])
        data=Path(filename).read_bytes()
        self.frames=[np.frombuffer(p.pack(self.c.payload_bytes),dtype=np.uint8)
                     for p in packetize(data,self.c.payload_bytes)]
        self.pos=0;self.repeat=repeat

    def work(self,inputs,outputs):
        if self.pos>=len(self.frames) and not self.repeat:
            return -1
        count=len(outputs[0]) if self.repeat else min(len(outputs[0]),len(self.frames)-self.pos)
        for i in range(count):
            outputs[0][i]=self.frames[self.pos%len(self.frames)]
            self.pos+=1
        return count


class VectorStage(gr.basic_block):
    def __init__(self,label,nin,nout,func):
        gr.basic_block.__init__(self,label,in_sig=[(np.uint8,nin)],out_sig=[(np.uint8,nout)])
        self.func=func
        self.rejected=0
        self.set_tag_propagation_policy(gr.TPP_DONT)

    def forecast(self,noutput,ninput):
        return [1]*ninput

    def general_work(self,inputs,outputs):
        count=min(len(inputs[0]),len(outputs[0]))
        produced=0
        for i in range(count):
            try:
                outputs[0][produced]=self.func(inputs[0][i])
                produced+=1
            except ValueError:
                self.rejected+=1
        self.consume(0,count)
        return produced


class BlockEncode(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);raw,info,_,_=sizes(c)
        super().__init__('4B/5B',raw,info,lambda a:block_4b5b.encode(a.tobytes()))

class Scramble(VectorStage):
    def __init__(self,config_path='config/default.json',inverse=False):
        c=Config.load(config_path);_,info,_,_=sizes(c)
        super().__init__('Descramble' if inverse else 'Scramble',info,info,
                         lambda a:Scrambler(c.lfsr_seed).process(a))

class ConvolutionalEncode(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);_,info,body,_=sizes(c)
        super().__init__('K=3 (7,5), terminate 00',info,body,convolutional.encode if c.fec else lambda a:a)

class AddTraining(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);_,_,body,frame=sizes(c)
        super().__init__('Public preamble + sync + coded body',body,frame,lambda a:np.r_[training(c),a])

class RemoveTraining(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);_,_,body,frame=sizes(c)
        def remove(a):
            head=a[len(training(c))-64:len(training(c))]
            errors=np.count_nonzero(head!=sync_bits(c))
            invert=errors>=64-c.sync_errors
            if errors>c.sync_errors and not invert:
                raise ValueError('Sync word mismatch')
            return a[-body:]^int(invert)
        super().__init__('Sync check + fixed frame extraction',frame,body,remove)

class ViterbiDecode(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);_,info,body,_=sizes(c)
        super().__init__('Viterbi K=3, end state 0',body,info,viterbi.decode if c.fec else lambda a:a)

class BlockDecode(VectorStage):
    def __init__(self,config_path='config/default.json'):
        c=Config.load(config_path);raw,info,_,_=sizes(c)
        super().__init__('5B/4B (reject invalid groups)',info,raw,
                         lambda a:np.frombuffer(block_4b5b.decode(a),dtype=np.uint8))


class Modulate(gr.basic_block):
    def __init__(self,config_path='config/default.json',pad_samples=0):
        self.c=Config.load(config_path);_,_,_,frame=sizes(self.c)
        gr.basic_block.__init__(self,'BPSK 0=+1, 1=-1 + RRC',in_sig=[(np.uint8,frame)],out_sig=[np.complex64])
        self.pending=np.array([],dtype=np.complex64)
        self.pad_samples=pad_samples
        self.set_tag_propagation_policy(gr.TPP_DONT)

    def forecast(self,noutput,ninput):
        return [0 if len(self.pending) else 1]*ninput

    def general_work(self,inputs,outputs):
        if not len(self.pending) and len(inputs[0]):
            self.pending=np.r_[pulse_shape(inputs[0][0],self.c),
                               np.zeros(self.pad_samples,dtype=np.complex64)]
            self.consume(0,1)
        count=min(len(self.pending),len(outputs[0]))
        outputs[0][:count]=self.pending[:count]
        self.pending=self.pending[count:]
        return count


class Synchronize(gr.basic_block):
    def __init__(self,config_path='config/default.json'):
        self.c=Config.load(config_path);_,_,_,frame=sizes(self.c)
        gr.basic_block.__init__(self,'Matched RRC + timing/CFO/phase + BPSK decisions',
                                in_sig=[np.complex64],out_sig=[(np.uint8,frame),(np.complex64,frame),np.float32])
        self.receiver=BurstReceiver(self.c)
        self.pending=deque()
        self.set_tag_propagation_policy(gr.TPP_DONT)
        self.set_max_noutput_items(8)

    def forecast(self,noutput,ninput):
        return [0 if self.pending else 1]*ninput

    def general_work(self,inputs,outputs):
        if not self.pending and len(inputs[0]):
            # Keep CPU batches and queues bounded; GNU Radio input buffering
            # remains subject to the scheduler's ordinary backpressure.
            count=min(len(inputs[0]),16384)
            self.pending.extend(self.receiver.feed(inputs[0][:count]))
            self.consume(0,count)
        n=min(len(self.pending),*(len(o) for o in outputs))
        for i in range(n):
            burst=self.pending.popleft()
            outputs[0][i]=burst.bits
            outputs[1][i]=burst.symbols
            outputs[2][i]=burst.sample_start
        return n


class PacketSink(gr.sync_block):
    def __init__(self,filename='results/grc_received.bin',config_path='config/default.json'):
        self.c=Config.load(config_path);raw,_,_,_=sizes(self.c)
        gr.sync_block.__init__(self,'CRC32 + reorder + recover file',in_sig=[(np.uint8,raw)],out_sig=None)
        self.assembler=Assembler();self.filename=Path(filename)
        self.valid=0;self.crc_failed=0;self.completed=0
        self.last_data=None

    def work(self,inputs,outputs):
        for a in inputs[0]:
            try:
                packet=Packet.unpack(a.tobytes(),self.c.payload_bytes)
            except ValueError:
                self.crc_failed+=1
                continue
            self.valid+=1
            data=self.assembler.add(packet)
            if data is not None and data!=self.last_data:
                self.filename.parent.mkdir(parents=True,exist_ok=True)
                temp=self.filename.with_suffix(self.filename.suffix+'.part')
                temp.write_bytes(data);temp.replace(self.filename)
                self.completed+=1;self.last_data=data
        return len(inputs[0])


class SimulationMetrics(gr.sync_block):
    """Ground truth alignment from known TX sample positions; never selects by
    CRC success or closest payload. Only for the fixed-rate simulation graph.
    Outputs BER pre/post FEC and cumulative PER including missed frames.
    """
    def __init__(self,filename='examples/message.txt',config_path='config/default.json'):
        self.c=Config.load(config_path);_,info,_,frame=sizes(self.c)
        gr.sync_block.__init__(self,'Simulation BER/PER (known sample alignment)',
             in_sig=[(np.uint8,frame),np.float32],out_sig=[np.float32,np.float32,np.float32])
        self.packets=packetize(Path(filename).read_bytes(),self.c.payload_bytes)
        self.expected=[encode_body(p,self.c) for p in self.packets]
        self.stride=len(pulse_shape(np.zeros(frame),self.c))
        self.ninfo=info
        self.rows=[];self.valid=0;self.last_index=-1

    def work(self,inputs,outputs):
        n=min(len(inputs[0]),len(inputs[1]),*(len(o) for o in outputs))
        for i in range(n):
            index=int(round((inputs[1][i]-self.c.guard_symbols*self.c.sps)/self.stride))
            expected=self.expected[index%len(self.expected)]
            body=inputs[0][i][-len(expected):]
            before=ber(expected,body)['ber']
            truth=viterbi.decode(expected) if self.c.fec else expected
            decoded=viterbi.decode(body) if self.c.fec else body
            after=ber(truth,decoded)['ber']
            try:
                raw=block_4b5b.decode(Scrambler(self.c.lfsr_seed).process(decoded))
                Packet.unpack(raw,self.c.payload_bytes)
                self.valid+=1
            except ValueError:
                pass
            self.last_index=max(self.last_index,index)
            per=1-self.valid/(self.last_index+1)
            outputs[0][i]=before;outputs[1][i]=after;outputs[2][i]=per
            self.rows.append({'tx_index':index,'sample':float(inputs[1][i]),'ber_pre':before,'ber_post':after,'per':per})
        return n
