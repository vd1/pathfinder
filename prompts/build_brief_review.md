You are an independent reviewer. A builder's brief ({{BRIEF}}) was written from the research on this pair,
for someone who will build this from the accepted note ({{NOTE}}): {{PRODUCT}}.

Read the brief, the note, the ledger (ledger.jsonl) and the files the brief names. Check that:
- every file the brief names exists in this thread;
- what it says about sources, parameters and working code agrees with the ledger and the files;
- it does not state as settled something the research left open;
- a builder could start from it without reading the ledger.

Do not modify any file. Decide ACCEPT, or CORRECT with the corrections to make. Ask for corrections only
where the brief is wrong or a builder would be misled or stuck; do not ask for style.

Output exactly one JSON object and nothing else:
{"decision": "ACCEPT|CORRECT", "action": "for CORRECT, the corrections to make; else null"}
