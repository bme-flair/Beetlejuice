import io
import json
import tempfile
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import fetch_aavso as fetch


def search_page(*rows, count=None):
    columns = ["#", "Target", "Observer", "Julian Date", "UTC Date", "Magnitude", "Uncertainty", "Band", "Type"]
    header = "".join(f"<th><a>{name}</a></th>" for name in columns)
    body = "".join("<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>" for row in rows)
    return f'<p id="row-count">Found {count or len(rows)} records</p><table><tr>{header}</tr>{body}</table>'


VIS = [1, "alf Ori", "WALG", "2461399.7013", "2026-12-25 04:49", "0.6", "N/A", "Visual", "Visual"]
V = [2, "alf Ori", "TEST", "2461399.6000", "2026-12-25 02:24", "0.5", "0.01", "Johnson V", "CCD"]
VSX = "JD@@@Mag@@@Band@@@By@@@ObsID\n2461399.701342@@@0.6@@@Vis.@@@WALG@@@42\n"


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(fetch, "now_utc", return_value=datetime(2026, 12, 26, tzinfo=timezone.utc)))
        self.sleep = self.enterContext(patch.object(fetch.time, "sleep"))
        self.open = self.enterContext(patch.object(fetch.urllib.request, "urlopen"))
        fetch.write_json(fetch.OBS_JSON, {"observations": [{
            "source": "AAVSO", "target": "ALF ORI", "band": "Vis.", "source_observation_id": "1",
            "magnitude": 0.45, "julian_date": 2461398.347222, "date_utc": "2026-12-23",
        }]})

    def run_fetch(self, *responses, args=()):
        self.open.side_effect = [io.BytesIO(r.encode()) if isinstance(r, str) else r for r in responses]
        return fetch.main(["--lookback-days", "3650", *args])

    def test_gateway_timeout_then_success(self):
        self.run_fetch(HTTPError("url", 504, "timeout", {}, None), VSX)
        self.sleep.assert_called_once_with(10)
        self.assertEqual(fetch.load_existing_observations()[-1]["source_observation_id"], "42")

    def test_fallback_repeat_and_recovery(self):
        self.run_fetch(TimeoutError(), TimeoutError(), search_page(VIS, V))
        self.assertIn("start_date=2026-12-24", self.open.call_args.args[0].full_url)
        self.run_fetch("<html>outage</html>", search_page(VIS, V))
        self.assertIn("start_date=2026-12-25", self.open.call_args.args[0].full_url)
        rows = fetch.load_existing_observations()
        self.assertEqual([r["band"] for r in rows], ["Vis.", "V", "Vis."])
        self.assertTrue(all(r["provisional"] for r in rows[1:]))
        self.run_fetch(VSX + "2461399.600012@@@0.5@@@V@@@TEST@@@43\n")
        rows = fetch.load_existing_observations()
        self.assertEqual([r["source_observation_id"] for r in rows], ["1", "43", "42"])
        self.assertEqual(json.loads(fetch.DAILY_JSON.read_text())["days"][-1]["observation_count"], 1)

    def test_unusable_fallback_preserves_files(self):
        before = fetch.OBS_JSON.read_bytes()
        for bad in ["<html>outage</html>", search_page(VIS, count=2), search_page([1, "Other", *VIS[2:]])]:
            with self.assertRaises(fetch.SourceUnavailable):
                self.run_fetch("", bad)
            self.assertEqual(fetch.OBS_JSON.read_bytes(), before)
            self.assertFalse(fetch.OBS_CSV.exists())
            self.assertFalse(fetch.DAILY_JSON.exists())

    def test_no_partial_history_for_backfill_or_first_run(self):
        with self.assertRaises(fetch.SourceUnavailable):
            self.run_fetch("", args=["--from-jd", "2461390"])
        fetch.OBS_JSON.unlink()
        with self.assertRaises(fetch.SourceUnavailable):
            self.run_fetch("")
        self.assertFalse(fetch.OBS_JSON.exists())

    def test_permanent_http_error_is_not_retried(self):
        with self.assertRaises(HTTPError):
            self.run_fetch(HTTPError("url", 403, "forbidden", {}, None))
        self.sleep.assert_not_called()
