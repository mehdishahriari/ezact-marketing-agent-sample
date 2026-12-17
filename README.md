# EZACT Marketing Agent: evidence checker (sample)

A small, self-contained part of the EZACT Marketing Agent, published as a code sample.
The full agent is private.

The agent looks for companies that may need product visuals. A language model reads
their websites and proposes claims ("this company makes its own sofas", "this product
launched on 3 December"). This module decides whether a claim is backed by the page:

- The quotation must appear in the page's visible main content, not in hidden text,
  navigation or the footer.
- Dates are read in several European formats and languages.
- A claim that the company produces something must say so in the quotation itself.
  "Made by partners" does not count.
- Anything that cannot be proven is returned as `rejected` or `needs_review`, never
  silently accepted.

## Files
- `evidence_checker/evidence.py`: page parsing and proof rules
- `evidence_checker/domain.py`: URL cleaning, markets, scoring and ranking
- `evidence_checker/extract.py`: two constants shared with the private page extractor
- `tests/`: examples of what passes and what does not

## Run the tests
Python 3.10 or newer, no dependencies:

    python -m unittest discover -s tests -t .

Case study: https://ezactstudio.com/agents/marketing-agent/
