#!/usr/bin/env python3
"""Export one revalidated offline case for manual editorial review; no API calls."""
import argparse
import json
from pathlib import Path

import conflict_evaluation as evaluation

VERSION = "editorial-ai-report-v1"
FIELDS = {"cashMax", "currency", "closeDate", "applicantCountryEligible", "projectCountryEligible"}


def export(bundle, references, directory, case_id):
    # score reparses the raw provider responses against the frozen request plan.
    # Never trust a saved score/result or include reference answers in the export.
    scored = evaluation.score(bundle, references, directory)
    case = next(c for c in bundle["cases"] if c["id"] == case_id)
    if case.get("citationPolicy") != "evidence-ids-v1" or not set(case["fields"]) <= FIELDS:
        raise ValueError("Unsupported editorial fields or citation policy")
    combined = next(c["combined"] for c in scored["cases"] if c["id"] == case_id)
    return report_from_claims(case, combined, scored["planSha256"])


def report_from_claims(case, combined, plan_sha, origin="offline-evaluation"):
    if origin not in ("offline-evaluation", "editorial-extraction"):
        raise ValueError("Unsupported report origin")
    fields = {}
    for name, field in combined["fields"].items():
        fields[name] = {
            "status": field["status"], "value": field["value"], "reason": field["reason"],
            "claims": [{
                "order": c["order"], "scope": c["scope"], "value": c["value"],
                "reason": c["scopeReason"], "conditions": c.get("conditions", []),
                "countryCode": c.get("countryCode"), "dimension": c.get("geographyDimension"),
                "basis": c.get("ruleBasis"), "role": c.get("evidenceRole"),
                "citations": c["resolvedEvidence"],
            } for c in field["claims"]],
        }
    report = {
        "schema": VERSION, "caseId": case["id"], "origin": origin,
        "sourceUrl": case["sourceUrl"], "sourceSha256": case["sourceSha256"],
        "textSha256": case["textSha256"], "planSha256": plan_sha,
        "requestedScope": case["requestedScope"],
        "geographyContext": case.get("geographyContext", {}),
        "segments": case["segments"], "fields": fields,
    }
    if len(json.dumps(report, ensure_ascii=False).encode()) > 750_000:
        raise ValueError("Report exceeds editorial import limit")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = export(evaluation.base.read_json(args.bundle), evaluation.base.read_json(args.references), args.run, args.case)
    evaluation.base.save(args.output, report)
    print(json.dumps({"caseId": report["caseId"], "fields": list(report["fields"]), "apiCalls": 0}))


if __name__ == "__main__":
    main()
