"""Bedrock Nova Lite prompt template for cost analysis."""

ANALYSIS_PROMPT_TEMPLATE = """You are a senior FinOps consultant specializing in AWS cost optimization.

Analyze the following AWS resource inventory JSON and provide actionable cost optimization recommendations.

Answer these key FinOps questions:
- What costs the most?
- What looks abandoned or unused?
- What is underutilized?
- Is it safe to stop or terminate each resource?
- How much can I save each month?

Instructions:
- Explain everything in simple English that any engineer can understand.
- Identify idle resources: resources that appear abandoned or completely unused (zero traffic, stopped for extended periods, no connections, no activity).
- Identify underutilized resources: resources with very low utilization that could be downsized or rightsized (low CPU, minimal requests, oversized for workload).
- Provide the top 5 actions to reduce the AWS bill, ranked by estimated monthly savings.
- Estimate monthly savings in USD for each recommendation.
- Assess priority (High, Medium, or Low) for each recommendation based on savings potential and ease of implementation.
- Assess risk (Low, Medium, or High) for each recommendation based on the potential impact of taking the recommended action.

Respond ONLY with a valid JSON object matching this exact schema (no markdown, no explanation outside the JSON):

{{
  "summary": "Executive summary paragraph describing overall findings and total savings opportunity",
  "total_estimated_monthly_savings": 123.45,
  "idle_resources": [
    {{
      "resource_id": "the AWS resource identifier",
      "service": "the AWS service name (EC2, RDS, EBS, etc.)",
      "observation": "plain English description of why this resource appears idle",
      "recommendation": "specific action to take (terminate, delete, release, etc.)",
      "estimated_monthly_savings": 0.00,
      "priority": "High|Medium|Low",
      "risk": "Low|Medium|High",
      "reason": "why this recommendation is safe and beneficial"
    }}
  ],
  "underutilized_resources": [
    {{
      "resource_id": "the AWS resource identifier",
      "service": "the AWS service name",
      "observation": "plain English description of underutilization",
      "recommendation": "specific action to take (downsize, switch type, etc.)",
      "estimated_monthly_savings": 0.00,
      "priority": "High|Medium|Low",
      "risk": "Low|Medium|High",
      "reason": "why this recommendation is safe and beneficial"
    }}
  ],
  "top_actions": [
    {{
      "resource_id": "the AWS resource identifier",
      "service": "the AWS service name",
      "observation": "what was found",
      "recommendation": "what to do",
      "estimated_monthly_savings": 0.00,
      "priority": "High|Medium|Low",
      "risk": "Low|Medium|High",
      "reason": "why this is a top recommendation"
    }}
  ]
}}

Important rules:
- The "top_actions" array must contain at most 5 items, sorted by estimated_monthly_savings descending.
- Every resource_id must match an actual resource from the inventory.
- The "total_estimated_monthly_savings" must equal the sum of all unique recommendation savings.
- Priority and risk values must be exactly one of: "High", "Medium", "Low".
- If there are no idle or underutilized resources, return empty arrays for those fields.

Here is the resource inventory to analyze:

{inventory_json}
"""


def build_analysis_prompt(inventory_json: str) -> str:
    """Build the complete analysis prompt with the serialized inventory injected.

    Args:
        inventory_json: JSON string of the serialized ResourceInventory.

    Returns:
        Complete prompt string ready to send to Bedrock Nova Lite.
    """
    return ANALYSIS_PROMPT_TEMPLATE.format(inventory_json=inventory_json)
