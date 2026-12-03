#!/usr/bin/env python3
"""Run the two pinned scan evaluations in a bounded local container, without network access."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import uuid

from full_documents import dataset

LANGUAGES = {"fondave-2027-pdf": "spa", "amphibian-emergency-pdf": "eng"}


def container_command(image, name, sources, output, case, psm=3):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image) or psm not in {3, 6, 11}:
        raise ValueError("Use the immutable local image ID, not a mutable tag")
    return ["docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "128",
            "--memory", "1g", "--cpus", "2", "--user", f"{os.getuid()}:{os.getgid()}",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "--mount", f"type=bind,source={sources},target=/sources,readonly",
            "--mount", f"type=bind,source={output},target=/output", image,
            "--input", "/sources/" + case["file"], "--sha256", case["sourceSha256"],
            "--output", "/output/" + case["id"], "--language", LANGUAGES[case["id"]], "--psm", str(psm)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--source-directory", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--psm", type=int, choices=[3, 6, 11], default=3)
    args = parser.parse_args()
    try:
        inputs, _ = dataset()
        sources = args.source_directory.resolve(strict=True)
        output = args.output_directory.resolve()
        if "," in str(sources) + str(output) or not sources.is_dir():
            raise ValueError("Unsupported mount path")
        output.mkdir(parents=True, exist_ok=True)
        for case in inputs["cases"]:
            if case["id"] not in LANGUAGES:
                continue
            if (output / case["id"]).exists():
                raise ValueError("Preserve previous OCR captures; choose a new output directory")
            name = "rf-ocr-" + uuid.uuid4().hex
            command = container_command(args.image, name, sources, output, case, args.psm)
            with (output / (case["id"] + ".log")).open("w") as log:
                try:
                    result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                            timeout=1800, check=False)
                    if result.returncode:
                        raise ValueError("Local OCR container failed")
                finally:
                    # A client timeout must not leave our OCR container consuming resources.
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30, check=False)
            proof = {"caseId": case["id"], "imageId": args.image, "network": "none",
                     "readOnlyRoot": True, "sourceMountReadOnly": True, "memory": "1g",
                     "cpus": 2, "pageSegmentationMode": args.psm,
                     "providerCalls": 0, "editorialReviewRequired": True}
            (output / (case["id"] + ".execution.json")).write_text(json.dumps(proof, indent=2) + "\n")
            print(json.dumps({"caseId": case["id"], "captured": True, "reviewRequired": True}), flush=True)
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired):
        print(json.dumps({"complete": False, "error": "Local OCR did not complete; inspect the task logs"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
