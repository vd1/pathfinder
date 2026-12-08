# Pilot of usefulness scoring, 6 December 2026

The matched portfolio application received **value unquantified** from both routes. The primary paper gives
considerably more information than the review, including a promising runtime comparison. It still leaves open
whether the manager obtains a sufficiently good portfolio more cheaply or in time for a decision. A second
finding concerns attribution. A fleet-routing paper reports an energy saving in kWh and identifies exactly
which change produced it. The comparison varies the dispatch policy. It cannot establish the value contributed
by the quantum solver.

## What was scored

I selected three review passages and three papers from the existing agQSL snapshot at commit
`a6dbd130227714a965ea34f103634d2df0476d8e`. Selection was deliberate: a common primary result, a known upper
anchor, a pricing claim examined earlier from its abstract, and cases with numerical performance or economic
proxies. The two pricing cases concern different products. Only dynamic portfolio allocation is a matched
application. This is a single-reader pilot using route-specific evidence. One reader saw both sources while
selecting the match. Independent-reader agreement and the operator's blind scores are outstanding.

The unit in the table is one algorithm applied to one user's problem. “Unquantified” means the evidence leaves
its incremental economic value open. Zero requires affirmative evidence for the stated problem and baseline.
Scores assume access to the machine the algorithm needs. A prospective change in a decision can justify a
score if its assumptions and consequences are supported. Each row concerns the named use only. The sample
cannot estimate either route's score distribution.

| Route and source | Algorithm and economic decision | Judgment on that use | What would move the judgment |
|---|---|---|---|
| Review · Babbush, Stage III and factoring resource table | Shor factoring. An operator relying on RSA must decide whether to retain or replace it when factoring a deployed key becomes practical. | **10**, the preset upper anchor. Recovering a key invalidates the security assumption on which the service depends. Organisations across an industry must respond. | Ceiling. The scope is systems still relying on RSA. Prior migration changes the residual exposure. |
| Review · Laura §3.2, ref. 21 | Chakrabarti's quantum derivative-pricing algorithm. A trading desk wants an accurate valuation of a path-dependent contract in time to quote or reprice it. | **Unquantified.** The review reports a roughly one-second target and the machine assumptions needed to compete with classical Monte Carlo. The economic consequence of reaching that target is unspecified. | The desk's deadline, quote volume and all-in cost on both platforms at the same valuation accuracy would distinguish a saving from a newly feasible quote. |
| Review · Laura §4.1, ref. 65 | Mugel's hybrid annealing algorithm. An asset manager selects a sequence of holdings subject to risk and trading costs. | **Unquantified.** The review reports comparisons with tensor-network optimisation on real data. The passage gives no matched-quality economic gain. Its subsequent static portfolio benchmark concerns a different problem. | A rebalancing deadline or cost difference tied to equal risk, constraints and execution quality. |
| Vendor · Mugel et al., e063.005 | Same dynamic allocation decision and hybrid annealing algorithm. | **Unquantified.** At the largest size the hybrid run is faster and earns a higher historical profit, while the classical tensor network gives the higher risk-adjusted return. On the medium instance, the hybrid takes 19 s versus 21 s for Gekko at the same reported profit and Sharpe ratio. These are estimated solver times. | For the modest two-second difference, repetitions, timing variability, full cost and the manager's workload would establish whether there is a repeatable saving. For the largest case, fix the risk target and benchmark a tuned classical implementation. |
| Vendor · Zając and Pracht, e089.001 | The finQbit neural network prices a European call under the specified Black–Scholes–Merton model. A desk wants the price for those inputs. | **0 for this benchmark.** The classical formula directly gives the target used to train and test the network. The hardware route approximates it with training and repeated sampling. Direct formula evaluation is the relevant practical alternative. This is a judgment from the known computation and reported workload, rather than a measured invoice comparison. | A claim about a harder model would need its own benchmark against that model's best applicable pricing method. Its value is open. |
| Vendor · Azfar and Ke, e152.001 | Linear-chain QAOA inside cooperative fleet dispatch. The dispatcher chooses routes and departure times to reduce energy while meeting service constraints. | **Unquantified at fleet scale.** Enabling cooperative platooning saves 66.3 kWh in a simulated day. The comparison varies the policy and leaves the incremental benefit of choosing a quantum solver unresolved. **0 on the five-node solver test** under the reported time and route-quality criteria. | A fleet-scale comparison with the same cooperative policy, traffic and service levels in both arms. Record energy, solve deadlines and end-to-end costs. |

Four of the six main judgments remain unquantified. Only Shor and the European call receive numeric scores.
The five-node result is a diagnostic within the fleet paper. The preset 10 checks that the scorer applies the
anchor. It supplies no independent evidence about calibration at the top. The best-supported use in a full
survey could differ from the use selected here.

## Sources and decision assumptions

- **Cryptography.** Babbush et al. connect factoring to RSA in their Stage III discussion; the resource table
  specifies RSA-2048. They also raise the prospect that migration could reduce the commercial value of
  attacking legacy systems. The anchor measures the consequence of introducing the capability into an industry
  relying on RSA.
  [Babbush et al., v3](https://arxiv.org/abs/2511.09124v3)
- **Pricing and allocation in the review.** Laura et al. §3.2 reports roughly 8,000 logical qubits and 54
  million sequential T layers for the cited exotic-derivative workloads. Its illustrative crossover plot
  varies classical throughput separately. In §4.1 the review identifies Mugel's primary study explicitly as
  ref. 65. The review scores above use only what these passages support.
  [Laura et al., §§3.2 and 4.1](https://doi.org/10.3390/info17090908)
- **Portfolio primary result.** Mugel et al. §IV, Tables II–IV, give 171 s for D-Wave Hybrid versus 116,833 s
  for a classical tensor network on a laptop at the largest size. Corresponding Sharpe ratios are 12.16 and
  15.83. Table III reports backtest profits, and §VI discusses transaction-cost modelling and market impact.
  The 1,272 variables describe the hybrid problem size. The paper puts the native fully connected D-Wave 2000Q
  limit near 65. The agQSL extraction identifies the distinct solvers and tables. Both routes point to this
  single primary result.
  [Mugel et al., v2](https://arxiv.org/html/2007.00017v2)
- **European call primary result.** The agQSL extraction identifies the known analytical price, the five
  hardware test points, and the difference between the simulator's test set and the hardware comparison. The
  paper's §§3–4 and §§6–7 confirm the target, two-qubit model and tests on IBM, IQM, IonQ and Rigetti. Table
  13 reports 56 s and 322 s for two sets of IBM runs. The full text supports a narrower and firmer conclusion
  than the abstract-only assessment.
  [Zając and Pracht, v1](https://arxiv.org/html/2604.19832v1)
- **Fleet primary result.** The snapshot has a queued dossier for e152.001. I read the linked paper directly.
  Its Table III compares 358.4 with 292.1 kWh under different dispatch policies. Table IV holds the local
  objective fixed. CPLEX reaches the optimum in 0.40 s. Linear-chain QAOA at depth two reaches the same best
  energy in 31.34 s on 25 IBM qubits, with an optimal-sample probability of 14.2%.
  [Azfar and Ke, v1, §VII](https://arxiv.org/html/2608.00524v1#S7)

## Calibration of the middle scores

The sample contains a candidate modest saving. Its two-second margin is small enough that timing variation or
service overhead could reverse it. It would be premature to make it the reference example for 2. None of the
six main judgments establishes a positive incremental value between the endpoints.

To check the intended distinctions, hold the exotic-pricing algorithm, accuracy and classical alternative
fixed. The following are hypothetical substitutions for the missing desk evidence, outside the paper results.

| If a desk could substantiate this consequence | Score |
|---|---|
| At its annual workload and after all costs, repricing saves the desk a few staff hours per year. It makes the same decisions. | **2** |
| The desk can already deliver its daily quotes. At matched quality, the quantum method removes a substantial recurring expense from its repricing operation. The scope is one existing desk workflow. | **5** |
| At the required risk tolerance the classical desk must decline a valuable book of contracts because quotes expire before it can price them. The quantum workflow meets the deadline and the book is profitable after all incremental costs. | **8** |

The 5-to-8 jump here depends on which contracts the desk can accept. An 8 can also be supported when a single
application removes a major cost. State the cost relative to the economics of that activity so another reader
can judge its significance.

**Change to test in the scoring prompt:** ask “What changed between the classical and quantum comparisons, and
what did that change let the user do or save?” Record the measured outcome and the further assumption linking
it to the decision. The fleet example catches gains caused by changing the policy. The portfolio example
catches speed comparisons made at different output quality. For a second empirical round, select prospective
costed applications with an explicit user threshold up front, then have readers score the two routes
independently. Retain the unquantified nominations for follow-up.
