#!/usr/bin/env python3
"""
Mail Merge Tool (Gmail SMTP)
=============================
Reads a CSV of recipients, renders an HTML email template with merge fields,
optionally personalizes a paragraph per recipient using Claude, and sends
via Gmail SMTP with batching and rate limiting for deliverability.

Usage:
    python mail_merge.py --csv recipients.csv --template template.html --subject "Hello {{first_name}}"

    # With AI personalization:
    python mail_merge.py --csv recipients.csv --template template.html --subject "Hello {{first_name}}" \
        --personalize --context "Reaching out about our new product launch"

    # Dry run (no emails sent, just preview):
    python mail_merge.py --csv recipients.csv --template template.html --subject "Test" --dry-run

    # Custom batch settings:
    python mail_merge.py --csv recipients.csv --template template.html --subject "Test" \
        --batch-size 10 --delay-between-emails 2 --delay-between-batches 60
"""

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from csv_reader import read_csv, validate_csv
from template_engine import load_template, render_template
from personalizer import create_client as create_anthropic_client, personalize_batch
from gmail_sender import send_batch


def parse_args():
    parser = argparse.ArgumentParser(description="Mail merge via Gmail SMTP with AI personalization")
    parser.add_argument("--csv", required=True, help="Path to CSV file with recipients")
    parser.add_argument("--template", required=True, help="Path to HTML email template")
    parser.add_argument("--subject", required=True, help="Email subject line (supports {{merge_fields}})")
    parser.add_argument("--personalize", action="store_true", help="Enable AI paragraph personalization")
    parser.add_argument("--context", default="", help="Context for AI personalization (what the email is about)")
    parser.add_argument("--tone", default="professional and warm", help="Tone for AI personalization")
    parser.add_argument("--dry-run", action="store_true", help="Preview emails without sending")
    parser.add_argument("--start", type=int, default=1, help="Start at row N in the CSV (1-indexed, default: 1)")
    parser.add_argument("--count", type=int, default=0, help="Send to N recipients starting from --start (0 = all remaining)")
    parser.add_argument("--batch-size", type=int, default=15, help="Emails per batch (default: 15)")
    parser.add_argument("--delay-between-emails", type=float, default=1.0, help="Seconds between emails (default: 1.0)")
    parser.add_argument("--delay-between-batches", type=float, default=30.0, help="Seconds between batches (default: 30.0)")
    parser.add_argument("--output", default="", help="Output CSV path for results (default: auto-generated)")
    return parser.parse_args()


def print_progress(current, total, label="Progress"):
    bar_len = 30
    filled = int(bar_len * current / total)
    bar = "█" * filled + "░" * (bar_len - filled)
    pct = current / total * 100
    print(f"\r  {label}: |{bar}| {current}/{total} ({pct:.0f}%)", end="", flush=True)
    if current == total:
        print()


def preview_email(recipient, rendered_html, subject):
    """Print a preview of a rendered email."""
    rendered_subject = subject
    for key, value in recipient.items():
        rendered_subject = rendered_subject.replace("{{" + key + "}}", value)
        rendered_subject = rendered_subject.replace("{{ " + key + " }}", value)

    print(f"\n  To: {recipient['email']} ({recipient.get('first_name', '')})")
    print(f"  Subject: {rendered_subject}")
    print(f"  Body preview (first 300 chars):")
    text = re.sub(r"<[^>]+>", " ", rendered_html)
    text = re.sub(r"\s+", " ", text).strip()
    print(f"  {text[:300]}...")


def write_results(results, output_path):
    """Write send results to a CSV file."""
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["email", "status", "error"])
        writer.writeheader()
        for r in results:
            writer.writerow({
                "email": r.get("email", ""),
                "status": r.get("status", ""),
                "error": r.get("error", ""),
            })
    print(f"\n  Results written to: {output_path}")


def estimate_time(total, batch_size, delay_emails, delay_batches):
    """Estimate total send time."""
    num_batches = (total + batch_size - 1) // batch_size
    email_time = total * delay_emails
    batch_pause_time = max(0, num_batches - 1) * delay_batches
    total_seconds = email_time + batch_pause_time
    minutes = int(total_seconds // 60)
    seconds = int(total_seconds % 60)
    return f"{minutes}m {seconds}s" if minutes > 0 else f"{seconds}s"


def main():
    args = parse_args()
    load_dotenv()

    print("\n╔══════════════════════════════════════╗")
    print("║     MAIL MERGE TOOL (Gmail SMTP)     ║")
    print("╚══════════════════════════════════════╝\n")

    # --- Validate environment ---
    gmail_address = os.getenv("GMAIL_ADDRESS")
    gmail_app_password = os.getenv("GMAIL_APP_PASSWORD")
    from_name = os.getenv("FROM_NAME", "")

    if not args.dry_run:
        if not gmail_address:
            print("Error: GMAIL_ADDRESS not set in .env file")
            sys.exit(1)
        if not gmail_app_password:
            print("Error: GMAIL_APP_PASSWORD not set in .env file")
            print("You need a Gmail App Password. See README for setup instructions.")
            sys.exit(1)

    if args.personalize:
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if not anthropic_key:
            print("Error: ANTHROPIC_API_KEY not set in .env file")
            sys.exit(1)

    # --- Step 1: Read CSV ---
    print("Step 1: Reading CSV...")
    rows = read_csv(args.csv)
    recipients = validate_csv(rows)

    # Apply --start and --count to slice the recipient list
    total_loaded = len(recipients)
    start_idx = max(0, args.start - 1)  # Convert 1-indexed to 0-indexed
    if start_idx > 0:
        recipients = recipients[start_idx:]
        print(f"  Starting at row {args.start} (skipping first {start_idx})")
    if args.count > 0:
        recipients = recipients[: args.count]
        print(f"  Sending to {len(recipients)} recipients (rows {args.start}-{args.start + len(recipients) - 1} of {total_loaded})")
    else:
        print(f"  Sending to {len(recipients)} recipients (rows {args.start}-{args.start + len(recipients) - 1} of {total_loaded})")

    # --- Step 2: Load template ---
    print("\nStep 2: Loading template...")
    template_str = load_template(args.template)
    print(f"  Template loaded ({len(template_str)} chars)")

    # --- Step 3: AI personalization (optional) ---
    personalized = {}
    if args.personalize:
        if not args.context:
            print("\nWarning: --personalize is set but --context is empty.")
            print("  Provide --context for better personalization.")
            print("  Example: --context 'Reaching out about our Q1 product launch'")

        print(f"\nStep 3: Generating AI personalization for {len(recipients)} recipients...")
        anthropic_client = create_anthropic_client(os.getenv("ANTHROPIC_API_KEY"))
        personalized = personalize_batch(
            client=anthropic_client,
            recipients=recipients,
            context=args.context,
            tone=args.tone,
            on_progress=lambda c, t: print_progress(c, t, "Personalizing"),
        )
        success_count = sum(1 for v in personalized.values() if v)
        print(f"  Generated {success_count}/{len(recipients)} personalized paragraphs")
    else:
        print("\nStep 3: Skipping AI personalization (use --personalize to enable)")

    # --- Step 4: Render templates ---
    print(f"\nStep 4: Rendering {len(recipients)} emails...")
    rendered_emails = {}
    for recipient in recipients:
        variables = dict(recipient)
        variables["personalized"] = personalized.get(recipient["email"], "")
        rendered_emails[recipient["email"]] = render_template(template_str, variables)
    print(f"  Rendered {len(rendered_emails)} emails")

    # --- Step 5: Send or preview ---
    if args.dry_run:
        print(f"\nStep 5: DRY RUN — previewing first 3 emails:")
        for recipient in recipients[:3]:
            preview_email(recipient, rendered_emails[recipient["email"]], args.subject)
        print(f"\n  Dry run complete. {len(recipients)} emails would be sent.")
        print("  Remove --dry-run to send for real.")
        return

    est_time = estimate_time(
        len(recipients), args.batch_size, args.delay_between_emails, args.delay_between_batches
    )
    num_batches = (len(recipients) + args.batch_size - 1) // args.batch_size

    print(f"\nStep 5: Sending {len(recipients)} emails...")
    print(f"  From: {from_name} <{gmail_address}>")
    print(f"  Batches: {num_batches} (size {args.batch_size})")
    print(f"  Delay: {args.delay_between_emails}s between emails, {args.delay_between_batches}s between batches")
    print(f"  Estimated time: {est_time}")

    # Confirm before sending
    print(f"\n  ⚠  About to send {len(recipients)} emails. Continue? [y/N] ", end="", flush=True)
    confirm = input().strip().lower()
    if confirm not in ("y", "yes"):
        print("  Aborted.")
        return

    results = send_batch(
        from_email=gmail_address,
        from_name=from_name,
        app_password=gmail_app_password,
        recipients=recipients,
        subject=args.subject,
        rendered_emails=rendered_emails,
        batch_size=args.batch_size,
        delay_between_emails=args.delay_between_emails,
        delay_between_batches=args.delay_between_batches,
        on_progress=lambda c, t: print_progress(c, t, "Sending"),
    )

    # --- Step 6: Report results ---
    sent = sum(1 for r in results if r["status"] == "sent")
    failed = sum(1 for r in results if r["status"] == "failed")
    errors = sum(1 for r in results if r["status"] == "error")
    skipped = sum(1 for r in results if r["status"] == "skipped")

    print(f"\n╔══════════════════════════════════════╗")
    print(f"║           SEND RESULTS               ║")
    print(f"╠══════════════════════════════════════╣")
    print(f"║  Sent:    {sent:>4}                       ║")
    print(f"║  Failed:  {failed:>4}                       ║")
    print(f"║  Errors:  {errors:>4}                       ║")
    print(f"║  Skipped: {skipped:>4}                       ║")
    print(f"╚══════════════════════════════════════╝")

    # Write results CSV
    if args.output:
        output_path = args.output
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f"results_{timestamp}.csv"

    write_results(results, output_path)

    # Print any errors
    error_results = [r for r in results if r["status"] in ("failed", "error")]
    if error_results:
        print("\n  Errors:")
        for r in error_results[:10]:
            print(f"    {r['email']}: {r.get('error', 'Unknown')}")
        if len(error_results) > 10:
            print(f"    ... and {len(error_results) - 10} more (see results CSV)")

    print()


if __name__ == "__main__":
    main()
