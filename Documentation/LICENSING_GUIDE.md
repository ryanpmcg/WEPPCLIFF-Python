# WEPPCLIFF 2.1 & Pro — Software Licensing Guide

*Plain-Language Explanation of Open-Source (AGPL-3.0) and Commercial Dual Licensing*

Copyright (c) 2020–2026 Models LLC. All rights reserved.

> **Disclaimer:** This guide explains the practical mechanics of WEPPCLIFF's dual-licensing model in plain language for informational purposes only. It is **not** formal legal advice and does not modify or supersede the governing license texts (`LICENSE` and `COMMERCIAL_LICENSE.md` in `WEPPCLIFF-Python`, [`LICENSE-COMMERCIAL.txt`](../LICENSE-COMMERCIAL.txt), or a signed Commercial License Agreement / WEPPCLIFF Pro EULA). Organizations with specific compliance questions should consult their own legal counsel. Standard published pricing is summarized in [`PRICING_ONE_PAGER.md`](PRICING_ONE_PAGER.md) ([PDF](WEPPCLIFF-Pro-Pricing-One-Pager.pdf)) and below; the executed Order Form governs specific commercial quantities and fees ([`ORDER_FORM_TEMPLATE.md`](ORDER_FORM_TEMPLATE.md)).

---

## 1. Overview: Open-Core Dual Licensing

The WEPPCLIFF ecosystem consists of two distinct software packages governed by complementary licenses:

1. **WEPPCLIFF 2.1 Core (`WEPPCLIFF-Python`)** is **dual-licensed**. Users may choose either:
   - the **Community Edition** under the **GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`)**, or
   - a **Commercial & Enterprise License** that waives AGPL-3.0 copyleft and network source-disclosure obligations.
2. **WEPPCLIFF Pro (`weppcliff-pro` — Pro, Pro+, and Pro HPC)** is **proprietary commercial software** published by **Models LLC** and governed exclusively by the WEPPCLIFF Pro Commercial End User License Agreement ([`LICENSE-COMMERCIAL.txt`](../LICENSE-COMMERCIAL.txt)). It is **not** released under AGPL-3.0. Running Pro features requires a paid annual **Machine License** (Section 6) or a manually issued evaluation license (Section 9).

| Capability / Requirement | WEPPCLIFF Core - Community | WEPPCLIFF Core - Commercial Waiver | WEPPCLIFF Pro / Pro+ / Pro HPC |
| --- | --- | --- | --- |
| **License Fee** | Free (no fee) | Paid AGPL-3.0 Waiver (from $4,995/yr) | Annual Machine License (Pro $595→$345; Pro+ $2,495→$1,995; Pro HPC from $9,995/yr). No public trial. |
| **Who May Use It** | Anyone complying with AGPL-3.0 | Licensed organizations | Licensed organizations (1 active machine/install per license, transferable anytime) |
| **Internal Consulting & Local Modeling** | Permitted without contacting Models LLC (no distribution or network exposure) | Permitted | Permitted on internal workstations, internal servers, VMs, and internal Docker nodes |
| **Closed-Source SaaS, Cloud API, or Web App** | **Not permitted** (AGPL-3.0 §13 requires releasing the entire combined application's source under AGPL-3.0) | **Permitted** (AGPL-3.0 copyleft waived) | **Not included** in a Machine License. Requires a separately quoted AGPL-3.0 / SaaS / OEM Waiver (Section 8) |
| **Closed-Source Desktop / OEM Redistribution** | **Not permitted** (entire combined product must be licensed under AGPL-3.0 with source) | **Permitted** (AGPL-3.0 copyleft waived) | **Not included** in a Machine License. Requires the same separately quoted waiver (Section 8) |
| **Open-Source SaaS or Distributed Product** | Permitted if the entire combined product is released under AGPL-3.0 with full source | Permitted | Not applicable (proprietary) |
| **Pro Automation, Regional Multicore & QA/QC Suite** | Not included | Optional add-on | **Included** per edition (Pro: single-station; Pro+: regional batch & multicore ≤32 cores; Pro HPC: >32 cores / clusters) |
| **Warranty, Indemnification & Priority Support** | None — provided strictly "AS IS" | Available by agreement | Base Machine Licenses exclude live support and SLAs (Section 7). Software is provided **AS IS** unless an executed Order Form expressly states otherwise. |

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

You **must** obtain a paid Commercial License from **Models LLC** if you want to do any of the following:

1. **Keep Your Code Proprietary in SaaS, Cloud, or Redistributed Products (AGPL-3.0 Waiver)**
   Embed, wrap, call as part of a combined service, or distribute WEPPCLIFF 2.1 Core inside a commercial web application, cloud API, SaaS platform, or closed-source desktop/OEM product **without** releasing your own source code under AGPL-3.0. A WEPPCLIFF Pro desktop/internal subscription does not include this waiver (Section 8).

2. **Install or Use WEPPCLIFF Pro (`weppcliff-pro`)**
   Access any component of the proprietary WEPPCLIFF Pro companion suite, including:
   - nearest-station discovery and automated multi-source meteorological data retrieval and harmonization (`weppcliff-pro stations` and `weppcliff-pro fetch` — IEM ASOS, NASA POWER, Open-Meteo, NOAA GHCNd, ORNL Daymet, PRISM, NLDAS-2),
   - multi-station IDW spatial donor gap-filling (`weppcliff-pro spatial-fill`),
   - preflight schema, unit, and quality auditing (`weppcliff-pro check`),
   - client-ready PDF and Microsoft Word (`.docx`) QA/QC verification reports with EI30/R-factor erosivity analysis and SHA-256 provenance audit trails (`weppcliff-pro report`),
   - model and OGC GIS bridges (`weppcliff-pro export` — RUSLE2, WEPPcloud, SWAT/SWAT+, HEC-HMS, GeoJSON, GeoPackage `.gpkg`, and Float32 GeoTIFF `.tif`),
   - the desktop graphical user interface (`weppcliff-pro gui`) and native QGIS / ArcGIS Pro toolboxes,
   - the Verification & Validation (V&V) Technical Reference PDF, and
   - signed standalone installers, air-gapped offline bundles, or commercial Docker images under the deployment mode specified on the Order Form (Section 9).

3. **Obtain a Support Pack, Commercial Warranties, or Indemnification**
   Receive optional technical support with a defined response-time SLA (Section 7), or negotiate custom commercial warranty or indemnification terms in an executed Order Form rather than accepting the software strictly **"AS IS"**.

---

## 4. Practical Scenarios: Which License Applies?

| Scenario | License Required | Why |
| --- | --- | --- |
| **University researcher or PhD student** running WEPPCLIFF Core for a thesis or journal paper | Community | Free for all compliant use; cite the WEPPCLIFF paper and follow AGPL-3.0 if redistributing modified code. |
| **Federal, state, or watershed agency** generating `.cli` files internally for watershed assessments | Community or Commercial | Free under AGPL-3.0 for internal use; Pro optional for automated fetching, QA/QC reports, and optional support packs. |
| **Engineering consulting firm** running WEPPCLIFF Core locally on staff laptops to prepare WEPP inputs for client projects | Community | Internal commercial use without software distribution or network exposure triggers no AGPL-3.0 disclosure. |
| **Engineering consulting firm** wanting automated ASOS/POWER/Open-Meteo/GHCNd/Daymet/PRISM/NLDAS-2 fetching, preflight checks, client-ready PDF/DOCX QA/QC reports, and SHA-256 provenance audit trails | Commercial Pro subscription | `weppcliff-pro` is proprietary commercial software and is not available under AGPL-3.0. Desktop/internal seats cover staff workstations and internal automation. |
| **Same firm** running those Pro jobs in internal Docker, or on air-gapped machines, for licensed named users | Commercial Pro subscription, offline `.lic` if air-gapped or Docker | Internal automation/Docker is included. Air-gapped and Docker deployments use a long-term signed `.lic` and do not require outbound network traffic (Section 9). |
| **AgTech or hydrology startup** integrating WEPPCLIFF Core into a closed-source paid web portal or cloud API | Commercial Core waiver | Network exposure triggers AGPL-3.0 §13; a Commercial License waives the requirement to open-source the SaaS platform. |
| **Startup or vendor** putting WEPPCLIFF Pro behind a customer-facing portal, hosted API, or OEM product | Commercial Pro seats **plus** a SaaS / OEM / AGPL-3.0 waiver | Desktop/internal seats do not cover customer-facing SaaS, web portals, or OEM redistribution (Section 8). |
| **Environmental software vendor** bundling WEPPCLIFF Core inside a proprietary desktop modeling suite | Commercial Core waiver | Redistribution of a combined proprietary product requires an AGPL-3.0 waiver. |
| **Open-source web platform** hosting WEPPCLIFF Core and publishing its entire platform codebase under AGPL-3.0 | Community | Fully compliant with AGPL-3.0 §13 network source-disclosure terms. |

---

## 5. Frequently Asked Questions

### Does modifying WEPPCLIFF Core internally require us to publish our patches?
No—**as long as the modified version stays strictly internal** and is neither distributed outside your organization nor exposed over a network to external users. The moment you distribute the modified software or make it accessible to external users over a network, AGPL-3.0 requires providing the complete corresponding source code of your modifications (and any combined work) under AGPL-3.0 unless you hold a Commercial License.

### Are WEPP `.cli` files generated by WEPPCLIFF Core subject to AGPL-3.0?
No. Climate output files (`.cli`, `.csv`, `.log`) produced by running WEPPCLIFF on meteorological observations are data outputs of the program, not derivative works of the software's source code. You may deliver generated `.cli` files to clients or submit them in regulatory modeling packages without licensing those data files under AGPL-3.0.

### Can an organization use WEPPCLIFF Core under AGPL-3.0 first and upgrade to a Commercial License or WEPPCLIFF Pro later?
Yes. Many consulting firms and engineering teams evaluate WEPPCLIFF 2.1 Core internally under AGPL-3.0 and later purchase WEPPCLIFF Pro (for automated fetching, QA/QC reporting, and provenance audit trails) or a Commercial License (before launching a hosted service or commercial product). Live support is a separate add-on (Section 7).

### Does a WEPPCLIFF Pro subscription include live technical support?
No. The base named-user seat is self-service. During the active term it includes software updates, security patches, weather-API connector maintenance, documentation, the V&V technical reference, and fixes for verified reproducible bugs. Live support, response-time SLAs, calls and screen-shares, custom data cleaning, modeling or calibration advice, regulatory defense, and custom feature work require an optional support pack or consulting (Section 7). A verified reproducible software bug does not consume support hours.

### Is there a free trial?
No public or self-service trial is offered, and unlicensed installations cannot run Pro features. Upon request to `ryanpmcgehee@gmail.com`, the author may manually issue a signed 14-day evaluation license (`tier: eval`), under which generated QA/QC reports display an `EVALUATION — NOT FOR COMMERCIAL USE` banner.

### Do desktop seats cover a customer web portal or OEM product?
No. Standard seats cover internal workstations, internal servers, and internal automation/Docker for licensed named users only. Customer-facing SaaS, web portals, hosted APIs, and OEM redistribution require a separately quoted waiver (Section 8).

### What engineering responsibilities apply regardless of license?
Under both AGPL-3.0 and commercial agreements, WEPPCLIFF formats, checks, and statistically imputes meteorological records for hydrologic and soil-erosion modeling. **All outputs, imputed rainfall sequences, storm erosivity metrics (EI30 / R-factor), and QA/QC reports must be independently reviewed and validated by a qualified engineer, hydrologist, or environmental scientist** prior to regulatory filing, engineering design, land management, or commercial reliance.

---

## 6. Annual Machine License Subscriptions (Pro, Pro+, and Pro HPC)

WEPPCLIFF Pro's base license is a **self-service annual Machine License**. One license authorizes **one (1) active installation** (workstation, internal server, VM, or internal Docker node) until deactivated or, for an offline `.lic` file, retired. Base licenses do not include live technical support. Fees are United States dollars.

Pricing is **all-units**: the rate for the organization's total active machine count applies to every license in that edition. **WEPPCLIFF Pro+** adds concurrent multi-station regional automation, watershed/AOI auto-discovery, regional GeoPackage/GeoTIFF surfaces, portfolio QA reports, and multicore parallel pipelines up to **32 CPU cores per licensed machine**. Existing Pro licenses may upgrade to Pro+ mid-term for the prorated difference.

| Total Machines | WEPPCLIFF Pro ($/machine-yr) | Pro Annual Total | WEPPCLIFF Pro+ ($/machine-yr, ≤32 cores) | Pro+ Annual Total |
| --- | ---: | ---: | ---: | ---: |
| 1 | $595 | $595 | **$2,495** | $2,495 |
| 2 | $495 | $990 | **$2,345** | $4,690 |
| 3 | $445 | $1,335 | **$2,245** | $6,735 |
| 4 | $415 | $1,660 | **$2,195** | $8,780 |
| 5 | $395 | $1,975 | **$2,145** | $10,725 |
| 6 | $380 | $2,280 | **$2,105** | $12,630 |
| 7 | $370 | $2,590 | **$2,075** | $14,525 |
| 8 | $360 | $2,880 | **$2,045** | $16,360 |
| 9 | $350 | $3,150 | **$2,015** | $18,135 |
| 10 or more | $345 | $3,450+ | **$1,995** | $19,950+ |

- **WEPPCLIFF Pro HPC (Starting at $9,995/year):** Custom quote for servers exceeding 32 CPU cores, multi-node / SLURM / Kubernetes HPC clusters, national/continental regional campaigns, and air-gapped cluster bundles.

**Example.** Four WEPPCLIFF Pro machines are $415/machine-year ($1,660/year). If a fifth machine is added with six months left in the term, that added license is billed at the 5-machine rate of $395, prorated to $197.50. At renewal, all five machines renew at $395/machine-year ($1,975/year).

### Included in each base Machine License (active subscription term only)

- Software updates and security patches
- Upstream weather-API connector maintenance for **ASOS, NASA POWER, Open-Meteo, GHCNd, Daymet, PRISM, and NLDAS-2**
- Documentation and the V&V technical reference
- Fixes for verified, reproducible software bugs reported during the term

### Explicitly excluded from the base seat

- Live technical support and response-time SLAs
- Live calls and screen-shares
- Custom input-data cleaning
- Hydrologic or erosion modeling or calibration advice
- Regulatory defense
- Custom feature work

Use [`ORDER_FORM_TEMPLATE.md`](ORDER_FORM_TEMPLATE.md) to record seat count, the unit price from this table, and the annual seat fee.

---

## 7. Optional Technical Support & Consulting Add-Ons

Support packs and consulting engagements are optional **organization-level** add-ons (not priced per seat). Unused Starter and Team support hours expire at the end of the annual subscription term and **do not roll over**. Time spent investigating or resolving a **verified, reproducible software defect does not consume support hours**. A support pack's response-time SLA is a reply-time commitment for requests submitted under that pack and does not alter the EULA's **"AS IS"** software warranty unless an executed Order Form expressly states otherwise.

| Add-on | Fee (USD) | What it includes | Response |
| --- | ---: | --- | --- |
| **Starter Support Pack** | $750/year | Up to 4 hours of email or video technical support | 2-business-day SLA |
| **Team Support Pack** | $2,000/year | Up to 10 hours of priority technical support, plus one 1-hour onboarding/GIS setup session | 1-business-day SLA |
| **Ad-hoc technical support / modeling & data consulting** | $250/hour (1-hour minimum) | Technical support, or modeling and data consulting, outside a pack | No SLA |
| **Prepaid 5-hour block** | $1,100 | Same ad-hoc work, prepaid | No SLA |
| **Prepaid 10-hour block** | $2,000 | Same ad-hoc work, prepaid | No SLA |

Hydrologic or erosion modeling advice, calibration help, and custom data cleaning are purchased as ad-hoc consulting or a prepaid block. Starter and Team packs are technical support for the software. The Team pack also includes the one-hour onboarding/GIS setup session.

---

## 8. Commercial SaaS / OEM / AGPL-3.0 Waiver

Standard desktop/internal seats cover:

- internal workstations and internal servers used by licensed named users, and
- internal automation, including internal Docker, for those same licensed users.

They do **not** cover:

- customer-facing SaaS, web portals, or hosted APIs, or
- OEM redistribution of WEPPCLIFF Pro or of a combined product.

They also do **not** waive AGPL-3.0 for WEPPCLIFF Core. Core remains dual-licensed: AGPL-3.0-or-later, or a commercial license when one is purchased.

A **Commercial SaaS / OEM / AGPL-3.0 Waiver** is quoted separately. Published quotes **start at $4,995/year** and depend on deployment scope (what is hosted or redistributed, and for whom). When the Order Form includes that waiver, the EULA grants the right to use and embed WEPPCLIFF Core without AGPL-3.0 source-disclosure obligations, only within the scope written on the Order Form.

An organization that publishes its entire combined Core service under AGPL-3.0 does not need a Core waiver for that AGPL release. That choice does not license WEPPCLIFF Pro. Pro stays proprietary.

---

## 9. Technical License Enforcement & Activation

Enforcement is **hybrid Ed25519 + Cloudflare**. Unlicensed installations cannot run Pro features. There is no public trial.

### Standard workstations (online activation key)

1. The organization receives a license key in the format `WPRO-XXXX-XXXX-XXXX-XXXX`.
2. Each authorized user activates their workstation via `weppcliff-pro activate <KEY>` or through the Desktop GUI (`License...` dialog).
3. Activation binds a **SHA-256 machine fingerprint** against the organization's purchased seat limit.
4. The workstation caches a cryptographically signed **30-day offline Ed25519 lease**.
5. Whenever the workstation is online, the lease **refreshes silently** through the Cloudflare-backed license service.
6. Running **`weppcliff-pro deactivate`** (or clicking **Deactivate Seat** in the GUI) releases that machine immediately so the seat can be transferred to another workstation.

The 30-day offline lease supports normal field and travel operation during an active subscription term; it does not extend license rights beyond the subscription expiration date.

### Air-gapped and Docker deployments (offline `.lic`)

Air-gapped workstations and internal Docker containers use a **long-term signed offline `.lic` file** requiring **zero outbound network traffic**. Configure the offline license using any of the following methods:

- run `weppcliff-pro install-license <path-to-license.lic>`,
- set the `WEPPCLIFF_PRO_LICENSE` environment variable to either the `.lic` file path or the inline JSON license envelope (convenient for Docker/Kubernetes secrets), or
- place the file directly at `%LOCALAPPDATA%\WEPPCLIFF-Pro\license.lic` (Windows) or `~/.config/weppcliff-pro/license.lic` (Linux / Docker).

To move an air-gapped or Docker seat to a replacement host, request a replacement `.lic` file and retire the prior copy so active installations remain within the purchased seat count. Internal Docker execution on behalf of licensed named users is covered by standard desktop/internal seats, whereas customer-facing SaaS or API exposure requires a Commercial SaaS / OEM / AGPL-3.0 Waiver (Section 8).

### Evaluation licenses

Evaluation licenses are issued **manually on request**. Each one is a signed **14-day** license with `tier: eval`. Reports from an evaluation copy are stamped with an **`EVALUATION`** banner. An evaluation license is not a subscription and does not include a support pack.

### Provenance attribution

The licensee organization name and the seat/tier attribution appear in the **GUI** and in the **provenance footers** of generated PDF and DOCX QA/QC reports. Evaluation copies show tier `eval`. Licensees may not remove that attribution. Organization name on the Order Form is the name used for that provenance unless the Order Form gives a different display name.

---

## 10. Governing License Files & Contact Information

- **WEPPCLIFF Pro EULA:** [`LICENSE-COMMERCIAL.txt`](../LICENSE-COMMERCIAL.txt)
- **Order Form template:** [`ORDER_FORM_TEMPLATE.md`](ORDER_FORM_TEMPLATE.md)
- **Community Edition Full Legal Text:** [`LICENSE`](https://github.com/ryanpmcg/WEPPCLIFF-Python/blob/v2.1/LICENSE) (`AGPL-3.0-or-later`)
- **Commercial Licensing Summary:** [`COMMERCIAL_LICENSE.md`](https://github.com/ryanpmcg/WEPPCLIFF-Python/blob/v2.1/COMMERCIAL_LICENSE.md)

For commercial quotes, AGPL-3.0 commercial waivers, named-user subscriptions, evaluation licenses, air-gapped `.lic` files, support packs, or OEM inquiries:

- **Licensor / Publisher:** Models LLC
- **Contact:** Ryan P. McGehee
- **Email:** `ryanpmcgehee@gmail.com`
