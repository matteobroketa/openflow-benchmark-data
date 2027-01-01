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
| `.wsp`, `.wspt` | FlowJo 10 workspace, template | |
| `.xml` | FlowJo Mac 9 workspace, FACSDiva experiment, Gating-ML | |
| `.xit` | Beckman CytExpert experiment | .NET BinaryFormatter stream: parse it, never deserialize it |
| `.mqd` | Miltenyi MACSQuant native | Header is `MQD3.1`, not FCS |
| `.c6` | BD Accuri CFlow workspace | ZIP containing FCS |
| `.wtml` | Cytek SpectroFlo worksheet | |
| `.rif`, `.cif`, `.daf` | Amnis ImageStream raw, compensated, analysis | |

Each entry has a `rights` value:

- `open-data-licence`: the depositor put CC BY 4.0 or CC0 on the data record itself. CC BY requires attribution. `--open-only` selects these.
- `repository-licence`: test files inside an open-source project. The project licence is the only statement, and it may not have been written with the data in mind. Use these for testing, and check before relying on them for anything else.

`cyt` is the instrument string read from the file itself. It can disagree with `instrument` where a source project labelled its files differently.

### Known gaps

- **`.jo` (legacy FlowJo Mac):** no openly licensed file found. `workspace-flowjo-mac-xml` is a FlowJo 9.5.2 workspace saved as XML, the closest substitute.
- **Not found on Zenodo by instrument name:** Sony ID7000 and SH800, Bigfoot, ZE5, Apogee, NanoFCM. BD FACSDiscover has a name match but no confirmed file.
- **Also not found:** `.xitc`, Kaluza `.analysis`, FCS Express `.fey`.
- **Not searched:** FlowRepository, Dryad, Figshare, OSF, Dataverse and Cytobank were unreachable from the environment used for this survey (2027-01-01). FlowRepository FR-FCM-ZZZ4 is a vendor test set worth checking next.

## Missing original events

No raw MM1, MM2 or MM3 FCS files or control/gate annotations are included. FlowRepository TLS validation failed on 2026-10-19. MM1 (FR-FCM-Z2SS) supplies controls for MM2 (FR-FCM-Z2SW); MM3 (FR-FCM-Z2SJ) needs its own compatible controls. Raw FCS redistribution is prohibited by project policy, regardless of dataset licensing. Only scientific accession identifiers, source URLs, checksums, benchmark definitions, downloader/guard code, documentation and lightweight references belong here.

Published matrices support numerical checks; they do not substitute for biological recovery measurements. Source figure 6B/C describes the MM3 CD25/CD19 challenge, despite different internal matrix display names.

The runner and instructions live in https://github.com/matteobroketa/Dropplet (`tools/run_classical_workflow_benchmark.mjs`, `docs/COMPENSATION_BENCHMARK.md`).

## Raw-data guard

Install the local commit guard with `git config core.hooksPath .githooks`. CI runs `python tools/check_benchmark_data_policy.py --tracked --references-only`. Before any reference release upload, run `python tools/check_benchmark_data_policy.py --release-assets <prepared-reference-assets> --reference-manifest autospill_manifest.json`. Only the pinned reference ZIP, manifest and checksum list are permitted; FCS files, renamed FCS, other raw vendor formats (`.lmd`, `.mqd`, `.acs`, `.c6`, `.xit`, `.rif`, `.cif`, `.daf`) and any of these in nested archives are rejected. There is no raw-data release publisher or archive-preparation command. Do not bypass the guard with `--no-verify` or manually upload raw data through GitHub.
