#!/usr/bin/env python3
"""Check whether each product in a record meets the evidence requirements.

Results describe the record, not whether a recommendation is true.
Python 3.9 or newer. Standard library only. Needs deduplicate.py beside it.
"""
import os
import re
import sys
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from deduplicate import (  # noqa: E402
    DEFAULT_LONG_TERM_MONTHS, RecordError, normalize_url, run_cli, words)

MET = "EVIDENCE REQUIREMENTS MET"
LIMITED = "LIMITED EVIDENCE"
NOT_MET = "EVIDENCE REQUIREMENTS NOT MET"
DISCLAIMER = ("Results describe the record, not whether a recommendation "
              "is true.")

# Labels that sit before a country code, as in "example.co.uk".
_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu"}
_ALIASES = {"youtu.be": "youtube.com", "redd.it": "reddit.com"}


def site_name(value):
    """'reddit', 'Reddit.com', 'old.reddit.com' and 'r/x' all give 'reddit'."""
    text = value.strip().casefold()
    if text.startswith("r/"):
        return "reddit"
    if "://" in text:
        text = urlsplit(text).hostname or text
    text = text.split("/")[0].rstrip(".")
    if text.startswith("www."):
        text = text[4:]
    text = _ALIASES.get(text, text)
    if "." in text and " " not in text:
        labels = text.split(".")[:-1]          # drop the ending, any ending
        if len(labels) > 1 and labels[-1] in _SECOND_LEVEL:
            labels.pop()
        text = labels[-1]
    return re.sub(r"[\W_]+", "", text) or value.strip().casefold()


class _Groups:
    """Union-find."""

    def __init__(self):
        self.parent = {}

    def find(self, item):
        self.parent.setdefault(item, item)
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _same_review(a, b):
    """The same review entered twice: same page, same text, same author."""
    if normalize_url(a["url"]) != normalize_url(b["url"]):
        return False
    text = words(a["text"])
    if not text or text != words(b["text"]):
        return False
    authors = [(s["author"] or "").strip().casefold() for s in (a, b)]
    return not authors[0] or not authors[1] or authors[0] == authors[1]


def _evidence_groups(record):
    groups = _Groups()
    sources = record["sources"]
    for group in record["confirmed_duplicates"]:
        for other in group[1:]:
            groups.join(group[0], other)
    for i, a in enumerate(sources):
        for b in sources[i + 1:]:
            if _same_review(a, b):
                groups.join(a["id"], b["id"])
    members = {}
    for source in sources:
        members.setdefault(groups.find(source["id"]), []).append(source)
    for items in members.values():
        kinds = {s["type"] for s in items} - {"other"}
        if len(kinds) > 1:
            raise RecordError(
                "sources %s are one piece of evidence but have different "
                "types (%s); correct the types or the duplicate list"
                % (", ".join(s["id"] for s in items), ", ".join(sorted(kinds))))
    return groups, members


def _places(record):
    """An origin and the site it was read on are the same independent place."""
    groups = _Groups()
    for source in record["sources"]:
        groups.join(("origin", site_name(source["origin"])),
                    ("origin", site_name(urlsplit(source["url"]).hostname)))
    return {s["id"]: groups.find(("origin", site_name(s["origin"])))[1]
            for s in record["sources"]}


def _fewest_places(place_sets):
    """How few places could account for all owner evidence."""
    remaining = list(place_sets)
    count = 0
    while remaining:
        every = sorted(set().union(*remaining))
        best = max(every, key=lambda p: sum(p in s for s in remaining))
        remaining = [s for s in remaining if best not in s]
        count += 1
    return count


def _qualifies(source):
    return source["access"] == "full" and source["model_verified"]


def audit_product(product, record, groups, members, places):
    threshold = record["long_term_months"]
    by_id = {s["id"]: s for s in record["sources"]}
    linked = {}
    for source_id in product["source_ids"]:
        linked.setdefault(groups.find(source_id), []).append(by_id[source_id])

    counted, excluded, flags = {}, [], []
    for key, mine in linked.items():
        paid = any(s["relationship"] == "paid" for s in members[key])
        good = [s for s in mine if _qualifies(s)]
        for source in mine:
            why = []
            if source["access"] != "full":
                why.append("access is " + source["access"])
            if not source["model_verified"]:
                why.append("exact model not verified")
            if source["relationship"] == "paid":
                why.append("paid")
            elif paid:
                why.append("duplicate of paid content")
            if why:
                excluded.append({"id": source["id"], "why": "; ".join(why)})
        if good and not paid:
            counted[key] = good
            if len(good) > 1:
                flags.append("%s count once (duplicate)"
                             % ", ".join(s["id"] for s in good))
            marks = {s["relationship"] for s in members[key]}
            for mark in ("sample", "affiliate", "unknown"):
                if mark in marks:
                    flags.append("%s: relationship %s" % (good[0]["id"], mark))

    def of_type(kind):
        return [key for key, items in counted.items()
                if any(s["type"] == kind for s in items)]

    tests = of_type("test")
    owners = of_type("owner")
    owner_places = _fewest_places(
        [{places[s["id"]] for s in linked[key]} for key in owners])
    long_owners = 0
    for key in owners:
        months = [s["ownership_months"] for s in counted[key]
                  if s["ownership_months"] is not None]
        if months and min(months) >= threshold:
            long_owners += 1

    safety = product["safety"]
    safety_keys = {
        groups.find(i) for i in safety["source_ids"]
        if _qualifies(by_id[i]) and by_id[i]["type"] == "safety"
    } & set(counted)

    missing = []
    if not tests:
        missing.append("no countable test")
    if owner_places < 2:
        missing.append("owners from %d independent place(s); 2 needed"
                       % owner_places)
    if safety["status"] != "none_found":
        missing.append("safety status is " + safety["status"])
    else:
        if safety["date_checked"] is None:
            missing.append("safety check has no date")
        if not safety_keys:
            missing.append("no countable safety source")
    long_gap = ("no owner at %s months or more" % threshold)

    reliability, note = None, None
    if not missing and long_owners:
        status = MET
    elif not missing:
        status = LIMITED
        reliability = "Low"
        note = ("New product: long-term ownership is not yet established."
                if product["new_product"] else
                "Established product, but long-term owner evidence is "
                "lacking.")
        missing.append(long_gap)
    else:
        status = NOT_MET
        if not long_owners:
            missing.append(long_gap)

    return {
        "name": product["name"],
        "status": status,
        "new_product": product["new_product"],
        "reliability_confidence": reliability,
        "note": note,
        "missing": missing,
        "counts": {
            "tests": len(tests),
            "owner_experiences": len(owners),
            "independent_owner_places": owner_places,
            "long_term_owners": long_owners,
            "safety_sources": len(safety_keys),
        },
        "safety": {"status": safety["status"],
                   "date_checked": safety["date_checked"]},
        "excluded": excluded,
        "flags": flags,
    }


def check_picks(record, products):
    """A product that does not meet the requirements cannot be a pick."""
    status = {p["name"]: p["status"] for p in products}
    return [{"rank": n, "name": name, "status": status[name],
             "allowed": status[name] != NOT_MET}
            for n, name in enumerate(record.get("picks") or [], 1)]


def audit(record):
    groups, members = _evidence_groups(record)
    places = _places(record)
    months = record["long_term_months"]
    products = [audit_product(p, record, groups, members, places)
                for p in record["products"]]
    return {
        "script": "evidence_audit",
        "market": record["market"],
        "long_term_months": str(months),
        "long_term_reason": record["long_term_reason"],
        "threshold_changed": months != DEFAULT_LONG_TERM_MONTHS,
        "disclaimer": DISCLAIMER,
        "products": products,
        "picks": check_picks(record, products),
    }


def render(result):
    lines = ["EVIDENCE AUDIT (market: %s)" % result["market"],
             "Long-term threshold: %s months" % result["long_term_months"]]
    if result["threshold_changed"]:
        lines[-1] += " (CHANGED from %d). Reason: %s" % (
            DEFAULT_LONG_TERM_MONTHS, result["long_term_reason"])
    for p in result["products"]:
        c = p["counts"]
        lines += [
            "", "%s: %s" % (p["name"], p["status"]),
            "  Counted: %d test(s), %d owner experience(s) from %d "
            "independent place(s), %d long-term, %d safety source(s)"
            % (c["tests"], c["owner_experiences"],
               c["independent_owner_places"], c["long_term_owners"],
               c["safety_sources"]),
        ]
        if p["reliability_confidence"]:
            lines.append("  Long-term reliability confidence: "
                         + p["reliability_confidence"])
        if p["note"]:
            lines.append("  " + p["note"])
        lines += ["  Missing: " + m for m in p["missing"]]
        lines += ["  Not counted: %s (%s)" % (e["id"], e["why"])
                  for e in p["excluded"]]
        lines += ["  Flag: " + f for f in p["flags"]]
    if result["picks"]:
        lines += ["", "Pick check (evidence only):"]
        lines += ["  #%d %s: %s" % (
            p["rank"], p["name"], "allowed" if p["allowed"]
            else "NOT ALLOWED, evidence requirements not met")
            for p in result["picks"]]
    lines += ["", result["disclaimer"]]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(run_cli("Check evidence requirements.", audit, render))
