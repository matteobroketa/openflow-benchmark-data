# ACS files that contain images

An `.acs` file is a ZIP with a table of contents (`ToC.xml`). In the files surveyed here it comes in two very different shapes:

| | Analysis archive | Imaging archive |
|---|---|---|
| Written by | FlowJo, Cytobank | Attune CytPix |
| Contents | FCS + one or more workspaces | One FCS + one TIFF per imaged event + masks |
| Size seen | 4 MB to 1.8 GB, 4 to 134 members | 0.8 to 1.1 GB, 7,000 to 10,000 images |
| Workspace | Yes (up to 64 in one file) | None |

## How an image maps to an event

Checked on all four imaging archives in Zenodo record [12734667](https://zenodo.org/records/12734667) (35,018 images):

- `N.tif` is the event whose `Event` parameter equals `N`. In these files that is row `N` counted from 1, so row `N - 1` in a zero-based array.
- The set of TIFF numbers equals the set of events with `ImageFlag = 1`, with no exceptions.
- Images are uncompressed 200 x 200, 16-bit greyscale. The six viewed peaked at or below 1023, so stretch the contrast for display.
- `<GUID>_masks.zip`, nested inside the ACS, holds `N.json` with the segmentation. `pixelIndexes.indexes` are flat indexes into the image: `row * 200 + column`.
- The FCS also carries per-image measurements (area, circularity, intensity and so on).

Most events have no image (7,277 of 21,395 in the catalogued file). That is normal, not missing data.

## Recommended handling in OpenFlow

1. Open the ZIP directory first and classify members. Do not extract everything.
2. Load the FCS normally. Treat images as an optional layer on top of it.
3. Link by the `Event` value, never by archive order or position in a filtered table. Gating and downsampling reorder rows.
4. Only link when the image numbers equal the flagged events of exactly one FCS. Otherwise show the pictures as unlinked attachments. A wrong picture on a dot is worse than none.
5. Decode on demand: selected event, or a small gallery sampled from the current gate. Keep a bounded cache.
6. Cap member count, member size, total unpacked size and ZIP nesting, and never write a member using its stored path.
7. Accept a broken table of contents. `acs-flowjo-gatingml` has a real one, truncated mid-attribute.

Loose pictures without event numbers (figures or attachments) fall under rule 4. No open example of that was found.

## Trying it without an 800 MB download

ZIP allows random access and Zenodo supports range requests, so a sample can be read remotely:

```sh
python tools/benchmark_data.py acs acs-cytpix-images --sample 12 --out benchmark-cache/cytpix-sample
```

This writes the FCS, 12 evenly spaced images, their masks and an `index.json` giving the event and zero-based row for each. ZIP CRC-32 is checked for every extracted member. The full-file MD5 is only checked by `fetch`.

## Benchmark assertions

- 7,277 images, 21,395 events, all images linked, none left over.
- Event 1 is row 0 and has an image. Event 2 has none.
- Every mask index is below 40,000.
- Selecting an event, applying a gate, then selecting it again shows the same image.
- Opening the file does not read all image data.
