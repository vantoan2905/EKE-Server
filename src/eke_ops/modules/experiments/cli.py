"""Run an experiment's configurations from the command line and compare them.

    uv run eke-ops-eval                       # every configuration of the demo experiment
    uv run eke-ops-eval -c config-keyword     # one configuration
    uv run eke-ops-eval --json                # machine-readable output

The exit status is 1 when any run reports an access violation, an invalid
citation or an invalid dataset, so the command can guard CI. Runs whose retriever is not implemented
yet are reported as failed without changing the exit status.
"""

import argparse
import json
import sys

from eke_ops.modules.evaluation import validate_dataset

COLUMNS = (
    ("recall_at_k", "Recall@K"),
    ("mrr", "MRR"),
    ("ndcg_at_k", "nDCG@K"),
    ("citation_precision", "Cite P"),
    ("answer_f1", "Ans F1"),
    ("key_fact_recall", "Facts"),
    ("faithfulness", "Faithful"),
    ("abstention_accuracy", "Abstain"),
    ("access_violations", "Violations"),
    ("latency_ms_mean", "ms"),
)


def _cell(value) -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eke-ops-eval", description=__doc__.split("\n")[0])
    parser.add_argument("-e", "--experiment", default="experiment-atlas-demo")
    parser.add_argument(
        "-c", "--configuration", action="append", help="configuration ID; repeat to select several"
    )
    parser.add_argument("--json", action="store_true", help="print runs and results as JSON")
    args = parser.parse_args(argv)

    from eke_ops.api.dependencies import ApplicationServices
    from eke_ops.core.config import settings
    from eke_ops.infrastructure.database.session import create_database

    engine = create_database(settings.database_url)
    try:
        services = ApplicationServices(settings, engine)
        service = services.experiments
        experiment = service.store.get_experiment(args.experiment)
        if experiment is None:
            print(f"experiment not found: {args.experiment}", file=sys.stderr)
            return 2
        dataset = service.store.load_dataset(experiment.dataset_id)
        issues = (
            validate_dataset(dataset, service.find_principal, service.readable_chunks)
            if dataset
            else []
        )
        selected = args.configuration or [item.id for item in experiment.configurations]
        unknown = [item for item in selected if experiment.configuration(item) is None]
        if unknown:
            print(f"unknown configuration: {', '.join(unknown)}", file=sys.stderr)
            return 2
        runs = [service.runner.run(experiment, experiment.configuration(item)) for item in selected]
        results = {run.id: service.store.list_results(run.id) for run in runs}
    finally:
        engine.dispose()

    if args.json:
        from dataclasses import asdict

        print(
            json.dumps(
                [
                    {**asdict(run), "results": [asdict(item) for item in results[run.id]]}
                    for run in runs
                ],
                default=str,
                indent=2,
            )
        )
    else:
        print(f"{experiment.name or experiment.id}")
        if dataset:
            print(
                f"dataset {dataset.id} v{dataset.version}, {len(dataset.cases)} cases, "
                f"{dataset.checksum[:19]}"
            )
        for issue in issues:
            print(f"  dataset issue: {issue.case_id} {issue.code} {', '.join(issue.chunk_ids)}")
        header = ["Configuration", "Status", *(label for _, label in COLUMNS)]
        rows = [
            [
                run.configuration_id,
                run.status if not run.error else f"{run.status} ({run.error})",
                *(_cell(run.metrics.get(key)) for key, _ in COLUMNS),
            ]
            for run in runs
        ]
        widths = [max(len(str(row[i])) for row in [header, *rows]) for i in range(len(header))]
        for row in [header, *rows]:
            print(
                "  ".join(str(cell).ljust(width) for cell, width in zip(row, widths, strict=True))
            )
        for run in runs:
            print(f"run {run.id}: {run.configuration_id}, code {run.code_version}")
            for item in results[run.id]:
                if item.access_violation_chunk_ids:
                    print(
                        f"  ACCESS VIOLATION {item.case_id}: "
                        + ", ".join(item.access_violation_chunk_ids)
                    )

    violated = any(
        run.metrics.get("access_violations") or run.metrics.get("invalid_citation_cases")
        for run in runs
    )
    invalid = bool(issues) or any(run.error == "dataset_invalid" for run in runs)
    return 1 if violated or invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
