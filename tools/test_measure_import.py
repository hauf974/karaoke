import unittest

from measure_import import parse_memory, parse_step_times, render_report

LOGS = """
2026-11-30 19:49:17,075 INFO worker.loop event=job_started job_id=2
2026-11-30 19:49:23,580 INFO worker.pipeline event=step_finished job_id=2 step=download seconds=6.5
2026-11-30 19:49:36,913 INFO worker.pipeline event=step_finished job_id=2 step=normalize seconds=13.3
2026-11-30 19:50:00,000 INFO worker.pipeline event=step_finished job_id=3 step=download seconds=99.0
2026-11-30 19:59:00,000 INFO worker.pipeline event=step_finished job_id=2 step=separate seconds=412.0
"""


class MeasureImportTest(unittest.TestCase):
    def test_steps_of_the_requested_job_only(self):
        self.assertEqual(
            parse_step_times(LOGS, 2), {"download": 6.5, "normalize": 13.3, "separate": 412.0}
        )

    def test_no_step_for_unknown_job(self):
        self.assertEqual(parse_step_times(LOGS, 42), {})

    def test_memory_units(self):
        self.assertAlmostEqual(parse_memory("1.5GiB / 3GiB"), 1536.0)
        self.assertAlmostEqual(parse_memory("200MiB / 3GiB"), 200.0)
        self.assertAlmostEqual(parse_memory("1048576B / 3GiB"), 1.0)

    def test_memory_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_memory("")

    def test_report_lists_steps_in_pipeline_order(self):
        job = {"status": "lyrics_missing", "error_message": None}
        report = render_report("Artiste : Titre", job, {"separate": 400.0, "download": 6.0}, 450, 2100)
        self.assertLess(report.index("Téléchargement"), report.index("Séparation"))
        self.assertIn("2100 Mio", report)
        self.assertIn("| Total des étapes | 406.0 |", report)
        self.assertNotIn("Message d'erreur", report)

    def test_report_without_memory_measure(self):
        report = render_report("x", {"status": "error", "error_message": "boum"}, {}, 3, None)
        self.assertIn("non mesuré", report)
        self.assertIn("Message d'erreur : boum", report)


if __name__ == "__main__":
    unittest.main()
