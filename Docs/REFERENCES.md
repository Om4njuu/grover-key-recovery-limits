# References

## Course material and Grover search

- De Wolf, R. (2026). [Quantum Computing: Lecture Notes](Grover%20Search.pdf), §§7.1–7.2. Figure 1 in our report reproduces Figure 7.1.
- Polla, S. (2026). [Near-term Quantum Computing lecture notes](ntqc-lecture-notes.PDF), §§1.3–1.4, 2.4–2.5 and 5.1–5.3.1. Gate connectivity, shot noise, dynamical decoupling and readout mitigation.
- Near-term Quantum Computing. [Project proposals](NTQC-project-outlines.pdf) and [tutorials by Stefano Polla](https://stefanopolla.com/ntqc/#tutorials).
- Grover, L. K. (1996). [A fast quantum mechanical algorithm for database search](https://arxiv.org/abs/quant-ph/9605043).

## Simulation and hardware

- IBM Quantum. [Qiskit transpiler](https://qiskit.qotlabs.org/docs/api/qiskit/transpiler). Qubit placement and routing.
- Qiskit Aer. [Noise models](https://qiskit.github.io/qiskit-aer/apidocs/aer_noise). Gate noise in the connectivity simulations.
- IQM. [Qiskit on IQM](https://docs.iqm.tech/iqm-client/user_guide_qiskit.html) and [IQM Resonance](https://iqm.tech/products/iqm-resonance/). Simulation with Fake Garnet and execution on IQM Garnet.
- IQM. [Dynamical decoupling in the IQM circuit-to-pulse compiler](https://docs.iqm.tech/iqm-pulla/Example%20-%20Dynamical%20Decoupling.html).
- Bravyi, S., Sheldon, S., Kandala, A., McKay, D. C., & Gambetta, J. M. (2021). [Mitigating measurement errors in multiqubit experiments](https://doi.org/10.1103/PhysRevA.103.042605). We used the independent-error model for the four key qubits.

## Additional sources for the code and hardware tests

- OLCF. [IQM system guide](https://docs.olcf.ornl.gov/quantum/quantum_systems/iqm.html). Job limits for the dynamical decoupling tests.
- Wilson, E. B. (1927). [Probable inference, the law of succession, and statistical inference](https://doi.org/10.1080/01621459.1927.10502953). Confidence intervals for individual recovery rates.
- Newcombe, R. G. (1998). [Interval estimation for the difference between independent proportions](https://pubmed.ncbi.nlm.nih.gov/9595617/). Intervals for the initial two-job comparison with dynamical decoupling on and off.
- Temme, K., Bravyi, S., & Gambetta, J. M. (2017). [Error mitigation for short-depth quantum circuits](https://pubmed.ncbi.nlm.nih.gov/29219599/). Zero-noise extrapolation pilot.

