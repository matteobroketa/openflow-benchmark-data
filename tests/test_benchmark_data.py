"""Offline tests; every container here is synthetic and built in memory."""
import array
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import benchmark_data as bd
import check_benchmark_data_policy as policy


def fcs(rows, names=("Event", "ImageFlag"), order="1,2,3,4"):
    values = array.array("f", [v for row in rows for v in row])
    if (order == "1,2,3,4") != (sys.byteorder == "little"):
        values.byteswap()
    data = values.tobytes()
    text = f"|$PAR|{len(names)}|$TOT|{len(rows)}|$DATATYPE|F|$BYTEORD|{order}|$CYT|Syn||thetic|" + "".join(f"$P{i + 1}N|{n}|" for i, n in enumerate(names))
    start = 58 + len(text)
    return f"FCS3.1    {58:8}{start - 1:8}{start:8}{start + len(data) - 1:8}{0:8}{0:8}".encode() + text.encode() + data


def toc(names, head=""):
    files = "".join(f'<t:file t:URI="file://{n}"/>' for n in names)
    return f'<?xml version="1.0"?>{head}<t:TOC xmlns:t="http://www.isac-net.org/std/ACS/1.0/toc/">{files}</t:TOC>'.encode()


def acs(members):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    stream.seek(0)
    return stream


def imaging(**changes):
    masks = acs({"2.json": "[2]", "4.json": "[4]"}).getvalue()
    members = {"2.tif": b"two", "4.tif": b"four", "run.fcs": fcs([(1, 0), (2, 1), (3, 0), (4, 1)]), "X_masks.zip": masks}
    members.update(changes.pop("add", {}))
    return acs({**members, "Toc1.xml": toc(members)})


class Acs(unittest.TestCase):
    def test_links_images_to_events(self):
        for order in ("1,2,3,4", "4,3,2,1"):
            _, report, link = bd.read_acs(imaging(add={"run.fcs": fcs([(1, 0), (2, 1), (3, 0), (4, 1)], order=order)}))
            self.assertTrue(report["images"]["linked"])
            self.assertEqual(report["images"]["instrument"], "Syn|thetic")
            self.assertEqual((link["rows"][2], link["rows"][4]), (1, 3))
            self.assertEqual(report["toc"], {"wellFormed": True, "listed": 4, "missingFromArchive": [], "notListed": []})

    def test_never_guesses_a_link(self):
        cases = {
            "image without a flagged event": {"3.tif": b"x"},
            "unnumbered image": {"figure.png": b"x"},
            "two FCS files both match": {"copy.fcs": fcs([(2, 1), (4, 1)])},
            "no event column": {"run.fcs": fcs([(1, 0)], names=("A", "B"))},
        }
        for reason, add in cases.items():
            with self.subTest(reason):
                _, report, link = bd.read_acs(imaging(add=add))
                self.assertFalse(report["images"]["linked"])
                self.assertIsNone(link)

    def test_reports_flagged_events_whose_image_is_missing(self):
        _, report, link = bd.read_acs(imaging(add={"run.fcs": fcs([(1, 0), (2, 1), (4, 1), (5, 1)])}))
        self.assertTrue(report["images"]["linked"])
        self.assertEqual(report["images"]["flaggedWithoutImage"], [5])
        self.assertEqual(link["rows"][4], 2)

    def test_sample_writes_image_mask_and_row(self):
        with tempfile.TemporaryDirectory() as folder:
            archive, _, link = bd.read_acs(imaging())
            index = bd.sample_acs(archive, link, 99, folder)
            self.assertEqual(index[1], {"event": 4, "row": 3, "image": "4.tif", "mask": "4.mask.json"})
            self.assertEqual(pathlib.Path(folder, "4.tif").read_bytes(), b"four")
            self.assertEqual(pathlib.Path(folder, "4.mask.json").read_text(), "[4]")
            self.assertEqual(json.loads(pathlib.Path(folder, "index.json").read_text())["fcs"], "run.fcs")

    def test_workspaces_extensionless_fcs_and_toc_problems(self):
        stream = acs({"a b.wsp": b"<W/>", "experiments/1/fcs_files/9": fcs([(1, 0)]), "experiments/1/attachments/3": b"%PDF",
                      "ToC.xml": toc(["a%20b.wsp", "gone.fcs", "http://example.org/x"])})
        _, report, _ = bd.read_acs(stream)
        self.assertEqual(report["members"], {"attachment": 1, "fcs": 1, "toc": 1, "workspace": 1})
        self.assertEqual(report["toc"]["missingFromArchive"], ["gone.fcs"])
        self.assertEqual(len(report["toc"]["notListed"]), 2)

    def test_truncated_toc_is_reported_not_fatal(self):
        _, report, _ = bd.read_acs(acs({"a.fcs": fcs([(1, 0)]), "ToC.xml": toc(["a.fcs", "b.fcs"])[:-25]}))
        self.assertFalse(report["toc"]["wellFormed"])
        self.assertEqual(report["toc"]["notListed"], [])

    def test_rejects_doctype(self):
        with self.assertRaises(ValueError):
            bd.read_acs(acs({"toc.xml": toc([], "<!DOCTYPE x>")}))


class Fetch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = pathlib.Path(folder.name)
        self.item = {"name": "a.bin", "url": "https://example.org/a", "bytes": 3, "md5": hashlib.md5(b"abc").hexdigest()}

    def fetch(self, body):
        with mock.patch.object(bd, "open_url", return_value=io.BytesIO(body)):
            return bd.fetch({"id": "x"}, self.item, self.cache)

    def test_verifies_then_reuses_cache(self):
        self.assertTrue(self.fetch(b"abc")[1])
        self.assertFalse(self.fetch(b"never read")[1])
        (self.cache / "x" / "a.bin").write_bytes(b"xyz")
        with self.assertRaises(ValueError):
            self.fetch(b"abc")

    def test_bad_content_leaves_nothing_behind(self):
        for body in (b"abd", b"ab", b"abcd"):
            with self.subTest(body), self.assertRaises(ValueError):
                self.fetch(body)
            self.assertEqual(list((self.cache / "x").iterdir()), [])

    def test_range_file_reads_zip_in_parts(self):
        blob = acs({f"{i}.txt": bytes([i]) * 5000 for i in range(50)}).getvalue()

        def serve(url, headers):
            start, end = map(int, headers["Range"][6:].split("-"))
            response = io.BytesIO(blob[start:end + 1])
            response.status = 206
            return response
        with mock.patch.object(bd, "open_url", side_effect=serve) as requests, mock.patch.object(bd.RangeFile, "BLOCK", 4096):
            archive = zipfile.ZipFile(io.BufferedReader(bd.RangeFile("https://example.org", len(blob)), 4096))
            self.assertEqual(archive.read("25.txt"), bytes([25]) * 5000)
            self.assertLess(requests.call_count, len(blob) // 4096 // 2)


    def test_remote_failure_is_not_reported_as_a_bad_zip(self):
        with mock.patch.object(bd, "open_url", side_effect=OSError("HTTP 429")), self.assertRaisesRegex(ValueError, "429"):
            zipfile.ZipFile(io.BufferedReader(bd.RangeFile("https://example.org", 9999)))


class Catalogue(unittest.TestCase):
    def test_shipped_catalogue_is_valid(self):
        self.assertEqual(bd.validate(bd.load_catalog()), [])

    def test_select_by_event_count(self):
        sizes = [item["events"] for _, item in bd.select(bd.load_catalog(), min_events=10_000_000)]
        self.assertEqual(sorted(sizes), [13_145_065, 19_844_008])

    def test_validate_reports_bad_entries(self):
        bad = {"id": "Bad Id", "rights": "?", "files": [{"name": "../x", "url": "http://x", "bytes": 0, "md5": "zz"}]}
        self.assertGreaterEqual(len(bd.validate([bad])), 6)


class Policy(unittest.TestCase):
    def test_rejects_vendor_raw_data_even_when_renamed_or_nested(self):
        cases = {"a.LMD": b"x", "a.rif": b"II*\0", "renamed.txt": b"MQD3.1  ", "a.acs": b"PK",
                 "bundle.zip": acs({"deep/a.mqd": b"x"}).getvalue(), "other.zip": acs({"a.txt": b"MQD3.1"}).getvalue()}
        for name, content in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                policy.inspect(name, io.BytesIO(content))
        policy.inspect("notes.md", io.BytesIO(b"about .mqd files"))


if __name__ == "__main__":
    unittest.main()
