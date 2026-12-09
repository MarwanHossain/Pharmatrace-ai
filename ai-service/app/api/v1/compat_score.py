"""Express ai.service.js compatibility endpoints (/api/v1/health, /api/v1/score, /api/v1/score/batch)."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.core.security import verify_service_token
from app.graph.builder import SupplyChainGraphBuilder
from app.graph.features import extract_features_from_graph
from app.models.loader import model_registry
from app.models.predictor import ModelPredictor, map_score_to_severity
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.schemas.request import (
    OrganizationInput,
    PackageInput,
    ShipmentInput,
    ShipmentPackageInput,
    SupplyChainSnapshot,
    TraceabilityEventInput,
)
from app.schemas.score import (
    CompatBatchScoreRequest,
    CompatBatchScoreResponse,
    CompatHealthResponse,
    CompatScoreRequest,
    CompatScoreResponse,
)


router = APIRouter(prefix="/api/v1", tags=["express-integration"])

DECISION_SUPPORT_NOTICE = (
    "Advisory AI decision-support signal only. Anomaly scores do not constitute proof of "
    "counterfeiting or fraud; authorized investigators remain responsible for regulatory action."
)

_ALLOWED_ORG_TYPES = {"manufacturer", "distributor", "wholesaler", "pharmacy"}
_ALLOWED_PKG_STATUSES = {
    "available",
    "in_transit",
    "accepted",
    "quarantined",
    "dispensed",
    "rejected",
    "missing",
}


def _parse_dt(raw: str | None, fallback: datetime) -> datetime:
    if not raw:
        return fallback
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return fallback


def _score_single_item(item: CompatScoreRequest) -> CompatScoreResponse:
    assert model_registry.bundle is not None
    bundle = model_registry.bundle
    now_dt = datetime.now(timezone.utc)

    orgs: list[OrganizationInput] = []
    seen_orgs: set[str] = set()
    for o in item.organizations:
        otype = o.org_type.strip().lower()
        if otype not in _ALLOWED_ORG_TYPES:
            otype = "wholesaler"
        orgs.append(
            OrganizationInput(
                organization_ref=o.id,
                organization_type=otype,
                pharmacy_classification=o.pharmacy_classification,
                status="active" if o.license_active else "suspended",
            )
        )
        seen_orgs.add(o.id)

    custodian_org = item.custodian_org_id or (orgs[-1].organization_ref if orgs else "ORG-UNKNOWN")
    if custodian_org not in seen_orgs:
        orgs.append(
            OrganizationInput(
                organization_ref=custodian_org,
                organization_type="wholesaler",
                status="active",
            )
        )
        seen_orgs.add(custodian_org)

    pkg_status = item.status.strip().lower()
    if pkg_status == "in_custody":
        pkg_status = "accepted"
    elif pkg_status not in _ALLOWED_PKG_STATUSES:
        pkg_status = "available"

    alloc_type = "GOVERNMENT" if str(item.allocation_type).upper() == "GOVERNMENT" else "COMMERCIAL"

    events: list[TraceabilityEventInput] = []
    shipments_map: dict[str, ShipmentInput] = {}
    for idx, ev in enumerate(item.events):
        actor_org = ev.actor_org_id or custodian_org
        if actor_org not in seen_orgs:
            orgs.append(OrganizationInput(organization_ref=actor_org, organization_type="wholesaler"))
            seen_orgs.add(actor_org)
        if ev.target_org_id and ev.target_org_id not in seen_orgs:
            orgs.append(OrganizationInput(organization_ref=ev.target_org_id, organization_type="wholesaler"))
            seen_orgs.add(ev.target_org_id)

        events.append(
            TraceabilityEventInput(
                event_ref=str(ev.id if ev.id is not None else f"EVT-{idx+1}"),
                event_type=ev.event_type,
                package_ref=ev.serial or item.serial,
                shipment_ref=ev.shipment_ref,
                actor_org_ref=actor_org,
                target_org_ref=ev.target_org_id,
                occurred_at=_parse_dt(ev.created_at, now_dt),
                attributes=ev.event_payload,
            )
        )
        if ev.shipment_ref and ev.shipment_ref not in shipments_map and ev.target_org_id:
            from_org, to_org = (
                (actor_org, ev.target_org_id)
                if ev.event_type.upper() == "DISPATCHED"
                else (ev.target_org_id, actor_org)
            )
            shipments_map[ev.shipment_ref] = ShipmentInput(
                shipment_ref=ev.shipment_ref,
                from_org_ref=from_org,
                to_org_ref=to_org,
                status="accepted",
            )

    shipment_packages: list[ShipmentPackageInput] = []
    if item.expected_qty > item.received_qty:
        qty_ship_ref = next(iter(shipments_map.keys()), "SHIP-QTY-DISCREPANCY")
        if qty_ship_ref not in shipments_map:
            shipments_map[qty_ship_ref] = ShipmentInput(
                shipment_ref=qty_ship_ref,
                from_org_ref=orgs[0].organization_ref,
                to_org_ref=custodian_org,
                status="reconciliation_required",
            )
        shipment_packages.append(
            ShipmentPackageInput(
                shipment_ref=qty_ship_ref,
                package_ref=item.serial,
                disposition_status="missing",
                scanned_at_receiving=False,
            )
        )

    snapshot = SupplyChainSnapshot(
        organizations=orgs,
        packages=[
            PackageInput(
                package_ref=item.serial,
                batch_ref=f"BATCH-{item.serial}",
                status=pkg_status,  # type: ignore[arg-type]
                custodian_org_ref=custodian_org,
                verify_count=item.verify_count,
                allocation_type=alloc_type,  # type: ignore[arg-type]
            )
        ],
        shipments=list(shipments_map.values()),
        shipment_packages=shipment_packages,
        events=events,
    )

    built = SupplyChainGraphBuilder().build(snapshot)
    features_df, contexts = extract_features_from_graph(built)

    predictor = ModelPredictor(bundle)
    scores, baseline_scores = predictor.score_all(features_df)
    raw_prob = round(float(scores[0]), 4) if len(scores) else 0.0
    baseline_prob = round(float(baseline_scores[0]), 4) if len(baseline_scores) else 0.0

    # Incorporate explicit non-graph Express operational indicators (inactive org license / expiry)
    signals: list[str] = []
    for o in item.organizations:
        if not o.license_active:
            signals.append(f"Inactive or suspended license for organization {o.id}")
            raw_prob = max(raw_prob, 0.72)
    if item.days_to_expiry < 0:
        signals.append(f"Package past expiration date ({item.days_to_expiry} days)")
        raw_prob = max(raw_prob, 0.65)
    if item.expected_qty > item.received_qty:
        signals.append(
            f"Shipment quantity discrepancy: expected {item.expected_qty}, received {item.received_qty}"
        )

    contributors = predictor._top_contributors(contexts[0].feature_row) if contexts else []
    for c in contributors:
        if c.description not in signals:
            signals.append(c.description)

    risk_score = int(round(min(1.0, max(0.0, raw_prob)) * 100))
    baseline_risk_score = int(round(min(1.0, max(0.0, baseline_prob)) * 100))
    risk_level = map_score_to_severity(raw_prob)
    is_anomalous = raw_prob >= bundle.default_threshold

    feature_summary = (
        {k: round(float(v), 4) for k, v in contexts[0].feature_row.items()} if contexts else {}
    )

    return CompatScoreResponse(
        serial=item.serial,
        entity_type=item.entity_type,
        entity_id=item.entity_id or item.serial,
        risk_score=risk_score,
        raw_probability=round(raw_prob, 4),
        baseline_risk_score=baseline_risk_score,
        risk_level=risk_level,
        is_anomalous_pattern=bool(is_anomalous),
        model_name=bundle.model_name,
        model_version=bundle.model_version,
        signals=signals,
        feature_summary=feature_summary,
        decision_support_notice=DECISION_SUPPORT_NOTICE,
    )


@router.get("/health", response_model=CompatHealthResponse)
def compat_health() -> CompatHealthResponse:
    """Health endpoint matching Express checkAiHealth()."""
    version = model_registry.bundle.model_version if model_registry.bundle else "1.0.0"
    return CompatHealthResponse(
        status="ok",
        service="pharmatrace-ai-service",
        version=version,
        model_loaded=model_registry.is_ready,
    )


@router.post(
    "/score",
    response_model=CompatScoreResponse,
    responses={401: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def compat_score_single(
    payload: CompatScoreRequest,
    request: Request,
    _: str = Depends(verify_service_token),
) -> CompatScoreResponse | JSONResponse:
    """Single-package scoring endpoint matching Express scorePackageWithAi()."""
    if not model_registry.is_ready or model_registry.bundle is None:
        err = ErrorResponse(
            request_id=getattr(request.state, "request_id", "compat-score"),
            error=ErrorDetail(
                code="MODEL_NOT_READY",
                message="The inference model is not currently available.",
            ),
        )
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=err.model_dump())

    return _score_single_item(payload)


@router.post(
    "/score/batch",
    response_model=CompatBatchScoreResponse,
    responses={401: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def compat_score_batch(
    payload: CompatBatchScoreRequest,
    request: Request,
    _: str = Depends(verify_service_token),
) -> CompatBatchScoreResponse | JSONResponse:
    """Batch scoring endpoint matching Express scoreBatchWithAi()."""
    if not model_registry.is_ready or model_registry.bundle is None:
        err = ErrorResponse(
            request_id=getattr(request.state, "request_id", "compat-batch"),
            error=ErrorDetail(
                code="MODEL_NOT_READY",
                message="The inference model is not currently available.",
            ),
        )
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=err.model_dump())

    results = [_score_single_item(item) for item in payload.items]
    return CompatBatchScoreResponse(count=len(results), results=results)
