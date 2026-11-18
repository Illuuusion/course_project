"""
Headless simulation & analytical evaluation of BPSK PHY layer in GNU Radio.
Computes constellation statistics, EVM, and Bit Error Rate (BER) over AWGN channel.
Saves constellation plots directly to disk as PNG.
"""

import os
import numpy as np
import matplotlib.pyplot as plt
from gnuradio import gr, digital, blocks, filter, analog, channels

def run_simulation(noise_voltage=0.15, num_bits=100000, seed=42):
    sps = 4
    samp_rate = 2400000

    np.random.seed(seed)
    # Generate test bits (including repetitive patterns to verify scrambler)
    test_pattern = (0,) * 40 + (1,) * 10
    repeats = num_bits // len(test_pattern)
    tx_bits = np.tile(test_pattern, repeats).tolist()

    tb = gr.top_block()

    # TX Chain
    src = blocks.vector_source_b(tx_bits, False)
    scrambler = digital.scrambler_bb(0x8A, 0x7F, 7)
    u2p = blocks.unpacked_to_packed_bb(1, gr.GR_MSB_FIRST)
    bpsk = digital.constellation_bpsk().base()
    mod = digital.generic_mod(bpsk, differential=True, samples_per_symbol=sps, excess_bw=0.35)

    # AWGN Channel Model
    chan = channels.channel_model(
        noise_voltage=noise_voltage,
        frequency_offset=0.0,
        epsilon=1.0,
        taps=[1.0],
        noise_seed=seed
    )

    # RX Chain (Fixed architecture):
    # 1. AGC
    # 2. RRC Matched Filter
    # 3. Symbol Sync (Gardner TED -> 1 sps strobe output)
    # 4. Costas Loop (at 1 sps)
    # 5. Constellation Decoder -> Diff Decoder -> Descrambler
    agc = analog.agc_cc(1e-4, 1.0, 1.0)
    rrc = filter.fir_filter_ccf(1, filter.firdes.root_raised_cosine(1, samp_rate, samp_rate/sps, 0.35, 11*sps))
    sync = digital.symbol_sync_cc(
        digital.TED_GARDNER,
        sps,
        0.02, # loop_bw
        1.0,  # damping
        1.0,  # ted_gain
        1.5,  # max_dev
        1,    # osps: 1 sample per symbol
        bpsk,
        digital.IR_MMSE_8TAP,
        128,
        []
    )
    costas = digital.costas_loop_cc(0.04, 2, False)
    dec = digital.constellation_decoder_cb(bpsk)
    diff_dec = digital.diff_decoder_bb(2, digital.DIFF_DIFFERENTIAL)
    descrambler = digital.descrambler_bb(0x8A, 0x7F, 7)

    # Output probes
    snk_tx_symbols = blocks.vector_sink_c()
    snk_rx_symbols = blocks.vector_sink_c()
    snk_rx_bits = blocks.vector_sink_b()

    tb.connect(src, scrambler, u2p, mod)
    tb.connect(mod, snk_tx_symbols)
    tb.connect(mod, chan, agc, rrc, sync, costas)
    tb.connect(costas, snk_rx_symbols)
    tb.connect(costas, dec, diff_dec, descrambler, snk_rx_bits)

    tb.run()

    tx_syms = np.array(snk_tx_symbols.data())
    rx_syms = np.array(snk_rx_symbols.data())
    rx_b = np.array(snk_rx_bits.data())
    tx_b = np.array(tx_bits)

    # Discard startup transients (first 3000 symbols)
    transient = 3000
    rx_syms = rx_syms[transient:]
    rx_b = rx_b[transient:]
    tx_b = tx_b[transient:]

    # Cross-correlation to align bits and measure BER
    corr = np.correlate(rx_b[:10000].astype(float)*2 - 1, tx_b[:5000].astype(float)*2 - 1, mode='valid')
    best_shift = np.argmax(corr)
    aligned_rx = rx_b[best_shift : best_shift + 20000]
    aligned_tx = tx_b[:20000]

    bit_errors = np.sum(aligned_rx != aligned_tx)
    ber = bit_errors / len(aligned_rx)

    # Constellation metrics
    evm_rms = np.std(rx_syms.imag) / np.mean(np.abs(rx_syms.real)) * 100

    return {
        'tx_syms': tx_syms,
        'rx_syms': rx_syms,
        'aligned_tx': aligned_tx,
        'aligned_rx': aligned_rx,
        'bit_errors': bit_errors,
        'ber': ber,
        'evm_rms': evm_rms,
        'noise_voltage': noise_voltage
    }

if __name__ == '__main__':
    work_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"Running PHY layer simulation in: {work_dir}")

    # 1. Run simulation with moderate noise
    noise_val = 0.15
    res = run_simulation(noise_voltage=noise_val, num_bits=80000)

    print("\n--- Simulation Results ---")
    print(f"AWGN Noise Voltage: {noise_val}")
    print(f"Total evaluated bits: {len(res['aligned_tx'])}")
    print(f"Bit Errors: {res['bit_errors']}")
    print(f"BER: {res['ber']:.6f}")
    print(f"EVM (RMS): {res['evm_rms']:.2f} %")
    print(f"Mean symbol amplitude: {np.mean(np.abs(res['rx_syms'].real)):.4f}")

    # 2. Save raw numerical results to disk
    dat_path = os.path.join(work_dir, "rx_symbols.dat")
    res['rx_syms'][:10000].tofile(dat_path)
    print(f"Saved 10,000 raw complex symbols to: {dat_path}")

    # 3. Generate high-quality figure with constellations
    plt.figure(figsize=(10, 5), dpi=150)

    # Subplot 1: Synchronized Constellation (1 sps)
    plt.subplot(1, 2, 1)
    pts = res['rx_syms'][:3000]
    plt.scatter(pts.real, pts.imag, s=6, c='blue', alpha=0.5, edgecolors='none')
    plt.axhline(0, color='gray', linestyle='--', linewidth=0.8)
    plt.axvline(0, color='gray', linestyle='--', linewidth=0.8)
    plt.title(f"Fixed RX Constellation (1 sps)\nNoise Voltage = {noise_val}, BER = {res['ber']:.1e}")
    plt.xlabel("In-Phase (I)")
    plt.ylabel("Quadrature (Q)")
    plt.xlim(-2.0, 2.0)
    plt.ylim(-2.0, 2.0)
    plt.grid(True, linestyle=':', alpha=0.6)

    # Subplot 2: Bit comparison snapshot
    plt.subplot(1, 2, 2)
    sample_len = 100
    t = np.arange(sample_len)
    plt.step(t, res['aligned_tx'][:sample_len] + 1.2, 'b-', label='TX Bits (shifted +1.2)', where='mid')
    plt.step(t, res['aligned_rx'][:sample_len], 'r--', label='RX Bits (recovered)', where='mid')
    plt.title("Transmitted vs Received Bit Streams")
    plt.xlabel("Symbol Index")
    plt.ylabel("Bit Value")
    plt.ylim(-0.3, 2.5)
    plt.legend(loc='upper right')
    plt.grid(True, linestyle=':', alpha=0.6)

    plt.tight_layout()
    plot_path = os.path.join(work_dir, "constellation_fixed.png")
    plt.savefig(plot_path)
    plt.close()
    print(f"Saved constellation comparison figure to: {plot_path}")
