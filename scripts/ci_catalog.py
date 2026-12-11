#!/usr/bin/env python3
"""Rehearse publication offline in a disposable PR worktree.

The PR checkout is source, not a sealed release. Never rewrite its manifest to
make it look published. Verify the pinned published tree first, then assemble
checked-in datasets with current review decisions and render a separate candidate.
No acquisition, classifier API, deployment, commits, or ref updates are performed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def run(root, *args):
    subprocess.run(args, cwd=root, check=True)


def validate_inputs(root):
    """Do not let regeneration silently repair corrupt RDF/JSON source pairs."""
    from rdflib import Graph
    import semantic_config
    import validate_catalog
    import validate_shared_tags

    report = validate_catalog.ValidationReport()
    graphs = {
        f"data/{stem}.ttl": Graph().parse(root / f"data/{stem}.ttl")
        for stem in ("ontologies", "software")
    }
    payloads = {
        kind: json.loads((root / f"data/{stem}.json").read_text())
        for kind, stem in (("resource", "ontologies"), ("software", "software"))
    }
    validate_catalog.validate_json_contract_and_projection(
        graphs, payloads, semantic_config.load_source_mappings(root / "sources.ttl"), report
    )
    if report.errors:
        raise ValueError(validate_catalog.render_report(report))
    validate_shared_tags.validate(root)


def assemble(root, published, baseline_ref):
    import catalog_snapshot as catalog
    import dataset_snapshots as datasets
    import shared_tags as tags

    validate_inputs(root)
    started = catalog.utc_now()
    # Bootstrap means use precisely the datasets checked into this PR. Do not
    # pull moving snapshot branches or contact upstream sites during CI.
    with tempfile.TemporaryDirectory(prefix="okg-ci-inputs-") as directory:
        pinned = Path(directory)
        tags.write_json(pinned / "selection.json", {
            kind: {"bootstrap": True, "commit": datasets.git(root, "rev-parse", "HEAD")}
            for kind in datasets.KINDS
        })
        datasets.assemble(root, root, pinned)
        run(root, sys.executable, "scripts/generate_pages.py", "--skip-link-check",
            "--membership-baseline", str(published), "--refresh-shared-projections",
            "--reuse-assembled-projections")
        datasets.record_inputs(root, root)
        run(root, sys.executable, "scripts/validate_catalog.py", "--baseline-ref", baseline_ref)
        run(root, sys.executable, "scripts/validate_shared_tags.py")
        for command in ("finalize-jobs", "finalize"):
            run(root, sys.executable, "scripts/dataset_snapshots.py", command,
                "--directory", str(pinned), "--started-at", started)
        catalog.verify_all_manifests(root)


def prepare(repository, destination, published, baseline_ref):
    import catalog_snapshot as catalog

    repository, destination, published = (p.resolve() for p in (repository, destination, published))
    if destination == repository or repository in destination.parents:
        raise ValueError("CI candidate must be outside the source checkout")
    if destination.exists():
        raise ValueError("CI candidate destination must not already exist")
    # Check before creating/rebuilding anything. A corrupt published snapshot
    # must never be blessed by generating a replacement manifest.
    catalog.verify_all_manifests(published)
    run(repository, "git", "worktree", "add", "--detach", str(destination), "HEAD")
    # Run the worker from the candidate so module-level repository paths, review
    # stores, and subprocesses all resolve to the same source revision.
    run(destination, sys.executable, "scripts/ci_catalog.py", "assemble",
        "--published", str(published), "--baseline-ref", baseline_ref)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "assemble"))
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--published", type=Path, required=True)
    parser.add_argument("--baseline-ref", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        if args.destination is None:
            parser.error("prepare requires --destination")
        prepare(args.repository, args.destination, args.published, args.baseline_ref)
    else:
        assemble(args.repository.resolve(), args.published.resolve(), args.baseline_ref)


if __name__ == "__main__":
    main()
