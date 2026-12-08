# Independent usefulness calibration, 6 December 2026

Two Codex agents scored the same fictional cases independently. They agreed on every score, including two
cases where the size of the benefit and the novelty of the capability pointed in different directions.
The papers test a different question: can each evidence route substantiate the incremental economic value
that the scale asks readers to judge?

## Design

The coordinator chose the cases and compiled the results. Each scorer started in a fresh context, saw the
common rubric and its own assignments, and returned judgments without seeing the other reader's scores.
The agents had the same workspace and model configuration. Independence here means separate readings.
One agent read the review text. The other read agQSL records, available dossiers and the corresponding
primary papers. The vendor snapshot was `a6dbd130227714a965ea34f103634d2df0476d8e`.

Both scored incremental economic value to one user against a strong applicable classical alternative at
matched quality. They assumed the required machine exists and included full workflow costs. All integers
from 0 to 10 were available. The rubric supplied 0 for supported absence of gain, 2 for a small real
saving, 5 for substantial improvement to an existing activity, 8 for enabling a high-stakes activity or
removing a major cost, and 10 for Shor-scale impact. U means value unquantified. A supported prospective
consequence can justify a score before deployment. An absent nomination receives no judgment.

Each reader received the same four initial vignettes and was asked to score them in a different order.
After dispatch, the coordinator added Reed and Ash to probe competing interpretations of the anchors.
The real-paper assignments included a proposed common paper and a free choice per route. During source
validation the coordinator added the Haghshenas paper as a matched case. No scores were reconciled or averaged.

## Same evidence, independent scores

All savings below are annual and net. Cedar, Elm, Pine and Reed stipulate a best-classical comparison at
the required quality. The values and organisations in this table are fictional.

| Case and decision facts | Review agent | agQSL agent |
|---|---:|---:|
| Cedar. A contractor produces the same accepted maps quarterly. It saves €900 on a €720,000 operation, with unchanged deadlines and contracts. | 2 | 2 |
| Elm. A testing service already runs every requested assay. Scheduling releases €330,000 of recurring capacity on a €2.2m operation. Staffing, prices, contracts and entry decisions stay the same. | 5 | 5 |
| Pine. The operator must quote a binding guarantee within one hour. Classical pricing takes two days and outsourcing is unavailable. The 18-minute quantum workflow opens a previously declined line with signed conditional orders worth €4m net. | 8 | 8 |
| Alder. Scrap falls 12% after a manufacturer changes its supplier mix and planning solver together. Quality, volumes and computing bills are known. The classical solver was never tested with the new mix. | U | U |
| Reed. On a viable line, €420,000 saved is 35% of workflow cost, 2.1% of operating cost and 70% of prior operating profit. All contracts were already feasible. No threat to continuation is documented. | 5 | 5 |
| Ash. A previously impossible optional service meets its deadline and earns €1,800 on a €3m operation. All core contracts and decisions stay the same. | 2 | 2 |

The control results are six exact agreements, comprising five numeric pairs and one joint U. Reed shows why
the denominator belongs in the justification. A 70% increase in profit can be substantial even though only
2.1% of operating cost disappears. Ash shows why clearing a deadline alone cannot justify 8. The review
reader considered 1 defensible for Cedar and selected the explicit small-saving anchor of 2. These cases
test the named anchors. They provide little evidence on agreement between adjacent integers.

The operator independently described Ash as **“near zero”** after receiving its facts and before the
agents' scores were disclosed. No exact integer was supplied. The readings agree on the low economic
stakes. The agents used the explicit small-saving anchor; the operator's wording suggests finer resolution
at the bottom. A candidate convention for the next round is **1** for an established positive gain that is
negligible to the user, and **2** for a small but appreciable gain. **0** retains its existing meaning of
supported absence of incremental value. The agents' original scores above are preserved.

## Papers and provenance

- **Digital quantum magnetism.** Both routes identify Haghshenas et al., arXiv:2503.20870. The review reader
  gave **U**. Babbush's Stage II discussion says a classical method subsequently reproduced results and
  gives no observable, tolerance or action that would determine which material a user should test.
  The vendor reader also gave **U** on e024.003. Second-order Trotter evolution on 56 Quantinuum H2 qubits
  yields a diffusion coefficient for an Ising model. The paper's toughest classical magnetisation comparison
  concerns a different observable. Neither reader could identify a material, a design tolerance and a
  candidate-selection decision that the reported result changes.
  [Review, Stage II](https://arxiv.org/abs/2511.09124v3) · [Primary study, §IV](https://arxiv.org/html/2503.20870v3)
- **Aluminium cluster energies.** The review reader gave **U**. Bidart et al. cite Pollard and Choudhary
  for a VQE benchmark under simulated IBM noise. The reported deviation below 0.02% from classical
  reference data supports accuracy. It leaves the relevant materials decision and comparative costs open.
  The coordinator initially paired it by name with agQSL entry e074.004. The vendor reader flagged the
  missing experiment. The identifiers resolve the mismatch: Pollard and Choudhary is arXiv:2502.09595;
  e074.004 is Geissler et al., arXiv:2504.11204. The latter covers a different benchmarking project.
  The assigned vendor record receives no aluminium nomination and is excluded from paired agreement.
  [Bidart review](https://arxiv.org/abs/2509.19709v1) · [Pollard and Choudhary](https://arxiv.org/abs/2502.09595)
  · [Geissler et al.](https://arxiv.org/abs/2504.11204v1)
- **Trading across two venues, review reader's choice.** **U.** Laura et al. describe a protocol that
  outperforms the best classical shared-randomness strategy for a specified game when the desks must act
  before a message can arrive. A trading firm needs executable gains at the observed frequency of those
  opportunities after distribution, timing and operating costs. The review supports the game result
  and identifies the open economic comparison.
  [Laura et al., section on entanglement-assisted coordination](https://doi.org/10.3390/info17090908)
- **Deutsche Bahn rolling stock, vendor reader's choice.** **U.** Entry e124.001 concerns a concrete
  decision: allocate trains to 190 scheduled trips over two days while reducing empty kilometres and
  respecting maintenance. The paper compares QAOA on IQM Emerald with classical subproblem solvers.
  At fixed subproblem size the methods yield similar schedules with substantial run-to-run variation.
  The figure showing fewer empty kilometres as subproblems grow uses a classical solver throughout.
  A repeatable change in kilometres at the same fleet size and coverage, valued after solver costs,
  could support a numerical score. The reader used the primary paper because the pinned checkout lacks
  the indexed dossier for this entry.
  [Jarkovský et al., §IV and Figs. 1–2](https://arxiv.org/html/2606.11383v1)

The matched empirical comparison yielded one U/U pair. Both free choices also received U.
This sample supports agreement on when to withhold judgment. It supplies no published application
that independently locates scores 2, 5 or 8. The agreed fictional anchors should remain distinct from
empirical examples used to train future readers.

## Follow-up on magnetism as a laboratory use case

The original prompts confined readers to their assigned sources. That design tested extraction but left out
part of the usefulness judgment. In Steps 1 and 2, the agent should investigate who uses the algorithm's
output and what decision it informs, including when a paper gives only a physical observable. Cite domain
evidence for the use case and identify which link to the quantum algorithm is the scorer's inference.

Magnetic measurements already inform research decisions. Woodland et al. used neutron spectra from a
triangular-lattice magnet in applied fields to distinguish models of its spin interactions and rule out a
proposed interaction. This establishes an identifiable user and task: an experimental team deciding which
model of a crystal to carry forward. [Woodland et al.](https://doi.org/10.1103/1pvl-kzjm)

Haghshenas et al. simulated how an Ising spin system evolves and extracted an energy diffusion coefficient.
A prospective use is to predict how rival models respond to a field and choose a measurement where their
predictions diverge. Applying the method to the Woodland case would require the material's interactions
and a predicted excitation spectrum at experimental resolution. The published diffusion coefficient answers
a different physical question. For this nomination, the first users to count are laboratories modelling
quantum magnets. The strength of impact turns on which experiments they could design or interpret better
than with their existing methods. [Haghshenas et al.](https://doi.org/10.1038/s41586-026-10445-3)

This follow-up establishes a use for magnetic characterisation and a concrete route for assessing the
algorithm's potential impact. The original independent U/U judgments describe what the two readers found
under their pilot instructions. This later research did not produce an independent numerical rescore.
