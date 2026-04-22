# GitHub AI PR Reviewer

A GitHub App that automatically reviews pull requests using an LLM (OpenAI or Anthropic) and posts the review as a comment.

## How It Works

1. GitHub sends a webhook event when a PR is opened, reopened, or synchronized.
2. The app fetches the PR diff using the GitHub API.
3. The diff is analyzed by an LLM via a LangGraph pipeline.
4. The review is posted as a comment on the PR.

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Create a GitHub App

- Go to **GitHub → Settings → Developer settings → GitHub Apps → New GitHub App**
- Set the webhook URL to `https://<your-domain>/webhook`
- Generate and download a private key (`.pem` file)
- Note your **App ID** and **Webhook Secret**
- Install the app on your repository

### 3. Configure environment variables

```bash
export GITHUB_APP_ID=<your_app_id>
export GITHUB_PRIVATE_KEY_PATH=<path_to_your_private_key.pem>
export GITHUB_WEBHOOK_SECRET=<your_webhook_secret>

# LLM provider (default: openai)
export REVIEWER_PROVIDER=openai          # or "anthropic"
export REVIEWER_MODEL=gpt-4o-mini        # or e.g. "claude-3-5-sonnet-latest"
export OPENAI_API_KEY=<your_openai_key>  # if using openai
# export ANTHROPIC_API_KEY=<your_key>    # if using anthropic
```

### 4. Run the server

```bash
uvicorn webhook_app:app --host 0.0.0.0 --port 8000
```

The webhook endpoint will be available at `http://localhost:8000/webhook`.

> To expose it publicly for GitHub webhooks, use a tunnel like [ngrok](https://ngrok.com/):
> ```bash
> ngrok http 8000
> ```
