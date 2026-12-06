# nobel aftermath 1, after nobel: the campaign's ratings were not blind;
# released papers are rated again, then tested for use. No note is redone.

corpora
  Papers : released paper
    from        the nobel campaign                    # 83
    revised by  remarks made by hand, then present; release
  Anchors : published paper
    from        38 arXiv papers in three venue tiers
  Uses : scenario  "an invented use of one paper's result"
    grows by    invent(paper)
  Apps : application paper
    from        apply
    revised by  recheck

questions
  Worth : (paper)  "How significant is this result?"
                   rate:    score 1 to 10 + note | journal | strong
  Use   : (paper)  "Does this result beat the best classical method anywhere?"
                   scan:    kind of speedup + black box or not + testable claims
  True  : (paper)  "Do the central claims hold on small instances?"
                   verify:  note + HOLDS | FAILS | UNTESTABLE
  Run   : (paper, scenario)
                   "What would it take to run this on hardware for this use?"
                   interest: break-even against the best classical method
                   apply:   application paper
  Right : (application paper)  "Are its numbers and conclusions right?"
                   recheck: note + CONFIRMED | FRAGILE | WRONG
  Known : (question)  "Is this extension already published?"
                   check:   note + DONE | PARTLY | OPEN

graph
  G = links(Papers, Uses) by invention          # one scenario per paper so far

pipeline
  rate(Anchors, Worth, Opus | Astra)            # a scale per rater
  keep rated 7 or more by the campaign; keep sample 8 -> Top      # 32 + 8
  rate(Top, Worth, blind, Opus | Astra)
  experiment: rate(notes of Top, Worth) without the verifier's text
  keep above 6 on Opus -> Best                  # 1: Q422-P465
  experiment: lengthen(Best) -> three versions; rate again        # no effect
  apply(the edge of G at Best, Run) -> Apps; recheck(Apps, Right) # FRAGILE
  check(weighted extension, Known)              # PARTLY
  keep above 7 on Astra -> Pilot                # 5, by hand
  scan(Pilot, Use); verify(Pilot, True)         # running
  keep by hand; apply                           # planned
  report                                        # to the operator

policy
  rate     one call per paper; blinded text; one to three repeats
  apply    one agent with web search and a simulation it runs
  recheck  another agent; derives its figures before reading the author's
  verify   exact linear algebra on small instances; searches for violations