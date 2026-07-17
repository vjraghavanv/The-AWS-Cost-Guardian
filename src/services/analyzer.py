"""Bedrock analyzer service for AI-powered cost analysis."""

import json
import logging

import boto3

from src.models.analysis import AnalysisResult, Recommendation
from src.models.exceptions import AnalysisError
from src.models.resources import ResourceInventory
from src.prompts.analysis_prompt import build_analysis_prompt
from src.utils.retry import with_retry

logger = logging.getLogger(__name__)

NOVA_LITE_MODEL_ID = "amazon.nova-lite-v1:0"


def analyze_inventory(inventory: ResourceInventory) -> AnalysisResult:
    """Send resource inventory to Nova Lite for cost analysis.

    Serializes the inventory to JSON, injects it into the prompt template,
    calls Bedrock InvokeModel, and parses the response into an AnalysisResult.

    If the inventory has no items, skips the Bedrock call and returns an
    empty AnalysisResult.

    Args:
        inventory: The scanned resource inventory to analyze.

    Returns:
        AnalysisResult with recommendations parsed from Nova Lite response.

    Raises:
        AnalysisError: If the Bedrock API call fails after all retries.
    """
    if not inventory.items:
        logger.info("Empty inventory, skipping Bedrock analysis.")
        return AnalysisResult(
            scan_timestamp=inventory.scan_timestamp,
            total_estimated_monthly_savings=0.0,
            idle_resources=[],
            underutilized_resources=[],
            top_actions=[],
            all_recommendations=[],
            summary="No resources found to analyze.",
        )

    inventory_json = json.dumps(inventory.to_dict(), indent=2)
    prompt = build_analysis_prompt(inventory_json)

    try:
        response_body = _invoke_bedrock(prompt)
    except Exception as exc:
        raise AnalysisError(
            f"Bedrock analysis failed after retries: {exc}"
        ) from exc

    return _parse_response(response_body, inventory.scan_timestamp)


@with_retry(
    max_retries=3,
    base_delay=1.0,
    max_delay=30.0,
    exceptions=(Exception,),
    logger=logger,
)
def _invoke_bedrock(prompt: str) -> dict:
    """Call Bedrock InvokeModel API with the analysis prompt.

    Args:
        prompt: The complete prompt string to send to Nova Lite.

    Returns:
        Parsed JSON response body from Bedrock.

    Raises:
        Exception: On any Bedrock API failure (caught by retry decorator).
    """
    client = boto3.client("bedrock-runtime")

    request_body = json.dumps(
        {
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": prompt}],
                }
            ],
            "inferenceConfig": {
                "maxTokens": 4096,
                "temperature": 0.1,
            },
        }
    )

    response = client.invoke_model(
        modelId=NOVA_LITE_MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=request_body,
    )

    response_bytes = response["body"].read()
    response_json = json.loads(response_bytes)

    # Extract text content from Nova Lite response structure
    output_text = response_json["output"]["message"]["content"][0]["text"]

    # Strip markdown code fences if present (Nova sometimes wraps JSON in ```json ... ```)
    text = output_text.strip()
    if text.startswith("```"):
        # Remove opening fence (```json or ```)
        first_newline = text.index("\n")
        text = text[first_newline + 1:]
        # Remove closing fence
        if text.endswith("```"):
            text = text[:-3].strip()

    # Parse the JSON from the model's text response
    return json.loads(text)


def _parse_response(response_body: dict, scan_timestamp: str) -> AnalysisResult:
    """Parse Bedrock response JSON into an AnalysisResult dataclass.

    Args:
        response_body: Parsed JSON dict from the Nova Lite response.
        scan_timestamp: Timestamp from the original inventory scan.

    Returns:
        Structured AnalysisResult with all recommendations.
    """
    idle_resources = [
        _parse_recommendation(item)
        for item in response_body.get("idle_resources", [])
    ]

    underutilized_resources = [
        _parse_recommendation(item)
        for item in response_body.get("underutilized_resources", [])
    ]

    top_actions = [
        _parse_recommendation(item)
        for item in response_body.get("top_actions", [])
    ]

    all_recommendations = idle_resources + underutilized_resources

    return AnalysisResult(
        scan_timestamp=scan_timestamp,
        total_estimated_monthly_savings=float(
            response_body.get("total_estimated_monthly_savings", 0.0)
        ),
        idle_resources=idle_resources,
        underutilized_resources=underutilized_resources,
        top_actions=top_actions,
        all_recommendations=all_recommendations,
        summary=response_body.get("summary", ""),
    )


def _parse_recommendation(data: dict) -> Recommendation:
    """Parse a single recommendation dict into a Recommendation dataclass.

    Args:
        data: Dict with recommendation fields from the Bedrock response.

    Returns:
        A Recommendation instance.
    """
    return Recommendation(
        resource_id=data.get("resource_id", ""),
        service=data.get("service", ""),
        observation=data.get("observation", ""),
        recommendation=data.get("recommendation", ""),
        estimated_monthly_savings=float(
            data.get("estimated_monthly_savings", 0.0)
        ),
        priority=data.get("priority", "Medium"),
        risk=data.get("risk", "Medium"),
        reason=data.get("reason", ""),
    )
