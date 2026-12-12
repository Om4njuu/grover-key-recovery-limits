# References

## Grover search and the toy cipher

- Grover, L. K. (1996). [A fast quantum mechanical algorithm for database search](https://arxiv.org/abs/quant-ph/9605043). The original quantum search algorithm.
- Boyer, M., Brassard, G., Høyer, P., and Tapp, A. (1998). [Tight bounds on quantum searching](https://arxiv.org/abs/quant-ph/9605034). Success probability as a function of the number of Grover rounds.
- Near-term Quantum Computing course materials. [Project outlines](NTQC-project-outlines.pdf), [lecture notes](ntqc-lecture-notes.PDF), and [Grover search material](Grover%20Search.pdf).
- Stefano Polla. [Near-term Quantum Computing tutorials](https://stefanopolla.com/ntqc/#tutorials).
- Project-specific definitions and implementation. [Four-bit toy cipher specification](toy-cipher-spec.md), [reversible oracle and circuit variants](../src/quantum_oracle.py), and [Grover circuit builder](../src/grover_circuit.py).

## Hardware, compilation, and simulation

- IBM Quantum. [Qiskit transpiler documentation](https://qiskit.qotlabs.org/docs/api/qiskit/transpiler). Physical placement, routing, and circuit compilation.
- Qiskit Aer. [Noise models](https://qiskit.github.io/qiskit-aer/apidocs/aer_noise). Noise channels used to study gate errors and connectivity in simulation.
- IQM. [Qiskit on IQM](https://docs.iqm.tech/iqm-client/user_guide_qiskit.html) and [IQM client integration guide](https://docs.iqm.tech/iqm-client/integration_guide.html). Backend integration, representative noise models, job results, and execution metadata.
- IQM and OLCF. [IQM Resonance](https://iqm.tech/products/iqm-resonance/) and [OLCF IQM system guide](https://docs.olcf.ornl.gov/quantum/quantum_systems/iqm.html). Hosted QPU access and operational context for job limits and billing.

## Error suppression and mitigation

- Viola, L., Knill, E., and Lloyd, S. (1999). [Dynamical decoupling of open quantum systems](https://doi.org/10.1103/PhysRevLett.82.2417). The physical basis of noise suppression with control pulses.
- IQM. [Dynamical decoupling in the IQM circuit-to-pulse compiler](https://docs.iqm.tech/iqm-pulla/Example%20-%20Dynamical%20Decoupling.html). How the DD option applies pulse sequences during eligible idle windows.
- Bravyi, S., Sheldon, S., Kandala, A., McKay, D. C., and Gambetta, J. M. (2021). [Mitigating measurement errors in multiqubit experiments](https://doi.org/10.1103/PhysRevA.103.042605). Independent and correlated readout-error models. The project's [readout correction](../src/readout_mitigation.py) adjusts probabilities estimated from measured counts.
- Temme, K., Bravyi, S., and Gambetta, J. M. (2017). [Error mitigation for short-depth quantum circuits](https://pubmed.ncbi.nlm.nih.gov/29219599/). Background for zero-noise extrapolation in the [Garnet ZNE pilot](../src/grover_hardware_zne.py).

## Statistical analysis and project evidence

- Wilson, E. B. (1927). [Probable inference, the law of succession, and statistical inference](https://doi.org/10.1080/01621459.1927.10502953). Score intervals for a binomial proportion.
- Newcombe, R. G. (1998). [Interval estimation for the difference between independent proportions](https://pubmed.ncbi.nlm.nih.gov/9595617/). Wilson-based intervals for the initial two-job DD contrasts. The four-job robustness contrasts use an approximate extension that combines weighted Wilson bounds. Both analyses quantify finite-shot uncertainty conditional on the observed jobs.
- Project results and reproducibility. [Project guide](project_explained.md), [connectivity experiments](../src/connectivity_success_test.py), [initial DD comparison](../src/analyze_dd.py), and [four-block DD results and reproduction commands](../README.md#garnet-dd-robustness-study). The hardware recovery values come from the project's Garnet measurements.
