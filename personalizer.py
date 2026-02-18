"""
AI-powered email paragraph personalizer using Claude API.
Generates a unique paragraph for each recipient based on their data.
"""

import anthropic


def create_client(api_key: str) -> anthropic.Anthropic:
    """Create an Anthropic client."""
    return anthropic.Anthropic(api_key=api_key)


def personalize(
    client: anthropic.Anthropic,
    recipient: dict,
    context: str,
    tone: str = "professional and warm",
) -> str:
    """
    Generate a personalized paragraph for a recipient.

    Args:
        client: Anthropic API client
        recipient: Dict with recipient fields (first_name, company, role, etc.)
        context: What the email is about / what you're reaching out for
        tone: Desired tone of the paragraph

    Returns:
        A personalized paragraph string (plain text, no HTML).
    """
    # Build a description of what we know about the recipient
    details = []
    for key, value in recipient.items():
        if key == "email" or not value:
            continue
        label = key.replace("_", " ").title()
        details.append(f"- {label}: {value}")

    details_str = "\n".join(details) if details else "- No additional details available"

    message = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=300,
        messages=[
            {
                "role": "user",
                "content": f"""Write a single short personalized paragraph (2-4 sentences) for an email.

Recipient info:
{details_str}

Email context: {context}
Tone: {tone}

Rules:
- Write ONLY the paragraph, no greeting or sign-off
- Reference specific details about the recipient naturally
- Keep it concise and genuine — avoid sounding like a template
- Do not use placeholder brackets or variables
- Output plain text only, no HTML or markdown""",
            }
        ],
    )

    return message.content[0].text.strip()


def personalize_batch(
    client: anthropic.Anthropic,
    recipients: list[dict],
    context: str,
    tone: str = "professional and warm",
    on_progress=None,
) -> dict[str, str]:
    """
    Generate personalized paragraphs for a list of recipients.

    Returns:
        Dict mapping email -> personalized paragraph
    """
    results = {}
    for i, recipient in enumerate(recipients):
        email = recipient["email"]
        try:
            paragraph = personalize(client, recipient, context, tone)
            results[email] = paragraph
        except Exception as e:
            print(f"  Warning: Failed to personalize for {email}: {e}")
            results[email] = ""

        if on_progress:
            on_progress(i + 1, len(recipients))

    return results
