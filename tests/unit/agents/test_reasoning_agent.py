import pytest

from app.agents import reasoning_agent
from app.agents.state import ExtractedClaim, RankedEvidence
from app.models.enums import Stance, Verdict


@pytest.mark.asyncio
async def test_produces_valid_verdict_and_bounded_certainty(base_state, providers):
    base_state.claims = [ExtractedClaim(text="orig", normalized_text="hot water cures covid")]
    base_state.ranked_evidence = [
        RankedEvidence(claim_snippet="False: ...", stance=Stance.contradicts, relevance_score=0.9, rank=1)
    ]
    result = await reasoning_agent.run(base_state, providers)
    assert isinstance(result.reasoning.verdict, Verdict)
    assert 0.0 <= result.reasoning.certainty <= 1.0
    assert result.reasoning.rationale


@pytest.mark.asyncio
async def test_handles_no_evidence_gracefully(base_state, providers):
    base_state.input_text = "some unverifiable claim"
    result = await reasoning_agent.run(base_state, providers)
    assert isinstance(result.reasoning.verdict, Verdict)


def test_prompt_marks_live_search_and_includes_image_findings(base_state):
    from app.agents.state import ImageAnalysisResult

    base_state.input_text = None
    base_state.ranked_evidence = [
        RankedEvidence(claim_snippet="X is CM", stance=Stance.supports, relevance_score=0.9, rank=1, is_live_search=True)
    ]
    base_state.image_analysis = ImageAnalysisResult(
        ocr_text="Breaking: X resigns", reverse_matches=[], ai_generated_probability=0.97,
        c2pa_has_manifest=True, c2pa_generator="DALL-E", c2pa_is_ai_indicated=True,
    )
    prompt = reasoning_agent._build_user_prompt(base_state)
    assert "[Live web search]" in prompt
    assert "AI-generated image probability: 0.97" in prompt
    assert "AI-generated per manifest: True" in prompt
    assert "Breaking: X resigns" in prompt
