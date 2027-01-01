#!/usr/bin/env python3
"""Total ownership cost over 1, 3, 5 and 10 years, using Decimal.

Unknown costs are reported, never treated as zero. Repurchase of the whole
product is a scenario, computed only when a lifespan and its basis are given.
Python 3.9 or newer. Standard library only. Needs deduplicate.py beside it.
"""
import os
import sys
from decimal import ROUND_HALF_UP, Decimal

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from deduplicate import run_cli  # noqa: E402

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


def ownership(record):
    products = []
    for product in record["products"]:
        life = product.get("lifespan_years")
        products.append({
            "name": product["name"],
            "lifespan": ({"years": str(life["years"]), "basis": life["basis"]}
                         if life else None),
            "periods": [cost_for(product, y) for y in HORIZONS],
        })
    return {"script": "ownership_cost", "currency": record["currency"],
            "products": products}


def render(result):
    lines = ["OWNERSHIP COST (%s)" % result["currency"]]
    for product in result["products"]:
        lines += ["", product["name"]]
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
