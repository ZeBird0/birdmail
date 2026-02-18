"""
Gmail SMTP email sender.
Sends individual personalized emails through Gmail's SMTP server.
Includes rate limiting and batch delays to respect Gmail's sending limits.

Gmail limits:
  - Regular Gmail: ~500 emails/day
  - Google Workspace: ~2,000 emails/day
  - Recommended: send in batches of 10-20 with pauses between batches
"""

import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587


def create_connection(email: str, app_password: str) -> smtplib.SMTP:
    """Create and authenticate a Gmail SMTP connection."""
    server = smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT)
    server.ehlo()
    server.starttls()
    server.ehlo()
    server.login(email, app_password)
    return server


def send_email(
    server: smtplib.SMTP,
    from_email: str,
    from_name: str,
    to_email: str,
    to_name: str,
    subject: str,
    html_body: str,
) -> dict:
    """
    Send a single email via Gmail SMTP.

    Returns:
        Dict with 'email', 'status', and optionally 'error'.
    """
    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = f"{from_name} <{from_email}>" if from_name else from_email
        msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email
        msg["Subject"] = subject

        # Attach HTML body
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        server.sendmail(from_email, to_email, msg.as_string())

        return {"email": to_email, "status": "sent"}

    except smtplib.SMTPRecipientsRefused as e:
        return {"email": to_email, "status": "failed", "error": f"Recipient refused: {e}"}
    except smtplib.SMTPException as e:
        return {"email": to_email, "status": "error", "error": str(e)}
    except Exception as e:
        return {"email": to_email, "status": "error", "error": str(e)}


def send_batch(
    from_email: str,
    from_name: str,
    app_password: str,
    recipients: list[dict],
    subject: str,
    rendered_emails: dict[str, str],
    batch_size: int = 15,
    delay_between_emails: float = 1.0,
    delay_between_batches: float = 30.0,
    on_progress=None,
) -> list[dict]:
    """
    Send emails in batches through Gmail SMTP.

    Args:
        from_email: Gmail address
        from_name: Sender display name
        app_password: Gmail App Password
        recipients: List of recipient dicts
        subject: Email subject line (can contain {{merge_fields}})
        rendered_emails: Dict mapping email -> rendered HTML body
        batch_size: Emails per batch before pausing (default: 15)
        delay_between_emails: Seconds between individual emails (default: 1.0)
        delay_between_batches: Seconds to pause between batches (default: 30.0)
        on_progress: Callback(sent_count, total_count)

    Returns:
        List of result dicts with send status per recipient.
    """
    results = []
    total = len(recipients)

    # Process in batches
    for batch_start in range(0, total, batch_size):
        batch_end = min(batch_start + batch_size, total)
        batch = recipients[batch_start:batch_end]
        batch_num = (batch_start // batch_size) + 1
        total_batches = (total + batch_size - 1) // batch_size

        print(f"\n  Batch {batch_num}/{total_batches} ({len(batch)} emails)")

        # Create a fresh SMTP connection for each batch
        try:
            server = create_connection(from_email, app_password)
        except Exception as e:
            # Mark all in this batch as errors
            for recipient in batch:
                results.append({
                    "email": recipient["email"],
                    "status": "error",
                    "error": f"SMTP connection failed: {e}",
                })
            continue

        for i, recipient in enumerate(batch):
            email = recipient["email"]
            name = recipient.get("first_name", "")
            html_body = rendered_emails.get(email, "")

            if not html_body:
                results.append({"email": email, "status": "skipped", "error": "No rendered email body"})
                continue

            # Render subject line merge fields
            rendered_subject = subject
            for key, value in recipient.items():
                rendered_subject = rendered_subject.replace("{{" + key + "}}", value)
                rendered_subject = rendered_subject.replace("{{ " + key + " }}", value)

            result = send_email(
                server=server,
                from_email=from_email,
                from_name=from_name,
                to_email=email,
                to_name=name,
                subject=rendered_subject,
                html_body=html_body,
            )
            results.append(result)

            if on_progress:
                on_progress(batch_start + i + 1, total)

            # Delay between individual emails
            if i < len(batch) - 1:
                time.sleep(delay_between_emails)

        # Close connection after each batch
        try:
            server.quit()
        except Exception:
            pass

        # Delay between batches (skip after last batch)
        if batch_end < total:
            print(f"  Pausing {delay_between_batches}s before next batch...")
            time.sleep(delay_between_batches)

    return results
