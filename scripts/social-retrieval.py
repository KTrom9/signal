"""Read-only public X retrieval probe; no authentication or publication."""
import argparse
import json
import re
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

def canonical(url):
    p = urlparse(url)
    m = re.fullmatch(r"/([A-Za-z0-9_]{1,15})/status/(\d+)/?", p.path)
    if p.scheme != "https" or p.netloc.lower() not in ("x.com", "twitter.com", "www.x.com") or not m:
        raise ValueError("Expected a public X status URL")
    return "https://x.com/" + m.group(1) + "/status/" + m.group(2), m.group(2)

def probe(url):
    url, status_id = canonical(url)
    result = {"sourceUrl": url, "status": "retrieval_failed", "text": "", "video": False}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(accept_downloads=False)
            page.route("**/*", lambda route: route.abort() if route.request.resource_type in ("font", "image") else route.continue_())
            response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
            result["httpStatus"] = response.status if response else None
            article = page.locator("article").filter(has=page.locator('a[href$="/status/' + status_id + '"] time')).first
            article.wait_for(timeout=15000)
            result["text"] = "\n".join(article.locator('[data-testid="tweetText"]').all_inner_texts())[:12000]
            result["video"] = article.locator("video, [data-testid=videoPlayer]").count() > 0
            result["status"] = "post_retrieved" if result["text"] or result["video"] else "empty_post"
        except Exception as exc:
            result["reason"] = type(exc).__name__
        finally:
            browser.close()
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    args = parser.parse_args()
    result = probe(args.url)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "post_retrieved" else 1)
