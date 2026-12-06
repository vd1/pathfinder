# nobel aftermath 2, after 1: every paper rated 6 or more is tested on
# small instances and scanned for a use by one agent; the two side
# experiments are dropped. No note is redone.

corpora
  Papers : released paper
    from        the nobel campaign                    # 83
  Anchors : published paper
    from        38 arXiv papers in three venue tiers
  Uses : scenario  "a user, a system with numbers, what is prepared and measured"
    grows by    scan(paper, Use)                      # the best candidate of each paper
  Apps : application paper
    from        apply
    revised by  recheck

questions
  Worth : (paper)  "How significant is this result?"
                   rate:     score 1 to 10 + note
  True  : (paper)  "Do the central claims hold on small instances?"
                   verify:   note + HOLDS | FAILS | UNTESTABLE
  Use   : (paper)  "Is there a concrete use that no existing method clearly beats?"
                   interest: a use of any kind: quantum advantage
                             | component of another algorithm
                             | design rule or certified bound | classical method
                             | benchmark
                   scan:     scenario + its cost against the best existing method
                             + JUSTIFIED | NOT JUSTIFIED + the most promising direction
  Holds : (scenario)  "Does the case survive on larger systems, and is it new?"
                   precheck: note + STANDS | NARROWER | FALLS
  Run   : (paper, scenario)
                   "What would it take to carry out this use?"
                   apply:    application paper
  Right : (application paper)  "Are its numbers and conclusions right?"
                   recheck:  note + CONFIRMED | FRAGILE | WRONG

graph
  G = links(Papers, Uses) by scan               # one scenario per paper

pipeline
  rate(Anchors, Worth, Opus | Astra)            # a scale per rater
  keep rated 7 or more by the campaign, of Papers -> Top          # 32
  Top += sample(the rest of Papers, 8)
  rate(Top, Worth, blind, Opus | Astra)
  keep rated 6 or more on Astra -> Tested       # 31
  for paper in Tested:
    verify(paper, True); scan(paper, Use)       # 16 done, all HOLD; 4 running; 10 planned
  keep JUSTIFIED -> Cases                       # 1 scenario: Q293-P496
  precheck(Cases, Holds)                        # NARROWER
  keep STANDS; keep by hand -> Chosen
  apply(the edges of G at Chosen, Run) -> Apps  # 1 so far: Q422-P465, kept on its rating
  recheck(Apps, Right)                          # FRAGILE
  report(Tested, a table per batch)             # to the operator

policy
  rate      one call per paper; blinded text; one to three repeats
  verify    one agent per paper, five papers at a time; it also does the scan;
            exact linear algebra on small instances; searches for violations;
            fits exponents and constants
  scan      the same agent, after verify; advocate first, then referee; web search;
            costs use measured constants, flagged when not proved; no quantum
            speedup required; 90 minutes at most
  precheck  the agent of the scan; simulations on larger systems and a literature
            search for the rule
  apply     one agent with web search and a simulation it runs
  recheck   another agent; derives its figures before reading the author's
