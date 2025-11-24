#!/usr/bin/env python3
"""
Download images from a Google Photos album into a local directory.

Usage flow (Colab or local):
1. Create a Google Cloud Project and enable the "Google Photos Library API".
2. Create OAuth 2.0 credentials (Desktop type is fine). Download the JSON as `client_secrets.json`.
3. Place `client_secrets.json` in the working directory (Colab: upload file).
4. Run this script to authenticate and download images.
5. Run `foreground_person_filter.py` on the downloaded folder.

Scopes: read-only access to avoid modification of your library.
"""
import os
import sys
import time
import json
import argparse
import pathlib
from typing import Optional, List

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Scopes: start with read-only; add full access if read-only fails for listing
# photoslibrary.readonly should be sufficient for listing albums, but some accounts
# have exhibited 403 issues; including the broader scope as a fallback.
SCOPES = [
    # "https://www.googleapis.com/auth/photoslibrary.readonly",
    # Uncomment below ONLY if read-only continues to produce 403 after re-auth.
     "https://www.googleapis.com/auth/photoslibrary"
]


def load_credentials(client_secrets: str, token_path: str) -> Credentials:
    creds: Optional[Credentials] = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets, SCOPES)
            # Colab-friendly: manual auth code flow with explicit redirect
            flow.redirect_uri = 'urn:ietf:wg:oauth:2.0:oob'
            auth_url, _ = flow.authorization_url(prompt='consent')
            print("\n" + "="*60)
            print("AUTHORIZATION REQUIRED")
            print("="*60)
            print(f"\n1. Visit this URL:\n   {auth_url}\n")
            print("2. Authorize the application")
            print("3. Copy the authorization code shown on the page\n")
            code = input("Paste the authorization code here: ").strip()
            
            if not code:
                raise ValueError("No authorization code provided")
            
            flow.fetch_token(code=code)
            creds = flow.credentials
        with open(token_path, 'w') as f:
            f.write(creds.to_json())
    return creds


def ensure_scope(creds: Credentials):
    have = set(getattr(creds, 'scopes', []) or [])
    needed = set(SCOPES)
    if not needed.issubset(have):
        print("\n[Scope Check] Token missing required scopes.")
        print("Token scopes:", have)
        print("Needed scopes:", needed)
        print("Delete token file and re-authenticate: !rm photos_token.json")
        raise SystemExit(3)
    else:
        print(f"[Scope OK] Active token scopes: {have}")


def get_service(creds: Credentials):
    return build("photoslibrary", "v1", credentials=creds, static_discovery=False)


def find_album_by_title(service, title: str) -> Optional[str]:
    page_token = None
    while True:
        resp = service.albums().list(pageSize=50, pageToken=page_token).execute()
        for album in resp.get("albums", []):
            if album.get("title") == title:
                return album.get("id")
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return None


def find_shared_album_by_title(service, title: str) -> Optional[str]:
    """Search shared albums as a fallback if owned album not found."""
    page_token = None
    while True:
        resp = service.sharedAlbums().list(pageSize=50, pageToken=page_token).execute()
        for album in resp.get("sharedAlbums", []):
            if album.get("title") == title:
                return album.get("id")
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return None


def list_album_media(service, album_id: str, max_items: Optional[int] = None) -> List[dict]:
    items = []
    page_token = None
    while True:
        body = {"albumId": album_id, "pageSize": 100}
        if page_token:
            body["pageToken"] = page_token
        resp = service.mediaItems().search(body=body).execute()
        batch = resp.get("mediaItems", [])
        items.extend(batch)
        if max_items and len(items) >= max_items:
            return items[:max_items]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items


def filter_image_items(items: List[dict]) -> List[dict]:
    out = []
    for it in items:
        mime = it.get("mimeType", "")
        if mime.startswith("image/") and not mime.endswith("gif"):
            out.append(it)
    return out


def download_items(items: List[dict], out_dir: str, overwrite: bool = False):
    os.makedirs(out_dir, exist_ok=True)
    import requests
    downloaded = 0
    for i, media in enumerate(items, 1):
        base_url = media.get("baseUrl")
        filename = media.get("filename") or f"image_{i}.jpg"
        # Append '=d' for original (may still be compressed). Could also specify size: '=w2048-h2048'
        url = base_url + "=d"
        out_path = os.path.join(out_dir, filename)
        if os.path.exists(out_path) and not overwrite:
            continue
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200:
                with open(out_path, 'wb') as f:
                    f.write(r.content)
                downloaded += 1
            else:
                print(f"Failed {filename}: status {r.status_code}")
        except Exception as e:
            print(f"Error downloading {filename}: {e}")
        if i % 50 == 0:
            print(f"Progress: {i}/{len(items)} downloaded={downloaded}")
        time.sleep(0.1)  # polite pacing
    print(f"Download complete. Saved {downloaded} files to {out_dir}")


def parse_args(args=None):
    p = argparse.ArgumentParser(description="Download images from a Google Photos album")
    p.add_argument("--album-title", required=True, help="Exact Google Photos album title")
    p.add_argument("--client-secrets", default="client_secrets.json", help="OAuth client secrets JSON path")
    p.add_argument("--token", default="photos_token.json", help="Path to store OAuth token")
    p.add_argument("--out", default="photos_album_download", help="Output directory for images")
    p.add_argument("--max", type=int, default=None, help="Optional max number of images to download")
    p.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    return p.parse_args(args)


def main():
    args = parse_args()
    if not os.path.exists(args.client_secrets):
        print(f"Client secrets file not found: {args.client_secrets}", file=sys.stderr)
        sys.exit(1)
    creds = load_credentials(args.client_secrets, args.token)
    ensure_scope(creds)
    service = get_service(creds)
    album_id = find_album_by_title(service, args.album_title)
    if not album_id:
        print(f"Owned album not found by title: {args.album_title}. Trying shared albums...")
        album_id = find_shared_album_by_title(service, args.album_title)
        if not album_id:
            print(f"Album not found (owned or shared): {args.album_title}", file=sys.stderr)
            print("Troubleshooting steps:\n - Ensure your email is added as a test user on OAuth consent screen.\n - Confirm the album is actually shared with you (open in Photos).\n - Delete token and re-authenticate: !rm photos_token.json\n - If still failing with 403, enable full scope by uncommenting photoslibrary scope in script, re-auth.")
            sys.exit(2)
    print(f"Found album id: {album_id}")
    items = list_album_media(service, album_id, max_items=args.max)
    images = filter_image_items(items)
    print(f"Total media items fetched: {len(items)} | Images retained: {len(images)}")
    download_items(images, args.out, overwrite=args.overwrite)
    print("Ready to run foreground_person_filter.py on the downloaded folder.")

if __name__ == "__main__":
    main()
