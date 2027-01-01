"""Acceptance tests. All sample data is invented for testing.

Set SKILL_DIR to test another copy, for example an extracted zip:
    SKILL_DIR=/path/to/claude/hype-sniffer python3 -m unittest -v
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.abspath(
    os.environ.get("SKILL_DIR")
    or os.path.join(HERE, "..", "claude", "hype-sniffer"))
SCRIPTS = os.path.join(SKILL_DIR, "scripts")
ALL = ("deduplicate.py", "evidence_audit.py", "ownership_cost.py")

MET = "EVIDENCE REQUIREMENTS MET"
LIMITED = "LIMITED EVIDENCE"
NOT_MET = "EVIDENCE REQUIREMENTS NOT MET"


def src(source_id, type_="owner", **changes):
    base = {
        "id": source_id,
        "url": "https://%s-site.com/post" % source_id,
        "type": type_, "access": "full", "origin": source_id + "site",
        "author": "author-" + source_id,
        "text": "Unique notes from source %s about this item." % source_id,
        "relationship": "independent",
        "ownership_months": 3 if type_ == "owner" else None,
        "model_verified": True, "publication_date": "2026-05-01",
    }
    base.update(changes)
    return base


def record(sources, product=None, **top):
    """A record whose single product uses every source."""
    item = {
        "name": "Widget 1", "new_product": False,
        "source_ids": [s["id"] for s in sources],
        "safety": {"status": "none_found",
                   "source_ids": [s["id"] for s in sources
                                  if s["type"] == "safety"],
                   "date_checked": "2026-12-01"},
        "purchase": {"status": "documented", "amount": 300},
        "recurring": [], "parts": [],
    }
    item.update(product or {})
    data = {"market": "US", "currency": "USD", "sources": sources,
            "products": [item]}
    data.update(top)
    return data


def good_sources(months=24):
    return [src("t1", "test"), src("o1", ownership_months=months),
            src("o2"), src("r1", "safety")]


class Base(unittest.TestCase):
    def run_script(self, script, data, raw=None, extra=("--json", "-")):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "record.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(raw if raw is not None else json.dumps(data))
            return subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, script), path]
                + list(extra),
                capture_output=True, text=True, timeout=60, cwd=folder)

    def result(self, script, data):
        done = self.run_script(script, data)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def audit(self, data):
        return self.result("evidence_audit.py", data)["products"][0]

    def period(self, product, years, **top):
        data = record(good_sources(), product, **top)
        result = self.result("ownership_cost.py", data)
        return {p["years"]: p
                for p in result["products"][0]["periods"]}[years]

    def assert_rejected(self, data=None, raw=None, contains="", scripts=ALL):
        for script in scripts:
            done = self.run_script(script, data, raw=raw)
            self.assertEqual(done.returncode, 2, script + done.stdout)
            self.assertIn("error:", done.stderr)
            self.assertIn(contains, done.stderr)
            self.assertNotIn("Traceback", done.stderr)


class Acceptance(Base):
    def test_00_baseline_is_met(self):
        """Guards the other tests: the full record really does pass."""
        self.assertEqual(self.audit(record(good_sources()))["status"], MET)

    def test_01_new_product_without_owners_not_met(self):
        data = record([src("t1", "test"), src("r1", "safety")],
                      {"new_product": True})
        self.assertEqual(self.audit(data)["status"], NOT_MET)

    def test_02_new_product_short_term_owners_limited(self):
        got = self.audit(record(good_sources(months=2),
                                {"new_product": True}))
        self.assertEqual(got["status"], LIMITED)
        self.assertEqual(got["reliability_confidence"], "Low")
        self.assertTrue(got["note"].startswith("New product"))

    def test_03_only_test_is_paid_not_met(self):
        sources = good_sources()
        sources[0]["relationship"] = "paid"
        got = self.audit(record(sources))
        self.assertEqual(got["status"], NOT_MET)
        self.assertEqual(got["counts"]["tests"], 0)

    def test_04_same_owner_review_twice_counts_once(self):
        first = src("o1", origin="shop", url="https://shop.example.com/p",
                    author="sam", ownership_months=24)
        again = dict(first, id="o1b",
                     url="https://shop.example.com/p?utm_source=x")
        got = self.audit(record(
            [src("t1", "test"), first, again, src("r1", "safety")]))
        self.assertEqual(got["counts"]["owner_experiences"], 1)
        self.assertEqual(got["counts"]["independent_owner_places"], 1)
        self.assertEqual(got["status"], NOT_MET)

    def test_05_safety_unchecked_or_undated_not_met(self):
        for safety in (
                {"status": "unchecked", "source_ids": [],
                 "date_checked": None},
                {"status": "unresolved", "source_ids": ["r1"],
                 "date_checked": "2026-12-01"},
                {"status": "none_found", "source_ids": ["r1"],
                 "date_checked": None},
                {"status": "none_found", "source_ids": [],
                 "date_checked": "2026-12-01"}):
            with self.subTest(safety=safety):
                got = self.audit(record(good_sources(), {"safety": safety}))
                self.assertEqual(got["status"], NOT_MET)

    def test_06_key_sources_snippet_only_not_met(self):
        for ids in (["t1"], ["o1", "o2"], ["r1"], ["t1", "o1", "o2", "r1"]):
            with self.subTest(snippets=ids):
                sources = good_sources()
                for source in sources:
                    if source["id"] in ids:
                        source["access"] = "snippet"
                self.assertEqual(
                    self.audit(record(sources))["status"], NOT_MET)

    def test_07_three_year_life_ten_years_is_1450(self):
        got = self.period({
            "recurring": [{"name": "filters", "status": "documented",
                           "amount": 25}],
            "lifespan_years": {"years": 3, "basis": "test assumption"}}, 10)
        self.assertEqual(got["known_total"], "1450.00")
        self.assertEqual(got["documented"]["purchase"], "300.00")
        self.assertEqual(got["documented"]["repurchase"], "900.00")
        self.assertEqual(got["documented"]["recurring"], "250.00")
        self.assertTrue(got["complete"])

    def test_08_unknown_cost_marks_total_incomplete(self):
        got = self.period({"recurring": [
            {"name": "app plan", "status": "unknown"}]}, 5)
        self.assertFalse(got["complete"])
        self.assertIn("app plan (recurring)", got["unknown"])
        text = self.run_script(
            "ownership_cost.py",
            record(good_sources(), {"purchase": {"status": "unknown"}}),
            extra=()).stdout
        self.assertIn("INCOMPLETE", text)

    def test_09_confirmed_syndication_counts_once(self):
        words = "The motor failed after the update and support refused help."
        sources = [
            src("t1", "test"), src("r1", "safety"),
            src("o1", origin="alpha", text=words, author="a"),
            src("o2", origin="beta", text=words, author="b"),
        ]
        before = self.audit(record(copy.deepcopy(sources)))
        self.assertEqual(before["counts"]["owner_experiences"], 2)
        after = self.audit(record(sources,
                                  confirmed_duplicates=[["o1", "o2"]]))
        self.assertEqual(after["counts"]["owner_experiences"], 1)
        self.assertEqual(after["counts"]["independent_owner_places"], 1)
        self.assertEqual(after["status"], NOT_MET)

    def test_10_two_short_term_owners_new_product_limited(self):
        got = self.audit(record(good_sources(months=1),
                                {"new_product": True}))
        self.assertEqual(got["status"], LIMITED)
        self.assertEqual(got["counts"]["independent_owner_places"], 2)

    def test_11_replacement_at_end_of_period_excluded(self):
        part = {"name": "battery", "status": "documented", "amount": 40,
                "interval_years": 5}
        self.assertEqual(
            self.period({"parts": [part]}, 5)["documented"]["parts"], "0.00")
        self.assertEqual(
            self.period({"parts": [part]}, 10)["documented"]["parts"], "40.00")
        life = {"years": 5, "basis": "test assumption"}
        got = self.period({"lifespan_years": life}, 5)
        self.assertEqual(got["repurchase_count"], 0)
        self.assertEqual(got["known_total"], "300.00")

    def test_12_manual_fallback_instructions_exist(self):
        """Text check only. The fallback is NOT behavior-tested."""
        with open(os.path.join(SKILL_DIR, "SKILL.md"),
                  encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("### Manual fallback (no Python)", text)
        self.assertIn("No script ran; checks were done manually.", text)

    @unittest.skip("NOT behavior-tested: needs a model without Python. "
                   "Use tests/MANUAL_TEST.md.")
    def test_12_manual_fallback_behavior(self):
        pass

    def test_13_established_without_long_term_owner_limited(self):
        got = self.audit(record(good_sources(months=11)))
        self.assertEqual(got["status"], LIMITED)
        self.assertFalse(got["new_product"])
        self.assertTrue(got["note"].startswith("Established product"))

    def test_14_changed_threshold_needs_reason(self):
        reason = "Seasonal item: a full season is six months."
        data = record(good_sources(months=7), long_term_months=6,
                      long_term_reason=reason)
        result = self.result("evidence_audit.py", data)
        self.assertEqual(result["products"][0]["status"], MET)
        self.assertEqual(result["long_term_reason"], reason)
        text = self.run_script("evidence_audit.py", data, extra=()).stdout
        self.assertIn("6 months", text)
        self.assertIn(reason, text)
        longer = record(good_sources(months=24), long_term_months=36,
                        long_term_reason="Appliance expected to last years.")
        self.assertEqual(self.audit(longer)["status"], LIMITED)
        for bad in (None, "", "   "):
            with self.subTest(reason=bad):
                self.assert_rejected(
                    record(good_sources(), long_term_months=6,
                           long_term_reason=bad),
                    contains="long_term_reason")

    def test_15_two_comments_one_url_preserved_one_place(self):
        url = "https://reddit.com/r/widgets/comments/abc"
        sources = [
            src("t1", "test"), src("r1", "safety"),
            src("o1", url=url, origin="reddit", author="a",
                ownership_months=20),
            src("o2", url=url, origin="reddit.com", author="b"),
        ]
        got = self.audit(record(sources))
        self.assertEqual(got["counts"]["owner_experiences"], 2)
        self.assertEqual(got["counts"]["independent_owner_places"], 1)
        self.assertEqual(got["status"], NOT_MET)
        flags = self.result("deduplicate.py", record(sources))
        self.assertEqual(flags["removed"], 0)
        pair = [f for f in flags["flags"] if f["ids"] == ["o1", "o2"]][0]
        self.assertIn("not merged", pair["note"])


class DefaultThreshold(Base):
    """long_term_months and long_term_reason are optional."""

    def test_records_without_long_term_fields_run_everywhere(self):
        data = record(good_sources(months=12))
        self.assertNotIn("long_term_months", data)
        self.assertNotIn("long_term_reason", data)
        for name in ALL:
            with self.subTest(script=name):
                self.result(name, copy.deepcopy(data))
        self.assertEqual(self.audit(copy.deepcopy(data))["status"], MET)
        got = self.result("evidence_audit.py", data)
        self.assertEqual(got["long_term_months"], "12")
        self.assertFalse(got["threshold_changed"])
        text = self.run_script("evidence_audit.py", data, extra=()).stdout
        self.assertIn("Long-term threshold: 12 months", text)


class EvidenceRules(Base):
    def test_place_names_are_normalized(self):
        for first, second in (("Reddit", "reddit.com"),
                              ("old.reddit.com", "r/widgets")):
            with self.subTest(pair=(first, second)):
                got = self.audit(record([
                    src("o1", origin=first), src("o2", origin=second)]))
                self.assertEqual(
                    got["counts"]["independent_owner_places"], 1)

    def test_one_site_is_one_place_even_with_two_origin_names(self):
        got = self.audit(record([
            src("o1", origin="alice", url="https://forum.example.org/1"),
            src("o2", origin="bob", url="https://forum.example.org/2")]))
        self.assertEqual(got["counts"]["independent_owner_places"], 1)

    def test_different_sites_on_any_ending_stay_separate(self):
        for first, second in (("alpha.info", "beta.info"),
                              ("alpha.se", "beta.se"),
                              ("alpha.co.uk", "beta.co.uk")):
            with self.subTest(pair=(first, second)):
                got = self.audit(record([
                    src("o1", origin=first, url="https://%s/1" % first),
                    src("o2", origin=second, url="https://%s/2" % second)]))
                self.assertEqual(
                    got["counts"]["independent_owner_places"], 2)

    def test_unverified_model_not_counted(self):
        sources = good_sources()
        sources[0]["model_verified"] = False
        self.assertEqual(self.audit(record(sources))["status"], NOT_MET)

    def test_duplicate_of_paid_content_not_counted(self):
        sources = good_sources() + [src("ad", "test", relationship="paid")]
        got = self.audit(record(sources,
                                confirmed_duplicates=[["t1", "ad"]]))
        self.assertEqual(got["counts"]["tests"], 0)

    def test_sample_affiliate_unknown_count_and_are_flagged(self):
        sources = good_sources()
        for source, mark in zip(sources, ("affiliate", "sample", "unknown")):
            source["relationship"] = mark
        got = self.audit(record(sources))
        self.assertEqual(got["status"], MET)
        flags = " ".join(got["flags"])
        for mark in ("affiliate", "sample", "unknown"):
            self.assertIn(mark, flags)

    def test_disclaimer_printed(self):
        text = self.run_script("evidence_audit.py", record(good_sources()),
                               extra=()).stdout
        self.assertIn("not whether a recommendation is true", text)

    def test_mixed_type_duplicate_rejected(self):
        self.assert_rejected(
            record(good_sources(), confirmed_duplicates=[["t1", "o1"]]),
            contains="different types", scripts=("evidence_audit.py",))


class Duplicates(Base):
    def flags(self, sources):
        return self.result("deduplicate.py", record(sources))

    def test_tracking_url_duplicates(self):
        got = self.flags([
            src("a", url="https://www.example.com/r?id=7&utm_source=n"),
            src("b", url="https://example.com/r/?fbclid=zz&id=7")])
        self.assertIn("same URL", got["flags"][0]["reasons"][0])

    def test_meaningful_query_is_kept(self):
        got = self.flags([src("a", url="https://example.com/r?id=7"),
                          src("b", url="https://example.com/r?id=8")])
        self.assertEqual(got["flags"], [])

    def test_exact_short_text_across_sites(self):
        got = self.flags([src("a", text="Stopped working!"),
                          src("b", text="stopped   working")])
        self.assertIn("identical text", got["flags"][0]["reasons"])

    def test_similar_long_text_and_unrelated_text(self):
        base = ("I used this blender every morning for six weeks and then the "
                "coupling cracked and the company said my warranty was denied")
        got = self.flags([
            src("a", text=base),
            src("b", text="Reposted: " + base + " so avoid it"),
            src("c", text="A completely different account describing a quiet "
                          "motor and easy cleaning after a long time of use")])
        self.assertEqual([f["ids"] for f in got["flags"]], [["a", "b"]])
        self.assertIn("similar text", got["flags"][0]["reasons"][0])
        self.assertFalse(got["threshold_validated"])

    def test_summary_says_unvalidated(self):
        text = self.run_script("deduplicate.py", record(good_sources()),
                               extra=()).stdout
        self.assertIn("UNVALIDATED", text)


class Costs(Base):
    def test_documented_estimated_unknown_kept_apart(self):
        got = self.period({
            "purchase": {"status": "estimated", "amount": 100},
            "recurring": [
                {"name": "a", "status": "documented", "amount": 10},
                {"name": "b", "status": "unknown"}],
            "parts": "unknown"}, 3)
        self.assertEqual(got["estimated"]["subtotal"], "100.00")
        self.assertEqual(got["documented"]["subtotal"], "30.00")
        self.assertEqual(got["unknown"],
                         ["b (recurring)", "part replacements"])

    def test_parts_not_double_counted_after_repurchase(self):
        product = {
            "lifespan_years": {"years": 4, "basis": "test assumption"},
            "parts": [{"name": "brush", "status": "documented", "amount": 10,
                       "interval_years": 2}]}
        got = self.period(product, 10)
        # lives 0-4, 4-8, 8-10: brush due at 2 and 6 only
        self.assertEqual(got["documented"]["parts"], "20.00")
        self.assertEqual(got["repurchase_count"], 2)

    def test_no_lifespan_no_repurchase(self):
        got = self.period({}, 10)
        self.assertEqual(got["repurchase_count"], 0)
        self.assertEqual(got["known_total"], "300.00")

    def test_decimal_precision(self):
        got = self.period({
            "purchase": {"status": "documented", "amount": 0.1},
            "recurring": [{"name": "x", "status": "documented",
                           "amount": 0.2}]}, 1)
        self.assertEqual(got["known_total"], "0.30")

    def test_unknown_interval(self):
        got = self.period({"parts": [
            {"name": "pad", "status": "documented", "amount": 5,
             "interval_years": None}]}, 1)
        self.assertFalse(got["complete"])


class Malformed(Base):
    def test_negative_price(self):
        self.assert_rejected(
            record(good_sources(),
                   {"purchase": {"status": "documented", "amount": -1}}),
            contains="amount")

    def test_not_json_nan_and_repeated_key(self):
        for raw in ("{not json", "[]", "",
                    '{"market": NaN}', '{"market": "a", "market": "b"}',
                    "[" * 100000):
            with self.subTest(raw=raw[:30]):
                self.assert_rejected(raw=raw)

    def test_missing_fields(self):
        for path in (("market",), ("currency",), ("sources",), ("products",),
                     ("sources", 0, "access"), ("products", 0, "purchase"),
                     ("products", 0, "recurring"),
                     ("products", 0, "safety", "status")):
            with self.subTest(path=path):
                data = record(good_sources())
                target = data
                for key in path[:-1]:
                    target = target[key]
                del target[path[-1]]
                self.assert_rejected(data, contains=path[-1])

    def test_bad_values(self):
        cases = (
            ("sources", 0, "access", "read"),
            ("sources", 0, "url", "not a url"),
            ("sources", 0, "url", "http://[bad"),
            ("sources", 0, "model_verified", "yes"),
            ("sources", 0, "publication_date", "2026-02-30"),
            ("sources", 1, "ownership_months", -2),
            ("sources", 1, "id", "t1"),
            ("sources", 0, "text", ""),
            ("products", 0, "source_ids", ["nope"]),
            ("products", 0, "purchase", {"status": "documented"}),
            ("products", 0, "purchase", {"status": "unknown", "amount": 0}),
            ("products", 0, "purchase",
             {"status": "documented", "amount": True}),
            ("products", 0, "purchase",
             {"status": "documented", "amount": 1e300}),
            ("products", 0, "lifespan_years", {"years": 3, "basis": ""}),
            ("products", 0, "lifespan_years", {"years": 0, "basis": "x"}),
        )
        for section, index, key, value in cases:
            with self.subTest(key=key, value=value):
                data = record(good_sources())
                data[section][index][key] = value
                self.assert_rejected(data)

    def test_misspelled_field(self):
        data = record(good_sources())
        data["sources"][0]["acces"] = "full"
        self.assert_rejected(data, contains="unrecognized")

    def test_input_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "record.json")
            with open(path, "w") as handle:
                json.dump(record(good_sources()), handle)
            done = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, ALL[0]), path,
                 "--json", path], capture_output=True, text=True)
            self.assertEqual(done.returncode, 2)
            with open(path) as handle:
                self.assertIn("sources", json.load(handle))


class Whole(Base):
    def read_skill(self):
        with open(os.path.join(SKILL_DIR, "SKILL.md"),
                  encoding="utf-8") as handle:
            return handle.read()

    def test_all_scripts_on_one_record(self):
        data = record(good_sources())
        for script in ALL:
            with self.subTest(script=script):
                with tempfile.TemporaryDirectory() as folder:
                    out = os.path.join(folder, "out.json")
                    done = self.run_script(script, data,
                                           extra=("--json", out))
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertGreater(len(done.stdout.splitlines()), 2)
                    with open(out) as handle:
                        self.assertEqual(json.load(handle)["script"],
                                         script[:-3])

    def test_example_in_skill_md_runs(self):
        example = re.search(r"```json\n(.*?)```", self.read_skill(), re.S)
        for script in ALL:
            done = self.run_script(script, None, raw=example.group(1))
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_frontmatter(self):
        head = self.read_skill().split("---\n")[1].splitlines()
        self.assertEqual(head[0], "name: hype-sniffer")
        self.assertTrue(head[1].startswith("description: "))
        self.assertEqual(len(head), 2)
        self.assertLess(len(head[1][len("description: "):]), 200)

    def test_scripts_use_standard_library_only_and_no_network(self):
        allowed = {"argparse", "datetime", "json", "os", "re", "sys",
                   "decimal", "urllib.parse", "deduplicate"}
        for script in ALL:
            with open(os.path.join(SCRIPTS, script)) as handle:
                found = re.findall(r"^(?:from|import) ([\w.]+)",
                                   handle.read(), re.M)
            self.assertLessEqual(set(found), allowed, script)


def offer(store="A", price=700, **changes):
    base = {"store": store, "url": "https://%s.test/item" % store.lower(),
            "price": price, "shipping": 0, "fees": 0, "condition": "new",
            "flags": [], "date_checked": "2027-01-01", "page_opened": True}
    base.update(changes)
    return base


def shelf(count, picks):
    """A record with several well-evidenced products."""
    data = record(good_sources())
    first = data["products"][0]
    data["products"] = [dict(copy.deepcopy(first), name="P%d" % n)
                        for n in range(1, count + 1)]
    data["picks"] = picks
    return data


class Picks(Base):
    def test_five_picks_accepted(self):
        names = ["P%d" % n for n in range(1, 6)]
        got = self.result("evidence_audit.py", shelf(6, names))
        self.assertEqual([p["allowed"] for p in got["picks"]], [True] * 5)

    def test_sixth_pick_rejected(self):
        self.assert_rejected(shelf(6, ["P%d" % n for n in range(1, 7)]),
                             contains="no more than 5")

    def test_duplicate_or_unknown_pick_rejected(self):
        self.assert_rejected(shelf(2, ["P1", "P1"]), contains="twice")
        self.assert_rejected(shelf(2, ["P9"]), contains="unknown product")

    def test_thin_evidence_cannot_be_a_pick(self):
        data = shelf(2, ["P1", "P2"])
        data["products"][1]["safety"] = {
            "status": "unchecked", "source_ids": [], "date_checked": None}
        got = self.result("evidence_audit.py", data)
        self.assertEqual([p["allowed"] for p in got["picks"]], [True, False])
        text = self.run_script("evidence_audit.py", data, extra=()).stdout
        self.assertIn("NOT ALLOWED", text)

    def test_no_picks_is_valid(self):
        got = self.result("evidence_audit.py", shelf(1, []))
        self.assertEqual(got["picks"], [])


class Prices(Base):
    def check(self, offers, limit=750, **product):
        data = record(good_sources(), dict(product, offers=offers),
                      hard_price_limit=limit, picks=["Widget 1"],
                      search_date="2027-01-01")
        result = self.result("ownership_cost.py", data)
        return result, result["products"][0]["price_check"]

    def test_limit_includes_shipping_and_fees(self):
        for changes, want in (({"price": 750}, "yes"),
                              ({"price": 750, "shipping": 0.01}, "no"),
                              ({"price": 740, "fees": 20}, "no"),
                              ({"price": 700, "shipping": None},
                               "yes_before_unknown_costs")):
            with self.subTest(changes=changes):
                result, got = self.check([offer(**changes)])
                self.assertEqual(got["within_hard_limit"], want)
                self.assertEqual(result["picks_outside_limit"],
                                 ["Widget 1"] if want == "no" else [])

    def test_conditional_price_does_not_meet_limit(self):
        result, got = self.check([
            offer("A", 700, flags=["membership"]), offer("B", 800)])
        self.assertEqual(got["within_hard_limit"], "only_with_conditions")
        self.assertEqual(result["picks_outside_limit"], ["Widget 1"])

    def test_no_price_does_not_confirm_limit(self):
        result, got = self.check([])
        self.assertEqual(got["within_hard_limit"], "not_confirmed")
        self.assertEqual(result["picks_outside_limit"], ["Widget 1"])

    def test_lowest_is_new_and_unconditional(self):
        _, got = self.check([
            offer("A", 500, condition="refurbished"),
            offer("B", 550, flags=["rebate"]),
            offer("C", 600, shipping=50), offer("D", 640)])
        self.assertEqual(got["lowest_verified"]["store"], "D")
        self.assertEqual(got["lowest_verified"]["known_total"], "640.00")

    def test_one_store_is_noted_not_dropped(self):
        result, got = self.check([offer()])
        self.assertIn("only 1 store", got["notes"][0])
        self.assertEqual(result["picks_outside_limit"], [])
        audit = self.result("evidence_audit.py",
                            record(good_sources(), {"offers": [offer()]},
                                   picks=["Widget 1"]))
        self.assertTrue(audit["picks"][0]["allowed"])

    def test_unopened_or_old_price_is_unconfirmed(self):
        for changes, why in (({"page_opened": False}, "store page not opened"),
                             ({"date_checked": "2026-12-30"}, "old date"),
                             ({"date_checked": "2027-01-02"},
                              "date is after the search")):
            with self.subTest(changes=changes):
                result, got = self.check([offer(**changes)])
                self.assertEqual(got["offers"][0]["unconfirmed"], [why])
                self.assertIsNone(got["lowest_verified"])
                self.assertEqual(got["stores"], 0)
                self.assertEqual(got["within_hard_limit"], "not_confirmed")
                self.assertEqual(result["picks_outside_limit"], ["Widget 1"])
                self.assertIn("UNCONFIRMED", " ".join(got["notes"]))
                self.assertIn(got["offers"][0]["url"], " ".join(got["notes"]))

    def test_unconfirmed_price_never_beats_a_confirmed_one(self):
        _, got = self.check([offer("A", 100, page_opened=False),
                             offer("B", 700, date_checked="2026-12-31")])
        self.assertEqual(got["lowest_verified"]["store"], "B")

    def test_page_opened_is_required(self):
        bad = offer()
        del bad["page_opened"]
        self.assert_rejected(record(good_sources(), {"offers": [bad]}),
                             contains="page_opened")

    def test_missing_photo(self):
        for extra in ({}, {"photo_url": None}):
            self.assertEqual(self.check([offer()], **extra)[1]["photo"],
                             "photo unavailable")
        url = "https://maker.test/p.jpg"
        self.assertEqual(self.check([], photo_url=url)[1]["photo"], url)

    def test_tracking_and_affiliate_links_rejected(self):
        for url in ("https://shop.test/p?utm_source=x",
                    "https://www.amazon.com/dp/B0?tag=someone-20",
                    "https://shop.test/p?irclickid=1"):
            with self.subTest(url=url):
                self.assert_rejected(
                    record(good_sources(), {"offers": [offer(url=url)]}),
                    contains="tracking or affiliate")

    def test_undated_price_rejected(self):
        self.assert_rejected(
            record(good_sources(), {"offers": [offer(date_checked=None)]}),
            contains="date")


class Cards(Base):
    def cards(self, sources=None, **product):
        data = record(sources or good_sources(), product,
                      picks=["Widget 1"], search_date="2027-01-01")
        return self.result("ownership_cost.py", data)["incomplete_cards"]

    def complete(self, **changes):
        base = {"photo_url": "https://maker.test/p.jpg", "offers": [offer()]}
        base.update(changes)
        return base

    def test_complete_card_passes(self):
        self.assertEqual(self.cards(**self.complete()), [])

    def test_no_photo_needs_all_three_tries(self):
        tried = {"store_page": True, "maker_page": True, "image_search": True}
        self.assertEqual(self.cards(**self.complete(
            photo_url=None, photo_search=tried)), [])
        for place in tried:
            with self.subTest(untried=place):
                got = self.cards(**self.complete(
                    photo_url=None,
                    photo_search=dict(tried, **{place: False})))
                self.assertIn(place.replace("_", " "), got[0]["missing"][0])
        self.assertTrue(self.cards(**self.complete(photo_url=None)))

    def test_missing_price_or_research_link(self):
        self.assertEqual(self.cards(**self.complete(offers=[]))[0]["missing"],
                         ["linked price"])
        sources = good_sources()
        for source in sources:
            source["access"] = "snippet"
        self.assertEqual(
            self.cards(sources, **self.complete())[0]["missing"],
            ["research link"])

    def test_incomplete_card_is_printed(self):
        data = record(good_sources(), {}, picks=["Widget 1"])
        text = self.run_script("ownership_cost.py", data, extra=()).stdout
        self.assertIn("CARD INCOMPLETE", text)


class Wording(unittest.TestCase):
    """Text checks only. None of these tests how a model behaves."""

    def text(self, *parts):
        path = os.path.join(*parts)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_description_is_exact(self):
        self.assertIn(
            '\ndescription: %s\n' % (
                'Use for "sniff this/these/the market", "check on a product '
                'for me", or any wording that asks which product is best or '
                'top, or to find, compare or vet one to buy. Up to 5 '
                'evidence-backed picks.'),
            self.text(SKILL_DIR, "SKILL.md"))

    def test_rules_are_written(self):
        skill = self.text(SKILL_DIR, "SKILL.md")
        for phrase in (
                "What are we sniffing out today?", "talk me out of it",
                "Judge the meaning, not the words",
                "opened during this search",
                "every store named has a link",
                "Give no recommendation list until the scripts have run",
                "**Card check.**",
                "Layout of the first answer",
                "One photo per pick, every time",
                "**Tap to buy.**",
                "Normal: 9 to 15.", "## Check these first",
                "## Counting sources", "## Profiles", "## Other sources",
                "**Consumer-led**", "**Specialist-led**", "**Balanced**",
                "At least 3 websites, up to 3 picks",
                "At least 5 websites, up to 5 picks",
                "At least 7 websites, up to 5 picks",
                "The coverage line", "wait for the user to confirm",
                "**Reddit:**", "**YouTube:** subtitles and comments only",
                "**Consumer Reports:**", "never get around the paywall", "## Every answer uses the card layout", "`#deep`: 15 to 30.",
                "Too few sources is not a failure.",
                "](<lowest-price product page>)",
                "count the photos in your reply", "| Store | Price |",
                "Skip and show recommendations",
                "Up to 5 picks", "My recommendation", "photo unavailable",
                "are hard limits", "are flexible", "not enough evidence",
                "Never hide a safety concern",
                "Do not drop a strong pick for limited store coverage"):
            self.assertIn(phrase, skill)

    def test_card_page_template(self):
        page = re.search(r"```html\n(.*?)```",
                         self.text(SKILL_DIR, "SKILL.md"), re.S).group(1)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn(".cards{display:flex;flex-direction:column", page)
        for banned in ("<img", "<script", "scroll-snap", "@import",
                       "https://", "http://"):
            self.assertNotIn(banned, page)

    def test_readme_opening(self):
        readme = self.text(HERE, "..", "README.md")
        self.assertTrue(readme.startswith(
            "# HypeSniffer\n*Something smells sponsored.* \U0001F438\n\n"
            "**Picks. Pics. Prices. No BS.**\n"))

    def repo_files(self):
        root = os.path.join(HERE, "..")
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for name in files:
                if not name.endswith((".zip", ".DS_Store")):
                    yield name, self.text(folder, name)

    def test_the_frog_is_the_only_emoji(self):
        found = [(name, char) for name, body in self.repo_files()
                 for char in body if ord(char) >= 0x2600 and not
                 0x3000 <= ord(char) < 0xF000]
        self.assertEqual(found, [("README.md", "\U0001F438")])

    def test_old_branding_is_gone(self):
        old = re.compile("ve" + "tt|product[-_ ]?" + "research", re.I)
        for name, body in self.repo_files():
            self.assertIsNone(old.search(body), name)

    def test_sniff_shortcut_block(self):
        readme = self.text(HERE, "..", "README.md")
        block = re.search(r"```markdown\n(.*?)```", readme, re.S).group(1)
        for part in ("name: sniff\n", "$ARGUMENTS",
                     "disable-model-invocation: true",
                     "What are we sniffing out today?"):
            self.assertIn(part, block)


class Editions(unittest.TestCase):
    """The Claude and ChatGPT versions share one method and one set of code."""
    ROOT = os.path.join(HERE, "..")
    CLAUDE = os.path.join(ROOT, "claude", "hype-sniffer")
    PLUGIN = os.path.join(ROOT, "chatgpt", "hype-sniffer")
    GPT = os.path.join(PLUGIN, "skills", "hype-sniffer")

    def read(self, *parts):
        with open(os.path.join(*parts), "rb") as handle:
            return handle.read()

    def sections(self, folder):
        text = self.read(folder, "SKILL.md").decode("utf-8")
        parts = re.split(r"(?m)^## (?=[A-Z])", text)
        return {p.split("\n", 1)[0]: p for p in parts}

    def test_scripts_are_identical(self):
        for name in ALL:
            self.assertEqual(self.read(self.CLAUDE, "scripts", name),
                             self.read(self.GPT, "scripts", name), name)

    def test_method_is_identical(self):
        a, b = self.sections(self.CLAUDE), self.sections(self.GPT)
        platform = {"Updating this skill", "Results", "Photos",
                    "Research tools", "Extras on request"}
        self.assertEqual(set(a) - platform, set(b) - platform)
        for name in set(a) - platform:
            self.assertEqual(a[name], b[name], name)
        cut = "### Card page"
        self.assertEqual(a["Results"].split(cut)[0],
                         b["Results"].split(cut)[0])

    def test_plugin_manifest_and_marketplace(self):
        manifest = json.loads(self.read(self.PLUGIN, "plugin.json"))
        self.assertEqual(manifest["name"], "hype-sniffer")
        shown = manifest["extensions"]["com.openai"]["interface"]
        self.assertEqual(shown["displayName"], "HypeSniffer")
        self.assertLessEqual(len(shown["shortDescription"]), 30)
        market = json.loads(self.read(
            self.ROOT, ".agents", "plugins", "marketplace.json"))
        path = market["plugins"][0]["source"]["path"]
        self.assertTrue(os.path.isfile(
            os.path.join(self.ROOT, path, "plugin.json")))

    def test_chatgpt_features_are_written(self):
        text = self.read(self.GPT, "SKILL.md").decode("utf-8")
        for phrase in ("Shopping Research", "never decide the ranking",
                       "Deep research", "manufacturer ownership",
                       "side-by-side comparison table",
                       "ten-year ownership cost chart",
                       "Replacement cost scenarios",
                       "priorities changed", "downloadable research report"):
            self.assertIn(phrase, text)
        self.assertTrue(os.path.isfile(os.path.join(
            self.ROOT, "chatgpt", "PROJECT-INSTRUCTIONS.md")))

    def test_zips_match_the_folders(self):
        for archive, folder, prefix in (
                (("claude", "hype-sniffer.zip"), self.CLAUDE,
                 "hype-sniffer/"),
                (("chatgpt", "hype-sniffer-chatgpt.zip"), self.PLUGIN, "")):
            with zipfile.ZipFile(os.path.join(self.ROOT, *archive)) as z:
                packed = {n: z.read(n) for n in z.namelist()}
            wanted = {}
            for base, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for name in files:
                    if name != ".DS_Store":
                        full = os.path.join(base, name)
                        rel = os.path.relpath(full, folder).replace(os.sep, "/")
                        wanted[prefix + rel] = self.read(full)
            self.assertEqual(packed, wanted, archive)


if __name__ == "__main__":
    unittest.main()
