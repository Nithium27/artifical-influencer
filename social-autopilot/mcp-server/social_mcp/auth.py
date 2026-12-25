"""One-time OAuth sign-in for each platform. Saves tokens to ~/.social-autopilot/tokens.json.

    social-autopilot-auth youtube   [--redirect-uri URI]
    social-autopilot-auth tiktok    [--redirect-uri URI]
    social-autopilot-auth instagram [--redirect-uri URI]

Flow: open the printed URL, approve, then paste the full URL your browser was
redirected to (it contains ?code=...). Nothing needs to listen at the redirect
URI, so any URI registered in the platform's developer console works.
"""
from __future__ import annotations

import argparse
import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from . import config, tiktok, youtube

DEFAULT_REDIRECT = "http://localhost:8765/callback"
# HTTPS page that just shows the URL to copy back (Instagram and TikTok reject localhost).
CALLBACK_PAGE = "https://nithium27.github.io/artifical-influencer/callback.html"
IG_SCOPES = ("instagram_business_basic,instagram_business_content_publish,"
             "instagram_business_manage_comments,instagram_business_manage_insights")


def _need(*names: str) -> list[str]:
    vals = [config.env(n) for n in names]
    missing = [n for n, v in zip(names, vals) if not v]
    if missing:
        sys.exit(f"Set these environment variables first: {', '.join(missing)}")
    return vals


def _code(auth_url: str, state: str) -> str:
    print("\n1. Open this URL and approve access:\n\n   " + auth_url)
    print("\n2. Paste the full URL you were redirected to (or just the code):")
    raw = input("> ").strip()
    if raw.startswith("http"):
        q = parse_qs(urlparse(raw).query)
        if q.get("state", [state])[0] != state:
            sys.exit("State mismatch; start again.")
        if "error" in q:
            sys.exit(f"Authorization failed: {q}")
        raw = q["code"][0]
    return raw.split("#")[0]


def _post(url: str, data: dict) -> dict:
    r = httpx.post(url, data=data, timeout=30)
    body = r.json()
    if r.status_code >= 400 or "error" in body and body.get("error") not in (None, "", {}):
        sys.exit(f"Token exchange failed ({r.status_code}): {body}")
    return body


def do_youtube(redirect: str) -> None:
    cid, secret = _need("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET")
    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code",
        "scope": " ".join(youtube.SCOPES), "access_type": "offline", "prompt": "consent", "state": state})
    body = _post(youtube.TOKEN_URL, {"client_id": cid, "client_secret": secret, "code": _code(url, state),
                                     "grant_type": "authorization_code", "redirect_uri": redirect})
    if "refresh_token" not in body:
        sys.exit("Google returned no refresh_token. Remove the app's access at "
                 "myaccount.google.com/permissions and try again.")
    config.save_tokens("youtube", refresh_token=body["refresh_token"])
    print("YouTube connected.")


def do_tiktok(redirect: str) -> None:
    key, secret = _need("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
    state = secrets.token_urlsafe(16)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
        "client_key": key, "scope": tiktok.scopes(), "response_type": "code",
        "redirect_uri": redirect, "state": state})
    body = _post(f"{tiktok.API}/oauth/token/", {
        "client_key": key, "client_secret": secret, "code": _code(url, state),
        "grant_type": "authorization_code", "redirect_uri": redirect})
    config.save_tokens("tiktok", access_token=body["access_token"], refresh_token=body["refresh_token"],
                       open_id=body.get("open_id"), expires_at=time.time() + body.get("expires_in", 86400))
    print(f"TikTok connected (scopes: {body.get('scope')}).")


def do_instagram(redirect: str) -> None:
    app_id, secret = _need("INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET")
    state = secrets.token_urlsafe(16)
    url = "https://www.instagram.com/oauth/authorize?" + urlencode({
        "client_id": app_id, "redirect_uri": redirect, "response_type": "code", "state": state,
        "scope": IG_SCOPES})
    short = _post("https://api.instagram.com/oauth/access_token", {
        "client_id": app_id, "client_secret": secret, "grant_type": "authorization_code",
        "redirect_uri": redirect, "code": _code(url, state)})
    r = httpx.get("https://graph.instagram.com/access_token", timeout=30, params={
        "grant_type": "ig_exchange_token", "client_secret": secret, "access_token": short["access_token"]})
    long = r.json()
    if r.status_code >= 400:
        sys.exit(f"Long-lived token exchange failed: {long}")
    instagram_from_token(long["access_token"], long.get("expires_in", 5184000))


def instagram_from_token(token: str, expires_in: int = 5184000) -> str:
    """Save an Instagram-Login access token (e.g. one generated in the Meta app
    dashboard), after checking it works. Returns the username."""
    token = token.strip()
    if token.startswith("EAA"):
        return _instagram_from_facebook_token(token)
    r = httpx.get("https://graph.instagram.com/v23.0/me", timeout=30,
                  params={"fields": "user_id,username", "access_token": token})
    me = r.json()
    if r.status_code >= 400 or "user_id" not in me:
        sys.exit("That token didn't work: "
                 f"{me.get('error', {}).get('message', me) if isinstance(me, dict) else me}")
    config.save_tokens("instagram", access_token=token, user_id=str(me["user_id"]),
                       host="graph.instagram.com", expires_at=time.time() + expires_in)
    print(f"Instagram connected as @{me.get('username')}.")
    return me.get("username", "")


def _instagram_from_facebook_token(token: str) -> str:
    """Tokens starting with EAA (Meta's "Unified login" / "Facebook login" setup pages).
    The Instagram account hangs off the business user, or off a linked Facebook Page."""
    def get(path: str, **params) -> dict:
        r = httpx.get(f"https://graph.facebook.com/v23.0/{path}", timeout=30,
                      params={**params, "access_token": token})
        body = r.json()
        return body if r.status_code < 400 else {"error": body.get("error", {})}

    perms = get("me/permissions")
    if "error" in perms:
        sys.exit(f"That token didn't work: {perms['error'].get('message', 'unknown error')}")
    granted = {p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"}

    accounts = {a["id"]: a.get("username", "?")
                for a in get("me/assigned_instagram_accounts", fields="id,username").get("data", [])}
    for page in get("me/accounts", fields="instagram_business_account{id,username}").get("data", []):
        ig = page.get("instagram_business_account")
        if ig:
            accounts[ig["id"]] = ig.get("username", "?")
    if not accounts:
        sys.exit("The token is valid but no Instagram account is linked to it. In Meta, add your Instagram "
                 "account on the API setup page and generate the token again.")

    ids = list(accounts)
    chosen = ids[0]
    if len(ids) > 1:
        for n, i in enumerate(ids, 1):
            print(f"  {n}. @{accounts[i]}")
        pick = input("Which account? [1]: ").strip() or "1"
        if not pick.isdigit() or not 1 <= int(pick) <= len(ids):
            sys.exit("Not one of the listed numbers; nothing was saved.")
        chosen = ids[int(pick) - 1]
    config.save_tokens("instagram", access_token=token, user_id=str(chosen),
                       host="graph.facebook.com", expires_at=0)
    print(f"Instagram connected as @{accounts[chosen]}.")
    for perm, what in (("instagram_content_publish", "posting"),
                       ("instagram_manage_comments", "comments"),
                       ("instagram_manage_insights", "analytics")):
        if perm not in granted:
            print(f"  Note: {what} won't work until you add the permission {perm} in Meta "
                  "and generate a new token.")
    return accounts[chosen]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("platform", choices=["youtube", "tiktok", "instagram"])
    ap.add_argument("--redirect-uri", help="defaults to <PLATFORM>_REDIRECT_URI, then OAUTH_REDIRECT_URI")
    ap.add_argument("--token", help="instagram only: save an access token generated in the Meta dashboard")
    a = ap.parse_args()
    if a.token:
        if a.platform != "instagram":
            sys.exit("--token is only for instagram")
        instagram_from_token(a.token)
        return
    redirect = (a.redirect_uri or config.env(f"{a.platform.upper()}_REDIRECT_URI")
                or config.env("OAUTH_REDIRECT_URI")
                or (DEFAULT_REDIRECT if a.platform == "youtube" else CALLBACK_PAGE))
    {"youtube": do_youtube, "tiktok": do_tiktok, "instagram": do_instagram}[a.platform](redirect)


if __name__ == "__main__":
    main()
