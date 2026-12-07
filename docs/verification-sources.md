# External verification sources (responsible institutions & APIs)

The rulebook (`docs/rulebook.md`) proves a document is **internally consistent and consistent with the deal**. It
cannot prove the document is **genuine**: a well-made forgery can agree with itself. Genuineness is confirmed with
the institution that issued the document, or with independent data about the shipment.

These sources are what the *Check manually* items on each document point to. Before integrating any of them, confirm
current availability, pricing, terms of use and **data-sharing approval** (sending party names, B/L or container
numbers to a third party is an outsourcing / data-protection decision for the bank).

## Priority order (most fraud caught per integration)

| # | What it proves | Source (responsible institution) | Access | Notes |
|---|---|---|---|---|
| 1 | **B/L and container really exist; shipment happened** | The **carrier** (shipping line) track & trace. Most large carriers implement the **DCSA Track & Trace** API standard | Carrier API keys (per carrier) | Fake B/Ls are the most common LC fraud. Look up by B/L or booking number and container; compare vessel, ports, on-board date. |
| 2 | **Vessel exists and sailed that route on that date** | **IMO GISIS** (ship particulars by IMO number); AIS position-history providers (e.g. MarineTraffic, Spire Maritime, Lloyd's List Intelligence, Windward) | GISIS: free registration. AIS: commercial API | Catches phantom voyages, AIS gaps / dark activity and ship-to-ship transfers (sanctions evasion). |
| 3 | **Electronic B/L is authentic** | eBL platform the carrier uses (e.g. WAVE BL, essDOCS, Bolero, CargoX, IQAX) | Platform membership / API | For eBLs, the platform's title registry is the source of truth, not the PDF. |
| 4 | **Parties are real legal entities** | **GLEIF** (Legal Entity Identifier register) | Free public REST API, no key | Name, address and registration authority for entities that have an LEI. |
| 5 | **Indian exporter is registered** | **DGFT** (IEC lookup); **GSTN** (GSTIN status); **MCA** (company master data) | DGFT / GST public search portals; API access via GST Suvidha Providers or licensed data vendors | Applies to the beneficiary in your sample pack (Chennai). |
| 6 | **UAE applicant's licence is valid** | Licensing authority, e.g. **Dubai Department of Economy & Tourism** (business licence enquiry); other emirates' economic departments | Public portals; API by agreement | Match licence number, trade name, activities and expiry with the trade licence uploaded. |
| 7 | **Import permit is genuine** | Issuing trade / customs authority (e.g. **Dubai Trade** / customs e-services) | Portal; API by agreement | Confirm permit number, validity, importer and HS codes. |
| 8 | **Certificate of origin is registered** | The **issuing chamber of commerce** e-CO verification (certificate number or QR); for Indian preferential COs, the **DGFT e-CoO** platform | Public verification pages | Many chambers print a QR code that links to the registered copy - compare it field by field. |
| 9 | **Insurance cover exists** | The **insurer** (certificate verification desk / portal); insurer licence: **IRDAI** list (India) | Phone / portal; some insurers offer APIs | Confirm certificate number, sum insured, voyage and that it is not cancelled. |
| 10 | **Inspection certificate is genuine** | The **inspection company** (e.g. SGS, Bureau Veritas, Intertek certificate verification) | Online verification portals | Confirm certificate number, date, quantities and result. |
| 11 | **Banks named are real (BIC)** | **SWIFT SwiftRef** (BIC directory) | Licensed API | Validates issuing / advising bank BICs printed on documents. |
| 12 | **Sanctions & PEP** | Official lists: **OFAC SDN**, **UN Security Council** consolidated list, **EU** financial sanctions, **UK OFSI**, **India MHA**; or an aggregator such as **OpenSanctions** | Official lists: free downloads. OpenSanctions: API, commercial licence for business use | Already wired: set `SANCTIONS_LIST_PATH`; rule VR-063 screens every party, vessel and port. |
| 13 | **Trade-fraud intelligence** | **ICC International Maritime Bureau (IMB)** - document and vessel verification service for members | Membership | Useful for high-value or high-risk deals. |
| 14 | **Price plausibility (TBML)** | **UN Comtrade** trade statistics; internal historical price data | Free / premium API | Flags over- or under-invoicing per HS code. |

## Already built in (no external call needed)

- ISO 6346 container check digit (VR-061) - made-up container numbers usually fail it.
- PDF tamper signals (VR-003): incremental saves, modification after creation.
- Duplicate / re-used documents across packs (VR-005).
- Sanctions screening against a configurable list (VR-063).

## How a connector plugs in (next step)

Each source becomes a connector with one method, `verify(document) -> list[result]`, that returns the same
pass / fail / warn / manual results as the rulebook, so the dashboard shows them in the same place. Connectors
run only when enabled and configured (API key + approved data sharing), log every call, and send only the minimum
data (e.g. a container number, never the whole document).
