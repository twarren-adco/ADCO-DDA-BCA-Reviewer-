# Construction tolerance margins

Status **No construction tolerance**: the drawing meets the requirement, but the
designed value sits so close to the limit that normal site variation could make
the built work non-compliant. ADCO wants these flagged early so the design
can be adjusted while it is cheap to do so.

Flag an item when the designed value (printed dimension first, otherwise
confirmed-scale geometry) is compliant but inside the margin below. The limit
itself always comes from the standard, quoted word for word in the register.
The margins are ADCO's own site allowances, not code requirements.

> **PROPOSED margins, to be confirmed by ADCO.** Edit this table to change
> what gets flagged; the review reads it each time.

| Element | Flag when the design is within | Example |
|---|---|---|
| Ramp, walkway and kerb ramp gradients | one step of the gradient ratio (1:14 limit: designs from 1:14 to 1:15) | Ramp drawn at 1:14 |
| Crossfall on accessible paths | one step of the ratio (1:40 limit: 1:40 to 1:42) | Path crossfall 1:40 |
| Clear widths (doors, corridors, paths of travel, ramps, stairs) | 20 mm above the minimum | Door clear opening 850 mm where 850 mm is required |
| Circulation spaces (doors, sanitary, turning, passing spaces) | 20 mm of the minimum, either direction | Circulation space dimensioned exactly at the minimum |
| Heights with a permitted range (grabrails, handrails, switches, controls, basins, benches) | 10 mm of either end of the range | Grabrail at the top of the allowed range |
| Pan and fixture setouts with a range (pan centreline, basin, mirror) | 10 mm of either end of the range | Pan centreline at the end of the allowed range |
| Stair risers and goings | 5 mm of a limit | Riser at the maximum |
| Stair 2R + G rule | 10 mm of either end of the range | 2R + G at the upper limit |
| Landing lengths and level areas at doors and ramps | 50 mm above the minimum | Landing drawn at the minimum length |
| Lift landing and car dimensions | 20 mm of the minimum | |
| Accessible car space and shared zone dimensions | 50 mm of the minimum | Shared zone at the minimum width |
| Travel distances and distances between exits | 0.5 m below the maximum | Travel distance 39.6 m where 40 m is allowed |

Notes
- A value exactly at the limit is always flagged.
- If the drawing gives no dimension and the value is measured from geometry,
  only flag it when the measurement basis is a confirmed scale (CLAUDE.md rule 3).
- The "Drawing shows" text gives the designed value, the limit and the margin
  left, e.g. "Ramp gradient noted 1:14; limit 1:14; no allowance for site
  variation".
