# Candidate findings

739,498 crash records; years 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023; sources crss, fars.
KSI = killed or seriously injured, as a weighted share of crashes with known severity. It measures how bad crashes are in a scenario, not how likely they are.

## Severity comparisons (CRSS, all severities, survey-weighted)

| Comparison | A records | A KSI (95% CI) | B records | B KSI (95% CI) | A/B |
|---|---:|---|---:|---|---:|
| Snow vs clear | 6,974 | 1.6% (1.3%-1.9%) | 295,798 | 3.1% (3.0%-3.1%) | 0.52x |
| Rain vs clear | 35,866 | 2.3% (2.2%-2.5%) | 295,798 | 3.1% (3.0%-3.1%) | 0.75x |
| Dark, unlighted vs daylight | 42,484 | 5.4% (5.2%-5.6%) | 283,107 | 2.4% (2.4%-2.5%) | 2.21x |
| Dark, lighted vs dark, unlighted | 68,801 | 3.7% (3.6%-3.8%) | 42,484 | 5.4% (5.2%-5.6%) | 0.69x |
| Rural vs urban | 99,004 | 3.7% (3.6%-3.9%) | 318,331 | 2.7% (2.6%-2.7%) | 1.40x |
| Interstate vs other roads | 39,137 | 2.9% (2.8%-3.1%) | 378,163 | 2.9% (2.9%-3.0%) | 1.00x |
| Rain at night on rural roads vs clear daytime interstate | 2,739 | 3.9% (3.3%-4.8%) | 16,623 | 2.3% (2.1%-2.5%) | 1.71x |
| Weekend overnight vs weekday midday | 14,318 | 6.2% (5.8%-6.6%) | 109,626 | 2.2% (2.2%-2.3%) | 2.77x |
| Midwest snow vs Midwest clear | 3,499 | 1.3% (1.0%-1.7%) | 51,242 | 3.3% (3.1%-3.5%) | 0.40x |

## Most severe two-condition scenarios (>= 500 records)

- lighting=dark_unlighted AND weather=fog: KSI 7.2% (CI 5.3%-9.7%), n=559, lift 2.45x
- lighting=dark_unlighted AND time_of_day=overnight: KSI 6.8% (CI 6.4%-7.2%), n=12,802, lift 2.31x
- day_type=weekend AND lighting=dark_unlighted: KSI 6.4% (CI 6.0%-6.8%), n=13,547, lift 2.16x
- time_of_day=overnight AND weather=cloudy: KSI 6.3% (CI 5.6%-7.2%), n=3,426, lift 2.16x
- day_type=weekend AND time_of_day=overnight: KSI 6.2% (CI 5.8%-6.6%), n=14,318, lift 2.12x
- area=rural AND time_of_day=overnight: KSI 6.0% (CI 5.5%-6.5%), n=8,818, lift 2.03x
- time_of_day=overnight AND weather=clear: KSI 6.0% (CI 5.7%-6.3%), n=24,186, lift 2.02x
- lighting=dark_unlighted AND weather=clear: KSI 5.7% (CI 5.4%-6.0%), n=28,651, lift 1.94x
- lighting=dark_unlighted AND weather=cloudy: KSI 5.7% (CI 5.1%-6.3%), n=5,507, lift 1.92x
- road_class=non_interstate AND time_of_day=overnight: KSI 5.6% (CI 5.4%-5.9%), n=28,800, lift 1.91x
- time_of_day=overnight: KSI 5.6% (CI 5.4%-5.9%), n=33,785, lift 1.91x
- road_class=interstate_freeway AND time_of_day=overnight: KSI 5.5% (CI 4.9%-6.2%), n=4,982, lift 1.88x
- area=urban AND time_of_day=overnight: KSI 5.5% (CI 5.2%-5.8%), n=24,967, lift 1.86x
- lighting=dark_unlighted AND road_class=non_interstate: KSI 5.4% (CI 5.2%-5.6%), n=36,144, lift 1.84x
- area=urban AND lighting=dark_unlighted: KSI 5.4% (CI 5.1%-5.7%), n=25,362, lift 1.84x

## Least severe two-condition scenarios (>= 500 records)

- weather=snow: KSI 1.6%, n=6,974, lift 0.54x
- lighting=daylight AND weather=snow: KSI 1.5%, n=3,757, lift 0.51x
- time_of_day=midday AND weather=snow: KSI 1.4%, n=2,089, lift 0.49x
- time_of_day=morning AND weather=snow: KSI 1.4%, n=1,560, lift 0.47x
- day_type=weekend AND weather=snow: KSI 1.4%, n=1,809, lift 0.47x
- area=urban AND weather=snow: KSI 1.3%, n=4,283, lift 0.44x
- road_class=interstate_freeway AND weather=snow: KSI 1.2%, n=863, lift 0.42x
- lighting=dark_lighted AND weather=snow: KSI 1.1%, n=1,409, lift 0.38x

## Deaths per fatal crash (FARS, all states)

- area=rural AND road_class=interstate_freeway: 1.151 deaths per crash, n=18,778, lift 1.06x
- area=rural AND road_class=arterial: 1.136 deaths per crash, n=59,279, lift 1.05x
- area=rural AND weather=rain: 1.132 deaths per crash, n=9,922, lift 1.04x
- lighting=dark_unknown_lighting AND road_class=interstate_freeway: 1.131 deaths per crash, n=375, lift 1.04x
- road_class=interstate_freeway AND weather=fog: 1.131 deaths per crash, n=597, lift 1.04x
- day_type=weekend AND road_class=interstate_freeway: 1.130 deaths per crash, n=19,079, lift 1.04x
- lighting=daylight AND weather=fog: 1.130 deaths per crash, n=716, lift 1.04x
- time_of_day=midday AND weather=rain: 1.128 deaths per crash, n=4,934, lift 1.04x
- road_class=interstate_freeway AND time_of_day=midday: 1.124 deaths per crash, n=11,450, lift 1.03x
- road_class=interstate_freeway AND time_of_day=overnight: 1.122 deaths per crash, n=16,704, lift 1.03x
- area=rural AND time_of_day=midday: 1.121 deaths per crash, n=38,974, lift 1.03x
- lighting=dark_unlighted AND road_class=interstate_freeway: 1.121 deaths per crash, n=17,544, lift 1.03x

## Michigan vs the US: what Michigan's fatal crashes look like (FARS)

Michigan: 8,789 fatal crashes; US: 322,163.

| Condition | Share of Michigan fatal crashes | Share of US fatal crashes | Michigan / US |
|---|---:|---:|---:|
| weather=snow | 4.4% | 1.0% | 4.49x |
| weather=cloudy | 19.9% | 14.0% | 1.42x |
| weather=rain | 7.8% | 7.1% | 1.10x |
| road_class=local | 13.3% | 12.3% | 1.08x |
| road_class=collector | 20.0% | 18.8% | 1.06x |
| time_of_day=midday | 25.3% | 23.9% | 1.06x |
| lighting=daylight | 48.6% | 46.3% | 1.05x |
| area=urban | 59.1% | 56.8% | 1.04x |
| lighting=dawn_dusk | 4.5% | 4.3% | 1.04x |
| road_class=arterial | 53.0% | 51.4% | 1.03x |
| time_of_day=afternoon_rush | 16.7% | 16.4% | 1.02x |
| day_type=weekday | 67.3% | 67.0% | 1.00x |
| time_of_day=evening | 26.8% | 26.8% | 1.00x |
| time_of_day=overnight | 19.7% | 19.8% | 1.00x |
| lighting=dark_lighted | 20.4% | 20.6% | 0.99x |
| day_type=weekend | 32.7% | 33.0% | 0.99x |
| area=rural | 40.4% | 42.9% | 0.94x |
| lighting=dark_unlighted | 25.7% | 27.4% | 0.94x |
| weather=clear | 66.0% | 71.1% | 0.93x |
| time_of_day=morning | 11.3% | 12.3% | 0.92x |
| weather=fog | 0.9% | 1.1% | 0.81x |
| road_class=interstate_freeway | 13.1% | 17.0% | 0.77x |
| lighting=dark_unknown_lighting | 0.2% | 0.9% | 0.22x |

## Which conditions are over-represented among fatal crashes? (FARS vs weighted CRSS)

Ratio = share of US fatal crashes (FARS) / share of all US police-reported crashes (CRSS, weighted).

| Condition | Share of fatal crashes | Share of all crashes | Over-representation |
|---|---:|---:|---:|
| lighting=dark_unlighted | 27.4% | 10.3% | 2.67x |
| time_of_day=overnight | 19.8% | 7.9% | 2.49x |
| area=rural | 42.9% | 24.9% | 1.72x |
| time_of_day=evening | 26.8% | 16.4% | 1.63x |
| day_type=weekend | 33.0% | 23.5% | 1.41x |
| lighting=dark_lighted | 20.6% | 15.6% | 1.32x |
| lighting=dawn_dusk | 4.3% | 4.0% | 1.09x |
| weather=clear | 71.1% | 69.2% | 1.03x |
| weather=cloudy | 14.0% | 14.0% | 1.00x |
| lighting=dark_unknown_lighting | 0.9% | 0.9% | 0.95x |
| day_type=weekday | 67.0% | 76.5% | 0.88x |
| weather=rain | 7.1% | 9.2% | 0.77x |
| area=urban | 56.8% | 75.1% | 0.76x |
| time_of_day=morning | 12.3% | 17.1% | 0.72x |
| time_of_day=afternoon_rush | 16.4% | 22.8% | 0.72x |
| time_of_day=midday | 23.9% | 35.0% | 0.68x |
| lighting=daylight | 46.3% | 68.3% | 0.68x |
| weather=snow | 1.0% | 2.1% | 0.46x |
