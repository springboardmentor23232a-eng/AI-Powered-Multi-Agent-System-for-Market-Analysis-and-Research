# Sprint 5: Module 5 (News and Sentiment Analysis Agent)

**Sprint goal:** an agent that collects recent news and official company filings for a stock, measures how positive or negative the coverage is, finds the important events (earnings, deals, regulatory news, management changes), and points out unconfirmed and conflicting reports, always with links and dates.

**Status:** Done

## How the agent works

```
GET /agents/news/{market}/{ticker}
        │
        ▼
NewsSentimentAgent.run(ticker, market)
  1. company name (profile) ─> aliases          "Infosys", "INFY"; "Apple", "iPhone", "AAPL"
  2. MarketDataService.get_news()               Yahoo Finance news feed (up to 25 stories)
  3. SecEdgarFilings.recent_filings()           US stocks only: 10-K, 10-Q, 8-K ... of the last 90 days
  4. keep a story only if                       published in the last 30 days AND names the company
                                                (headline = full weight, summary only = half weight)
  5. merge the same story from several outlets  ("also reported by")
  6. per story: sentiment.py  ─> score -1..+1, label, the words behind it
                events.py     ─> event categories, unconfirmed wording
  7. combine: recency-weighted average (weight halves every 7 days), counts,
              daily timeline, key events, conflicts on the same topic within 7 days
        │
        ▼
NewsAnalysis (Pydantic)  ── nothing relevant? status "unavailable", nothing invented
```

## Sentiment method and its accuracy

| Method | Accuracy on 2,264 all-agree Financial PhraseBank sentences |
|---|---|
| Always "neutral" (baseline) | 61.4% |
| VADER (general-purpose sentiment tool) | 63.2% |
| **Our finance rules** | **82.1%** |

The rules look at **what moved and in which direction** (a good thing going up or a bad thing going down is positive: "profit rose", "loss narrowed", "cut costs"; the opposite is negative: "revenue fell", "expenses increased"), a list of finance words that carry meaning on their own (beat, upgrade, record / miss, downgrade, probe, fraud), and negation ("did not rise"). Every label comes with the words that decided it.

The rules were tuned only on the 50%-agreement sentences of the dataset (2,582 sentences, where annotators disagreed a lot); the all-agree sentences were kept aside and used once for the final number above, so the accuracy is not flattered by tuning on the test set. Adding VADER on top of the rules was tried and gave no gain (+0.7 points on the tuning set), so it was left out.

## Design decisions

| Decision | Reason |
|---|---|
| Rule-based sentiment instead of a large model (e.g. FinBERT) | Explainable per story, no 400 MB model download, runs in tests, 82% measured accuracy. An LLM will write the final report in Module 8 |
| Only stories that **name** the company | Yahoo tags stories loosely (an Arc'teryx story was tagged AAPL). A story about the whole market says little about one company |
| Curated aliases + guarded name matching | "Tata" alone would match Tata Motors and Tata Steel; tickers must match in capitals so "Tcs" in a sentence is not a hit |
| Recency weighting with a 7-day half-life | Yesterday's results matter more than a three-week-old rumour |
| Official filings from SEC EDGAR, scored as neutral facts | A filing is the company's own statement; 8-K item numbers say exactly what happened (2.02 = results, 5.02 = management change) |
| No NSE/BSE announcements | The exchanges offer no permitted free API; scraping their websites with browser headers was ruled out. The result says so |
| Google News RSS not used | Its terms allow use only in a personal feed reader, which does not fit "permitted sources" |
| SEC User-Agent configurable (`SEC_USER_AGENT`) | The SEC asks automated clients to identify themselves; requests are spaced to stay under its 10-per-second limit |

## Product backlog and task status

| ID | Story / task | Priority | Status |
|---|---|---|---|
| M5-01 | News feed in the market data provider (title, summary, publisher, link, time, tagged tickers) | Must | Done |
| M5-02 | Finance sentiment scorer with reasons | Must | Done |
| M5-03 | Measure the scorer on a labelled dataset (Financial PhraseBank) | Must | Done |
| M5-04 | Event categories: earnings, M&A, legal/regulatory, guidance, analyst rating, management, capital, deals, business | Must | Done |
| M5-05 | Official announcements: SEC EDGAR filings with 8-K item mapping | Should | Done (US) |
| M5-06 | Relevance filter, duplicate merging, lookback window | Must | Done |
| M5-07 | Unconfirmed wording and conflicting reports | Must | Done |
| M5-08 | `GET /agents/news/{market}/{ticker}` | Must | Done |
| M5-09 | News tab in the React app | Must | Done |
| M5-10 | Tests and documentation | Must | Done |

## Requirements review against the PDF

| PDF requirement (Module 5) | Where | Result |
|---|---|---|
| Retrieve recent financial news from permitted sources | Yahoo Finance feed via the provider | Met |
| Analyze official company announcements | SEC EDGAR filings (US); NSE/BSE: stated as unavailable | Met for US, documented gap for India |
| Summarize important corporate events | `events`, Key events card | Met |
| Identify earnings announcements, acquisitions, regulatory developments | `events.py` categories + 8-K items | Met |
| Classify news sentiment as positive, negative or neutral | `sentiment.py`, 82.1% measured accuracy | Met |
| Attach source links and publication dates | every article and event | Met |
| Identify conflicting reports and uncertain information | `conflicts`, `uncertain` + terms | Met |
| Must not invent news when retrieval fails (PDF supervisor example) | status `unavailable`, "Nothing is invented" | Met |
| Milestone 2: news summaries include source links and dates | as above | Met |

## Bugs and findings during the sprint

| # | Finding | How found | Action |
|---|---|---|---|
| 1 | VADER scored only 63% on financial sentences ("loss narrowed" read as negative) | Evaluation on the dataset | Wrote the direction × subject rules |
| 2 | Yahoo tags unrelated stories with big tickers (Arc'teryx → AAPL) | Live run | Company must be named; 15 of 25 AAPL stories correctly left out |
| 3 | "sell" / "buy" misread outside analyst ratings ("to sell AI services") | Live run | Removed from the word list (tuning-set accuracy also improved) |
| 4 | "project" was treated as guidance ("coal-to-gas project") | Live run | Pattern changed to "target(s)" |
| 5 | Three mildly worded neutral stories gave an overall "positive" | Live run (Infosys) | Overall is neutral unless at least one story is positive or negative |
| 6 | Sentiment-by-day bars were drawn as thin time slices | Browser check | Day axis is now a category axis |
| 7 | BSE announcements request was blocked (it needed browser-like headers) | Probe | Not used; documented as a limitation |

## Known issues and limitations

1. **Headline and summary only.** Full article text is not downloaded (publishers' terms and paywalls).
2. **About 4 in 5 labels are right.** Each story shows its reasons so a wrong label is easy to spot.
3. **Feed depth.** Yahoo returns about 25 recent stories per stock; quiet stocks may have few relevant ones (a "few_articles" warning appears).
4. **Indian official announcements are missing** (no permitted free API for NSE/BSE).
5. **Conflicts are topic-level.** Two stories on the same topic with opposite tone are flagged; the agent does not judge which one is right.
