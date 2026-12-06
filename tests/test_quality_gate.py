import unittest

from worker import validate_timeline


def clip(kind, seconds, key="asset", **kw):
    return dict(kind=kind, duration=seconds, source=key, credit="Synthetic test only", **kw)


def documentary(authentic):
    # Exactly 1,740s of editorial running time, 45s intro, 15s ending.
    # Keep a 20-second authentic hook and give the interview its own source id.
    body = 1740
    moving = body * authentic
    each = (moving - 40) / 10
    return {"shots": [clip("moving", 20, "hook"), clip("intro", 45, native_audio=True)] +
            [clip("moving", each, str(i), fresh=True) for i in range(10)] +
            [clip("interview", 10, "expert-a", native_audio=True),
             clip("interview", 10, "expert-b", native_audio=True),
             clip("animated_photo", 10), clip("ai", 10),
             clip("illustration", 10), clip("graphic", body - moving - 30),
             clip("ending", 15)]}


class QualityGateTests(unittest.TestCase):
    def test_preferred_and_boundaries_accept_with_intro_and_ending(self):
        for fraction in (.70, .75, .80):
            with self.subTest(fraction=fraction):
                gate = validate_timeline(documentary(fraction))
                self.assertAlmostEqual(gate["seconds"], 1800)
                self.assertAlmostEqual(gate["body_seconds"], 1740)
                self.assertAlmostEqual(gate["authentic_body_fraction"], fraction)
                self.assertAlmostEqual(gate["authentic_target_fraction"], .75)

    def test_just_outside_mix_rejects(self):
        for fraction in (.69, .81):
            with self.subTest(fraction=fraction):
                with self.assertRaisesRegex(ValueError, "Authentic body footage"):
                    validate_timeline(documentary(fraction))

    def test_preview_does_not_require_full_film_source_counts_or_mix(self):
        gate = validate_timeline({"scope": "preview", "shots": [
            clip("moving", 28, "a", fresh=True), clip("graphic", 47)]})
        self.assertFalse(gate["mix_enforced"])
        self.assertFalse(gate["authentic_mix_met"])
        self.assertEqual(gate["fresh_sources"], 1)
        self.assertEqual(gate["interview_sources"], 0)

    def test_preview_rejects_invalid_runtime(self):
        for length in (59, 91):
            with self.assertRaisesRegex(ValueError, "60–90"):
                validate_timeline({"scope": "preview", "shots": [clip("moving", length)]})

    def test_preview_enforces_original_interview_audio_and_reading_gap(self):
        with self.assertRaisesRegex(ValueError, "native audio"):
            validate_timeline({"scope": "preview", "shots": [clip("interview", 75)]})
        with self.assertRaisesRegex(ValueError, "Reading gap"):
            validate_timeline({"scope": "preview", "shots": [
                clip("reading", 4), clip("moving", 65), clip("reading", 6)]})

    def test_full_reading_gap_uses_end_of_previous_reading(self):
        t = documentary(.75)
        t["shots"][-2:-1] = [clip("reading", 10), clip("graphic", 180),
                              clip("reading", 10), clip("graphic", 205)]
        validate_timeline(t)
        t["shots"][-4]["duration"] -= .01
        with self.assertRaisesRegex(ValueError, "Reading gap"):
            validate_timeline(t)

    def test_missing_duplicate_or_misplaced_intro(self):
        for edit in (lambda s: s.pop(1), lambda s: s.insert(2, clip("intro", 45, native_audio=True)),
                     lambda s: s.insert(0, s.pop(1))):
            t = documentary(.75)
            edit(t["shots"])
            with self.assertRaisesRegex(ValueError, "intro"):
                validate_timeline(t)

    def test_approved_intro_audio_must_be_preserved(self):
        t = documentary(.75)
        t["shots"][1]["native_audio"] = False
        with self.assertRaisesRegex(ValueError, "intro.*native audio"):
            validate_timeline(t)

    def test_end_cannot_be_used_to_hide_graphics_mid_film(self):
        t = documentary(.75)
        t["shots"][4]["kind"] = "ending"
        with self.assertRaisesRegex(ValueError, "last segment"):
            validate_timeline(t)

    def test_expert_narration_fallback_requires_a_reason(self):
        t = documentary(.75)
        for shot in t["shots"]:
            if shot["kind"] == "interview":
                shot["kind"] = "moving"
        t["interview_minimum"] = 0
        with self.assertRaisesRegex(ValueError, "narration fallback"):
            validate_timeline(t)
        t["interview_fallback_reason"] = "No reusable recordings; use attributed research in the narration."
        self.assertEqual(validate_timeline(t)["interview_sources"], 0)

    def test_full_length_still_requires_distinct_fresh_sources(self):
        t = documentary(.75)
        t["shots"][2]["source"] = t["shots"][3]["source"]
        with self.assertRaisesRegex(ValueError, "distinct fresh"):
            validate_timeline(t)


if __name__ == "__main__":
    unittest.main()
