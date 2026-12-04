from pydantic import BaseModel

from app.agents._call_logging import llm_provider_name
from app.agents.prompts import load as load_prompt
from app.agents.state import PipelineState, ProviderCallRecord, ReasoningResult
from app.models.enums import Verdict
from app.providers.bundle import Providers

SYSTEM_PROMPT = load_prompt("reasoning_agent")


class _ReasoningSchema(BaseModel):
    verdict: Verdict
    rationale: str
    certainty: float = 0.5


def _build_user_prompt(state: PipelineState) -> str:
    claim_text = state.claims[0].normalized_text if state.claims else (state.input_text or "(no text claim - image only)")
    if state.ranked_evidence:
        evidence_lines = "\n".join(
            f"- [{e.stance.value}]{' [Live web search]' if e.is_live_search else ''} {e.claim_snippet} "
            f"(source: {e.source_domain or 'unknown'}, relevance={e.relevance_score})"
            for e in state.ranked_evidence
        )
    else:
        evidence_lines = "No evidence was found."
    prompt = f"Claim: {claim_text}\n\nEvidence:\n{evidence_lines}"
    image_lines = _image_findings(state)
    if image_lines:
        prompt += "\n\nImage findings:\n" + "\n".join(image_lines)
    return prompt


def _image_findings(state: PipelineState) -> list:
    """The image branch's own results (AI-generation detection, C2PA, OCR)
    used to never reach the verdict, so a caption-less AI-generated image
    could be called TRUE/UNVERIFIABLE while the same reply said it looked
    AI-generated."""
    ia = state.image_analysis
    if ia is None:
        return []
    lines = []
    if ia.ai_generated_probability is not None:
        lines.append(f"- AI-generated image probability: {ia.ai_generated_probability:.2f}")
    if ia.c2pa_has_manifest:
        lines.append(
            f"- C2PA content credentials present (generator: {ia.c2pa_generator or 'unknown'}, "
            f"AI-generated per manifest: {bool(ia.c2pa_is_ai_indicated)})"
        )
    if ia.ocr_text:
        lines.append(f"- Text visible in the image: {ia.ocr_text[:500]}")
    lines.append(f"- Reverse image search matches: {len(ia.reverse_matches)}")
    return lines


async def run(state: PipelineState, providers: Providers) -> PipelineState:
    response = await providers.llm.generate(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=_build_user_prompt(state),
        response_schema=_ReasoningSchema,
        # The verdict itself should be as consistent as possible for the
        # same evidence - confirmed live that the default temperature let
        # an identical claim/evidence pair flip between a correct and an
        # incorrect verdict from one call to the next on genuinely
        # conflicting evidence. Rationale wording can still vary a little
        # at this temperature; the verdict/certainty are what matter most
        # here and benefit from low variance, not creative phrasing.
        temperature=0.0,
    )
    state.provider_calls.append(
        ProviderCallRecord(provider=llm_provider_name(response), endpoint="generate:reasoning_agent")
    )
    parsed = _ReasoningSchema.model_validate(response.parsed)
    certainty = min(1.0, max(0.0, parsed.certainty))
    state.reasoning = ReasoningResult(verdict=parsed.verdict, rationale=parsed.rationale, certainty=certainty)
    return state
