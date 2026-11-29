# Construction tolerance margins

Status **No construction tolerance**: the drawing meets the requirement, but the
designed value sits so close to the limit that normal site variation could make
the built work non-compliant. ADCO wants these flagged early so the design
can be adjusted while it is cheap to do so.

Flag an item when the designed value (printed dimension first, otherwise
confirmed-scale geometry) is compliant but inside the margin below. The limit
itself always comes from the standard, quoted word for word in the register.
The margins are ADCO's own site allowances, not code requirements.

> **Confirmed by ADCO 30/11/26** (the more generous option: twice the first draft
> for dimensions, 15% for gradients). Edit this table to change what gets
> flagged; the review reads it each time.

| Element | Flag when the design is within | Example |
|---|---|---|
| Ramp, walkway and kerb ramp gradients | 15% of the limiting ratio (1:14 limit: designs from 1:14 to 1:16.1; 1:20 limit: 1:20 to 1:23) | Ramp drawn at 1:15 |
| Crossfall on accessible paths | 15% of the limiting ratio (1:40 limit: 1:40 to 1:46) | Path crossfall 1:42 |
| Clear widths (doors, corridors, paths of travel, ramps, stairs) | 40 mm above the minimum | Door clear opening 880 mm where 850 mm is required |
| Circulation spaces (doors, sanitary, turning, passing spaces) | 50 mm of the minimum, either direction | Circulation space 30 mm over the minimum |
| Heights with a permitted range (grabrails, handrails, switches, controls, basins, benches) | 20 mm of either end of the range | Grabrail 15 mm below the top of the allowed range |
| Pan and fixture setouts with a range (pan centreline, basin, mirror) | 20 mm of either end of the range | Pan centreline 10 mm inside the allowed range |
| Stair risers and goings | 10 mm of a limit | Riser 5 mm under the maximum |
| Stair 2R + G rule | 20 mm of either end of the range | 2R + G 15 mm under the upper limit |
| Landing lengths and level areas at doors and ramps | 100 mm above the minimum | Landing 50 mm over the minimum length |
| Lift landing and car dimensions | 40 mm of the minimum | |
| Accessible car space and shared zone dimensions | 100 mm of the minimum | Shared zone 60 mm over the minimum width |
| Travel distances and distances between exits | 1.0 m below the maximum | Travel distance 39.2 m where 40 m is allowed |

Gradient rule in numbers: with a limit of 1:L, flag any design of 1:N where
N is less than or equal to 1.15 x L.

Notes
- A value exactly at the limit is always flagged.
- If the drawing gives no dimension and the value is measured from geometry,
  only flag it when the measurement basis is a confirmed scale (CLAUDE.md rule 3).
- The "Drawing shows" text gives the designed value, the limit and the margin
  left, e.g. "Ramp gradient noted 1:14; limit 1:14; no allowance for site
  variation".
