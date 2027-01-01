#!/usr/bin/env python3
"""Price check and total ownership cost over 1, 3, 5 and 10 years.

Uses Decimal. Store offers are compared as entered; nothing is fetched.

Unknown costs are reported, never treated as zero. Repurchase of the whole
product is a scenario, computed only when a lifespan and its basis are given.
Python 3.9 or newer. Standard library only. Needs deduplicate.py beside it.
"""
import datetime
import os
import sys
from decimal import ROUND_HALF_UP, Decimal

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from deduplicate import PHOTO_PLACES, run_cli  # noqa: E402

HORIZONS = (1, 3, 5, 10)
CATEGORIES = ("purchase", "recurring", "parts", "repurchase")


def due_before(period, interval):
    """Replacements due strictly before the end of the period."""
    count = int(period // interval)
    if count and count * interval == period:
        count -= 1
    return count


def money(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def cost_for(product, years):
    years = Decimal(years)
    sums = {status: dict.fromkeys(CATEGORIES, Decimal(0))
            for status in ("documented", "estimated")}
    unknown = []

    def add(category, item, factor, label):
        if item["status"] == "unknown":
            unknown.append(label)
        else:
            sums[item["status"]][category] += item["amount"] * factor

    life = product.get("lifespan_years")
    lifetime = life["years"] if life else None
    repurchases = due_before(years, lifetime) if lifetime else 0

    add("purchase", product["purchase"], 1, "purchase price")
    if repurchases:
        add("repurchase", product["purchase"], repurchases,
            "repurchase price")

    if product["recurring"] == "unknown":
        unknown.append("recurring costs")
    else:
        for item in product["recurring"]:
            add("recurring", item, years, item["name"] + " (recurring)")

    if product["parts"] == "unknown":
        unknown.append("part replacements")
    else:
        for item in product["parts"]:
            interval = item["interval_years"]
            if interval is None:
                unknown.append(item["name"] + " (replacement interval)")
                continue
            # A repurchased product arrives with new parts, so each life
            # restarts the parts clock.
            if lifetime:
                last = years - repurchases * lifetime
                count = (repurchases * due_before(lifetime, interval)
                         + due_before(last, interval))
            else:
                count = due_before(years, interval)
            if count:
                add("parts", item, count, item["name"] + " (part)")

    result = {"years": int(years)}
    total = Decimal(0)
    for status, values in sums.items():
        subtotal = sum(values.values(), Decimal(0))
        total += subtotal
        result[status] = {k: money(v) for k, v in values.items()}
        result[status]["subtotal"] = money(subtotal)
    result["unknown"] = unknown
    result["known_total"] = money(total)
    result["complete"] = not unknown
    result["repurchase_count"] = repurchases
    return result


CONDITIONAL = {"membership", "rebate", "conditional_discount"}
FITS = ("yes", "yes_before_unknown_costs")
MAX_PRICE_AGE_DAYS = 1      # "this search", allowing for passing midnight


def unconfirmed_reasons(item, search_date):
    reasons = [] if item["page_opened"] else ["store page not opened"]
    age = (search_date
           - datetime.date.fromisoformat(item["date_checked"])).days
    if age > MAX_PRICE_AGE_DAYS:
        reasons.append("old date")
    elif age < 0:
        reasons.append("date is after the search")
    return reasons


def price_check(product, limit, search_date):
    """Lowest verified price and whether a hard limit is met.

    Only prices read on an opened store page during this search count. Of
    those, only new offers without membership, rebate or conditional terms can
    set the lowest price or show that a limit is met.
    """
    offers = []
    for item in product.get("offers") or []:
        total = item["price"] + sum(item[k] or 0 for k in ("shipping", "fees"))
        offers.append({
            "store": item["store"], "url": item["url"], "known_total": total,
            "unknown": [k for k in ("shipping", "fees") if item[k] is None],
            "condition": item["condition"], "flags": item["flags"],
            "date_checked": item["date_checked"],
            "unconfirmed": unconfirmed_reasons(item, search_date)})
    offers.sort(key=lambda o: o["known_total"])
    confirmed = [o for o in offers if not o["unconfirmed"]]
    plain = [o for o in confirmed if o["condition"] == "new"
             and not CONDITIONAL & set(o["flags"])]
    complete = [o for o in plain if not o["unknown"]]
    lowest = (complete or plain or [None])[0]
    stores = len({o["store"].strip().casefold() for o in confirmed})

    within = None
    if limit is not None:
        if any(o["known_total"] <= limit for o in complete):
            within = "yes"
        elif any(o["known_total"] <= limit for o in plain):
            within = "yes_before_unknown_costs"
        elif any(o["known_total"] <= limit and o["condition"] == "new"
                 for o in confirmed):
            within = "only_with_conditions"
        elif any(o["condition"] == "new" for o in confirmed):
            within = "no"
        else:
            within = "not_confirmed"

    notes = []
    if not confirmed:
        notes.append("no verified price")
    elif stores < 2:
        notes.append("only %d store verified; do not drop the product for this"
                     % stores)
    if complete and any(o["unknown"] and o["known_total"]
                        < complete[0]["known_total"] for o in plain):
        notes.append("a cheaper listing has unknown shipping or fees")
    for offer in offers:
        offer["known_total"] = money(offer["known_total"])
        if offer["unconfirmed"]:
            notes.append("UNCONFIRMED %s %s (%s): %s" % (
                offer["store"], offer["known_total"],
                ", ".join(offer["unconfirmed"]), offer["url"]))
    return {
        "lowest_verified": lowest,
        "stores": stores,
        "offers": offers,
        "within_hard_limit": within,
        "photo": product.get("photo_url") or "photo unavailable",
        "notes": notes,
    }


def card_check(product, record):
    """What a pick still needs before it can be sent."""
    missing = []
    if not product.get("photo_url"):
        tried = product.get("photo_search") or {}
        untried = [p.replace("_", " ") for p in PHOTO_PLACES
                   if not tried.get(p)]
        if untried:
            missing.append("photo (not yet tried: %s)" % ", ".join(untried))
    if not product.get("offers"):
        missing.append("linked price")
    if not any(s["id"] in product["source_ids"] and s["access"] == "full"
               and s["model_verified"] and s["relationship"] != "paid"
               for s in record["sources"]):
        missing.append("research link")
    return missing


def ownership(record):
    given = record.get("search_date")
    search_date = (datetime.date.fromisoformat(given) if given
                   else datetime.date.today())
    products = []
    for product in record["products"]:
        life = product.get("lifespan_years")
        check = price_check(product, record.get("hard_price_limit"),
                            search_date)
        products.append({
            "name": product["name"],
            "price_check": check,
            "lifespan": ({"years": str(life["years"]), "basis": life["basis"]}
                         if life else None),
            "periods": [cost_for(product, y) for y in HORIZONS],
        })
    limit = record.get("hard_price_limit")
    picked = record.get("picks") or []
    return {"script": "ownership_cost", "currency": record["currency"],
            "hard_price_limit": None if limit is None else money(limit),
            "picks_outside_limit": [
                p["name"] for p in products
                if limit is not None and p["name"] in picked
                and p["price_check"]["within_hard_limit"] not in FITS],
            "incomplete_cards": [
                {"name": p["name"], "missing": card_check(p, record)}
                for name in picked for p in record["products"]
                if p["name"] == name and card_check(p, record)],
            "products": products}


def render(result):
    lines = ["OWNERSHIP COST (%s)" % result["currency"]]
    if result["hard_price_limit"]:
        lines.append("Hard price limit: " + result["hard_price_limit"])
        lines += ["NOT ALLOWED as a pick, price limit not met: " + name
                  for name in result["picks_outside_limit"]]
    lines += ["CARD INCOMPLETE, do not send: %s. Missing: %s"
              % (c["name"], "; ".join(c["missing"]))
              for c in result["incomplete_cards"]]
    for product in result["products"]:
        lines += ["", product["name"]]
        check = product["price_check"]
        best = check["lowest_verified"]
        if best:
            lines.append("  Lowest verified: %s at %s (checked %s)%s" % (
                best["known_total"], best["store"], best["date_checked"],
                ", before unknown " + " and ".join(best["unknown"])
                if best["unknown"] else ""))
        if check["within_hard_limit"]:
            lines.append("  Within hard limit: "
                         + check["within_hard_limit"].replace("_", " "))
        lines.append("  Photo: " + check["photo"])
        lines += ["  Note: " + note for note in check["notes"]]
        if product["lifespan"]:
            lines.append(
                "  Repurchase SCENARIO: assumed life %s years. Basis: %s"
                % (product["lifespan"]["years"], product["lifespan"]["basis"]))
        else:
            lines.append("  No lifespan given: whole-product repurchase is "
                         "not modeled.")
        for period in product["periods"]:
            label = "total" if period["complete"] else "known part, INCOMPLETE"
            lines.append("  %d year(s): %s (%s)"
                         % (period["years"], period["known_total"], label))
            for status in ("documented", "estimated"):
                v = period[status]
                lines.append(
                    "    %-10s purchase %s | recurring %s | parts %s | "
                    "repurchase %s | subtotal %s"
                    % (status, v["purchase"], v["recurring"], v["parts"],
                       v["repurchase"], v["subtotal"]))
            lines.append("    unknown    "
                         + (", ".join(period["unknown"]) or "none listed"))
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(run_cli("Total ownership cost.", ownership, render))
