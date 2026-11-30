# D-04 Power

- **Status:** Open. Owner decides. Due at M3.
- **Charter:** section 7. Affects GSN-SR-001, SR-003, SR-004, SR-005, O-1.

## Options

| Option | What it means | For | Against |
|---|---|---|---|
| (a) Low-voltage cable from a GFCI-protected receptacle | A listed, isolated low-voltage supply indoors or at a GFCI outlet with an in-use cover, and a low-voltage cable to the node. | Reliable, no battery to manage, best for O-1's 7-day log. | The cable run limits placement. SR-003 and SR-005 apply (GFCI, in-use cover, conduit if buried, no buried mains). |
| (b) Solar panel with battery | Panel, charge controller and battery at the node. | Place the node anywhere in the garden. | SR-004 applies (protection circuit or BMS, fused output, shade). Winter sun may not keep a 1 Hz Wi-Fi node running; size it against a measured current draw first. |

## Questions to answer before deciding

- The node's measured average current at M1 (needed to size option b).
- Where an outdoor GFCI receptacle is, and the cable route from it.

## Decision

Not made yet. Bench milestones M0 and M1 run from USB power, so this can wait.
