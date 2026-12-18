#!/usr/bin/env python3
"""List the companies the user can access and their tests, correlated by id.

Demonstrates the two read tools and how to join them:
  - ``companies_list``  -> each company has an ``id``
  - ``pentests_list``   -> each test has a ``company`` field = that company id

Run::

    export MATRIX_URL="https://matrix.example.com"
    export MATRIX_PAT="sm_pat_xxxxxxxx"
    python3 list_companies_and_tests.py
"""

from collections import defaultdict

from mcp_client import MatrixMCP


def main():
    mcp = MatrixMCP()
    mcp.initialize()

    companies = mcp.call("companies_list") or []
    pentests = mcp.call("pentests_list") or []

    # Group tests by their company id (the correlation key).
    by_company = defaultdict(list)
    for p in pentests:
        by_company[p.get("company")].append(p)

    if not companies:
        print("No accessible companies for this token.")
        return

    for c in sorted(companies, key=lambda x: x.get("name", "")):
        lang = c.get("report_language", "?")
        tests = by_company.get(c["id"], [])
        print(f"\n# {c['name']}  (id={c['id']}, report_language={lang})")
        if not tests:
            print("  (no accessible tests)")
            continue
        for t in sorted(tests, key=lambda x: x.get("name", "")):
            state = "closed" if t.get("closed") else "open"
            print(f"  - [{state}] {t.get('name')}  (id={t['id']}, "
                  f"type={t.get('type_slug')})")


if __name__ == "__main__":
    main()
