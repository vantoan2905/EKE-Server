"""Experiment and evaluation HTTP API."""

import json
import time
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from eke_ops.api.dependencies import get_experiment_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import (
    CaseResultResponse,
    DatasetValidationResponse,
    ExperimentCreate,
    ExperimentResponse,
    RunCreate,
    RunResponse,
)
from .experiment_not_found import ExperimentNotFound
from .experiment_rejected import ExperimentRejected
from .service import ExperimentService

TERMINAL = {"succeeded", "failed", "illustrative"}
EVENT_POLL_SECONDS = 1.0
EVENT_TIMEOUT_SECONDS = 600

ServiceDep = Annotated[ExperimentService, Depends(get_experiment_service)]
PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]


def _call(operation):
    try:
        return operation()
    except ExperimentNotFound as exc:
        raise HTTPException(404, "Not found") from exc
    except ExperimentRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except AuthorizationDenied as exc:
        raise HTTPException(403, "experiment access denied") from exc


class ExperimentController(APIRouter):
    def __init__(self) -> None:
        super().__init__(tags=["Experiments"])
        routes = [
            ("/experiments", self.list_experiments, "GET", list[ExperimentResponse], 200),
            ("/experiments", self.create_experiment, "POST", ExperimentResponse, 201),
            ("/experiments/{experiment_id}", self.get_experiment, "GET", ExperimentResponse, 200),
            ("/experiments/{experiment_id}/runs", self.list_runs, "GET", list[RunResponse], 200),
            ("/experiments/{experiment_id}/runs", self.create_run, "POST", RunResponse, 201),
            ("/runs/{run_id}", self.get_run, "GET", RunResponse, 200),
            ("/runs/{run_id}/events", self.run_events, "GET", None, 200),
            ("/runs/{run_id}/results", self.results, "GET", list[CaseResultResponse], 200),
            (
                "/evaluation/datasets/{dataset_id}/validation",
                self.validate_dataset,
                "GET",
                DatasetValidationResponse,
                200,
            ),
        ]
        for path, endpoint, method, model, status in routes:
            self.add_api_route(
                path,
                endpoint,
                methods=[method],
                response_model=model,
                status_code=status,
                summary=(endpoint.__doc__ or "").strip().splitlines()[0],
            )

    def list_experiments(
        self, principal: PrincipalDep, service: ServiceDep
    ) -> list[ExperimentResponse]:
        """List experiments in your organization."""
        return [
            ExperimentResponse.of(item)
            for item in _call(lambda: service.list_experiments(principal))
        ]

    def create_experiment(
        self, body: ExperimentCreate, principal: PrincipalDep, service: ServiceDep
    ) -> ExperimentResponse:
        """Create an experiment over the current version of a dataset."""
        return ExperimentResponse.of(
            _call(
                lambda: service.create_experiment(
                    principal,
                    body.name,
                    body.dataset_id,
                    [item.record() for item in body.configurations],
                )
            )
        )

    def get_experiment(
        self, experiment_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> ExperimentResponse:
        """Show an experiment and its configurations."""
        return ExperimentResponse.of(
            _call(lambda: service.get_experiment(principal, experiment_id))
        )

    def list_runs(
        self, experiment_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> list[RunResponse]:
        """List an experiment's runs, newest first."""
        return [
            RunResponse.of(item)
            for item in _call(lambda: service.list_runs(principal, experiment_id))
        ]

    def create_run(
        self, experiment_id: str, body: RunCreate, principal: PrincipalDep, service: ServiceDep
    ) -> RunResponse:
        """Run every dataset case with one configuration.

        By default the run executes in the request. With `background: true` it is
        queued for the worker and returned as `queued`; follow it with
        `GET /runs/{id}` or `GET /runs/{id}/events`. Every run is stored whether it
        succeeds or fails.
        Each case is answered as the case's user, and any retrieved or cited chunk
        that user may not read is reported as an access violation.
        """
        return RunResponse.of(
            _call(
                lambda: service.start_run(
                    principal, experiment_id, body.configuration_id, body.background
                )
            )
        )

    def get_run(self, run_id: str, principal: PrincipalDep, service: ServiceDep) -> RunResponse:
        """Show a run's configuration snapshot, versions and summary metrics."""
        return RunResponse.of(_call(lambda: service.get_run(principal, run_id)))

    def run_events(
        self, run_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> StreamingResponse:
        """Stream run status changes as server-sent events until the run finishes."""
        first = _call(lambda: service.get_run(principal, run_id))

        def events() -> Iterator[str]:
            run, last, deadline = first, None, time.monotonic() + EVENT_TIMEOUT_SECONDS
            while True:
                if run.status != last:
                    last = run.status
                    payload = RunResponse.of(run).model_dump(mode="json")
                    yield f"event: status\ndata: {json.dumps(payload)}\n\n"
                if run.status in TERMINAL or time.monotonic() > deadline:
                    return
                time.sleep(EVENT_POLL_SECONDS)
                run = service.get_run(principal, run_id)

        return StreamingResponse(events(), media_type="text/event-stream")

    def results(
        self, run_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> list[CaseResultResponse]:
        """List per-case results of a run."""
        return [
            CaseResultResponse.of(item)
            for item in _call(lambda: service.list_results(principal, run_id))
        ]

    def validate_dataset(
        self, dataset_id: str, principal: PrincipalDep, service: ServiceDep
    ) -> DatasetValidationResponse:
        """Check a dataset's users, expected evidence and expected citations."""
        dataset, issues = _call(lambda: service.validate_dataset(principal, dataset_id))
        return DatasetValidationResponse.of(dataset, issues)


router = ExperimentController()
