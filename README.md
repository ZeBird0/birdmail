# Mail Merge Tool (Gmail SMTP)

Send personalized bulk emails through Gmail's SMTP servers, with optional AI-generated paragraph personalization via Claude. Better deliverability than third-party ESPs when using a Gmail or Google Workspace account.

## Setup

### 1. Install dependencies

```bash
cd mail-merge-gmail
pip3 install -r requirements.txt
```

### 2. Create a Gmail App Password

Gmail won't let you log in with your regular password via SMTP. You need an **App Password**:

1. Go to https://myaccount.google.com/security
2. Make sure **2-Step Verification** is turned ON (required)
3. Go to https://myaccount.google.com/apppasswords
4. Select app: "Mail", device: "Other" (enter "Mail Merge")
5. Click **Generate**
6. Copy the 16-character password (looks like: `abcd efgh ijkl mnop`)
7. Use this password in your `.env` file (remove the spaces)

**For Columbia (.edu) accounts:** The process is the same, but go through your Columbia Google account. If App Passwords aren't available, your university admin may have disabled it — in that case, use a personal Gmail account.

### 3. Get an Anthropic API key (for AI personalization)

1. Go to https://console.anthropic.com/
2. Create an API key

### 4. Configure your `.env` file

```bash
cp .env.example .env
```

Edit `.env`:
```
GMAIL_ADDRESS=you@gmail.com
GMAIL_APP_PASSWORD=abcdefghijklmnop
FROM_NAME=Your Name
ANTHROPIC_API_KEY=sk-ant-xxxxx
```

## Usage

### Basic mail merge (no AI)

```bash
python3 mail_merge.py \
  --csv recipients.csv \
  --template template.html \
  --subject "Hello {{first_name}}"
```

### With AI personalization

```bash
python3 mail_merge.py \
  --csv recipients.csv \
  --template template.html \
  --subject "Hello {{first_name}}" \
  --personalize \
  --context "Reaching out about our new developer tools platform"
```

### Dry run (preview without sending)

```bash
python3 mail_merge.py \
  --csv example_recipients.csv \
  --template example_template.html \
  --subject "Hello {{first_name}}" \
  --dry-run
```

### Send to first N recipients only

```bash
python3 mail_merge.py \
  --csv recipients.csv \
  --template template.html \
  --subject "Test" \
  --limit 5
```

### Custom batch settings (for large sends)

```bash
python3 mail_merge.py \
  --csv recipients.csv \
  --template template.html \
  --subject "Hello {{first_name}}" \
  --batch-size 10 \
  --delay-between-emails 2 \
  --delay-between-batches 60
```

## CSV format

Minimum required columns: `email` and `first_name`. Any extra columns become merge fields:

```csv
email,first_name,last_name,company,role
jane@example.com,Jane,Smith,Acme Corp,VP of Engineering
```

## Template format

HTML with Jinja2 syntax:

- `{{ first_name }}` — merge field from CSV
- `{{ company }}` — any CSV column
- `{{ personalized }}` — AI-generated paragraph (with `--personalize`)
- `{% if personalized %}...{% endif %}` — conditional block

See `example_template.html` for a full example.

## Rate limiting & Gmail limits

| Account type | Daily limit | Recommended batch size |
|-------------|-------------|----------------------|
| Regular Gmail | ~500/day | 10-15 per batch |
| Google Workspace | ~2,000/day | 15-20 per batch |

Default settings: 15 emails per batch, 1s between emails, 30s between batches. For large sends, consider spreading across multiple days.

## Options

| Flag | Description | Default |
|------|-------------|---------|
| `--csv` | Path to recipient CSV | (required) |
| `--template` | Path to HTML template | (required) |
| `--subject` | Email subject line | (required) |
| `--personalize` | Enable AI personalization | off |
| `--context` | What the email is about (for AI) | "" |
| `--tone` | Tone for AI paragraph | "professional and warm" |
| `--dry-run` | Preview without sending | off |
| `--limit N` | Send to first N recipients only | 0 (all) |
| `--batch-size` | Emails per batch | 15 |
| `--delay-between-emails` | Seconds between emails | 1.0 |
| `--delay-between-batches` | Seconds between batches | 30.0 |
| `--output` | Output CSV path for results | auto-generated |

## Why Gmail SMTP over SendGrid?

- Emails come from Gmail's actual servers → proper SPF/DKIM authentication
- Gmail has excellent sender reputation
- No domain verification needed beyond App Password
- Much less likely to land in spam
- Tradeoff: no built-in open/click tracking (can add separately if needed)
