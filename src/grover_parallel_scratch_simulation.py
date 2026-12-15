"""Reproduce the 20-seed Fake Garnet sweep for the final six-qubit circuit."""

import argparse
import csv
from pathlib import Path
from statistics import mean

from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet
from qiskit import transpile

from grover_hardware_pilot import PARALLEL_SCRATCH_QUBIT_NAMES
from src.classical_search import PLAINTEXT, encrypt
from src.fake_backend_runner import run_seeded
from src.grover_circuit import build_grover_circuit, ideal_success_probability
from src.grover_hardware_key_sweep import OPTIMIZATION_LEVEL, TRANSPILER_SEED, target_rate
from src.quantum_oracle import NUM_BITS

IMPLEMENTATION = "parallel_scratch"
ROUNDS = 2
SHOTS = 512
SEEDS = range(1, 21)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=SHOTS, help="shots per circuit and seed")
    parser.add_argument("--output", type=Path, default=Path(
        "result/hardware_pilot/parallel_scratch_matched_fake_garnet_rerun.csv"
    ))
    args = parser.parse_args()
    if args.shots < 1:
        parser.error("--shots must be positive")
    backend = IQMFakeGarnet()
    layout = [backend.qubit_name_to_index(name) for name in PARALLEL_SCRATCH_QUBIT_NAMES]
    ciphertexts = {key: encrypt(key, PLAINTEXT) for key in range(1 << NUM_BITS)}
    compiled = transpile(
        [build_grover_circuit(PLAINTEXT, ciphertext, ROUNDS, True, IMPLEMENTATION)
         for ciphertext in ciphertexts.values()],
        backend=backend, initial_layout=layout, optimization_level=OPTIMIZATION_LEVEL,
        seed_transpiler=TRANSPILER_SEED, num_processes=1,
    )
    for circuit in compiled:
        if (circuit.count_ops().get("cz"), circuit.depth(),
                circuit.layout.final_index_layout()[:NUM_BITS]) != (46, 52, layout[:NUM_BITS]):
            raise SystemExit("Compilation differs from the hardware benchmark layout or gate cost.")

    ideals = {
        key: ideal_success_probability(PLAINTEXT, ciphertext, ROUNDS, [key], IMPLEMENTATION)
        for key, ciphertext in ciphertexts.items()
    }
    rows = []
    for seed in SEEDS:
        result = run_seeded(backend, compiled, args.shots, seed)
        for key, ciphertext in ciphertexts.items():
            rows.append({
                "key": f"0x{key:X}", "plaintext": f"0x{PLAINTEXT:X}",
                "ciphertext": f"0x{ciphertext:X}", "rounds": ROUNDS, "seed": seed,
                "shots": args.shots, "raw_success": target_rate(result.get_counts(key), key),
                "ideal_success": ideals[key], "cz_gates": 46, "depth": 52,
                "layout": ";".join(map(str, layout)), "optimization_level": OPTIMIZATION_LEVEL,
                "transpiler_seed": TRANSPILER_SEED, "backend": backend.name,
            })
        print(f"Finished seed {seed}/{len(SEEDS)}", flush=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    key_b_mean = mean(row["raw_success"] for row in rows if row["key"] == "0xB")
    all_key_mean = mean(row["raw_success"] for row in rows)
    print(f"Mean simulated recovery: {all_key_mean:.2%} for all keys, {key_b_mean:.2%} for 0xB")
    print(f"Saved {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
