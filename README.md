# OpenFlow benchmark data

Versioned, checksum-verified scientific inputs for OpenFlow. Large binaries belong in Release assets, never the application repository history.

## AutoSpill reference matrices v1

Eight original FlowJo `.mtx` files (337,693 bytes total), preserved byte-for-byte from Mendeley Data V1, DOI https://doi.org/10.17632/mtdww9hd3m.1.

Attribution: Liston, Adrian; Roca, Carlos; Burton, Oliver; Whyte, Carly (2020), “AutoSpill: a method for calculating spillover coefficients in high-parameter flow cytometry”, Mendeley Data, V1. License: Creative Commons Attribution 4.0 International (https://creativecommons.org/licenses/by/4.0/). License evidence: https://api.datacite.org/dois/10.17632/mtdww9hd3m.1.

Publication: Roca et al. (2021), “AutoSpill is a principled framework that simplifies the analysis of multichromatic flow cytometry data”, Nature Communications, DOI https://doi.org/10.1038/s41467-021-23126-8.

`autospill_manifest.json` records original filenames, source download URLs, byte sizes and SHA-256 hashes. Each download matched Mendeley’s own hash and size. Files contain detector names, numeric spillover/spreading coefficients, matrix labels and software metadata; no patient/donor identifiers or contact/file-path metadata were found during review. Matrix display names are retained and are not used to infer dataset identity.

## Missing original events

No raw MM1, MM2 or MM3 FCS files or control/gate annotations are included. FlowRepository TLS validation failed on 2026-10-19. MM1 (FR-FCM-Z2SS) supplies controls for MM2 (FR-FCM-Z2SW); MM3 (FR-FCM-Z2SJ) needs its own compatible controls. Dataset redistribution permissions remain unverified. Public availability of the paper does not establish an FCS redistribution license.

Published matrices support numerical checks; they do not substitute for biological recovery measurements. Source figure 6B/C describes the MM3 CD25/CD19 challenge, despite different internal matrix display names.

The runner and instructions live in https://github.com/matteobroketa/Dropplet (`tools/run_classical_workflow_benchmark.mjs`, `docs/COMPENSATION_BENCHMARK.md`).
