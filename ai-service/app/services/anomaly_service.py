"""Orchestration service for PharmaTrace AI snapshot analysis."""

from datetime import datetime, timezone

from app.core.config import get_settings
from app.graph.builder import SupplyChainGraphBuilder
from app.graph.features import extract_features_from_graph
from app.models.loader import ModelRegistry
from app.models.predictor import ModelPredictor
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalysisSummary, AnalyzeResponse, ModelMetadata


class ContractVersionConflictError(ValueError):
    """Raised when the request contract_version is unsupported."""


class ModelNotReadyError(RuntimeError):
    """Raised when inference is attempted while the model artifact is unavailable."""


class AnomalyAnalysisService:
    """Coordinates validation, graph building, feature extraction, and ML scoring."""

    def __init__(self, registry: ModelRegistry) -> None:
        self.registry = registry
        self.graph_builder = SupplyChainGraphBuilder()

    def analyze(self, request: AnalyzeRequest) -> AnalyzeResponse:
        settings = get_settings()
        if request.contract_version != settings.contract_version:
            raise ContractVersionConflictError(
                f"Unsupported contract_version '{request.contract_version}'. Expected '{settings.contract_version}'."
            )

        if not self.registry.is_ready or self.registry.bundle is None:
            raise ModelNotReadyError("The inference model is not currently available.")

        bundle = self.registry.bundle
        built = self.graph_builder.build(request.snapshot)
        features_df, contexts = extract_features_from_graph(built)

        predictor = ModelPredictor(bundle)
        predictions = predictor.predict(
            features_df,
            contexts,
            score_threshold=bundle.default_threshold,
        )

        return AnalyzeResponse(
            contract_version=settings.contract_version,
            request_id=request.request_id,
            status="success",
            model=ModelMetadata(
                name=bundle.model_name,
                version=bundle.model_version,
                approach=bundle.approach,
            ),
            analysis=AnalysisSummary(
                analyzed_entities=len(request.snapshot.packages),
                analyzed_events=len(request.snapshot.events),
                anomalies_found=len(predictions),
                generated_at=datetime.now(timezone.utc),
            ),
            predictions=predictions,
        )
