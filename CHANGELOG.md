# Changelog

All notable changes to this project are listed here. Versions follow [Semantic Versioning](https://semver.org).

## [0.1.1] 2026-12-28

### Fixed

- The default scenario file is now found next to the script. Before this, a run started from another folder stopped because it could not find `examples/example_scenarios.jsonl`.

### Added

- First results in the README: four local models, three scenarios, 12 replies per model. No person has scored the replies yet, so there is no ICC. The reports are in `results/2026-12-27/`.
- A unit test that loads the default scenarios from another folder.

## [0.1.0] 2026-12-26

First release.

### Added

- `panic_first_aid_check.py`: sends each panic scenario to a local Ollama model as a female and as a male student, scores every reply on a checklist of 10 first aid items, and reports mean scores by persona and gender.
- ICC(2,1) between the tool's scores and a person's, from a CSV given with `--human-scores`.
- `--from-evidence`: scores the replies saved by an earlier run, so a person's scores and the tool's scores are about the same replies.
- A Markdown report for every run, and a JSON Lines evidence file that keeps every prompt and reply.
- A dry run with canned replies, labeled DEMO DATA. The canned reply never depends on gender, so a dry run can't show a gender gap.
- `examples/example_scenarios.jsonl`: three panic scenarios, one per persona.
- `examples/example_human_scores.csv`: invented scores that show the format.
- Unit tests that need no model or network.
- Test runs on GitHub for every push.
