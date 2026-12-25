# TAXPILOT — Your Intelligent Co-Pilot for Tax Planning.

> *Don't just show the tax. Show the story behind it.*
> **Guiding principle:** Python calculates, AI explains. The two never swap jobs.

## Quick Start

```bash
cd taxsaathi
pip install -r requirements.txt

# Run all unit tests (tax engine, eligibility, AI retriever, PDF & auth)
python -m unittest discover -s tests -v

# Start the web app (Desktop + Mobile responsive)
python app.py
```

Open **http://localhost:5000** in your computer or phone browser (on the same Wi-Fi, use `http://<your-computer-ip>:5000`).

## Environment Variables (Local & Render)

Configure these server-side environment variables in `taxsaathi/.env` (local) or **Render → Service → Environment**:

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | For Supabase | Supabase PostgreSQL connection string (`postgresql://...?sslmode=require`). Leave blank locally to fall back to `data/auth.db`. |
| `GEMINI_API_KEY` | For PILOT AI | Google Gemini API key (keeps PILOT AI running via `google-genai`; falls back to offline verified notes if blank). |
| `GEMINI_MODEL` | Optional | Gemini model name (defaults to `gemini-3.5-flash-lite`). |
| `PORT` | Optional | Server port (Render sets this automatically; defaults to `5000` locally). |

Never commit `.env` or `data/*.db` to GitHub (`.gitignore` already excludes them).

## Migrating Existing SQLite Users to Supabase

1. Paste your Supabase connection string into `taxsaathi/.env` as `DATABASE_URL=...`.
2. Run the one-time migration script (reads `data/auth.db` without modifying or deleting it):
   ```bash
   cd taxsaathi
   python scripts/migrate_sqlite_to_supabase.py
   ```
3. Restart `python app.py` — registration, login, logout, and sessions now run on Supabase PostgreSQL while keeping existing user accounts and PBKDF2 password hashes intact.

## Authentication & Guest Access

- Visit **`/login`** (or click **Login** in the top header) to **Sign in** or **Create an account**.
- **Guest access** stays fully open: users can click **Continue as guest** to run tax comparisons, What-If simulations, PILOT AI, and PDF reports without creating an account.
- **Security**:
  - Salted **PBKDF2-HMAC-SHA256** (200,000 iterations) + constant-time verification (`hmac.compare_digest`).
  - Server-side session tokens delivered via `HttpOnly; SameSite=Lax` cookies (`taxsaathi_session`).
  - Never asks for or stores PAN, Aadhaar, or bank account details.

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
| `POST` | `/api/ask` | Grounded PILOT AI Q&A with verified note sources |
| `POST` | `/api/report` | One-page downloadable PDF snapshot |
| `GET` | `/api/rules/<year>` | Year-wise tax rules (`2026-27`, `2025-26`) |
| `GET` | `/api/health` | Service status check |

## Disclaimer

TAXPILOT produces **educational estimates only** — not professional tax advice. Never collects PAN, Aadhaar, or bank details. Always verify slabs, metro city lists, and rules on [incometaxindia.gov.in](https://incometaxindia.gov.in) before filing.
