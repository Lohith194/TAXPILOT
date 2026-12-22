# TAXPILOT — Your Intelligent Co-Pilot for Tax Planning.

> *Don't just show the tax. Show the story behind it.*
> **Guiding principle:** Python calculates, AI explains. The two never swap jobs.

## Quick Start

```bash
cd taxsaathi
# Optional: install Flask & pytest (works even without external packages!)
pip install -r requirements.txt

# Run all unit tests (tax engine, eligibility, AI retriever, PDF & authentication)
python -m unittest discover -s tests -v

# Start the web app (Desktop + Mobile responsive)
python app.py
```

Open **http://localhost:5000** in your computer or phone browser (on the same Wi-Fi, use `http://<your-computer-ip>:5000`).

## Authentication & Guest Access

- Visit **`/login`** (or click **Login** in the top header) to **Sign in** or **Create an account**.
- **Guest access** stays fully open: users can click **Continue as guest** to run tax comparisons, What-If simulations, PILOT AI, and PDF reports without creating an account.
- **Security**:
  - Passwords are salted and hashed with **PBKDF2-HMAC-SHA256** (200,000 iterations) and verified using constant-time comparison (`hmac.compare_digest`).
  - Sessions use cryptographically random server-side tokens stored in SQLite (`data/auth.db`, auto-created on first run) delivered via `HttpOnly; SameSite=Lax` cookies.
  - **Keep me signed in** issues a 7-day persistent cookie; unchecking it issues a browser-session cookie.
  - **Logout** invalidates the server-side session token and clears the cookie.
  - Never asks for or stores PAN, Aadhaar, or bank account details.

## Optional LLM Explanations

Copy `.env.example` to `.env` and add `GEMINI_API_KEY=...` if you want Gemini-powered answers over the verified markdown notes. Without an API key, **PILOT AI** runs 100% locally and accurately using deterministic grounded retrieval over `ai/knowledge/*.md`.

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/login` | Sign In / Create Account page |
| `GET` | `/api/auth/me` | Current logged-in user (or `null` for guests) |
| `POST` | `/api/auth/register` | Create account & start session |
| `POST` | `/api/auth/login` | Authenticate & start session (`remember` supported) |
| `POST` | `/api/auth/logout` | End session & clear cookie |
| `POST` | `/api/calculate` | Both regimes with step-by-step breakdown & story |
| `POST` | `/api/opportunities` | 4-state eligibility badges & unused limits |
| `POST` | `/api/simulate` | What-If recalculation with delta vs baseline |
| `POST` | `/api/ask` | Grounded Q&A with verified note sources |
| `POST` | `/api/report` | One-page downloadable PDF snapshot |
| `GET` | `/api/rules/<year>` | Year-wise tax rules (`2026-27`, `2025-26`) |
| `GET` | `/api/health` | Service status check |

## Disclaimer

TAXPILOT produces **educational estimates only** — not professional tax advice. Never collects PAN, Aadhaar, or bank details. Always verify slabs, metro city lists, and rules on [incometaxindia.gov.in](https://incometaxindia.gov.in) before filing.
