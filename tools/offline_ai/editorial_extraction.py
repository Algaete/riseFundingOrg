#!/usr/bin/env python3
"""Prepare, budget and extract an editorial source without evaluation answers."""
import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import conflict_evaluation as claims
import editorial_export

base = claims.base
VERSION = "editorial-extraction-2026-12-07-v2"
MAX_INPUT_BYTES = 600_000
CODE_FILES = ("editorial_extraction.py", "editorial_export.py", "conflict_evaluation.py",
              "evidence_evaluation.py", "model_evaluation.py", "evidence_blocks.py",
              "geography_policy.py", "geography_evidence.py", "support_policy.py", "deadline_policy.py",
              "evaluate.py", "full_documents.py", "ocr_review.py", "ocr/ocr_document.py")


def prepare(raw, case_id, source_url, scope, fields, geography=None):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_INPUT_BYTES:
        raise ValueError("Source text exceeds the input limit")
    text = raw.decode("utf-8", errors="strict")
    if text.startswith("\ufeff") or "\x00" in text:
        raise ValueError("Use UTF-8 text without BOM or NUL characters")
    digest = base.sha(raw)
    case = {"id": case_id, "documentId": case_id, "inputKind": "operator-text",
            "sourceUrl": source_url, "sourceSha256": digest, "textSha256": digest,
            "requestedScope": scope, "fields": fields,
            "segments": [{"id": "source", "text": text, "textSha256": digest}],
            "evidencePolicy": claims.support_policy.NAME, "citationPolicy": claims.evidence_blocks.NAME}
    if "closeDate" in fields:
        case["deadlinePolicy"] = claims.deadline_policy.NAME
    if geography:
        case.update(geographyPolicy=claims.geography_policy.NAME, geographyContext=geography,
                    geographyEvidencePolicy=claims.geography_evidence.NAME)
    package = {"version": VERSION, "case": case}
    validate(package)
    return package


def validate(package):
    if not isinstance(package, dict) or set(package) != {"version", "case"} or package["version"] != VERSION:
        raise ValueError("Invalid editorial input; evaluation references are not accepted")
    case = package["case"]
    required = {"id", "documentId", "inputKind", "sourceUrl", "sourceSha256", "textSha256",
                "requestedScope", "fields", "segments", "evidencePolicy", "citationPolicy"}
    if not isinstance(case, dict) or not required <= set(case) or set(case) - required - {"geographyPolicy", "geographyContext", "deadlinePolicy", "geographyEvidencePolicy"}:
        raise ValueError("Unexpected source metadata")
    if not isinstance(case["id"], str) or not re.fullmatch(r"[a-z0-9-]{1,100}", case["id"]) or case["documentId"] != case["id"] or case["inputKind"] != "operator-text":
        raise ValueError("Invalid source identity")
    if not isinstance(case["sourceUrl"], str) or any(ord(c) <= 32 or ord(c) == 127 for c in case["sourceUrl"]):
        raise ValueError("Invalid source URL")
    if not isinstance(case["requestedScope"], str) or not case["requestedScope"].strip():
        raise ValueError("An explicit scope is required")
    url = urlsplit(case["sourceUrl"])
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment or len(case["sourceUrl"]) > 2000:
        raise ValueError("An explicit HTTPS source URL without credentials or fragment is required")
    if not isinstance(case["fields"], list) or not set(case["fields"]) <= editorial_export.FIELDS:
        raise ValueError("Unsupported editorial field")
    if case["evidencePolicy"] != claims.support_policy.NAME or case["citationPolicy"] != claims.evidence_blocks.NAME:
        raise ValueError("Current evidence policies are required")
    if ("closeDate" in case["fields"]) != (case.get("deadlinePolicy") == claims.deadline_policy.NAME):
        raise ValueError("Closing dates require explicit calendar validation")
    if not isinstance(case["segments"], list) or len(case["segments"]) != 1 or set(case["segments"][0]) != {"id", "text", "textSha256"} or case["segments"][0]["id"] != "source":
        raise ValueError("One source text snapshot is required")
    claims.validate_source_case(case, claims.geography_policy.VERSION)
    if case.get("geographyPolicy") and case.get("geographyEvidencePolicy") != claims.geography_evidence.NAME:
        raise ValueError("Current editorial extraction requires dimension-bound geographic evidence")
    raw = case["segments"][0]["text"].encode("utf-8")
    if len(raw) > MAX_INPUT_BYTES or raw.startswith(b"\xef\xbb\xbf") or b"\x00" in raw or case["sourceSha256"] != base.sha(raw):
        raise ValueError("Source snapshot hash or size mismatch")
    claims.evidence_blocks.catalogue(case)
    return case


def plan(package, max_usd="1.00"):
    case = validate(package)
    cap = Decimal(str(max_usd))
    if not cap.is_finite() or not Decimal("0") < cap <= Decimal("1.00"):
        raise ValueError("The round limit must be positive and no greater than USD 1")
    jobs = []
    for order in ("forward", "reverse"):
        body = base.encoded(claims.request_body(case, order))
        reserved = len(body) + 16_384
        if reserved > 922_000:
            raise ValueError("Context reservation exceeded")
        jobs.append({"id": case["id"] + "__" + order, "caseId": case["id"], "order": order,
                     "model": claims.MODEL, "requestSha256": base.sha(body), "reservedInputTokens": reserved,
                     "maxOutputTokens": claims.MAX_OUTPUT,
                     "reservedUsd": str(claims.cost_upper(reserved, claims.MAX_OUTPUT))})
    total = sum(Decimal(job["reservedUsd"]) for job in jobs)
    if total > cap:
        raise ValueError("The two-reading reservation exceeds the round limit")
    code = {name: base.sha((Path(__file__).parent / name).read_bytes()) for name in CODE_FILES}
    result = {"version": VERSION, "inputSha256": base.sha(base.encoded(package)),
              "endpoint": base.ENDPOINT, "model": claims.MODEL,
              "runCapUsd": str(cap), "reservedUsd": str(total), "jobs": jobs,
              "implementationSha256": code, "ratesCheckedOn": "2026-12-07",
              "readingMethod": "two-repetitions-of-identical-input-not-independent-evidence",
              "pricingPolicy": "support-claim-conservative-estimate-v1",
              "billingLimitGuaranteed": False, "automaticRetries": 0,
              "humanReviewRequired": True, "automaticPublishingAllowed": False}
    return dict(result, planSha256=base.sha(base.encoded(result)))


def verify_plan(package, prepared):
    current = plan(package, prepared["runCapUsd"])
    if current != prepared:
        raise ValueError("Source, scope, country, request, policy or budget changed; prepare a new plan")
    return current


def run(package, prepared, output, approved_sha):
    verify_plan(package, prepared)
    if approved_sha != prepared["planSha256"]:
        raise ValueError("Approval of this exact plan hash is required")
    key = os.environ.get("OPENAI_API_KEY", "")
    if not 20 <= len(key) <= 512 or any(not 33 <= ord(c) <= 126 for c in key):
        raise ValueError("Missing API credential")
    output.mkdir(parents=True, exist_ok=False)
    base.save(output / "input.json", package)
    base.save(output / "reservation.json", dict(prepared, reservedAtUtc=base.now()))
    rows = []
    for job in prepared["jobs"]:
        body = base.encoded(claims.request_body(package["case"], job["order"]))
        if base.sha(body) != job["requestSha256"]:
            raise ValueError("Request changed after reservation")
        # Persist the attempt before the paid operation. A timeout retains the full
        # reservation. This directory can never be resumed or automatically retried.
        base.save(output / (job["id"] + ".attempt.json"), dict(job, attemptedAtUtc=base.now()))
        row, started = {"id": job["id"], "order": job["order"]}, time.monotonic()
        try:
            raw = base.send_request(body, key, "")
            with (output / (job["id"] + ".response.json")).open("xb") as handle:
                handle.write(raw); handle.flush(); os.fsync(handle.fileno())
            parsed = claims.parse_response(package["case"], raw, job)
            row.update(status="completed", responseSha256=base.sha(raw),
                       costUsdUpperEstimate=parsed["costUsdUpperEstimate"], predictionValid=parsed["predictionValid"])
        except (ValueError, KeyError, TypeError, IndexError, OSError):
            row.update(status="failed-or-uncertain", error="Provider/transport/protocol failure; full reserve retained; no retry.")
        row["latencySeconds"] = round(time.monotonic() - started, 3)
        rows.append(row)
        base.save(output / (job["id"] + ".receipt.json"), row)
        print(json.dumps({k: row.get(k) for k in ("id", "status", "costUsdUpperEstimate")}), flush=True)
        if row["status"] != "completed":
            break
    result = {"version": VERSION, "planSha256": prepared["planSha256"], "complete": len(rows) == 2 and all(r["status"] == "completed" for r in rows),
              "results": rows, "reservedUsd": prepared["reservedUsd"], "automaticRetries": 0}
    base.save(output / "run.json", result)
    return result


def export(directory):
    # Replay the stored source and raw responses, never a saved derived prediction.
    package = base.read_json(directory / "input.json")
    reservation = base.read_json(directory / "reservation.json")
    reservation.pop("reservedAtUtc")
    prepared = verify_plan(package, reservation)
    run_record = base.read_json(directory / "run.json")
    if run_record.get("complete") is not True or run_record.get("planSha256") != prepared["planSha256"] or len(run_record["results"]) != 2:
        raise ValueError("Incomplete or mismatched run")
    passes = []
    for job, row in zip(prepared["jobs"], run_record["results"]):
        if row.get("id") != job["id"] or row.get("order") != job["order"] or row.get("status") != "completed":
            raise ValueError("Missing or reordered response receipt")
        attempt = base.read_json(directory / (job["id"] + ".attempt.json"))
        attempt.pop("attemptedAtUtc")
        if attempt != job:
            raise ValueError("Attempt differs from the reserved request")
        path = directory / (job["id"] + ".response.json")
        if path.stat().st_size > base.MAX_RESPONSE_BYTES:
            raise ValueError("Oversized provider response")
        raw = path.read_bytes()
        if base.sha(raw) != row.get("responseSha256"):
            raise ValueError("Stored response changed")
        passes.append(dict(claims.parse_response(package["case"], raw, job), order=job["order"], status="completed"))
    combined = claims.aggregate(package["case"], passes)
    return editorial_export.report_from_claims(package["case"], combined, prepared["planSha256"], "editorial-extraction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--text", type=Path, required=True)
    prep.add_argument("--id", required=True)
    prep.add_argument("--source-url", required=True)
    prep.add_argument("--scope", required=True)
    prep.add_argument("--field", action="append", choices=sorted(editorial_export.FIELDS), required=True)
    prep.add_argument("--applicant-country")
    prep.add_argument("--project-country")
    prep.add_argument("--output", type=Path, required=True)
    budget = sub.add_parser("plan")
    budget.add_argument("--input", type=Path, required=True)
    budget.add_argument("--max-usd", default="1.00")
    budget.add_argument("--output", type=Path, required=True)
    execute = sub.add_parser("run")
    execute.add_argument("--input", type=Path, required=True)
    execute.add_argument("--plan", type=Path, required=True)
    execute.add_argument("--approved-plan-sha256", required=True)
    execute.add_argument("--output", type=Path, required=True)
    replay = sub.add_parser("export")
    replay.add_argument("--run", type=Path, required=True)
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        if args.text.stat().st_size > MAX_INPUT_BYTES:
            raise ValueError("Source text exceeds the input limit")
        geography = {k: v for k, v in (("applicantCountry", args.applicant_country), ("projectCountry", args.project_country)) if v is not None}
        result = prepare(args.text.read_bytes(), args.id, args.source_url, args.scope, args.field, geography)
    elif args.command == "plan":
        result = plan(base.read_json(args.input), args.max_usd)
    elif args.command == "run":
        result = run(base.read_json(args.input), base.read_json(args.plan), args.output, args.approved_plan_sha256)
        print(json.dumps({"complete": result["complete"], "reservedUsd": result["reservedUsd"]}))
        return 0 if result["complete"] else 1
    else:
        result = export(args.run)
    base.save(args.output, result)
    print(json.dumps({k: result[k] for k in ("version", "schema", "planSha256", "reservedUsd", "origin") if k in result}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError):
        print(json.dumps({"status": "stopped", "reason": "Invalid or changed input, plan or response; no automatic retry."}))
        raise SystemExit(2)
