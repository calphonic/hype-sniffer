#!/usr/bin/env python3
"""Flag suspected duplicate evidence in a HypeSniffer record.

Removes and merges nothing. This file also holds the record loader that
evidence_audit.py and ownership_cost.py import, so keep the three together.

Python 3.9 or newer. Standard library only. No network. Stores nothing
unless you ask for JSON output with --json.
"""
import argparse
import datetime
import json
import os
import re
import sys
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urlsplit

MIN_PYTHON = (3, 9)
DEFAULT_LONG_TERM_MONTHS = 12

SOURCE_TYPES = ("test", "owner", "safety", "other")
ACCESS = ("full", "snippet", "blocked")
RELATIONSHIPS = ("independent", "affiliate", "sample", "paid", "unknown")
SAFETY = ("none_found", "unresolved", "unchecked")
COST_STATUS = ("documented", "estimated", "unknown")
CONDITIONS = ("new", "open_box", "refurbished", "used")
OFFER_FLAGS = ("membership", "rebate", "marketplace_seller",
               "conditional_discount")
MAX_PICKS = 5
PHOTO_PLACES = ("store_page", "maker_page", "image_search")

MAX_AMOUNT = Decimal("1000000000000")
MIN_YEARS = Decimal("0.01")
MAX_YEARS = Decimal("1000")

# Similarity settings. NOT validated against any labeled data.
SHORT_TEXT_WORDS = 12        # below this, only exact matches are flagged
SHINGLE_WORDS = 3
SIMILARITY_THRESHOLD = 0.6   # shared shingles / shingles in the shorter text

TRACKING_PARAMS = {
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid",
    "mc_cid", "mc_eid", "igshid", "srsltid", "ref_src", "_ga",
    "irclickid", "cjevent", "ranmid", "ransiteid", "affid", "aff_id",
}


class RecordError(ValueError):
    """The input record is malformed."""


# ---------------------------------------------------------------- validation

def _fail(where, message):
    raise RecordError("%s: %s" % (where, message))


def _object(value, where, required, optional=()):
    if not isinstance(value, dict):
        _fail(where, "must be an object")
    missing = [k for k in required if k not in value]
    if missing:
        _fail(where, "missing field(s): " + ", ".join(missing))
    extra = sorted(k for k in value if k not in required and k not in optional)
    if extra:
        _fail(where, "unrecognized field(s): " + ", ".join(extra))
    return value


def _list(value, where):
    if not isinstance(value, list):
        _fail(where, "must be a list")
    return value


def _text(value, where):
    if not isinstance(value, str) or not value.strip():
        _fail(where, "must be a non-empty string")
    return value


def _choice(value, where, choices):
    if value not in choices:
        _fail(where, "must be one of: " + ", ".join(choices))
    return value


def _boolean(value, where):
    if not isinstance(value, bool):
        _fail(where, "must be true or false")
    return value


def _number(value, where, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        _fail(where, "must be a number")
    value = Decimal(value)
    if value < low or value > high:
        _fail(where, "must be between %s and %s" % (low, high))
    return value


def _date(value, where):
    if value is None:
        return None
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            datetime.date.fromisoformat(value)
            return value
        except ValueError:
            pass
    _fail(where, "must be a real date written YYYY-MM-DD, or null")


def _id_list(value, where, known):
    ids = _list(value, where)
    for item in ids:
        if not isinstance(item, str) or item not in known:
            _fail(where, "unknown source id: %r" % (item,))
    if len(set(ids)) != len(ids):
        _fail(where, "lists the same source id twice")
    return ids


def _cost(value, where, extra=()):
    _object(value, where, ("status",) + extra, ("amount",))
    _choice(value["status"], where + ".status", COST_STATUS)
    amount = value.get("amount")
    if value["status"] == "unknown":
        if amount is not None:
            _fail(where, "an unknown cost must not have an amount")
        value["amount"] = None
    else:
        if amount is None:
            _fail(where, "a %s cost needs an amount" % value["status"])
        value["amount"] = _number(amount, where + ".amount",
                                  Decimal(0), MAX_AMOUNT)
    return value


def _url(value, where):
    _text(value, where)
    try:
        parts = urlsplit(value)
        parts.port
    except ValueError:
        _fail(where, "is not a readable URL")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        _fail(where, "must be a full http or https URL")


def is_tracking_param(host, key):
    """True for known tracking or affiliate query parameters."""
    host, key = host.lower(), key.lower()
    amazon = host.startswith("amazon.") or ".amazon." in host
    youtube = host in ("youtube.com", "www.youtube.com", "youtu.be",
                       "m.youtube.com")
    return (key.startswith("utm_") or key in TRACKING_PARAMS
            or (amazon and key in ("tag", "linkcode", "ascsubtag"))
            or (youtube and key == "si"))


def _offer(value, where):
    _object(value, where, ("store", "url", "price", "shipping", "fees",
                           "condition", "flags", "date_checked",
                           "page_opened"))
    _text(value["store"], where + ".store")
    _url(value["url"], where + ".url")
    parts = urlsplit(value["url"])
    bad = [k for k, _ in parse_qsl(parts.query, keep_blank_values=True)
           if is_tracking_param(parts.hostname, k)]
    if bad:
        _fail(where + ".url", "remove tracking or affiliate parameter(s): "
              + ", ".join(bad))
    value["price"] = _number(value["price"], where + ".price",
                             Decimal(0), MAX_AMOUNT)
    for key in ("shipping", "fees"):     # null means not established
        if value[key] is not None:
            value[key] = _number(value[key], "%s.%s" % (where, key),
                                 Decimal(0), MAX_AMOUNT)
    _boolean(value["page_opened"], where + ".page_opened")
    _choice(value["condition"], where + ".condition", CONDITIONS)
    for flag in _list(value["flags"], where + ".flags"):
        _choice(flag, where + ".flags", OFFER_FLAGS)
    if _date(value["date_checked"], where + ".date_checked") is None:
        _fail(where + ".date_checked", "every price needs the date checked")


def _source(value, where):
    _object(value, where, (
        "id", "url", "type", "access", "origin", "author", "text",
        "relationship", "ownership_months", "model_verified",
        "publication_date"))
    _text(value["id"], where + ".id")
    _url(value["url"], where + ".url")
    _choice(value["type"], where + ".type", SOURCE_TYPES)
    _choice(value["access"], where + ".access", ACCESS)
    _text(value["origin"], where + ".origin")
    if value["author"] is not None:
        _text(value["author"], where + ".author")
    if not isinstance(value["text"], str):
        _fail(where + ".text", "must be a string")
    if value["access"] == "full" and not value["text"].strip():
        _fail(where + ".text", "a fully read source needs its text or notes")
    _choice(value["relationship"], where + ".relationship", RELATIONSHIPS)
    if value["ownership_months"] is not None:
        value["ownership_months"] = _number(
            value["ownership_months"], where + ".ownership_months",
            Decimal(0), Decimal(1200))
    _boolean(value["model_verified"], where + ".model_verified")
    _date(value["publication_date"], where + ".publication_date")


def _product(value, where, known):
    _object(value, where, (
        "name", "new_product", "source_ids", "safety", "purchase",
        "recurring", "parts"), ("lifespan_years", "offers", "photo_url",
                                "photo_search"))
    _text(value["name"], where + ".name")
    _boolean(value["new_product"], where + ".new_product")
    _id_list(value["source_ids"], where + ".source_ids", known)

    safety = _object(value["safety"], where + ".safety",
                     ("status", "source_ids", "date_checked"))
    _choice(safety["status"], where + ".safety.status", SAFETY)
    _id_list(safety["source_ids"], where + ".safety.source_ids", known)
    outside = [i for i in safety["source_ids"] if i not in value["source_ids"]]
    if outside:
        _fail(where + ".safety.source_ids",
              "also list these in the product's source_ids: "
              + ", ".join(outside))
    _date(safety["date_checked"], where + ".safety.date_checked")

    if value.get("offers") is not None:
        for n, offer in enumerate(_list(value["offers"], where + ".offers")):
            _offer(offer, "%s.offers[%d]" % (where, n))
    if value.get("photo_url") is not None:
        _url(value["photo_url"], where + ".photo_url")

    if value.get("photo_search") is not None:
        at = where + ".photo_search"
        _object(value["photo_search"], at, PHOTO_PLACES)
        for place in PHOTO_PLACES:
            _boolean(value["photo_search"][place], "%s.%s" % (at, place))

    _cost(value["purchase"], where + ".purchase")
    # [] means "checked, there are none". "unknown" means not established.
    for key, extra in (("recurring", ("name",)),
                       ("parts", ("name", "interval_years"))):
        if value[key] == "unknown":
            continue
        if not isinstance(value[key], list):
            _fail(where + "." + key, 'must be a list, or "unknown"')
        for n, item in enumerate(value[key]):
            at = "%s.%s[%d]" % (where, key, n)
            _cost(item, at, extra)
            _text(item["name"], at + ".name")
            if key == "parts" and item["interval_years"] is not None:
                item["interval_years"] = _number(
                    item["interval_years"], at + ".interval_years",
                    MIN_YEARS, MAX_YEARS)

    if value.get("lifespan_years") is not None:
        life = _object(value["lifespan_years"], where + ".lifespan_years",
                       ("years", "basis"))
        life["years"] = _number(life["years"], where + ".lifespan_years.years",
                                MIN_YEARS, MAX_YEARS)
        _text(life["basis"], where + ".lifespan_years.basis")


def validate(record):
    """Check a parsed record, fill defaults and return it."""
    _object(record, "record", ("market", "currency", "sources", "products"),
            ("long_term_months", "long_term_reason", "confirmed_duplicates",
             "picks", "hard_price_limit", "search_date"))
    _text(record["market"], "market")
    _text(record["currency"], "currency")

    months = record.get("long_term_months")
    if months is None:
        months = DEFAULT_LONG_TERM_MONTHS
    months = _number(months, "long_term_months", Decimal(1), Decimal(1200))
    record["long_term_months"] = months
    reason = record.get("long_term_reason")
    if reason is not None and not isinstance(reason, str):
        _fail("long_term_reason", "must be a string or null")
    if months != DEFAULT_LONG_TERM_MONTHS and not (reason or "").strip():
        _fail("long_term_reason",
              "required when long_term_months is not %d"
              % DEFAULT_LONG_TERM_MONTHS)
    record["long_term_reason"] = reason

    known = set()
    for n, source in enumerate(_list(record["sources"], "sources")):
        _source(source, "sources[%d]" % n)
        if source["id"] in known:
            _fail("sources[%d].id" % n, "duplicate id: " + source["id"])
        known.add(source["id"])

    groups = record.get("confirmed_duplicates")
    if groups is None:
        groups = []
    for n, group in enumerate(_list(groups, "confirmed_duplicates")):
        where = "confirmed_duplicates[%d]" % n
        _id_list(group, where, known)
        if len(group) < 2:
            _fail(where, "needs at least two source ids")
    record["confirmed_duplicates"] = groups

    products = _list(record["products"], "products")
    if not products:
        _fail("products", "needs at least one product")
    names = set()
    for n, product in enumerate(products):
        _product(product, "products[%d]" % n, known)
        if product["name"] in names:
            _fail("products[%d].name" % n, "duplicate product name")
        names.add(product["name"])

    _date(record.get("search_date"), "search_date")

    if record.get("picks") is not None:
        picks = _list(record["picks"], "picks")
        if len(picks) > MAX_PICKS:
            _fail("picks", "no more than %d" % MAX_PICKS)
        for pick in picks:
            if not isinstance(pick, str) or pick not in names:
                _fail("picks", "unknown product name: %r" % (pick,))
        if len(set(picks)) != len(picks):
            _fail("picks", "lists the same product twice")
    if record.get("hard_price_limit") is not None:
        record["hard_price_limit"] = _number(
            record["hard_price_limit"], "hard_price_limit",
            Decimal(0), MAX_AMOUNT)
    return record


def _no_repeated_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RecordError("repeated field in one object: " + key)
        result[key] = value
    return result


def _no_constants(name):
    raise RecordError(name + " is not a valid number")


def load_record(path):
    """Read and validate a record from a file path, or '-' for stdin."""
    try:
        if path == "-":
            raw = sys.stdin.read()
        else:
            with open(path, encoding="utf-8-sig") as handle:
                raw = handle.read()
        record = json.loads(raw, parse_float=Decimal,
                            parse_constant=_no_constants,
                            object_pairs_hook=_no_repeated_keys)
    except RecordError:
        raise
    except OSError as error:
        raise RecordError("cannot read %s: %s" % (path, error.strerror))
    except (ValueError, ArithmeticError, RecursionError) as error:
        raise RecordError("not valid UTF-8 JSON: %s" % error)
    try:
        return validate(record)
    except ArithmeticError:
        raise RecordError("a number is too large or too small to process")


def run_cli(description, build, render, argv=None):
    """Shared command line: record path, optional --json, clean errors."""
    if sys.version_info < MIN_PYTHON:
        sys.stderr.write("error: Python %d.%d or newer is required\n"
                         % MIN_PYTHON)
        return 2
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("record", help="record JSON file, or - for stdin")
    parser.add_argument("--json", metavar="FILE", dest="json_out",
                        help="also write results as JSON (- for stdout only)")
    args = parser.parse_args(argv)
    try:
        if (args.json_out and args.json_out != "-" and args.record != "-"
                and os.path.exists(args.json_out)
                and os.path.samefile(args.json_out, args.record)):
            raise RecordError("--json would overwrite the input record")
        result = build(load_record(args.record))
        if args.json_out == "-":
            print(json.dumps(result, indent=2))
            return 0
        print(render(result))
        if args.json_out:
            with open(args.json_out, "w", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2)
                handle.write("\n")
    except RecordError as error:
        sys.stderr.write("error: %s\n" % error)
        return 2
    except OSError as error:
        sys.stderr.write("error: cannot write output: %s\n" % error)
        return 2
    return 0


# ---------------------------------------------------------------- comparison

def normalize_url(url):
    """Lowercase host, drop 'www.', tracking parameters and the fragment."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if parts.port and parts.port not in (80, 443):
        host += ":%d" % parts.port
    query = [(key, value) for key, value
             in parse_qsl(parts.query, keep_blank_values=True)
             if not is_tracking_param(host, key)]
    path = parts.path.rstrip("/")
    return host + path + ("?" + urlencode(sorted(query)) if query else "")


def words(text):
    return re.findall(r"\w+", text.casefold())


def similarity(words_a, words_b):
    def shingles(items):
        return {tuple(items[i:i + SHINGLE_WORDS])
                for i in range(len(items) - SHINGLE_WORDS + 1)}
    a, b = shingles(words_a), shingles(words_b)
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


# ---------------------------------------------------------------- report

def find_duplicates(record):
    confirmed = []
    for group in record["confirmed_duplicates"]:
        merged = set(group)
        for other in [g for g in confirmed if g & merged]:
            merged |= other
            confirmed.remove(other)
        confirmed.append(merged)

    prepared = [(s, normalize_url(s["url"]), words(s["text"]))
                for s in record["sources"]]
    flags = []
    for i, (a, url_a, words_a) in enumerate(prepared):
        for b, url_b, words_b in prepared[i + 1:]:
            reasons = []
            same_page = url_a == url_b
            if same_page:
                reasons.append("same URL after removing tracking parameters")
            if words_a and words_a == words_b:
                reasons.append("identical text")
            elif min(len(words_a), len(words_b)) >= SHORT_TEXT_WORDS:
                score = similarity(words_a, words_b)
                if score >= SIMILARITY_THRESHOLD:
                    reasons.append("similar text (score %.2f)" % score)
            if not reasons:
                continue
            note = "Suspected only. Read both in context."
            if reasons == ["same URL after removing tracking parameters"]:
                note = ("Same page, different text. May be separate comments; "
                        "not merged.")
            elif not same_page and a["origin"] != b["origin"]:
                note = "Possible syndication across sites. Read both."
            flags.append({
                "ids": [a["id"], b["id"]],
                "reasons": reasons,
                "confirmed": any({a["id"], b["id"]} <= g for g in confirmed),
                "note": note,
            })
    return {
        "script": "deduplicate",
        "sources_checked": len(prepared),
        "similarity_threshold": SIMILARITY_THRESHOLD,
        "threshold_validated": False,
        "removed": 0,
        "flags": flags,
    }


def render(result):
    lines = [
        "DUPLICATE CHECK: %d sources, %d suspected pair(s)"
        % (result["sources_checked"], len(result["flags"])),
        "Similarity threshold %.2f is UNVALIDATED: it can miss copies and "
        "flag unrelated text." % result["similarity_threshold"],
    ]
    for flag in result["flags"]:
        lines.append("- %s + %s: %s%s" % (
            flag["ids"][0], flag["ids"][1], "; ".join(flag["reasons"]),
            " [CONFIRMED in record]" if flag["confirmed"] else ""))
        lines.append("    " + flag["note"])
    lines.append("Nothing was removed or merged. After reading them, add only "
                 "true duplicates to confirmed_duplicates.")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(run_cli("Flag suspected duplicate evidence.",
                     find_duplicates, render))
