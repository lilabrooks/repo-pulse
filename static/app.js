/* Repo Pulse dashboard: consumes GET /api/repo/{owner}/{repo} per docs/specs/api.md. */

const form = document.getElementById("repo-form");
const input = document.getElementById("repo-input");
const status = document.getElementById("status");
const recovery = document.getElementById("recovery");
const editRepo = document.getElementById("edit-repo");
const dashboard = document.getElementById("dashboard");

function setText(id, value) {
  document.getElementById(id).textContent = value;
}

function showRecovery(title, detail, action) {
  status.textContent = "";
  setText("recovery-title", title);
  setText("recovery-detail", detail);
  editRepo.hidden = action !== "edit";
  document.getElementById("github-status").hidden = action !== "status";
  recovery.hidden = false;
}

const upstreamTitles = new Map([
  ["github_unavailable", "GitHub service error"],
  ["github_timeout", "Request timed out"],
  ["github_connection", "Check your connection"],
  ["github_response", "Check the repository URL"],
]);

function showApiError(httpStatus, body) {
  const detail = typeof body?.detail === "string" ? body.detail : "";
  if (httpStatus === 404) {
    showRecovery(detail || "Repository not found",
      "Check the owner and repository name. Make sure the repository is public, then enter owner/repo or paste its GitHub URL.", "edit");
  } else if (!detail) {
    showRecovery("Lookup failed", "Try again later. If the problem continues, check the Repo Pulse server logs.");
  } else if (upstreamTitles.has(body.code)) {
    showRecovery(upstreamTitles.get(body.code), detail, "status");
  } else if (body.code === "access_denied") {
    showRecovery("Check repository permissions", detail);
  } else if (!body.code && httpStatus === 502) {
    showRecovery("Check your GitHub token", detail);
  } else if (!body.code && httpStatus === 503) {
    showRecovery("When to retry", detail);
  } else {
    showRecovery("Lookup failed", detail);
  }
}

editRepo.addEventListener("click", () => {
  input.focus();
  input.select();
});

// Extract owner/repo from bare "owner/repo", "github.com/owner/repo", or a full
// https://github.com/owner/repo[/...] URL. Returns {owner, repo} or {error}.
// Non-GitHub hosts are rejected rather than silently mis-parsed; owner/repo come
// from the GitHub REST API only (docs/specs/frontend.md).
function parseRepo(raw) {
  let value = raw.trim()
    .replace(/^https?:\/\//i, "")
    .replace(/^www\./i, "")
    .split(/[?#]/)[0];

  const gh = value.match(/^github\.com\/(.+)$/i);
  if (gh) {
    value = gh[1];
  } else if (/^[^/\s]+\.[^/\s]+\//.test(value)) {
    return { error: "That looks like a non-GitHub URL. Enter owner/repo or a github.com URL." };
  }

  const parts = value.split("/").filter(Boolean);
  if (parts.length < 2) {
    return { error: "Enter a repository as owner/repo." };
  }
  const owner = parts[0];
  const repo = parts[1].replace(/\.git$/i, "");
  if (!owner || !repo) {
    return { error: "Enter a repository as owner/repo." };
  }
  return { owner, repo };
}

function render(data) {
  const banner = document.getElementById("pulse-banner");
  banner.textContent = data.pulse.verdict.toUpperCase() + " — " + data.pulse.reasons.join("; ");
  banner.className = "banner " + data.pulse.verdict;

  setText("repo-name", data.repo.full_name);
  setText("repo-description", data.repo.description || "");
  setText("stat-stars", data.repo.stars.toLocaleString());
  setText("stat-forks", data.repo.forks.toLocaleString());
  setText("stat-watchers", data.repo.watchers.toLocaleString());
  setText("stat-issues", data.issues.open_issues.toLocaleString());
  setText("stat-prs", data.issues.open_prs.toLocaleString());
  setText("stat-commits", data.activity.commits_last_30d.toLocaleString());
  setText("stat-release", data.release
    ? data.release.tag + " (" + (data.release.published_at || "").slice(0, 10) + ")"
    : "none");
  setText("stat-license", data.repo.license || "none detected");
  document.getElementById("repo-link").href = data.repo.html_url;

  dashboard.hidden = false;
}

// Edits and new submissions invalidate any response still in flight.
let lookupId = 0;
function clearLookup() {
  lookupId++;
  dashboard.hidden = true;
  recovery.hidden = true;
  status.textContent = "";
}

input.addEventListener("input", clearLookup);
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearLookup();
  const id = lookupId;
  const parsed = parseRepo(input.value);
  if (parsed.error) {
    showRecovery("Check the repository address", parsed.error, "edit");
    return;
  }
  const slug = parsed.owner + "/" + parsed.repo;

  status.textContent = "Checking pulse of " + slug + " …";

  try {
    const response = await fetch(
      "/api/repo/" + encodeURIComponent(parsed.owner) + "/" + encodeURIComponent(parsed.repo)
    );
    const body = await response.json().catch(() => null);
    if (id !== lookupId) return;
    if (!response.ok || !body) {
      showApiError(response.status, body);
      return;
    }
    render(body);
    status.textContent = "";
  } catch (err) {
    if (id !== lookupId) return;
    showRecovery("Could not reach Repo Pulse", "Start the local server with `make run`, then check the repository again.");
  }
});
