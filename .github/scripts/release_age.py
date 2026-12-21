#!/usr/bin/env python3
"""Hold Renovate PRs until the images they bring in are old enough.

Renovate's own minimumReleaseAge only works when it knows a release date, and
it only gets one from Docker Hub (and not even there for repos with more than
1000 tags). This check finds a release date for every image a Renovate PR
changes and sets a `release-age` commit status on the PR:

  success  every image is at least N days old
  pending  something is too new (or has no date); the description says until when

N comes from the PR's `release-age/<N>d` label, which renovate.json5 sets per
update type.

`release-age` is a required check on main, and Renovate turns on GitHub
auto-merge for its PRs, so GitHub merges a PR the moment this status turns
green. To keep merges to Renovate's Sunday window, a PR whose images are old
enough stays pending outside Sunday 06:00-16:00 Asia/Jerusalem; release-age.yml
re-checks open PRs every 30 minutes during the window. Majors (label
`release-age/30d`) are merged by hand, so they go green as soon as they are
old enough. PRs not opened by Renovate pass at once.

Release date of a new version = the earliest of:
  - the matching GitHub release in the image's source repo
    (org.opencontainers.image.source label, or linuxserver/docker-<app> for lscr.io)
  - Docker Hub's tag_last_pushed (Docker Hub images only)
  - the image config's `created` time
A digest-only update (same tag, rebuilt image) uses the new image's `created`.
Rebuilds and re-pushes only make dates later, so the earliest is the real one.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
STATUS_CONTEXT = "release-age"
LABEL_RE = re.compile(r"^release-age/(\d+)d$")
IMAGE_RE = re.compile(r"^\s*image:\s*[\"']?([^\s\"'#]+)")
# Dates before this are placeholders (reproducible builds set 1970 or 0001).
OLDEST_REAL_DATE = dt.datetime(2015, 1, 1, tzinfo=UTC)
RENOVATE_LOGIN = "renovate[bot]"
MAJOR_LABEL = "release-age/30d"  # majors: merged by hand, not held to the window
# Merge window: keep in step with automergeSchedule in .github/renovate.json5.
WINDOW_TZ = ZoneInfo("Asia/Jerusalem")
WINDOW_WEEKDAY = 6  # Sunday (Monday is 0)
WINDOW_HOURS = (6, 16)  # from 06:00 to before 16:00
MANIFEST_TYPES = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])


def log(msg):
    print(msg, file=sys.stderr)


def parse_time(value):
    if not value:
        return None
    value = re.sub(r"(\.\d{6})\d+", r"\1", value.replace("Z", "+00:00"))
    try:
        t = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t if t >= OLDEST_REAL_DATE else None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def http(url, headers=None, follow=True):
    """GET url; returns (status, headers, body). Never raises on HTTP errors."""
    req = urllib.request.Request(url, headers={"User-Agent": "release-age-check", **(headers or {})})
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers, err.read()


# --- GitHub ------------------------------------------------------------------

class GitHub:
    def __init__(self, token, repo):
        self.token = token
        self.repo = repo

    def request(self, method, path, body=None):
        url = path if path.startswith("https://") else f"https://api.github.com{path}"
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", "release-age-check")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read() or "null")

    def get(self, path):
        return self.request("GET", path)

    def pages(self, path, max_pages):
        sep = "&" if "?" in path else "?"
        for page in range(1, max_pages + 1):
            try:
                items = self.get(f"{path}{sep}per_page=100&page={page}")
            except urllib.error.HTTPError as err:
                log(f"  GitHub {path}: HTTP {err.code}")
                return
            yield from items
            if len(items) < 100:
                return

    def first_release(self, owner_repo, version):
        """Earliest published release whose tag names `version`."""
        releases = [r for r in self.pages(f"/repos/{owner_repo}/releases", max_pages=5) if not r.get("draft")]
        # Try the exact tag first. Only if nothing matches, drop a variant
        # suffix (1.3.1-slim -> 1.3.1): otherwise a linuxserver rebuild like
        # 12.4ubu2604-ls63 would match the first 12.4 build and skip its wait.
        candidates = [version]
        if "-" in version:
            candidates.append(version.split("-", 1)[0])
        for candidate in candidates:
            # optional "name@" / "name/" prefix, optional v, the version, then
            # end or a . - _ suffix (2.6.5.5292-ls130, v2.1.7-ls239, 5.3.1_v2.1.3-ls490).
            pattern = re.compile(r"^(?:.*[@/])?v?" + re.escape(candidate.lstrip("v")) + r"(?:[.\-_].*)?$")
            dates = [parse_time(r.get("published_at") or r.get("created_at"))
                     for r in releases if pattern.match(r["tag_name"])]
            dates = [d for d in dates if d]
            if dates:
                return min(dates)
        return None


# --- Registries --------------------------------------------------------------

def split_image(ref):
    """'traefik:v3@sha256:..' -> (registry, repo, tag, digest)."""
    digest = None
    if "@" in ref:
        ref, digest = ref.split("@", 1)
    name, tag = ref, "latest"
    if ":" in ref.rsplit("/", 1)[-1]:
        name, tag = ref.rsplit(":", 1)
    first = name.split("/", 1)[0]
    if "/" in name and ("." in first or ":" in first or first == "localhost"):
        registry, repo = name.split("/", 1)
    else:
        registry, repo = "docker.io", name
    if registry == "docker.io" and "/" not in repo:
        repo = f"library/{repo}"
    return registry, repo, tag, digest


class Registry:
    def __init__(self):
        self.tokens = {}

    def _get(self, registry, repo, path, accept=None, follow=True):
        host = "registry-1.docker.io" if registry == "docker.io" else registry
        url = f"https://{host}/v2/{repo}/{path}"
        headers = {"Accept": accept} if accept else {}
        key = (host, repo)
        if key in self.tokens:
            headers["Authorization"] = f"Bearer {self.tokens[key]}"
        status, resp_headers, body = http(url, headers, follow=follow)
        if status == 401 and key not in self.tokens:
            challenge = resp_headers.get("WWW-Authenticate", "")
            params = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
            if "realm" in params:
                query = {"scope": params.get("scope", f"repository:{repo}:pull")}
                if "service" in params:
                    query["service"] = params["service"]
                s, _, b = http(f"{params['realm']}?{urllib.parse.urlencode(query)}")
                if s == 200:
                    data = json.loads(b)
                    self.tokens[key] = data.get("token") or data.get("access_token")
                    return self._get(registry, repo, path, accept, follow)
        return status, resp_headers, body

    def image_config(self, registry, repo, reference):
        """The image config JSON (has `created` and labels) for linux/amd64."""
        status, _, body = self._get(registry, repo, f"manifests/{reference}", accept=MANIFEST_TYPES)
        if status != 200:
            log(f"  {registry}/{repo}:{reference}: manifest HTTP {status}")
            return None
        manifest = json.loads(body)
        if "manifests" in manifest:  # multi-arch index: pick linux/amd64
            chosen = next(
                (m for m in manifest["manifests"]
                 if m.get("platform", {}).get("os") == "linux"
                 and m.get("platform", {}).get("architecture") == "amd64"),
                None,
            )
            if not chosen:
                log(f"  {registry}/{repo}:{reference}: no linux/amd64 image")
                return None
            return self.image_config(registry, repo, chosen["digest"])
        config_digest = manifest.get("config", {}).get("digest")
        if not config_digest:
            return None
        # Blobs usually redirect to object storage, which rejects our registry
        # token: follow the redirect without the Authorization header.
        status, headers, body = self._get(registry, repo, f"blobs/{config_digest}", follow=False)
        if status in (301, 302, 303, 307, 308):
            status, _, body = http(headers["Location"])
        if status != 200:
            log(f"  {registry}/{repo}: config blob HTTP {status}")
            return None
        return json.loads(body)


def docker_hub_pushed(repo, tag):
    """Docker Hub's per-tag endpoint has no 1000-tag limit, unlike the tag list."""
    status, _, body = http(f"https://hub.docker.com/v2/repositories/{repo}/tags/{urllib.parse.quote(tag)}")
    if status != 200:
        return None
    return parse_time(json.loads(body).get("tag_last_pushed"))


def github_repo_of(registry, repo, labels):
    source = (labels or {}).get("org.opencontainers.image.source", "")
    m = re.match(r"https?://github\.com/([^/]+/[^/#?]+)", source)
    if m:
        return m.group(1).removesuffix(".git")
    if registry == "lscr.io" and repo.startswith("linuxserver/"):
        return f"linuxserver/docker-{repo.split('/', 1)[1]}"
    return None


# --- The check ---------------------------------------------------------------

def changed_images(files):
    """[(new_ref, old_ref or None)] for every image line a PR changes."""
    changes = []
    for f in files:
        removed, added = {}, []
        for line in (f.get("patch") or "").splitlines():
            if line[:1] not in "+-" or line.startswith(("+++", "---")):
                continue
            m = IMAGE_RE.match(line[1:])
            if not m:
                continue
            registry, repo, _, _ = split_image(m.group(1))
            if line[0] == "-":
                removed.setdefault((registry, repo), m.group(1))
            else:
                added.append(m.group(1))
        for ref in added:
            registry, repo, _, _ = split_image(ref)
            changes.append((ref, removed.get((registry, repo))))
    return changes


def release_date(gh, reg, new_ref, old_ref):
    """(date, how) for the image new_ref points at."""
    registry, repo, tag, digest = split_image(new_ref)
    old_tag = split_image(old_ref)[2] if old_ref else None
    config = reg.image_config(registry, repo, digest or tag) or {}
    created = parse_time(config.get("created"))
    found = []
    if old_tag == tag:
        # Digest-only update: the date that matters is when this build was made.
        if created:
            found.append((created, "image built"))
        elif registry == "docker.io":
            pushed = docker_hub_pushed(repo, tag)
            if pushed:
                found.append((pushed, "Docker Hub push"))
    else:
        if created:
            found.append((created, "image built"))
        if registry == "docker.io":
            pushed = docker_hub_pushed(repo, tag)
            if pushed:
                found.append((pushed, "Docker Hub push"))
        gh_repo = github_repo_of(registry, repo, config.get("config", {}).get("Labels"))
        if gh_repo:
            released = gh.first_release(gh_repo, tag)
            if released:
                found.append((released, f"{gh_repo} release"))
    return min(found) if found else (None, "no release date found")


def in_merge_window(now):
    local = now.astimezone(WINDOW_TZ)
    return local.weekday() == WINDOW_WEEKDAY and WINDOW_HOURS[0] <= local.hour < WINDOW_HOURS[1]


def evaluate(gh, reg, pr, now, days_override=None):
    """(state, description) for one PR."""
    if pr["user"]["login"] != RENOVATE_LOGIN:
        return "success", "not a Renovate PR"
    state, description = age_check(gh, reg, pr, now, days_override)
    labels = [l["name"] for l in pr.get("labels", [])]
    if state == "success" and MAJOR_LABEL not in labels and not in_merge_window(now):
        return "pending", f"ready, waiting for the merge window (Sunday 06:00-16:00 Asia/Jerusalem): {description}"
    return state, description


def age_check(gh, reg, pr, now, days_override=None):
    """(state, description) from the age of the images the PR brings in."""
    labels = [l["name"] for l in pr.get("labels", [])]
    days = [int(m.group(1)) for l in labels if (m := LABEL_RE.match(l))]
    days = days_override if days_override is not None else (max(days) if days else None)
    if days is None:
        return "pending", "no release-age/<N>d label: Renovate adds it on its next run"
    files = list(gh.pages(f"/repos/{gh.repo}/pulls/{pr['number']}/files", max_pages=3))
    changes = changed_images(files)
    if not changes:
        return "success", "no image changes to check"
    waiting = []
    for new_ref, old_ref in changes:
        name = new_ref.split("@")[0]
        date, how = release_date(gh, reg, new_ref, old_ref)
        if date is None:
            log(f"  {name}: {how} -> holding")
            waiting.append((dt.datetime.max.replace(tzinfo=UTC), f"{name}: no release date"))
            continue
        ready = date + dt.timedelta(days=days)
        log(f"  {name}: {how} {date:%Y-%m-%d %H:%M}Z, ready {ready:%Y-%m-%d %H:%M}Z (needs {days}d)")
        if ready > now:
            waiting.append((ready, f"{name.rsplit('/', 1)[-1]} until {ready:%b %d}"))
    if not waiting:
        return "success", f"all {len(changes)} image(s) are at least {days} days old"
    waiting.sort()
    return "pending", f"{days}d wait: " + "; ".join(w for _, w in waiting)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    target = ap.add_mutually_exclusive_group(required=True)
    target.add_argument("--pr", type=int, action="append", help="PR number (repeatable)")
    target.add_argument("--all", action="store_true", help="all open Renovate PRs")
    ap.add_argument("--dry-run", action="store_true", help="print the status instead of setting it")
    ap.add_argument("--now", help="evaluate as of this ISO time (testing)")
    ap.add_argument("--days", type=int, help="ignore labels and require this many days (testing)")
    args = ap.parse_args()

    gh = GitHub(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"), args.repo)
    reg = Registry()
    now = parse_time(args.now) if args.now else dt.datetime.now(UTC)
    if args.all:
        prs = [p for p in gh.pages(f"/repos/{args.repo}/pulls?state=open", max_pages=3)
               if p["user"]["login"] == RENOVATE_LOGIN]
    else:
        prs = [gh.get(f"/repos/{args.repo}/pulls/{n}") for n in args.pr]

    run_url = None
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/"
                   f"{args.repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    for pr in prs:
        log(f"#{pr['number']} {pr['title']}")
        state, description = evaluate(gh, reg, pr, now, args.days)
        description = description if len(description) <= 140 else description[:137] + "..."
        print(f"#{pr['number']}\t{state}\t{description}")
        if not args.dry_run:
            body = {"state": state, "context": STATUS_CONTEXT, "description": description}
            if run_url:
                body["target_url"] = run_url
            gh.request("POST", f"/repos/{args.repo}/statuses/{pr['head']['sha']}", body)


if __name__ == "__main__":
    main()
