# Document Forge

Document Forge is a Streamlit app for building resumes, CVs, cover letters, project proposals, and experience letters. Enter your profile in **Builder**, then choose a document from the sidebar. Drafts stay available as you navigate within the same session.

Use **Draft files** to download the current profile, skills, document text, and design choices as a JSON file. On a later visit, choose the file, review its contents, and select **Restore this draft**. Restoring replaces the document fields in the current session. The file contains personal information in plain text.

## Run locally

Use a Python virtual environment and run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

PDF generation works without an API key. To enable the AI assistant, set the `MISTRAL_API_KEY` environment variable or add the key to your local Streamlit secrets. When you request AI assistance, the app sends the relevant input to Mistral.

The job search uses RemoteOK or the built-in sample dataset. Sample results are labeled in the app. The match percentage counts the distinct listed skills that appear in your profile.

## Google accounts and site analytics

Guests can build, download, and restore documents without an account. Configuring both Google and PostgreSQL adds **Sign in** on Home and in the sidebar. The first Google sign-in creates an account. Use **My account** to save a named copy, review a draft, open it in Builder, or delete it. Signing in or out starts a fresh session, so download unsaved work first.

1. In the existing [Google Cloud project](https://console.cloud.google.com/), configure [Google sign-in for Streamlit](https://docs.streamlit.io/develop/tutorials/authentication/google). Create a web application OAuth client. Add the exact authorized redirect URI `https://document-forge.streamlit.app/oauth2callback`. For local testing use `http://localhost:8501/oauth2callback`. If the app is in testing, add your Google account as a test user.
2. In the existing [Supabase project](https://supabase.com/dashboard), use a dedicated PostgreSQL login role with a strong private password, without project admin privileges. Give it ownership of an empty private schema named `docforge` (for example, `CREATE SCHEMA docforge AUTHORIZATION docforge_app;` for a role named `docforge_app`). Leave this schema out of the Data API. The app initializes its three tables in that schema on first connection. Use **Connect** to get the [Session pooler](https://supabase.com/docs/guides/database/connecting-to-postgres) URL, using that role and its URL-encoded password.
3. In Streamlit Community Cloud, open the app's **Settings → Secrets**. Keep existing top-level entries such as `MISTRAL_API_KEY` above these sections. Replace the placeholders in private settings only. For local use, the equivalent file is `.streamlit/secrets.toml`. Never commit credentials.

```toml
[auth]
redirect_uri = "https://document-forge.streamlit.app/oauth2callback"
cookie_secret = "<fresh long random value>"
client_id = "<Google web client ID>"
client_secret = "<Google web client secret>"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[accounts]
database_url = "postgresql://docforge_app.<project-ref>:<encoded-password>@<pooler-host>:5432/postgres"
admin_sub = ""
```

4. Generate a private cookie secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Save the settings, restart the app, and sign in. Copy your account ID from **My account → Account settings** into `admin_sub` as a quoted string. Leave it empty to disable the dashboard. Only this Google account can open **Site analytics**.
5. Verify by saving a test draft, signing out and back in, and reopening it. Check in a separate guest window that neither the draft nor Site analytics is visible.

**What gets counted?** The dashboard separates registered accounts, accounts active in the last 30 UTC calendar days, and guest versus signed-in sessions. Reloading or signing in can start a new session. Editing a field does not count again. For Streamlit's viewer count, use [workspace analytics](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-analytics). Counts in the app start when storage is connected.

**What gets saved?** The account table stores a Google subject ID and timestamps. Sessions have a random ID, timestamp, and sign-in flag, without IP addresses or account identifiers. Visits older than 30 days are removed on the next visit. Explicitly saved drafts include editable document data and design settings, up to 30 copies or 10 MB per account. Database administrators can read stored fields. Account deletion removes the account and its drafts. A later sign-in creates a new account.

## Run the tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Install `pgserver` in the test environment to also run the disposable PostgreSQL integration test. It uses a temporary local database.
