import asyncio

from app.agents.state import ImageAnalysisResult, PipelineState, ProviderCallRecord
from app.logging_conf import get_logger
from app.models.enums import ProviderName
from app.providers.base import OCRResult
from app.providers.bundle import Providers
from app.services import c2pa_service

logger = get_logger(__name__)


async def run(state: PipelineState, providers: Providers) -> PipelineState:
    if state.input_image_bytes is None:
        return state

    # Each check is independent and best-effort: one provider failing (quota,
    # timeout) must not throw away the others' findings or the whole verdict.
    try:
        ocr_result = await providers.image_search.extract_text(state.input_image_bytes)
        state.provider_calls.append(ProviderCallRecord(provider=ProviderName.google_vision, endpoint="extract_text"))
    except Exception:
        logger.exception("image_ocr_failed")
        ocr_result = OCRResult(text="")

    try:
        matches = await providers.image_search.reverse_image_search(state.input_image_bytes)
        state.provider_calls.append(
            ProviderCallRecord(provider=ProviderName.google_vision, endpoint="reverse_image_search")
        )
    except Exception:
        logger.exception("reverse_image_search_failed")
        matches = []

    try:
        ai_detection = await providers.ai_detection.detect(state.input_image_bytes)
        state.provider_calls.append(ProviderCallRecord(provider=ProviderName.sightengine, endpoint="detect"))
    except Exception:
        logger.exception("ai_detection_failed")
        ai_detection = None

    # C2PA is a local metadata read, not an external provider call (no
    # network/API key involved) - not recorded as a ProviderCallRecord. It's
    # a synchronous native parse, so keep it off the event loop.
    c2pa_result = await asyncio.to_thread(c2pa_service.check_manifest, state.input_image_bytes)

    state.image_analysis = ImageAnalysisResult(
        ocr_text=ocr_result.text,
        reverse_matches=matches,
        ai_generated_probability=ai_detection.ai_generated_probability if ai_detection else None,
        ai_generated_reasoning=ai_detection.reasoning if ai_detection else None,
        c2pa_has_manifest=c2pa_result.has_manifest,
        c2pa_generator=c2pa_result.generator,
        c2pa_digital_source_type=c2pa_result.digital_source_type,
        c2pa_is_ai_indicated=c2pa_result.is_ai_indicated,
        c2pa_summary=c2pa_result.summary,
    )
    return state
