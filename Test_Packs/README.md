# Test packs - LC_06 to LC_10

Each credit has two ZIPs, built from the MT700 in `LCs/01_LC_XX.txt`:

| ZIP | What it is |
|---|---|
| `LC_XX.zip` | Error-free presentation: every document the credit's 46A asks for, all data consistent |
| `LC_XX_Errors.zip` | The same presentation with realistic discrepancies planted (see `LC_XX_Errors_Answer_Key.md`) |

Upload the ZIPs only, not the answer keys. Every PDF differs at byte level from its twin in the other pack, so VR-005 does not
report the PDFs as re-used files. The MT700 `.txt` *is* identical in both packs, so whichever pack you upload second gets a
VR-005 "already uploaded" warning on the credit (LC_06's `.txt` is also in your earlier LC_06 packs). To avoid this,
delete the earlier pack first.

Documents carry no SAMPLE/SPECIMEN marking (only a small footer saying the entities are fictional), so VR-002 should stay quiet.

## Local dry run (rulebook, before upload)

The rulebook was run on each pack using the values printed on the documents plus their real text layer. LC_06 clean
was also run through the real pipeline (Gemini extraction) and verified fully. In the app the AI extracts the fields,
so results can differ slightly.

### Error-free packs
| Pack | Result | Notes |
|---|---|---|
| LC_06 | all verified | - |
| LC_07 | all verified | - |
| LC_08 | all verified | Charter-party B/L, combined quality + weight certificate item (fixed in VR-047 / VR-056) |
| LC_09 | all verified | Multimodal transport document, 44A -> 44B insurance route, units vs sets (fixed in VR-056 / VR-067 / VR-068) |
| LC_10 | all verified | - |

LC_08 and LC_10 have shipment windows that start after today (44D), so their documents are dated in the future;
expect VR-009 info notes ("after today - accepted in training mode").

### Error packs - planted vs flagged (rulebook 2026.12-v3)
52 of the 56 planted discrepancies are flagged as failures, 1 is raised as a manual check, 3 are missed.

| Pack | Flagged | Manual check | Missed |
|---|---|---|---|
| LC_06 (14) | D01-D05, D07-D14 | - | D06 container rows add to 502 bundles (table arithmetic) |
| LC_07 (13) | D01-D07, D09, D10 (minor), D11-D13 | - | D08 MFI 18.4 vs nominal 12 (credit states no tolerance) |
| LC_08 (10) | D01, D02, D04-D10 | D03 invoice by a sister company - the credit is transferable, so the examiner must confirm whether it was transferred (UCP 600 38) | - |
| LC_09 (10) | D01-D08, D10 | - | D09 unit 2 tested at 462 m3/day vs rated 500 (certificate says "achieved") |
| LC_10 (9) | D01-D09 | - | - |

The three misses need reading a table's figures against each other or against a nominal rating; they are left to the
examiner.

## Gemini quota
The configured `gemini-3.6-flash` key is on the free tier and returned `429 RESOURCE_EXHAUSTED` ("free_tier_requests,
limit: 20"). Each document costs about two calls (classify + extract), so one pack needs about 12-18 calls. Expect to get
through roughly one pack per quota window unless the key is upgraded.
