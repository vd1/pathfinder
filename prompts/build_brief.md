You took part in the research on this pair, and its note was accepted. Someone will now build something
from the note: {{PRODUCT}}. The note was written to convince a reader. It leaves out what a builder
needs. Write that down as a builder's brief.

Read the ledger (ledger.jsonl), the accepted note ({{NOTE}}) and the peers' folders in this thread: their
scripts, their data files and their outputs. What worked is often in a script and not in the ledger's text.

Write the brief to {{BRIEF}} in Markdown, with these sections:

1. What to build: the result of the note, restated as a specification, in a few sentences.
2. Sources that worked: every endpoint, dataset or file the research used successfully, with the exact
   call or path, and what it returns.
3. Sources that failed: what was tried and did not work, and why, so the builder does not try it again.
4. Parameters: each value the research settled on, and the reason for it.
5. Working code: the scripts and data files a builder can reuse, each by its path relative to the thread
   folder, with one line on what it does. Name only files that exist.
6. Dead ends and warnings: approaches abandoned, and traps (units, time zones, look-ahead, survivorship).
7. Not in the note: anything else a builder needs that the note does not say.

Give every path, in every section and in any command you quote, relative to the thread folder. Write no
absolute path: the campaign may be moved or copied, and the brief must still be right.

State only what the ledger, the note or the files support. Where the research did not settle something a
builder will need, say so plainly; do not fill the gap. Do not change any file other than the brief.
{{CORRECTION}}
When the brief is written, reply with one line saying so.
