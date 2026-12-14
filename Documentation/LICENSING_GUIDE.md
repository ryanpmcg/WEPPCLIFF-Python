# WEPPCLIFF 2.1 & Pro — Software Licensing Guide

*Plain-Language Explanation of Open-Source (AGPL-3.0) and Commercial Dual Licensing*

Copyright (c) 2020–2026 Ryan P. McGehee. All rights reserved.

> **Disclaimer:** This guide explains the practical mechanics of WEPPCLIFF's dual-licensing model in plain language for informational purposes only. It is **not** formal legal advice and does not modify or supersede the governing license texts ([`LICENSE`](../LICENSE), [`COMMERCIAL_LICENSE.md`](../COMMERCIAL_LICENSE.md), or a signed Commercial License Agreement / WEPPCLIFF Pro EULA). Organizations with specific compliance questions should consult their own legal counsel.

---

## 1. Overview: Open-Core Dual Licensing

The WEPPCLIFF ecosystem consists of two distinct software packages governed by complementary licenses:

1. **WEPPCLIFF 2.1 Core (`WEPPCLIFF-Python`)** is **dual-licensed**. Users may choose either:
   - the **Community Edition** under the **GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`)**, or
   - a **Commercial & Enterprise License** that waives AGPL-3.0 copyleft and network source-disclosure obligations.
2. **WEPPCLIFF Pro (`weppcliff-pro`)** is **proprietary commercial software** governed exclusively by the WEPPCLIFF Pro Commercial End User License Agreement (`LICENSE-COMMERCIAL.txt`). It is **not** released under AGPL-3.0 and requires a valid commercial license for any installation or use.

| Capability / Requirement | Core — Community Edition (`AGPL-3.0-or-later`) | Core — Commercial License | WEPPCLIFF Pro (`weppcliff-pro`) |
| --- | --- | --- | --- |
| **License Fee** | Free (no fee) | Paid Commercial Agreement | Paid Commercial Agreement |
| **Who May Use It** | Anyone (academic, government, non-profit, or commercial) complying with AGPL-3.0 | Licensed organizations and authorized users | Licensed organizations and authorized seats/servers |
| **Internal Consulting & Local Modeling** | Permitted without contacting the author (no distribution or network exposure) | Permitted (includes commercial terms/support) | Permitted under active Pro license |
| **Closed-Source SaaS, Cloud API, or Web App** | **Not permitted** (AGPL-3.0 §13 requires releasing the entire combined application's source under AGPL-3.0) | **Permitted** (AGPL-3.0 copyleft waived) | Available via Enterprise / OEM addendum |
| **Closed-Source Desktop / OEM Redistribution** | **Not permitted** (entire combined product must be licensed under AGPL-3.0 with source) | **Permitted** (AGPL-3.0 copyleft waived) | Available via OEM addendum |
| **Open-Source SaaS or Distributed Product** | Permitted if the entire combined product is released under AGPL-3.0 with full source | Permitted | Not applicable (proprietary) |
| **Pro Automation & QA/QC Suite** (`check`, `fetch`, `report`, GUI, DOCX/PDF/ZIP reports, SHA-256 manifests) | Not included | Optional add-on | **Included** |
| **Warranty, Indemnification & Priority Support** | None — provided strictly "AS IS" | Available by agreement | Available by agreement |

---

## 2. Can Commercial Users Download and Use WEPPCLIFF 2.1 Core Without Contacting the Author?

**Yes.** Because WEPPCLIFF 2.1 Core is offered under the OSI-approved `AGPL-3.0-or-later` license, commercial use is explicitly permitted under open-source licensing law—**provided the user strictly complies with every term of the AGPL-3.0 license**.

An open-source license such as AGPL-3.0 does not restrict *who* may run the software or *why* they run it (including for-profit work). Instead, AGPL-3.0 governs *how* the software is modified, redistributed, or exposed to users over a computer network.

### Three Ways Commercial Users Can Legally Use Core Without a Paid License

1. **Internal Consulting and Modeling (No Distribution, No Network Service)**
   An engineering consultancy, agribusiness, or environmental firm may download WEPPCLIFF 2.1 Core, install it on its own internal workstations or private internal servers, and run it internally to generate WEPP `.cli` or `.csv` climate input files for paying clients—without contacting the author or sharing internal scripts. Because the firm is neither distributing WEPPCLIFF software to third parties nor exposing a WEPPCLIFF-powered service to external users over a network, AGPL-3.0 triggers no source-code disclosure obligations. Standard climate data files produced by running the tool (`.cli`, `.csv`, `.log`) remain the user's data outputs, not derivative source code.

2. **Commercial SaaS, Cloud APIs, or Hosted Web Platforms (Full AGPL-3.0 Disclosure)**
   A company may build a paid web application, cloud platform, or hosted API around WEPPCLIFF 2.1 Core without paying a license fee **if and only if** it complies fully with AGPL-3.0 Section 13: it must offer the complete corresponding source code of the entire combined application—including any proprietary wrappers, orchestration code, backend services, and web interfaces that form a combined work—freely under AGPL-3.0 to every user who interacts with the service over a network.

3. **Commercial Software Distribution / Bundling (Full AGPL-3.0 Disclosure)**
   A software vendor may bundle WEPPCLIFF 2.1 Core inside a paid desktop installer or commercial software package without contacting the author **if and only if** it licenses the entire combined software product under AGPL-3.0 and provides complete corresponding source code and license notices to all recipients.

---

## 3. When You Must Contact the Author for a Commercial License

You **must** obtain a paid Commercial License from Ryan P. McGehee if you want to do any of the following:

1. **Keep Your Code Proprietary in SaaS, Cloud, or Redistributed Products (AGPL-3.0 Waiver)**
   Embed, wrap, call as part of a combined service, or distribute WEPPCLIFF 2.1 Core inside a commercial web application, cloud API, SaaS platform, or closed-source desktop/OEM product **without** releasing your own source code under AGPL-3.0.

2. **Install or Use WEPPCLIFF Pro (`weppcliff-pro`)**
   Access any component of the proprietary WEPPCLIFF Pro companion suite, including:
   - automated multi-source meteorological data retrieval and harmonization (`weppcliff-pro fetch` — NOAA NCEI, IEM ASOS, NASA POWER, Open-Meteo),
   - preflight schema, unit, and quality auditing (`weppcliff-pro check`),
   - client-ready PDF, Word (`.docx`), and ZIP QA/QC packages with EI30/R-factor erosivity analysis and SHA-256 provenance manifests (`weppcliff-pro report`),
   - the desktop graphical user interface (`weppcliff-pro gui`),
   - the Verification & Validation (V&V) Technical Reference PDF, and
   - signed standalone installers, air-gapped offline bundles, or commercial Docker images.

3. **Obtain Commercial Warranties, Indemnification, or Priority Engineering Support**
   Receive a formal vendor agreement, defined SLA/priority support, warranty terms, or indemnification rather than accepting the Community Edition strictly **"AS IS"** without warranty.

---

## 4. Practical Scenarios: Which License Applies?

| Scenario | License Required | Why |
| --- | --- | --- |
| **University researcher or PhD student** running WEPPCLIFF Core for a thesis or journal paper | Community Edition (`AGPL-3.0`) | Free for all compliant use; cite the WEPPCLIFF paper and follow AGPL-3.0 if redistributing modified code. |
| **Federal, state, or watershed agency** generating `.cli` files internally for watershed assessments | Community Edition (`AGPL-3.0`) or Commercial/Pro | Free under AGPL-3.0 for internal use; Pro optional for automated fetching, QA/QC reports, and support. |
| **Engineering consulting firm** running WEPPCLIFF Core locally on staff laptops to prepare WEPP inputs for client projects | Community Edition (`AGPL-3.0`) | Internal commercial use without software distribution or network exposure triggers no AGPL-3.0 disclosure. |
| **Engineering consulting firm** wanting automated NOAA/ASOS/POWER fetching, preflight checks, client-ready PDF/DOCX QA/QC reports, and SHA-256 provenance audit trails | **WEPPCLIFF Pro License** | `weppcliff-pro` is proprietary commercial software and is not available under AGPL-3.0. |
| **AgTech or hydrology startup** integrating WEPPCLIFF Core into a closed-source paid web portal or cloud API | **Commercial License** (AGPL-3.0 Waiver) | Network exposure triggers AGPL-3.0 §13; a Commercial License waives the requirement to open-source the SaaS platform. |
| **Environmental software vendor** bundling WEPPCLIFF Core inside a proprietary desktop modeling suite | **Commercial / OEM License** | Redistribution of a combined proprietary product requires an AGPL-3.0 waiver. |
| **Open-source web platform** hosting WEPPCLIFF Core and publishing its entire platform codebase under AGPL-3.0 | Community Edition (`AGPL-3.0`) | Fully compliant with AGPL-3.0 §13 network source-disclosure terms. |

---

## 5. Frequently Asked Questions

### Does modifying WEPPCLIFF Core internally require us to publish our patches?
No—**as long as the modified version stays strictly internal** and is neither distributed outside your organization nor exposed over a network to external users. The moment you distribute the modified software or make it accessible to external users over a network, AGPL-3.0 requires providing the complete corresponding source code of your modifications (and any combined work) under AGPL-3.0 unless you hold a Commercial License.

### Are WEPP `.cli` files generated by WEPPCLIFF Core subject to AGPL-3.0?
No. Climate output files (`.cli`, `.csv`, `.log`) produced by running WEPPCLIFF on meteorological observations are data outputs of the program, not derivative works of the software's source code. You may deliver generated `.cli` files to clients or submit them in regulatory modeling packages without licensing those data files under AGPL-3.0.

### Can an organization use WEPPCLIFF Core under AGPL-3.0 first and upgrade to a Commercial License or WEPPCLIFF Pro later?
Yes. Many consulting firms and engineering teams evaluate WEPPCLIFF 2.1 Core internally under AGPL-3.0 and later purchase WEPPCLIFF Pro (for automated fetching, QA/QC reporting, provenance audit trails, and support) or a Commercial License (before launching a hosted service or commercial product).

### What engineering responsibilities apply regardless of license?
Under both AGPL-3.0 and commercial agreements, WEPPCLIFF formats, checks, and statistically imputes meteorological records for hydrologic and soil-erosion modeling. **All outputs, imputed rainfall sequences, storm erosivity metrics (EI30 / R-factor), and QA/QC reports must be independently reviewed and validated by a qualified engineer, hydrologist, or environmental scientist** prior to regulatory filing, engineering design, land management, or commercial reliance.

---

## 6. Governing License Files & Contact Information

- **Community Edition Full Legal Text:** [`LICENSE`](../LICENSE) (`AGPL-3.0-or-later`)
- **Commercial Licensing Summary:** [`COMMERCIAL_LICENSE.md`](../COMMERCIAL_LICENSE.md)
- **WEPPCLIFF Pro EULA:** `LICENSE-COMMERCIAL.txt` (distributed with `WEPPCLIFF-Pro`)

For commercial quotes, AGPL-3.0 commercial waivers, site/OEM licensing, WEPPCLIFF Pro access, or enterprise support agreements:

- **Contact:** Ryan P. McGehee
- **Email:** `ryanpmcgehee@gmail.com`
