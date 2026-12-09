# LC_08_Errors - answer key

Credit: `01_LC_08.txt` (LC EGBKOLILC2600041). Keep this file out of the upload.

## Planted discrepancies

| # | Document | Discrepancy | Basis |
|---|---|---|---|
| D01 | Bill of lading | Shipped on board 05 Feb 2027 - outside the shipment period 10 Jan to 31 Jan 2027 (44D); all other documents follow that date | 44D, UCP 600 14(c) |
| D02 | Commercial invoice | Quantity 10,284.350 MT (digits transposed) - the credit requires the invoice to be based on the B/L quantity 10,248.350 MT | 46A, UCP 600 14(d) |
| D03 | Commercial invoice | Issued by ARABIAN GULF COMMODITIES TRADING LLC (a sister company), not the beneficiary - 47A excludes third-party invoices | UCP 600 18(a)(i), 47A |
| D04 | Bill of lading | Marked 'FREIGHT PREPAID' - the credit requires 'FREIGHT PAYABLE AS PER CHARTER PARTY' | 46A |
| D05 | Bill of lading | Consigned to order of Eastern Gateway Bank Limited, MUMBAI - the credit requires to order of Eastern Gateway Bank Limited, KOLKATA | 46A |
| D06 | Bill of lading | Clause 'CARGO WET BEFORE SHIPMENT, PARTLY CAKED' - a defective-condition clause makes the B/L unclean | UCP 600 27 |
| D07 | Certificate of quality | Purity 99.30 PCT - below the 99.5 PCT minimum the certificate must confirm (45A) | 46A, 45A |
| D08 | Certificate of weight | Draft survey performed at the DISCHARGE port (Paradip) - the credit requires the certificate issued at the port of loading | 46A |
| D09 | Certificate of origin | Ordinary non-preferential certificate of origin from the chamber - not the India-UAE CEPA certificate the credit requires | 46A |
| D10 | Beneficiary's certificate | Confirms vessel name, B/L quantity and date only - omits the estimated time of arrival that 46A requires to be advised | 46A |

## Controls - acceptable, must NOT be reported

| # | Document | What | Why it is fine |
|---|---|---|---|
| C1 | Commercial invoice | Quantity 10,248.350 MT, amount USD 1,690,977.75 | Within the 10 PCT tolerance (39A) |
| C2 | Bill of lading | Charter party bill of lading signed by the master | 47A accepts charter party B/Ls; UCP 600 22 |
| C3 | Certificates of quality and weight | Issued by an independent surveyor, not the beneficiary | Required by 46A; 47A accepts third-party documents |
