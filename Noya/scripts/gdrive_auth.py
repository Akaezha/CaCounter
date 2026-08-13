"""One-time interactive Google Drive OAuth setup.

Run once locally: `python -m Noya.scripts.gdrive_auth`

Opens a browser window for you to sign in with your personal Google account and
grant Drive access. Saves the resulting token (including a refresh token that
does not expire under normal use) to NOYA__GDRIVE_OAUTH_TOKEN_PATH. After this,
the bot reads that file directly and refreshes the access token automatically —
no repeated interactive login is needed.

Requires NOYA__GDRIVE_OAUTH_CLIENT_SECRET_PATH to point at a Desktop-app OAuth
client secret JSON downloaded from Google Cloud Console.
"""

from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

from Noya.config import get_noya_settings
from Noya.gdrive import SCOPES


def main() -> None:
    settings = get_noya_settings()

    client_secret_path = Path(settings.gdrive_oauth_client_secret_path)
    if not client_secret_path.exists():
        raise SystemExit(
            f"Client secret file not found at {client_secret_path}. "
            "Download it from Google Cloud Console (OAuth client, Desktop app type) "
            "and set NOYA__GDRIVE_OAUTH_CLIENT_SECRET_PATH."
        )

    token_path = Path(settings.gdrive_oauth_token_path)
    if not token_path.parent.exists():
        token_path.parent.mkdir(parents=True, exist_ok=True)

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_path), SCOPES)
    credentials = flow.run_local_server(port=0)

    token_path.write_text(credentials.to_json(), encoding="utf-8")
    print(f"Saved Google Drive OAuth token to {token_path}")


if __name__ == "__main__":
    main()
