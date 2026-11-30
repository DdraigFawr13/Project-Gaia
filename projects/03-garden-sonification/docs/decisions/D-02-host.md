# D-02 Host

- **Status:** Open. Morgan chose "decide later" on the decisions form (2026-11-30). Due at M1.
- **Charter:** section 7. Affects GSN-FR-010, FR-014 to FR-017, NFR-001.

## Options

| Option | What it means | For | Against |
|---|---|---|---|
| (a) Existing always-on computer | Run the broker, logger and mapper on a computer you already keep on. | Zero cost. Likely more CPU for the synthesizer. | Shares a machine with other work; restarts and updates interrupt logging. |
| (b) Dedicated single-board computer | A small board that only runs the broker, logger and mapper. | Isolated and portable; can sit near the garden. | Extra cost (not in the charter budget, section 9). May be too weak to also run the synthesizer, so audio may still need another machine. |

## Questions to answer before deciding

- Where does the synthesizer run (D-03)? If on another machine, MIDI/OSC goes over the network and NFR-001's 500 ms budget must cover that hop.
- Can the host keep logging through a week unattended (O-1)?

## Decision

Not made yet.
