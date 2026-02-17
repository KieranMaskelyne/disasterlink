# DisasterLink SMS Protocol v0.1

## Request Format (User → Host)
Compact text fitting in a single SMS (≤160 chars):

```
DL1|<lat>,<lng>|<lang>|<disaster_type>|<urgency>
```

Fields:
- `DL1` — protocol version identifier
- `lat,lng` — GPS coordinates (decimal degrees, 4dp precision)
- `lang` — ISO 639-1 language code (e.g., `en`, `es`, `zh`)
- `disaster_type` — one of: `EQ` (earthquake), `FL` (flood), `CY` (cyclone), `WF` (wildfire), `TS` (tsunami), `GN` (general/unknown)
- `urgency` — `1` (info only), `2` (need guidance), `3` (immediate danger)

Example: `DL1|-27.4698,153.0251|en|FL|2`

## Response Format (Host → User)
Multi-part SMS using concatenation marker. Each part ≤160 chars.

```
DL1R|<part>/<total>|<severity>|<content>
```

Fields:
- `DL1R` — response protocol identifier
- `part/total` — message part numbering (e.g., `1/3`)
- `severity` — `G` (green/safe), `Y` (yellow/caution), `R` (red/danger), `B` (black/extreme)
- `content` — compressed advisory text

Example:
```
DL1R|1/2|Y|FLOOD WARNING: Brisbane River rising. Peak expected 6hrs. Your area: moderate risk. Move to higher ground if water approaches.
DL1R|2/2|Y|SHELTERS: RNA Showgrounds (2.1km NW), Kelvin Grove (3.4km W). Avoid low crossings. Boil water advisory active. Next update: 2hrs.
```
