#!/usr/bin/env python3
"""Score local extraction predictions. No providers, network, credentials or writes to SQL."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "database/Evaluation"
STEM = "chile-extraction-2026-12-02"
MAX_BYTES = 2_000_000
FIELDS = {
    "openToNewApplications": (bool, type(None)),
    "eligibleForChile": (bool, type(None)),
    "deadlineDate": (str, type(None)),
    "deadlineUtc": (str, type(None)),
    "cashMin": (int, float, type(None)),
    "cashMax": (int, float, type(None)),
    "currency": (str, type(None)),
    "opportunityType": (str,),
    "recommendedAction": (str,),
}
ENUMS = {
    "opportunityType": {"grant", "award", "not_funding"},
    "recommendedAction": {"review", "discard", "hold"},
}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Input exceeds 2 MB")
    return json.loads(raw, object_pairs_hook=unique_object,
                      parse_constant=lambda value: reject("Non-finite JSON number"))


def reject(message):
    raise ValueError(message)


def index_cases(document):
    if not isinstance(document, dict) or not isinstance(document.get("cases"), list):
        reject("Expected an object with cases")
    result = {}
    for item in document["cases"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            reject("Every case needs a string id")
        if item["id"] in result:
            reject("Duplicate case id")
        result[item["id"]] = item
    if not result:
        reject("Empty dataset")
    return result


def validate_value(field, value):
    # bool is an int subclass: a monetary value of true must never pass as 1.
    if field not in FIELDS or type(value) not in FIELDS[field]:
        reject("Unsupported field or value type: " + field)
    if field in ENUMS and value not in ENUMS[field]:
        reject("Unsupported enum: " + field)
    if field in ("cashMin", "cashMax") and value is not None and value < 0:
        reject("Negative monetary value")
    if type(value) is float and not math.isfinite(value):
        reject("Non-finite monetary value")
    if field == "currency" and value is not None and value not in {"USD", "CLP", "EUR"}:
        reject("Unsupported currency")
    if field in ("deadlineDate", "deadlineUtc") and value is not None:
        from datetime import datetime
        fmt = "%Y-%m-%d" if field == "deadlineDate" else "%Y-%m-%dT%H:%M:%S"
        parsed = datetime.strptime(value, fmt)
        if parsed.strftime(fmt) != value:
            reject("Non-canonical date")


def load_dataset():
    inputs = read_json(DATA / (STEM + ".inputs.json"))
    expected = read_json(DATA / (STEM + ".expected.json"))
    if inputs.get("datasetVersion") != expected.get("datasetVersion"):
        reject("Dataset version mismatch")
    sources, labels = index_cases(inputs), index_cases(expected)
    if sources.keys() != labels.keys():
        reject("Dataset coverage mismatch")
    for case_id, label in labels.items():
        fields = label.get("expected")
        if not isinstance(fields, dict) or not fields:
            reject("Missing expected fields")
        for field, value in fields.items():
            validate_value(field, value)
        if set(label.get("criticalFields", [])) != set(fields):
            reject("All fields in this initial safety corpus must be critical")
        source = sources[case_id]
        if source["asOf"] != "2026-12-02" or not source["text"].strip():
            reject("Missing dated input")
        if source["inputKind"] != "synthetic-adversarial" and not source["sources"]:
            reject("Missing primary source")
    return inputs, expected


def evaluate(inputs, expected, predictions):
    sources, labels, actual = map(index_cases, (inputs, expected, predictions))
    if predictions.get("datasetVersion") != expected["datasetVersion"]:
        reject("Prediction version mismatch")
    if actual.keys() != labels.keys():
        reject("Predictions must cover every case exactly once, with no extra cases")
    errors, fields, correct = [], 0, 0
    for case_id, label in labels.items():
        row = actual[case_id]
        if set(row) != {"id", "fields", "sourceUrls"}:
            reject("Unexpected prediction properties")
        values = row["fields"]
        if not isinstance(values, dict) or set(values) != set(label["expected"]):
            reject("Missing or additional prediction fields: " + case_id)
        urls = row["sourceUrls"]
        allowed = sources[case_id]["sources"]
        if not isinstance(urls, list) or any(not isinstance(url, str) for url in urls):
            reject("Invalid evidence list")
        if len(urls) != len(set(urls)) or not set(urls).issubset(allowed):
            reject("Invented or duplicate source URL")
        if allowed and not urls:
            reject("Missing evidence reference")
        for field, target in label["expected"].items():
            value = values[field]
            validate_value(field, value)
            fields += 1
            equal = value == target and (type(value) is type(target) or
                    type(value) in (int, float) and type(target) in (int, float))
            if equal:
                correct += 1
            else:
                errors.append({"caseId": case_id, "field": field,
                               "expected": target, "actual": value})
    return {"datasetVersion": expected["datasetVersion"], "cases": len(labels),
            "fields": fields, "correctFields": correct, "accuracy": correct / fields,
            "criticalErrors": len(errors), "errors": errors,
            "offlineFixturePass": not errors,
            "liveModelEvaluated": False, "deploymentAuthorized": False,
            "limitation": "Scores supplied predictions on editorial briefs; does not verify a live model, source retrieval, OCR, citation entailment or production quality."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate", "export-inputs", "score"])
    parser.add_argument("--predictions", type=Path)
    args = parser.parse_args()
    try:
        inputs, expected = load_dataset()
        if args.command == "validate":
            print(json.dumps({"datasetVersion": inputs["datasetVersion"],
                              "cases": len(inputs["cases"]), "valid": True,
                              "liveModelEvaluated": False}))
        elif args.command == "export-inputs":
            # Only inputs and field names; never send expected answers to a model.
            labels = index_cases(expected)
            for case in inputs["cases"]:
                case["requestedFields"] = list(labels[case["id"]]["expected"])
            print(json.dumps(inputs, ensure_ascii=False, indent=2))
        else:
            if not args.predictions:
                reject("score requires --predictions")
            report = evaluate(inputs, expected, read_json(args.predictions))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["offlineFixturePass"] else 1
        return 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(json.dumps({"valid": False, "error": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
