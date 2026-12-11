"""Plan or explicitly submit the balanced six-qubit Garnet DD study."""

import argparse
import csv
import getpass
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from iqm.iqm_client.models import CircuitCompilationOptions, DDMode, HeraldingMode
from iqm.qiskit_iqm import IQMProvider
from qiskit import transpile

from grover_hardware_pilot import PARALLEL_SCRATCH_QUBIT_NAMES, compile_calibrations, save_counts
from .classical_search import PLAINTEXT, encrypt
from .grover_circuit import build_grover_circuit
from .grover_hardware_key_sweep import OPTIMIZATION_LEVEL, TRANSPILER_SEED
from .quantum_oracle import NUM_BITS

KEYS = (0x1, 0x2, 0xB)
ROUNDS = (0, 2)
DD_ORDER = (False, True, True, False)
BLOCKS = 4
SHOTS = 1024
IMPLEMENTATION = "parallel_scratch"


def job_plan(counterbalanced=False):
    """Keep the original design by default; optionally reverse DD positions in even blocks."""
    return [{"block": block, "position": position, "dd": enabled}
            for block in range(1, BLOCKS + 1)
            for position, enabled in enumerate(
                DD_ORDER if not counterbalanced or block % 2 else tuple(not value for value in DD_ORDER), 1)]


def compile_plan(backend):
    layout = tuple(backend.qubit_name_to_index(name) for name in PARALLEL_SCRATCH_QUBIT_NAMES)
    labels = [(key, rounds) for key in KEYS for rounds in ROUNDS]
    circuits = transpile([
        build_grover_circuit(PLAINTEXT, encrypt(key, PLAINTEXT), rounds,
                             measure=True, implementation=IMPLEMENTATION)
        for key, rounds in labels
    ], backend=backend, initial_layout=list(layout), optimization_level=OPTIMIZATION_LEVEL,
        seed_transpiler=TRANSPILER_SEED)
    measured = layout[:NUM_BITS]
    calibration = compile_calibrations(backend, {"study": measured})[measured]
    if any(tuple(circuit.layout.final_index_layout()[:NUM_BITS]) != measured
           for circuit in [*circuits, *calibration]):
        raise ValueError("Compilation changed the ordered measurement layout")
    data = [dict(kind="grover", key=key, rounds=rounds, ciphertext=encrypt(key, PLAINTEXT))
            for key, rounds in labels]
    entries = [*data, {"kind": "calibration", "prepared": "0000"},
               {"kind": "calibration", "prepared": "1111"}]
    compiled = [*circuits, *calibration]
    for index, (entry, circuit) in enumerate(zip(entries, compiled)):
        circuit.name = f"dd_{index}_{entry['kind']}"
        operations = circuit.count_ops()
        entry.update(index=index, physical_key_qubits=list(measured), depth=circuit.depth(),
                     r_gates=operations.get("r", 0), cz_gates=operations.get("cz", 0))
    return layout, entries, compiled


def check_limits(backend, circuit_count):
    limits = {"max_circuits": getattr(backend, "max_circuits", None),
              "max_shots": getattr(getattr(backend, "options", None), "max_shots", None)}
    for field, needed in (("max_circuits", circuit_count), ("max_shots", SHOTS)):
        if limits[field] is not None and needed > limits[field]:
            raise ValueError(f"Backend {field}={limits[field]} is below the required {needed}")
    return limits


def show_plan(plan):
    print(f"{plan['backend']} | {IMPLEMENTATION} | P=0x{PLAINTEXT:X} | layout {plan['layout']}")
    print(f"Compiler optimization {OPTIMIZATION_LEVEL}, seed {TRANSPILER_SEED}. Calibration: "
          f"{plan['requested_calibration_set_id'] or 'not available offline'}")
    print(f"{len(plan['jobs'])} sequential jobs, {SHOTS:,} shots per circuit, "
          f"{len(plan['circuits']) * SHOTS:,} shots per job")
    print("Circuits per job, in submission order")
    for entry in plan["circuits"]:
        label = (f"K=0x{entry['key']:X} C=0x{entry['ciphertext']:X} rounds={entry['rounds']}"
                 if entry["kind"] == "grover" else f"readout calibration {entry['prepared']}")
        print(f"  {entry['index'] + 1}. {label} | depth={entry['depth']} "
              f"R={entry['r_gates']} CZ={entry['cz_gates']}")
    for block in range(1, BLOCKS + 1):
        print(f"Block {block}: " + " -> ".join("ON" if job["dd"] else "OFF"
              for job in plan["jobs"] if job["block"] == block))
    total_jobs = len(plan["jobs"])
    data, calibration = (sum(entry["kind"] == kind for entry in plan["circuits"]) * total_jobs * SHOTS
                         for kind in ("grover", "calibration"))
    print(f"Total {data + calibration:,} shots ({data:,} data + {calibration:,} calibration)")
    print(f"Exposed backend limits: {plan['limits']}. Runtime and credits unavailable in preview.")
    print("Each job completes before the next submission. DD order is recorded in plan.json.")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def timeline_of(result):
    """Keep the provider timeline without filling missing server times."""
    timeline = result.to_dict().get("timeline") or {}
    entries = ([{"status": str(status), "timestamp": value} for status, value in timeline.items()]
               if isinstance(timeline, dict) else
               [entry if isinstance(entry, dict) else entry.model_dump(mode="json") for entry in timeline])
    normalized = [{**entry, "status": str(entry["status"]),
                   "timestamp": entry["timestamp"].isoformat()
                   if isinstance(entry["timestamp"], datetime) else str(entry["timestamp"])}
                  for entry in entries if entry["timestamp"] is not None]
    milestones = {}
    for entry in normalized:
        milestones.setdefault(entry["status"], entry["timestamp"])
    return milestones, normalized


def write_job_csv(path, payload):
    timing = payload["timeline"]
    fields = {field: payload[field] for field in ("block", "position", "dd", "job_id",
              "requested_calibration_set_id", "submission_requested_utc", "submission_acknowledged_utc",
              "result_received_utc")}
    fields.update(execution_calibration_set_ids=";".join(payload["execution_calibration_set_ids"]),
                  execution_started_utc=timing.get("execution_started"),
                  execution_ended_utc=timing.get("execution_ended"))
    rows = [dict(fields, **entry, counts=json.dumps(counts, sort_keys=True), shots=sum(counts.values()))
            for entry, counts in zip(payload["circuits"], payload["counts"])]
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def preflight(backend, circuits):
    options = {enabled: CircuitCompilationOptions(dd_mode=DDMode.ENABLED if enabled else DDMode.DISABLED,
                                                  heralding_mode=HeraldingMode.NONE)
               for enabled in (False, True)}
    for mode in options.values():
        backend.create_circuit_job_definition(circuits, shots=SHOTS, circuit_compilation_options=mode)
    return options


def run_jobs(backend, plan, circuits, root):
    options = preflight(backend, circuits)
    directory = root / f"dd_robustness_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f_UTC}"
    directory.mkdir(parents=True, exist_ok=False)
    save_counts(directory / "plan.json", plan)
    print(f"Writing job records to {directory}", flush=True)
    for slot in plan["jobs"]:
        prefix = directory / f"block{slot['block']:02d}_job{slot['position']:02d}"
        request_time = utc_now()
        job = backend.run(circuits, shots=SHOTS, memory=False,
                          circuit_compilation_options=options[slot["dd"]])
        payload = dict(slot, job_id=job.job_id(), submission_requested_utc=request_time,
                       submission_acknowledged_utc=utc_now(),
                       requested_calibration_set_id=plan["requested_calibration_set_id"],
                       compiled_circuit_sha256=plan["compiled_circuit_sha256"],
                       circuits=plan["circuits"])
        save_counts(prefix.with_suffix(".submitted.json"), payload)
        print(f"Submitted block {slot['block']} job {slot['position']}: {job.job_id()}", flush=True)
        result = job.result()
        milestones, provider_timeline = timeline_of(result)
        payload.update(result_received_utc=utc_now(), timeline=milestones,
                       provider_timeline=provider_timeline)
        if not result.success:
            save_counts(prefix.with_suffix(".failed.json"), payload)
            raise RuntimeError(f"Job {job.job_id()} failed. Stopped the study.")
        payload.update(execution_calibration_set_ids=sorted({str(item.calibration_set_id)
                       for item in result.results if getattr(item, "calibration_set_id", None)}),
                       counts=[dict(result.get_counts(index)) for index in range(len(circuits))])
        save_counts(prefix.with_suffix(".counts.json"), payload)
        write_job_csv(prefix.with_suffix(".csv"), payload)
        if payload["execution_calibration_set_ids"] and payload["execution_calibration_set_ids"] != [
            plan["requested_calibration_set_id"]
        ]:
            raise RuntimeError(f"Job {job.job_id()} reported a different calibration. Stopped the study.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="offline compile and plan (default)")
    mode.add_argument("--live-preview", action="store_true", help="validate live circuits without submission")
    mode.add_argument("--submit", action="store_true", help="submit 16 paid live jobs sequentially")
    parser.add_argument("--output-dir", type=Path, default=Path("result/dd_robustness"))
    parser.add_argument("--counterbalanced", action="store_true",
                        help="alternate OFF ON ON OFF and ON OFF OFF ON across blocks")
    args = parser.parse_args()
    calibration_id = None
    use_live_backend = args.submit or args.live_preview
    if use_live_backend:
        token = os.environ.get("IQM_RESONANCE_TOKEN") or getpass.getpass("IQM Resonance access token: ")
        provider = IQMProvider("https://resonance.iqm.tech/", quantum_computer="garnet", token=token)
        current = provider.get_backend(use_metrics=False)
        calibration_id = current.architecture.calibration_set_id
        backend = provider.get_backend(calibration_set_id=calibration_id, use_metrics=True)
    else:
        from iqm.qiskit_iqm.fake_backends.fake_garnet import IQMFakeGarnet

        backend = IQMFakeGarnet()
    try:
        layout, entries, circuits = compile_plan(backend)
        limits = check_limits(backend, len(circuits))
    except ValueError as error:
        parser.error(str(error))
    # The submitted circuit objects are reused for all jobs. The digest covers
    # their compiled QASM before the server applies the job-level DD policy.
    from qiskit.qasm3 import dumps

    digest = hashlib.sha256("\n".join(dumps(circuit) for circuit in circuits).encode()).hexdigest()
    plan = {"backend": backend.name, "layout": list(layout), "plaintext": PLAINTEXT,
            "implementation": IMPLEMENTATION, "shots_per_circuit": SHOTS,
            "optimization_level": OPTIMIZATION_LEVEL, "transpiler_seed": TRANSPILER_SEED,
            "requested_calibration_set_id": str(calibration_id) if calibration_id else None,
            "use_metrics": use_live_backend, "heralding_mode": "none", "compiled_circuit_sha256": digest,
            "jobs": job_plan(counterbalanced=args.counterbalanced), "circuits": entries, "limits": limits}
    show_plan(plan)
    if args.submit:
        run_jobs(backend, plan, circuits, args.output_dir)
    elif args.live_preview:
        preflight(backend, circuits)
        print("Live circuit definitions validated. No jobs submitted.")
    else:
        print("Offline preview complete. No jobs submitted.")


if __name__ == "__main__":
    main()
