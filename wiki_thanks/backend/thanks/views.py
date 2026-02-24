import requests
from django.http import JsonResponse, HttpResponse
from collections import defaultdict
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.conf import settings
from requests_oauthlib import OAuth1Session

def home(request):
    return render(request, "thanks/index.html")

def get_revisions(request):
    title = request.GET.get('title')

    if not title:
        return JsonResponse({"error": "No title provided"}, status=400)

    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvprop": "ids|timestamp|user|comment",
        "rvlimit": 20,
        "format": "json"
    }

    headers = {
        "User-Agent": "WikiThanksHackathon/1.0 (contact: hackathon@example.com)"
    }

    response = requests.get(url, params=params, headers=headers)
    data = response.json()

    pages = data.get("query", {}).get("pages", {})
    page = next(iter(pages.values()), {})
    revisions = page.get("revisions", [])

    editor_stats = defaultdict(lambda: {"edits": 0, "last_edit": "", "last_rev_id": None})

    for rev in revisions:
        user = rev.get("user", "Unknown")
        timestamp = rev.get("timestamp", "")
        editor_stats[user]["edits"] += 1
        # Always store the last revision ID
        editor_stats[user]["last_edit"] = timestamp
        editor_stats[user]["last_rev_id"] = rev.get("revid")

    result = sorted(
        [
            {
                "user": u,
                "edits": i["edits"],
                "last_edit": i["last_edit"],
                "last_rev_id": i["last_rev_id"]
            } 
            for u, i in editor_stats.items()
        ],
        key=lambda x: x["edits"],
        reverse=True
    )

    return JsonResponse({"title": title, "editors": result})



# ==========================
# WIKIPEDIA OAUTH LOGIN
# ==========================

def wiki_login(request):
    request_token_url = "https://meta.wikimedia.org/w/index.php?title=Special:OAuth/initiate"
    authorization_url = "https://meta.wikimedia.org/w/index.php?title=Special:OAuth/authorize"

    oauth = OAuth1Session(
        settings.WIKI_CONSUMER_KEY,
        client_secret=settings.WIKI_CONSUMER_SECRET,
        callback_uri=settings.WIKI_CALLBACK_URL
    )

    try:
        fetch_response = oauth.fetch_request_token(
            request_token_url,
            headers={"User-Agent": "WikiThanksHackathon/1.0 (https://example.com; contact: hackathon@example.com)"}
        )
    except Exception as e:
        return HttpResponse(f"OAuth Error: {str(e)}", status=500)

    request.session["oauth_token"] = fetch_response.get("oauth_token")
    request.session["oauth_token_secret"] = fetch_response.get("oauth_token_secret")

    return redirect(oauth.authorization_url(authorization_url))

def wiki_logout(request):
    request.session.pop("wiki_logged_in", None)
    request.session.pop("wiki_access_token", None)
    request.session.pop("oauth_token", None)
    request.session.pop("oauth_token_secret", None)

    return redirect("/")

def wiki_callback(request):
    oauth_token = request.GET.get("oauth_token")
    oauth_verifier = request.GET.get("oauth_verifier")

    oauth = OAuth1Session(
        settings.WIKI_CONSUMER_KEY,
        client_secret=settings.WIKI_CONSUMER_SECRET,
        resource_owner_key=oauth_token,
        resource_owner_secret=request.session.get("oauth_token_secret"),
        verifier=oauth_verifier
    )

    access_token_url = "https://meta.wikimedia.org/w/index.php?title=Special:OAuth/token"
    oauth_tokens = oauth.fetch_access_token(
        access_token_url,
        headers={"User-Agent": "WikiThanksHackathon/1.0 (https://example.com; contact: hackathon@example.com)"}
    )

    # Store token in session
    request.session["wiki_access_token"] = oauth_tokens
    request.session["wiki_logged_in"] = True

    return redirect("/")


def send_thank(request):
    if not request.session.get("wiki_logged_in"):
        return JsonResponse({
            "status": "login_required",
            "message": "Please login with Wikipedia to send thanks"
        }, status=401)

    editor = request.POST.get("editor")
    title = request.POST.get("title")

    if not editor or not title:
        return JsonResponse({"status": "error", "message": "Missing editor or article title"}, status=400)

    access_token = request.session.get("wiki_access_token")
    if not access_token:
        return JsonResponse({"status": "error", "message": "OAuth access token missing"}, status=500)

    oauth = OAuth1Session(
        settings.WIKI_CONSUMER_KEY,
        client_secret=settings.WIKI_CONSUMER_SECRET,
        resource_owner_key=access_token.get("oauth_token"),
        resource_owner_secret=access_token.get("oauth_token_secret"),
    )

    headers = {
        "User-Agent": "WikiThanksHackathon/1.0 (https://example.com; contact: hackathon@example.com)"
    }

    try:
        # Step 0: Fetch the latest revision by this editor
        rev_id = request.POST.get("rev")
        if not rev_id:
            rev_params = {
                "action": "query",
                "prop": "revisions",
                "titles": title,
                "rvlimit": 20,
                "rvprop": "ids|user",
                "format": "json"
            }
            rev_resp = oauth.get("https://en.wikipedia.org/w/api.php", params=rev_params, headers=headers)
            rev_data = rev_resp.json()
            pages = rev_data.get("query", {}).get("pages", {})
            page = next(iter(pages.values()), {})
            revisions = page.get("revisions", [])
            # Find the latest revision by this editor
            for rev in revisions:
                if rev.get("user") == editor:
                    rev_id = rev.get("revid")
                    break
            if not rev_id:
                return JsonResponse({"status": "error", "message": "Could not find revision for this editor"}, status=400)

        # Step 1: Get CSRF token
        token_response = oauth.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "meta": "tokens", "type": "csrf", "format": "json"},
            headers=headers
        )
        token_data = token_response.json()
        csrf_token = token_data.get("query", {}).get("tokens", {}).get("csrftoken")
        if not csrf_token:
            return JsonResponse({"status": "error", "message": "Failed to get edit token"}, status=500)

        # Step 2: Send thanks
        payload = {
            "action": "thank",
            "rev": rev_id,
            "title": title,
            "target": editor,
            "token": csrf_token,
            "format": "json"
        }

        response = oauth.post("https://en.wikipedia.org/w/api.php", data=payload, headers=headers)
        data = response.json()

        if "error" in data:
            return JsonResponse({
                "status": "error",
                "message": data["error"].get("info", "Unknown error from Wikipedia API")
            }, status=500)

        return JsonResponse({
            "status": "success",
            "message": f"Thank you successfully sent to {editor} for editing '{title}'"
        })

    except Exception as e:
        return JsonResponse({"status": "error", "message": f"API request failed: {str(e)}"}, status=500)

