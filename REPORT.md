# Report: Which driving scenarios produce the worst crashes?

**Data.** The analysis uses 739,498 crash records from two NHTSA sources:
- **FARS 2015–2023:** every fatal crash in the US, 322,163 records (8,789 in Michigan).
- **CRSS 2016–2023:** a weighted national sample of police-reported crashes of every severity, 417,335 records.

**Measure.** All severity rates are CRSS survey-weighted. **KSI** is the share of crashes, among those with known severity, that killed or seriously injured someone.

**Caution.** KSI measures *how bad crashes are when they happen*, not how likely a crash is. The data has no miles driven per scenario, so none of this says that a scenario is "risky to drive in".

## 1. The data structure decision

The inverted index (attribute value → set of record IDs, intersected smallest set first) returned exactly the same records as the full scan:
- 1,000 random queries in the falsification check;
- 1,800 timed benchmark queries.

On 739,498 records:

| | Full scan | Inverted index |
|---|---:|---:|
| Median scenario query | 59.4 ms | 2.8 ms (21.3× faster) |
| Query whose rarest condition matches < 1% | 45.5 ms | 0.03 ms (1,433× faster) |
| Query where every condition is common (≥ 10%) | 60.2 ms | 4.7 ms (12.9× faster) |
| Drill-down facet counts (median), budget 100 ms | 392 ms, over budget from 203k records | 77 ms, within budget |
| Ranking all 268 one- and two-condition scenarios | 18.4 s (group-by) | 5.1 s |
| Build cost | none | 1.8 s, 790 MB; repaid after 33 queries |

The index matters most for rare scenarios, such as fog or freezing rain at night. Those are the cases an autonomous-vehicle team most needs to look at, and the cases where a full scan wastes the most work. The price is memory: 790 MB, about 1.07 KB per record. A bitmap index is the next step (SPEC.md, section 3.3).

## 2. Finding: darkness, not bad weather, marks the most severe crashes

| Comparison (CRSS, weighted) | KSI A | KSI B | A / B |
|---|---:|---:|---:|
| Dark, unlighted road vs daylight | 5.4% | 2.4% | **2.21×** |
| Dark, lighted vs dark, unlighted | 3.7% | 5.4% | **0.69×** |
| Weekend overnight vs weekday midday | 6.2% | 2.2% | **2.77×** |
| Rain vs clear | 2.3% | 3.1% | 0.75× |
| Snow vs clear | 1.6% | 3.1% | 0.52× |

- **Darkness dominates the ranking.** Of the 15 most severe scenarios with at least 500 records, **every one involves darkness or the overnight hours (00:00–05:59)**. None involves rain or snow. The top one is fog on an unlighted road at night (KSI 7.2%), but with only 559 records its interval is wide (5.3–9.7%).
- **Fatal crashes confirm it.** Unlighted roads at night account for **27.4% of US fatal crashes** but only **10.3% of all police-reported crashes**, 2.67× over-represented. The overnight hours are 2.49× over-represented.
- **Street lighting goes with less severe night crashes.** Crashes on lighted roads at night had a 0.69× lower KSI rate than on unlighted roads. This is an association, not proof that lighting causes it: lighted roads are mostly urban and slower.

**Why this is not obvious.** Testing for driving systems often focuses on adverse weather. In this data, the conditions that go with the worst outcomes are night, no street lighting and late hours. Clear weather overnight (KSI 6.0%) is far more severe than rain (2.3%) or snow (1.6%) on average.

## 3. Finding: the snow paradox, and what it means for Michigan

- **Snow crashes are the least severe.** They are about half as likely to kill or seriously injure as clear-weather crashes: **1.6% vs 3.1%** nationally, and **1.3% vs 3.3% in the Midwest**. **All 8 of the least severe scenarios involve snow.** A plausible explanation, not tested here, is that drivers slow down in snow, so crashes are more frequent but happen at lower speeds.
- **Yet snow matters far more for Michigan.** In FARS, **4.4% of Michigan's fatal crashes happen in snow, vs 1.0% nationally (4.49×)**. Michigan's fatal crashes are also less often on interstates (13.1% vs 17.0% of US fatal crashes).
- **Both facts are consistent.** In Michigan, snow is a much larger share of all driving, so even a lower severity per crash adds up to a larger share of fatal crashes. Telling these apart would need exposure data (miles driven in snow), which this project does not have.

## 4. A null result worth reporting

Once a crash is fatal, the scenario barely changes **how many people die**. The highest deaths-per-fatal-crash scenario is a rural interstate, at only 1.06× the average (1.151 deaths per crash). Scenario conditions are associated with *whether* a crash becomes severe, not with how many people a fatal crash kills.

## 5. Limitations

- **No exposure data,** so these are severity rates, not crash risk (see above).
- **Associations only.** Speed, alcohol, seat-belt use and vehicle type are not controlled for.
- **Approximate intervals.** The CRSS confidence intervals treat records as a simple random sample and ignore the survey design, so the true uncertainty is larger. The large effects above (2.2×, 2.8×, 0.5×) have intervals far apart; small differences should not be read into.
- **Severity is the police assessment at the scene.**
- **CRSS gives only the census region,** so Michigan-specific findings use fatal crashes (FARS) only.

Full tables are in `results/insights.md` and `results/benchmark.md`.
