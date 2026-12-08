"""Compare Grover circuit routing cost on a Garnet patch and all-to-all control.

This is an offline compilation study. It does not submit a hardware job and
does not simulate gate noise or success probability. The Garnet target is
restricted to one fixed eight-qubit patch; the control has the same eight
qubits and native gates, with every pair connected.

Run from the repository root with the project virtual environment active:

    python src/connectivity_isolation.py

The default layout is the eight-qubit starting patch previewed for the earlier
placement comparison. Layout numbers are zero-based Qiskit device indices.
"""

from __future__ import annotations

import argparse
import csv
import copy
from pathlib import Path
import sys

from qiskit import transpile
from qiskit.circuit.library import SwapGate
from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet
from iqm.qiskit_iqm.iqm_target import IQMTarget

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.grover_circuit import build_grover_circuit


DEFAULT_LAYOUT = [7, 8, 9, 12, 13, 14, 17, 18]
DEFAULT_ITERATIONS = [1, 2, 3]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--iterations", nargs="+", type=int, default=DEFAULT_ITERATIONS,
        help="Grover rounds to compile (default: 1 2 3)",
    )
    parser.add_argument(
        "--layout", nargs=8, type=int, default=DEFAULT_LAYOUT,
        metavar="QUBIT",
        help=(
            "eight distinct zero-based Garnet qubit indices, in logical order "
            "key0 key1 key2 key3 work0 work1 work2 work3"
        ),
    )
    parser.add_argument(
        "--optimization-level", type=int, choices=range(4), default=0,
        help="Qiskit optimization level used for both targets (default: 0)",
    )
    parser.add_argument(
        "--seed-transpiler", type=int, default=7,
        help="Qiskit transpiler seed used for every compilation (default: 7)",
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path("docs/connectivity_isolation.csv"),
        help="CSV output path (default: docs/connectivity_isolation.csv)",
    )
    args = parser.parse_args()
    if any(value < 0 for value in args.iterations):
        parser.error("iterations must be nonnegative")
    if len(set(args.layout)) != 8:
        parser.error("layout entries must be eight distinct qubit indices")
    return args


def restricted_topology_target(backend, physical_indices: list[int]):
    """Build a metrics-free IQM target for the selected physical-qubit patch."""
    qubit_names = [backend.index_to_qubit_name(index) for index in physical_indices]
    restricted = backend.target.restrict_to_qubits(qubit_names)
    component_to_idx = {
        name: index for index, name in enumerate(restricted.physical_qubits)
    }
    target = IQMTarget(
        architecture=restricted.iqm_dqa,
        component_to_idx=component_to_idx,
        include_resonators=False,
        include_fictional_czs=False,
        metrics=None,
    )
    # Keep logical qubit order aligned with the user's physical-index list,
    # even if restrict_to_qubits returns components in a different order.
    local_initial_layout = [component_to_idx[name] for name in qubit_names]
    return target, qubit_names, local_initial_layout


def all_to_all_target(topology_target: IQMTarget) -> IQMTarget:
    """Clone the selected patch target, changing only its CZ connectivity."""
    architecture = topology_target.iqm_dqa
    qubits = tuple(architecture.qubits)
    all_ordered_pairs = tuple(
        (left, right)
        for left in qubits
        for right in qubits
        if left != right
    )

    gates = dict(architecture.gates)
    cz_info = gates["cz"]
    implementations = {
        name: implementation.model_copy(update={"loci": all_ordered_pairs})
        for name, implementation in cz_info.implementations.items()
    }
    gates["cz"] = cz_info.model_copy(update={"implementations": implementations})
    dense_architecture = architecture.model_copy(update={"gates": gates})

    return IQMTarget(
        architecture=dense_architecture,
        component_to_idx=topology_target.iqm_component_to_idx,
        include_resonators=False,
        include_fictional_czs=False,
        metrics=None,
    )


def target_with_swap_output(target: IQMTarget) -> IQMTarget:
    """Copy a target and allow SWAP to remain visible after routing."""
    result = copy.deepcopy(target)
    cz_qargs = set(result["cz"])
    swap_qargs = cz_qargs | {(right, left) for left, right in cz_qargs}
    result.add_instruction(SwapGate(), {qargs: None for qargs in swap_qargs})
    return result


def compile_one(circuit, target, initial_layout, level, seed):
    return transpile(
        circuit,
        target=target,
        initial_layout=initial_layout,
        optimization_level=level,
        seed_transpiler=seed,
    )


def main() -> None:
    args = parse_args()
    backend = IQMFakeGarnet()
    if any(index >= backend.num_qubits for index in args.layout):
        raise SystemExit(
            f"Layout indices must be between 0 and {backend.num_qubits - 1}."
        )

    garnet_target, physical_names, local_layout = restricted_topology_target(
        backend, args.layout
    )
    dense_target = all_to_all_target(garnet_target)
    garnet_swap_target = target_with_swap_output(garnet_target)

    output_rows = []
    print("Offline Garnet connectivity compilation check")
    print("Cipher pair: P=0x6, C=0x7; fixed eight-qubit patch:")
    print("  logical: key0 key1 key2 key3 work0 work1 work2 work3")
    print(f"  indices: {args.layout}")
    print(f"  IQM names: {physical_names}")
    print(f"Native target operations: {list(garnet_target.operation_names)}")
    print(
        "Both targets use the same r/CZ native gates, fixed initial layout, "
        f"optimization level {args.optimization_level}, and transpiler seed "
        f"{args.seed_transpiler}. No calibration metrics are used."
    )

    for rounds in sorted(set(args.iterations)):
        circuit = build_grover_circuit(plaintext=6, ciphertext=7, iterations=rounds)
        print(f"Compiling {rounds} round(s): all-to-all native circuit...", flush=True)
        dense = compile_one(
            circuit, dense_target, local_layout,
            args.optimization_level, args.seed_transpiler,
        )
        dense_ops = dense.count_ops()
        if dense_ops.get("swap", 0):
            raise RuntimeError(
                "The all-to-all native circuit still contains SWAP gates; "
                "cannot use it as a routing-only baseline."
            )

        # Reuse the exact same already-decomposed native gate network for both
        # topology compiles. Clear only Qiskit's previous layout metadata so
        # the eight local wires are routed anew on the restricted patch.
        native_network = dense.copy()
        native_network._layout = None
        local_identity = list(range(8))

        print(f"Compiling {rounds} round(s): Garnet native CZ count...", flush=True)
        garnet = compile_one(
            native_network, garnet_target, local_identity,
            args.optimization_level, args.seed_transpiler,
        )
        print(f"Compiling {rounds} round(s): routing SWAP count...", flush=True)
        garnet_with_swaps = compile_one(
            native_network, garnet_swap_target, local_identity,
            args.optimization_level, args.seed_transpiler,
        )

        garnet_cz = int(garnet.count_ops().get("cz", 0))
        dense_cz = int(dense.count_ops().get("cz", 0))
        garnet_swaps = int(garnet_with_swaps.count_ops().get("swap", 0))
        # The baseline has no routing because every physical pair is connected.
        dense_swaps = 0
        delta_cz = garnet_cz - dense_cz
        delta_swaps = garnet_swaps - dense_swaps
        consistency = delta_cz - 3 * delta_swaps

        row = {
            "iterations": rounds,
            "all_to_all_cz": dense_cz,
            "garnet_topology_cz": garnet_cz,
            "delta_cz": delta_cz,
            "all_to_all_inserted_swaps": dense_swaps,
            "garnet_inserted_swaps": garnet_swaps,
            "delta_swaps": delta_swaps,
            "delta_cz_minus_3_delta_swaps": consistency,
            "all_to_all_depth": dense.depth(),
            "garnet_topology_depth": garnet.depth(),
            "initial_layout_indices": ";".join(map(str, args.layout)),
            "initial_layout_iqm_names": ";".join(physical_names),
            "optimization_level": args.optimization_level,
            "seed_transpiler": args.seed_transpiler,
        }
        output_rows.append(row)
        print(
            f"  {rounds} rounds: all-to-all {dense_cz} CZ, "
            f"Garnet {garnet_cz} CZ (delta {delta_cz}); "
            f"SWAPs {dense_swaps} vs {garnet_swaps}; "
            f"deltaCZ - 3*deltaSWAP = {consistency}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output_rows[0]))
        writer.writeheader()
        writer.writerows(output_rows)
    print(f"Saved: {args.output}")
    print(
        "Interpretation: this measures routing cost for this fixed patch only. "
        "It does not estimate noisy success probability or establish a "
        "device-wide connectivity effect."
    )


if __name__ == "__main__":
    main()
