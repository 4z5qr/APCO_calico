import cmath
import csv
import math
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

FFT_SIZE = 8192
CENTER_HZ = 868_000_000
RATE_HZ = 1_024_000
BIN_HZ = RATE_HZ / FFT_SIZE


def run_replay(scanner, directory, payload):
    (directory / "input.cf32").write_bytes(payload)
    return subprocess.run(
        [scanner, "--replay", "input.cf32", "868", "1.024"],
        cwd=directory, capture_output=True, text=True, timeout=15,
    )


def read_csv(path, header):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == header, reader.fieldnames
        return list(reader)


def check_spectrum(scanner, directory):
    rng = random.Random(2501)
    payload = bytearray()
    tone_bins = (-437, 721)
    for index in range(2 * FFT_SIZE + 1):
        sample = sum(
            amplitude * cmath.exp(2j * math.pi * offset * index / FFT_SIZE)
            for offset, amplitude in zip(tone_bins, (0.6, 0.25))
        )
        sample += complex(rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02))
        payload.extend(struct.pack("<ff", sample.real, sample.imag))

    result = run_replay(scanner, directory, payload)
    assert result.returncode == 0, result.stderr
    assert "2 complete FFT frames" in result.stdout, result.stdout
    assert "Trailing IQ samples ignored: 1" in result.stderr, result.stderr
    spectrum = read_csv(directory / "spectrum.csv", [
        "frequency_hz", "relative_db", "noise_floor_db", "snr_proxy_db",
    ])
    assert len(spectrum) == FFT_SIZE, len(spectrum)
    for index, row in enumerate(spectrum):
        assert float(row["frequency_hz"]) == CENTER_HZ + (index - FFT_SIZE // 2) * BIN_HZ, row
        assert all(math.isfinite(float(value)) for value in row.values()), row

    candidates = read_csv(directory / "candidates.csv", [
        "center_frequency_hz", "peak_excess_db", "width_hz",
    ])
    for offset, expected_power in zip(tone_bins, (-10.46, -18.06)):
        frequency = CENTER_HZ + offset * BIN_HZ
        row = spectrum[FFT_SIZE // 2 + offset]
        assert abs(float(row["relative_db"]) - expected_power) <= 0.2, row
        assert any(abs(float(candidate["center_frequency_hz"]) - frequency) <= BIN_HZ
                   for candidate in candidates), (frequency, candidates)


def check_invalid_input(scanner, directory):
    frame = bytes(FFT_SIZE * 8)
    for payload, error in (
        (b"", "no complete FFT frame"),
        (frame + b"\\0", "truncated CF32 sample"),
        (struct.pack("<f", math.nan) + frame[4:], "non-finite samples"),
    ):
        result = run_replay(scanner, directory, payload)
        assert result.returncode != 0 and error in result.stderr, result
        assert not list(directory.glob("*.csv")), "Invalid replay generated CSV files"


if __name__ == "__main__":
    scanner = str(Path(sys.argv[1]).resolve())
    check = {"spectrum": check_spectrum, "invalid": check_invalid_input}[sys.argv[2]]
    with tempfile.TemporaryDirectory() as tmp:
        check(scanner, Path(tmp))
