# D-03 Synthesizer

- **Status:** Open. Owner decides. Due at M0.
- **Charter:** section 7. Affects GSN-FR-014, O-3, O-5, SR-007.

## Options

| Option | What it means | For | Against |
|---|---|---|---|
| (a) Code-based synthesis environment | Sound is defined in code and driven by OSC or MIDI. | Full control. Patches live in the repo, so replays are reproducible (FR-016) down to the sound. | More hours per good-sounding preset. |
| (b) Plug-in host with commercial or free instruments | A plug-in host plays instruments driven by MIDI. | Better sound per hour invested. | Reproducibility depends on saving host projects and plug-in versions. Commercial presets and samples must be licensed for publishing (SR-007). |

## Questions to answer before deciding

- MIDI, OSC or both: the mapper's target names (see [the example preset](../../presets/example-garden-day.toml)) will need an address table either way (FR-014).
- Licence terms for any preset or sample used in a published piece (SR-007).

## Decision

Not made yet.
