"""Controlled offline test of connectivity's effect on Grover success.

Compares identical Grover circuits compiled to all-to-all and to the induced
Garnet coupling graph on one fixed eight-qubit patch. Both circuits receive
the same uniform depolarizing error after every one- and two-qubit gate. This
isolates routing/topology in this noise model; it is not a prediction of live
Garnet, whose coupler errors vary by edge.

Run from the repository root:
    python -m src.connectivity_success_test
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys

from qiskit import transpile
from qiskit.transpiler import CouplingMap
from qiskit_aer import AerSimulator
from qiskit_aer.noise import NoiseModel, depolarizing_error
from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.classical_search import exhaustive_search
from src.grover_circuit import build_grover_circuit

DEFAULT_LAYOUT = [7, 8, 9, 12, 13, 14, 17, 18]
DEFAULT_PAIRS = ["4:B", "C:7", "B:7", "6:1", "6:E", "F:C", "F:0", "8:D"]


def parse_pair(value: str) -> tuple[int, int]:
    try:
        plaintext, ciphertext = value.split(":", maxsplit=1)
        return int(plaintext, 16), int(ciphertext, 16)
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("pair must look like 6:7") from exc


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", nargs="+", type=parse_pair, default=[parse_pair(x) for x in DEFAULT_PAIRS],
                        help="plaintext:ciphertext pairs in hex (default: the project's eight-pair sample)")
    parser.add_argument("--iterations", nargs="+", type=int, default=[0, 1, 2])
    parser.add_argument("--layout", nargs=8, type=int, default=DEFAULT_LAYOUT,
                        help="fixed Garnet patch, in logical order: key0-3 then work0-3")
    parser.add_argument("--shots", type=int, default=4096)
    parser.add_argument("--seeds", nargs="+", type=int, default=[11, 29, 47],
                        help="simulator seeds; use several to estimate run-to-run variation")
    parser.add_argument("--p1", type=float, default=0.001,
                        help="uniform depolarizing parameter after each one-qubit u gate")
    parser.add_argument("--p2", type=float, default=0.005,
                        help="uniform depolarizing parameter after each two-qubit CZ gate")
    parser.add_argument("--output", type=Path, default=Path("docs/connectivity_success.csv"))
    args = parser.parse_args()
    if not args.iterations or min(args.iterations) < 0:
        parser.error("iterations must be nonnegative")
    if args.shots < 1 or not args.seeds:
        parser.error("shots and seeds must be positive")
    if not 0 <= args.p1 <= 1 or not 0 <= args.p2 <= 1:
        parser.error("p1 and p2 must be between 0 and 1")
    if len(set(args.layout)) != 8:
        parser.error("layout must contain eight distinct qubit indices")
    return args


def get_local_garnet_coupling(backend, physical_layout: list[int]) -> list[tuple[int, int]]:
    """Return the Garnet graph induced by the selected physical-qubit patch."""
    index = {physical: local for local, physical in enumerate(physical_layout)}
    native_cz_pairs = backend.target["cz"].keys()
    undirected = set()
    for pair in native_cz_pairs:
        if len(pair) == 2 and pair[0] in index and pair[1] in index:
            a, b = index[pair[0]], index[pair[1]]
            if a != b:
                undirected.add(tuple(sorted((a, b))))
    # Qiskit routes CZ on either orientation when the physical edge is native.
    return sorted({edge for a, b in undirected for edge in ((a, b), (b, a))})


def compile_pair(circuit, coupling_map, seed: int):
    return transpile(
        circuit,
        basis_gates=["u", "cz"],
        coupling_map=coupling_map,
        initial_layout=list(range(8)),
        optimization_level=0,
        seed_transpiler=seed,
    )


def correct_key_probability(counts: dict[str, int], keys: list[int]) -> float:
    total = sum(counts.values())
    hits = sum(count for bitstring, count in counts.items()
               if int(bitstring.replace(" ", ""), 2) in keys)
    return hits / total


def main() -> None:
    args = arguments()
    backend = IQMFakeGarnet()
    if any(q < 0 or q >= backend.num_qubits for q in args.layout):
        raise SystemExit(f"layout indices must be between 0 and {backend.num_qubits - 1}")

    garnet_edges = get_local_garnet_coupling(backend, args.layout)
    if not garnet_edges:
        raise SystemExit("No Garnet CZ edges were found inside the selected patch")
    dense_edges = [(a, b) for a in range(8) for b in range(8) if a != b]
    dense_map = CouplingMap(couplinglist=dense_edges)
    garnet_map = CouplingMap(couplinglist=garnet_edges)

    noise = NoiseModel()
    noise.add_all_qubit_quantum_error(depolarizing_error(args.p1, 1), ["u"])
    noise.add_all_qubit_quantum_error(depolarizing_error(args.p2, 2), ["cz"])
    simulator = AerSimulator(noise_model=noise)

    print("Controlled connectivity-versus-success simulation (offline)")
    print(f"Physical patch: {args.layout}; induced Garnet edges: {len(garnet_edges) // 2}")
    print(f"Same noise on both topologies: depolarizing p1={args.p1:g}, p2={args.p2:g}")
    print(f"Pairs={len(args.pairs)}, iterations={args.iterations}, shots={args.shots}, seeds={args.seeds}")
    print("Only the coupling map changes. This is a controlled model, not hardware calibration.")

    rows = []
    for pair_index, (plaintext, ciphertext) in enumerate(args.pairs):
        keys = exhaustive_search(plaintext, ciphertext)
        if not keys:
            raise SystemExit(f"P=0x{plaintext:X}, C=0x{ciphertext:X} has no matching key")
        for rounds in args.iterations:
            logical = build_grover_circuit(plaintext, ciphertext, rounds, measure=True)
            for topology, coupling in (("all_to_all", dense_map), ("garnet_patch", garnet_map)):
                print(f"Compiling {plaintext:X}->{ciphertext:X}, {rounds} rounds, {topology}...", flush=True)
                compiled = compile_pair(logical, coupling, seed=7)
                ops = compiled.count_ops()
                for seed in args.seeds:
                    result = simulator.run(compiled, shots=args.shots, seed_simulator=seed).result()
                    success = correct_key_probability(result.get_counts(), keys)
                    rows.append({
                        "pair_index": pair_index,
                        "plaintext": f"0x{plaintext:X}",
                        "ciphertext": f"0x{ciphertext:X}",
                        "matching_keys": ";".join(f"0x{k:X}" for k in keys),
                        "iterations": rounds,
                        "topology": topology,
                        "seed": seed,
                        "shots": args.shots,
                        "success_probability": success,
                        "depth": compiled.depth(),
                        "u_gates": int(ops.get("u", 0)),
                        "cz_gates": int(ops.get("cz", 0)),
                        "swap_gates": int(ops.get("swap", 0)),
                        "p1": args.p1,
                        "p2": args.p2,
                        "physical_patch": ";".join(map(str, args.layout)),
                    })
                vals = [r["success_probability"] for r in rows
                        if r["pair_index"] == pair_index and r["iterations"] == rounds
                        and r["topology"] == topology]
                print(f"  {plaintext:X}->{ciphertext:X}, {rounds} rounds, {topology}: "
                      f"mean={sum(vals)/len(vals):.4f}, depth={compiled.depth()}, "
                      f"CZ={ops.get('cz', 0)}, SWAP={ops.get('swap', 0)}", flush=True)

    print("\nPaired topology effect (Garnet patch minus all-to-all):")
    for rounds in args.iterations:
        by_condition = {}
        conditions = {(r["pair_index"], r["seed"]) for r in rows if r["iterations"] == rounds}
        for row in rows:
            if row["iterations"] == rounds:
                by_condition[(row["pair_index"], row["seed"], row["topology"])] = row["success_probability"]
        deltas = [by_condition[(pair, seed, "garnet_patch")] - by_condition[(pair, seed, "all_to_all")]
                  for pair, seed in conditions]
        mean_delta = sum(deltas) / len(deltas)
        se = ((sum((delta - mean_delta) ** 2 for delta in deltas) / (len(deltas) - 1)) ** 0.5
              / len(deltas) ** 0.5) if len(deltas) > 1 else 0.0
        print(f"  {rounds} rounds: Δ={mean_delta:+.4f} ± {se:.4f} (SE across pair/seed conditions, n={len(deltas)})")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved per-seed results: {args.output}")
    print("Interpretation: a repeated success difference across pairs/seeds supports a topology effect "
          "under this uniform-noise model only. Test alternate patches and noise strengths for robustness.")


if __name__ == "__main__":
    main()
