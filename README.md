# OpenFlow benchmark data

Versioned, checksum-verified lightweight reference matrices and provenance for OpenFlow. Raw FCS data must never be committed, uploaded, mirrored or redistributed through this repository or its Releases. Original FCS files are retrieved on demand directly from FlowRepository and cached locally by OpenFlow.

## AutoSpill reference matrices v1

Eight original FlowJo `.mtx` files (337,693 bytes total), preserved byte-for-byte from Mendeley Data V1, DOI https://doi.org/10.17632/mtdww9hd3m.1.

Attribution: Liston, Adrian; Roca, Carlos; Burton, Oliver; Whyte, Carly (2020), “AutoSpill: a method for calculating spillover coefficients in high-parameter flow cytometry”, Mendeley Data, V1. License: Creative Commons Attribution 4.0 International (https://creativecommons.org/licenses/by/4.0/). License evidence: https://api.datacite.org/dois/10.17632/mtdww9hd3m.1.

Publication: Roca et al. (2021), “AutoSpill is a principled framework that simplifies the analysis of multichromatic flow cytometry data”, Nature Communications, DOI https://doi.org/10.1038/s41467-021-23126-8.

`autospill_manifest.json` records original filenames, source download URLs, byte sizes and SHA-256 hashes. Each download matched Mendeley’s own hash and size. Files contain detector names, numeric spillover/spreading coefficients, matrix labels and software metadata; no patient/donor identifiers or contact/file-path metadata were found during review. Matrix display names are retained and are not used to infer dataset identity.

## Format and vendor catalogue

`catalog/sources.json` pins third-party test files by URL, byte size and checksum. Nothing in it is copied into this repository. Files download from their original host into `benchmark-cache/`, which Git ignores.

```sh
python tools/benchmark_data.py list --format xit
python tools/benchmark_data.py fetch --vendor miltenyi
python tools/benchmark_data.py fetch --all --open-only     # skips files over 50 MB, see --max-mb
python tools/benchmark_data.py acs <file.acs or dataset id>
```

| Format | What it is | Notes |
|---|---|---|
| `.fcs`, `.lmd`, `.001` | FCS 2.0, 3.0, 3.1 | Broad vendor range, plus malformed and edge-case files |
| `.acs` | ISAC archive (ZIP) | FlowJo, Cytobank, ISAC reference and Attune CytPix with images: see [docs/ACS_IMAGES.md](docs/ACS_IMAGES.md) |
| `.jo` | Legacy FlowJo Mac workspace, binary | `jo-flowjo-mac-with-fcs` is complete: its FCS files match by GUID |
| `.wsp`, `.wspt` | FlowJo 10 workspace, template | |
| `.xml` | FlowJo Mac 9 workspace, FACSDiva experiment, Gating-ML | |
| `.xit` | Beckman CytExpert experiment | .NET BinaryFormatter stream: parse it, never deserialize it |
| `.mqd` | Miltenyi MACSQuant native | Header is `MQD3.1`, not FCS |
| `.c6` | BD Accuri CFlow workspace | ZIP containing FCS |
| `.wtml`, `.expt`, `.ust` | Cytek SpectroFlo worksheet, experiment, settings | XML |
| `.ncf` | Agilent NovoExpress experiment | SQLite 3 database, 1.5 GB |
| `.nfa` | NanoFCM native | FCS-like keywords, `FNA1.1` signature |
| `.fey` | FCS Express layout | ZIP with encrypted entries: recognise it, do not expect to read it |
| `.mfl` | ModFit document | |
| `.rif`, `.cif`, `.daf` | Amnis ImageStream raw, compensated, analysis | |

### Very large single files

Each of these is one FCS file. `list --min-events 1000000` shows them. They exceed the default 50 MB limit, so pass `--max-mb`.

| Dataset | Events | Parameters | Size | Tests |
|---|---|---|---|---|
| `events-1m-gallios` | 1,500,000 | 12, integer | 72 MB | Everyday large file |
| `events-2m-cytoflex` | 1,860,736 | 14 | 104 MB | Same scale, float |
| `events-10m-canto` | 9,573,509 | 10 | 383 MB | Many events, few columns |
| `events-13m-lsrii` | 13,145,065 | 16 | 841 MB | Largest direct recording found |
| `events-20m-aurora` | 19,844,008 | 26 | 2.06 GB | Most events found (merged file) |
| `fcs-over-2gib-data` | 1,252,984 | 433 | 2.17 GB | Data past the signed 32-bit limit |
| `fcs-cytof-trailing-data` | 2,965,352 | 66 | 2.39 GB | 1.6 GB of undeclared data after the events |

```sh
python tools/benchmark_data.py fetch events-10m-canto --max-mb 400
```

In all but the first, the header's DATA offsets are 0, because the end offset does not fit its 8-digit field. Readers must use `$BEGINDATA` and `$ENDDATA`. Suggested measures: time to first plot, peak memory, gate update time, and whether event count and statistics stay exact when the display is downsampled.

Each entry has a `rights` value:

- `open-data-licence`: the depositor put CC BY 4.0, CC0 or a public domain mark on the data record itself. Figshare's API leaves some licences blank; for those, `licenceEvidence` links the DataCite record that states it. CC BY requires attribution. `--open-only` selects these.
- `repository-licence`: test files inside an open-source project. The project licence is the only statement, and it may not have been written with the data in mind. Use these for testing, and check before relying on them for anything else.

`cyt` is the instrument string read from the file itself. It can disagree with `instrument` where a source project labelled its files differently.

### Known gaps

- **Instruments not found on Zenodo or Figshare:** Sony SH800, Bigfoot, ZE5, Apogee, BD FACSDiscover. A sample of ZIPs in matching Zenodo records was checked too.
- **Formats not found:** `.xitc`, Kaluza `.analysis`, CytoSense `.cyz`, Luminex `.lxb`.
- **Not searched (attempted 2027-01-01):** FlowRepository was down, Dryad and OSF refused automated requests, and Harvard Dataverse rate-limited every query. FlowRepository FR-FCM-ZZZ4 is a vendor test set worth checking by hand in a browser.

## Missing original events

No raw MM1, MM2 or MM3 FCS files or control/gate annotations are included. FlowRepository TLS validation failed on 2026-10-19. MM1 (FR-FCM-Z2SS) supplies controls for MM2 (FR-FCM-Z2SW); MM3 (FR-FCM-Z2SJ) needs its own compatible controls. Raw FCS redistribution is prohibited by project policy, regardless of dataset licensing. Only scientific accession identifiers, source URLs, checksums, benchmark definitions, downloader/guard code, documentation and lightweight references belong here.

Published matrices support numerical checks; they do not substitute for biological recovery measurements. Source figure 6B/C describes the MM3 CD25/CD19 challenge, despite different internal matrix display names.

The runner and instructions live in https://github.com/matteobroketa/Dropplet (`tools/run_classical_workflow_benchmark.mjs`, `docs/COMPENSATION_BENCHMARK.md`).

## Raw-data guard

Install the local commit guard with `git config core.hooksPath .githooks`. CI runs `python tools/check_benchmark_data_policy.py --tracked --references-only`. Before any reference release upload, run `python tools/check_benchmark_data_policy.py --release-assets <prepared-reference-assets> --reference-manifest autospill_manifest.json`. Only the pinned reference ZIP, manifest and checksum list are permitted; FCS files, renamed FCS, other raw vendor formats (`.lmd`, `.mqd`, `.acs`, `.c6`, `.xit`, `.rif`, `.cif`, `.daf`, `.nfa`, `.ncf`) and any of these in nested archives are rejected. There is no raw-data release publisher or archive-preparation command. Do not bypass the guard with `--no-verify` or manually upload raw data through GitHub.
