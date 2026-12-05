# APCO_calico — P25 wideband spectrum scanner v0.1

First milestone: LimeSDR IQ → averaged FFT → candidate signal regions.

**Not yet a P25 detector.** The CLI captures one 5 MHz window; the experimental GUI includes a basic repeated sweep, not yet validated on hardware.

## Project documentation / Контекст проекта

- [REQUIREMENTS.md](REQUIREMENTS.md) — requirements and acceptance criteria
- [ARCHITECTURE.md](ARCHITECTURE.md) — current design direction and DSP pipeline
- [STATUS.md](STATUS.md) — verified code state and next steps
- [ROADMAP.md](ROADMAP.md) — milestones
- [REGRESSION.md](REGRESSION.md) — CSV schemas, test plan and hardware smoke test
- [KNOWN_ISSUES.md](KNOWN_ISSUES.md) — limitations and technical debt
- [CHANGELOG.md](CHANGELOG.md) — history
- [Observation windows](docs/observation-windows.md) and [dual display](docs/dual-spectrum-display.md) — detailed design proposals

The status documents distinguish code inspection, planned work and actual hardware validation. Keep real RF recordings and logs out of the public repository.

## Ubuntu dependencies

```bash
sudo apt update
sudo apt install -y build-essential cmake pkg-config libsoapysdr-dev libfftw3-dev soapysdr-tools qtbase5-dev
SoapySDRUtil --find
```

The LimeSDR Soapy module must also be installed and visible in `SoapySDRUtil --find`.

## Build and run

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/p25scanner 867.5 5 'driver=lime'
```

Arguments: center MHz, sample rate MS/s, SoapySDR device args.

Produces `spectrum.csv` (all FFT bins) and `candidates.csv` (regions above a local noise floor). `relative_db` and `snr_proxy_db` are **not calibrated dBm or receiver SNR**.

## Replay a CF32 capture

```bash
./build/p25scanner --replay path/to/capture.cf32 867.5 5
ctest --test-dir build --output-on-failure
```

Use the center frequency in MHz and sample rate in MS/s from the capture metadata. The input is headerless little-endian float32 with interleaved I and Q. Replay uses the CLI spectrum and candidate algorithms on all complete 8192-sample frames and writes the same two CSVs into the current directory. It reports any unused whole samples at the end and rejects files with a truncated sample, non-finite values, or fewer than 8192 samples.

CTest registers the replay checks when Python 3 is available at configure time. Replay and its tests run without attached SDR hardware. The build requires the dependencies above.

## Caveats / next milestone

- CLI has no protocol classification, persistent detection or sweep; the GUI prototype is described below.
- Gain, antenna and sample rate need to be checked on actual hardware.
- A single 5 MHz capture may lose usable spectrum at the edges; sweep with overlap.
- The center DC artifact is masked by 8 bins.
- Candidate extraction may split a modulated P25 channel into multiple regions. Next: channel-width-aware grouping, occupancy persistence, P25 sync validation.

## Experimental Qt GUI

Install Qt development dependencies:

```bash
sudo apt install -y qtbase5-dev
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/p25scanner_gui
```

The GUI provides start/stop frequencies, tuning step, sample rate, gain,
dwell time, total scan time, IQ capture duration, and a trigger menu.

**Current limitations:**
- SNR-proxy peak threshold triggers raw wideband CF32 IQ recordings.
- C4FM and CQPSK trigger choices are placeholders and intentionally do not
  record until channelization, symbol recovery and a classifier exist.
- The overview currently shows the most recent tuning window, not yet a
  persisted accumulated full-band history.
- The waterfall updates once per dwell, not continuously at FFT frame rate.
- The implementation is experimental and has not yet been validated with
  a physical LimeSDR-USB.

## CSV regression output (GUI)

Each GUI scan creates `results/<UTC_timestamp>_<id>/` containing:
- `config.csv`: parameter/value pairs for reproducibility
- `session.csv`: one session summary row (start/end/status/counts)
- `events.csv`: timestamped session, capture and error events
- `observations.csv`: one row per completed tuning dwell, including non-triggering dwells
- `candidates.csv`: SNR-proxy threshold hits (not protocol-confirmed channels)
- `captures.csv`: raw IQ recording metadata (frequency, rate, CF32, sample count, bytes)
- `captures/*.cf32`: binary interleaved complex float32 IQ; this cannot be CSV without impractical size/precision cost

All metadata and logs are UTF-8 CSV with headers and CSV-escaped text. Time stamps use UTC ISO 8601. The raw IQ payload is intentionally binary. Upload a zipped run directory to compare regressions.

Limitations: automated replay checks cover CLI CSV output, while GUI session validation and per-channel occupancy intervals are pending, no P25 modulation classification, and no complete FFT-bin CSV export from the GUI. The logged peak excess is a *relative noise-floor proxy*, not calibrated RF SNR.
