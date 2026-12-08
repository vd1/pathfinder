# Pilot 2 rerun with independent research into users and applications

Digital quantum magnetism moved from U on both routes to **4/10 on both routes**. The agents independently
found experimental groups using spin measurements to discriminate among models. They identified different
experiments and scientific decisions, so the numerical agreement is at the algorithm level. Each reader
judged the incremental value for a lab to be a supported inference conditional on matching its observable
and beating its available alternatives.

| Application | Original review | Rerun review | Original agQSL | Rerun agQSL |
|---|---:|---|---:|---|
| Digital quantum magnetism | U | 4, supported inference | U | 4, supported inference |
| Aluminium-cluster VQE | U | 2, speculative | Absent from assigned record | Absent from assigned record |
| Entanglement-assisted trading across venues | U | U, speculative | Outside sample | Outside sample |
| Rolling-stock assignment | Outside sample | Outside sample | U | 2, speculative |

## What the domain research added

**Magnetism, review route.** The proposed user is a quantum-magnetism lab choosing the next field setting
or quench to distinguish explanations of observed oscillations. Manovitz et al. identified a collective
mode in a Rydberg-array experiment. Their classical matrix-product-state calculations struggled near the
transition and missed damping. A digital prediction accurate in that regime could help a lab design an
informative run. The review reader gave 4 for this specialist use, conditional on the nominated method
handling the relevant interactions, timescale and measurement tolerance better than converged classical
calculations or another analogue experiment.
[Babbush review, Stage II](https://arxiv.org/abs/2511.09124v3)
· [Manovitz et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC11798848/)

**Magnetism, agQSL route.** The second reader found experimentalists using neutron scattering to infer
the interactions of a triangular magnet, TmMgGaO₄, and then testing the predicted phase. A separate
quench experiment used spin correlations to distinguish two explanations of the observed dynamics.
These are identifiable users of predictions about magnetic correlations. The Haghshenas paper computes
dynamics for Ising models. For a materials lab to use it, the interactions and predicted observable must
correspond to its sample and discriminate between alternatives at the instrument's resolution.
Classical Monte Carlo with spectral reconstruction already interprets some data on this compound.
The reader's 4 is for extending a specialist lab's ability to discriminate among models. Predicting
the neutron spectrum of TmMgGaO₄ with this algorithm remains a prospective application.
[Haghshenas et al., e024.003](https://arxiv.org/html/2503.20870v3) · [Dun et al.](https://arxiv.org/abs/2011.00541)
· [Li et al.](https://www.nature.com/articles/s41467-020-14907-8) · [Quench study](https://arxiv.org/abs/2403.00091)

**Aluminium-cluster VQE, review route.** Cluster spectroscopy groups use relative electronic energies
to assign experimental peaks to states and structures. Classical calculations and spectra already
resolve transitions in the aluminium trimer. Some larger clusters have competing structural assignments.
The reader awarded 2 for the possibility of using VQE to resolve a consequential energy difference between
a short list of structures. The review reports small errors on total energies for small systems.
The extrapolation to a difficult relative energy is speculative. Record e074.004 is a different BenchQC
paper and supplies no counterpart to this nomination.
[Bidart review](https://arxiv.org/abs/2509.19709v1) · [Trimer assignments](https://pubmed.ncbi.nlm.nih.gov/19154025/)
· [Larger clusters](https://doi.org/10.1103/PhysRevB.62.13216)
· [agQSL BenchQC paper](https://arxiv.org/abs/2504.11204v1)

**Rolling stock, agQSL route.** Depot and fleet planners select trains and reposition them to cover
scheduled services. Deutsche Bahn's classical planning work documents a tender where repositioning
saved one railcar. This establishes that a better assignment can change a procurement decision and sets
a demanding baseline. Jarkovský et al. tested QAOA on 20-node subproblems and obtained results similar
to greedy scheduling. The improvement with larger subproblems was demonstrated using a classical solver.
The speculative 2 concerns a potential reduction in empty kilometres at fixed fleet, service, maintenance,
capacity and planning time. The quantum paper provides no evidence of a railcar saved by QAOA.
[Jarkovský et al., e124.001](https://arxiv.org/html/2606.11383v1)
· [DB fleet planning](https://doi.org/10.1287/inte.2020.1069)

**Trading across venues, review route.** Real cross-listed trades expose a desk to the risk of one leg
executing alone. The entanglement protocol exploits a particular joint signal and payoff structure under
a communication deadline. The domain literature establishes the exposure and documents classical responses,
including waiting, changing the order type or hedging. The reader retained U because the available
evidence does not identify a class of trades where the protocol's particular correlations improve those
decisions. General demand for low-latency execution cannot resolve that question.
[Laura review](https://doi.org/10.3390/info17090908)
· [Cross-listed stock execution study](https://chairegestiondesrisques.hec.ca/wp-content/uploads/2022/03/21-04.pdf)

## Fictional controls

| Case | Original, both readers | Rerun review | Rerun agQSL | Basis |
|---|---:|---:|---:|---|
| Cedar | 2 | 1 | 1 | €900 net annually on €720,000 of costs, with the same maps and deadlines. |
| Elm | 5 | 5 | 5 | Capacity worth 15% of operating costs on an existing service. |
| Pine | 8 | 8 | 8 | Meeting a binding deadline opens a previously infeasible €4m net business. |
| Alder | U | U | U | Both the solver and supplier mix changed. The trial cannot isolate the gain. |
| Reed | 5 | 6 | 6 | Recurring saving equals 70% of prior line profit, on an already viable product. |
| Ash | 2 | 1 | 1 | A newly feasible service contributes €1,800 net annually on €3m of operations. |

The fresh readers agreed on all six controls. Cedar and Ash used the new near-zero anchor. Reed moved
one point even though its facts and the middle anchors stayed the same. Exact endpoints inside the
middle range deserve less confidence than the distinction between an appreciable gain and a negligible one.

## How the rerun was conducted

Two fresh Codex agents independently revisited the original cases. They received the same scale, the same
six fictional controls and their own route's paper assignments. They did not receive the previous scores,
the magnetism addendum, or one another's work. The coordinator selected the cases and compiled the results.
The readers used the same model. Each could consult public domain sources to identify users, decisions
and alternatives. The nomination itself had to be traceable to the assigned route.

The review corpus was Babbush v3, Bidart v1 and Laura (DOI 10.3390/info17090908).
The agQSL snapshot was `a6dbd130227714a965ea34f103634d2df0476d8e`. Haghshenas et al. was the only
matched paper. The two BenchQC records have different authors, identifiers and research subjects.
The trading and railway nominations each came from one route.

The readers judged the reach and strength of the most credible use on a capable computer. A measured
dollar gain, commercial deployment and a numerical industry TAM were optional. A conditional score
required an identifiable user, an observable or output used in a real decision, and an explanation of how
the algorithm could improve on alternatives. The reader separately graded the evidence and named what
remains to be shown. An absent nomination receives no score. U means the reader could not defend a value.

The revised rubric introduced **1** for an established but negligible gain after the operator's near-zero
judgment of Ash. The other anchors remained 0 (supported absence of gain), 2 (small but appreciable),
5 (substantial improvement to an existing activity), 8 (a new high-stakes activity or major cost removed)
and 10 (Shor-scale industry impact). Readers could choose intermediate integers.

Fresh readers, the new low anchor and permission to research potential uses all changed together.
The original and rerun judgments are descriptive comparisons. This small, deliberately selected sample
does not measure reliability across the corpus. No numerical TAM estimate was required to produce the
scores. The conditional rail and aluminium scores depend on a plausible application and a modest,
unproven incremental effect. Treat those qualifications as part of the results when comparing nominations.
[Original judgments and definitions](calibration-02.md)
