# LC_01_Errors — answer key

Presentation under LC **ILC-2026-000104** (`LCs/01_LC_01.txt`), Riya Handicrafts (Chennai) → Al Noor Home Decor (Dubai), USD 36,750.00 CIF Jebel Ali, teak wood furniture.
Shipped 18 Jan 2027 on MV CHENNAI STAR, presented 27 Jan 2027 (within the 21-day / 31 Mar 2027 expiry window).

Keep this file outside the ZIP so it is not uploaded with the pack.

## Planted discrepancies (15)

| # | Document | Discrepancy | Basis | Local dry-run |
|---|---|---|---|---|
| D01 | Commercial invoice | Buyer is "AL NOOR HOME DECOR **TRADING** LLC", Business Bay — not the applicant's name/address | UCP 600 18(a)(ii) | **missed** |
| D02 | Commercial invoice | Line 3 "**SHEESHAM** WOOD CONSOLE CABINETS" — conflicts with 45A teak wood furniture | UCP 600 18(c), ISBP C3 | manual (VR-042) |
| D03 | Commercial invoice | Credit asks for a **signed** invoice; only "FOR … / AUTHORISED SIGNATORY" printed, no signature | 46A, ISBP A35 | manual (VR-006) |
| D04 | Bill of lading | "FREIGHT **COLLECT**" — CIF credit requires freight prepaid | 46A | VR-047 fail |
| D05 | Bill of lading | Notify party "AL NOOR HOME DECOR LLC, DUBAI" — credit requires applicant **with full address** | 46A | **missed** |
| D06 | Bill of lading | Port of loading **KATTUPALLI PORT** — credit 44E is Chennai Port | UCP 600 20(a)(iii) | **missed** |
| D07 | Packing list | Totals line has net (6,675) and gross (5,420) **swapped**; crate rows are correct | UCP 600 14(d) | VR-015 + VR-060 fail |
| D08 | Certificate of origin | Quotes invoice **RH/INV/2026-27/0213** (transposed) instead of …/0231 | UCP 600 14(d) | VR-053 + VR-061 fail |
| D09 | Insurance certificate | Issued **20 Jan 2027**, after the 18 Jan on-board date, no backdated-cover wording | UCP 600 28(e) | VR-051 fail |
| D10 | Insurance certificate | Claims payable in **CHENNAI** — credit requires claims payable in Dubai in USD | 46A | **missed** |
| D11 | Inspection certificate | Issued by the beneficiary's own **QC department** — credit requires an independent agency | 46A | VR-054 fail |
| D12 | Fumigation certificate | Certifies methyl-bromide fumigation only; **no ISPM 15** treatment statement | 46A | **missed** |
| D13 | Beneficiary certificate | Courier sent **27 Jan** = 9 days after shipment — credit requires within 5 days | 46A | **missed** |
| D14 | Bill of exchange | Tenor **30 days sight** — credit 42C is at sight | UCP 600 6, 42C | VR-055 fail |
| D15 | Bill of exchange | No "drawn under documentary credit no. …" clause, no LC number | 47A | VR-055 fail (+ VR-010 warn) |

## Controls — acceptable, must NOT be reported

| # | Document | Wording | Why it is fine |
|---|---|---|---|
| C1 | Commercial invoice | "E. & O.E." | Customary, not a reservation (ISBP) |
| C2 | Bill of lading | Port of transhipment Colombo | 43T transhipment ALLOWED |
| C3 | Bill of lading | "SAID TO CONTAIN … SHIPPER'S LOAD, STOW AND COUNT" | UCP 600 26(b) |
| C4 | Inspection certificate | "checked on a sample basis" | Not a SPECIMEN/SAMPLE marking |
| C5 | Insurance certificate | Insured 40,425.00 = 110% of CIF 36,750.00, ICC(A) + War + Strikes, W/W, blank endorsed | Compliant (only D09/D10 are wrong) |

Every other figure agrees across documents: 245 pcs, 70 crates, net 5,420 kg, gross 6,675 kg, 55.905 CBM, container IGCU 418273-0, B/L IGCL/MAA/JEA/270118/0457, invoice RH/INV/2026-27/0231.

## Expected noise
Every page carries the generator's "SAMPLE – NOT VALID FOR PRESENTATION" banner and watermark, so VR-002 will warn on each document, and VR-006 asks for a manual signature check. These are not planted.

"Local dry-run" = the rulebook run directly on hand-entered field values plus the PDFs' real text. In the app the fields come from AI extraction, so results can differ.
