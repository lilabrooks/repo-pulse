/* Repo Pulse dashboard. API contract in docs/specs/api.md. */

const form = document.getElementById("repo-form");
const input = document.getElementById("repo-input");
const status = document.getElementById("status");
const recovery = document.getElementById("recovery");
const editRepo = document.getElementById("edit-repo");
const dashboard = document.getElementById("dashboard");
const partialSummary = document.getElementById("partial-summary");
const partialWait = document.getElementById("partial-wait");
const certificateChecks = [
  "Check the clock on the computer running Repo Pulse.",
  "Ask your administrator which certificates to trust for api.github.com. Keep TLS verification enabled.",
];
const connectionChecks = "Check your internet connection and whether a VPN or firewall blocks network access to api.github.com.";

function setText(id, value) {
  document.getElementById(id).textContent = value;
}

// Extract owner/repo from bare "owner/repo", "github.com/owner/repo", or a full
// https://github.com/owner/repo[/...] URL. Returns {owner, repo} or {error}.
// Non-GitHub hosts are rejected rather than silently mis-parsed; owner/repo come
// from the GitHub REST API only (docs/specs/frontend.md).
function parseRepo(raw) {
  const invalid = { error: "Check the owner and repository name. Use owner/repo." };
  if (/[\x00-\x1F\x7F]/.test(raw)) return invalid;
  let value = raw.trim().split(/[?#]/)[0];
  const gh = value.match(/^(?:https?:\/\/)?(?:www\.)?github\.com\/(.+)$/i);
  if (gh) {
    value = gh[1];
  } else if (value.includes("://") || /^[^/\s]+\.[^/\s]+\//.test(value)) {
    return { error: "That looks like a non-GitHub URL. Enter owner/repo or a github.com URL." };
  }

  const [owner, name] = value.split("/");
  const repo = (name || "").replace(/\.git$/i, "");
  if (!/^[A-Za-z0-9_-]{1,255}$/.test(owner) || !/^[A-Za-z0-9._-]{1,255}$/.test(repo) ||
      repo === "." || repo === "..") {
    return invalid;
  }
  return { owner, repo };
}

function quantity(count, unit) {
  return count.toLocaleString() + " " + unit + (count === 1 ? "" : "s");
}

function age(days) {
  return days === 0 ? "less than a day" : quantity(days, "day");
}

function duration(seconds) {
  if (seconds < 60) return "Under a minute";
  const hours = seconds / 3600;
  if (hours < 1) return quantity(Math.round(seconds / 60), "minute");
  if (hours < 24) return quantity(Math.round(hours * 10) / 10, "hour");
  return quantity(Math.round(hours / 24 * 10) / 10, "day");
}

// Keep cached observation times and the event dates on the same UTC calendar.
function asOf(stamp) {
  if (!utcStamp(stamp)) throw new Error("Missing observation time");
  return "As of " + stamp.slice(0, 19).replace("T", " ") + " UTC";
}

function renderDates(id, label, first, last) {
  const line = document.getElementById(id);
  line.replaceChildren();
  if (!first || !last) return;
  const date = stamp => {
    const time = document.createElement("time");
    time.textContent = stamp.slice(0, 10);
    return time;
  };
  line.append(label + " ", date(first));
  if (first.slice(0, 10) !== last.slice(0, 10)) line.append(" to ", date(last));
}

function renderActivity(activity) {
  const count = activity.commits_last_30d;
  const partial = activity.commits_truncated;
  const excluded = activity.commits_excluded;
  const undated = activity.commits_undated;
  const unavailable = !count && (excluded || partial);
  const daily = activity.daily_commits;
  setText("participation", partial ? "Participation · sample" : "Participation · 30d");
  setText("stat-commits", unavailable ? "Unavailable" : count + (partial ? "+" : ""));
  setText("commit-unit", unavailable ? "" : count === 1 && !partial ? "commit" : "commits");
  setText("active-days", partial ? "Partial sample" :
    activity.active_days == null ? "Active days unavailable" : quantity(activity.active_days, "active day"));

  // Missing dates and older commits beyond the first page are not zero-activity days.
  const chart = document.getElementById("commit-chart");
  chart.hidden = partial || !count || !daily;
  const notes = [];
  if (partial) notes.push("Only the first " + quantity(count + excluded, "commit") + " sampled.");
  if (excluded) notes.push("Excluded " + quantity(excluded, "commit") + " outside the 30-day window.");
  if (undated) notes.push("Included " + quantity(undated, "commit") + " without a date.");
  if (partial || !daily) notes.push("The daily trend is incomplete.");
  else if (!count) notes.push("No commits in this period.");
  setText("chart-note", notes.join(" "));
  const bars = document.getElementById("bars");
  bars.replaceChildren();
  chart.removeAttribute("aria-label");
  if (!chart.hidden) {
    const peak = Math.max(...daily);
    setText("peak", "Peak " + peak + "/day");
    chart.setAttribute("aria-label", "Commits per 24 hours, oldest to newest: " + daily.join(", "));
    daily.forEach((n, i) => {
      const bar = document.createElement("span");
      bar.className = "bar";
      bar.style.height = (100 * n / peak) + "%";
      bar.title = "Day " + (i + 1) + " of 30 · " + quantity(n, "commit");
      bars.append(bar);
    });
  }

  const authors = activity.contributors;
  const linked = authors.linked_commits;
  setText("author-count", unavailable ? "Unavailable" : quantity(authors.linked_authors, "linked author"));
  setText("author-basis", count ? linked + " of " + quantity(count, "commit") + " linked to users" : "");
  const share = linked ? Math.round(100 * authors.top_author_commits / linked) + "%" : null;
  setText("author-share", share || "Unavailable");
  document.getElementById("share-track").hidden = !linked;
  document.getElementById("share-bar").style.width = share || "0%";
  setText("author-detail", linked ? authors.top_author_commits + " of " + quantity(linked, "linked commit") : "");
  setText("author-exclusions", count ? "Excluded " + quantity(authors.bot_commits, "bot commit") +
    " and " + quantity(authors.unlinked_commits, "unlinked commit") + "." : "");
}

function usableMergeGroup(total, merged, median) {
  return Number.isInteger(total) && total >= 0 && total <= 50 &&
    Number.isInteger(merged) && merged >= 0 && merged <= total &&
    (merged ? Number.isFinite(median) && median >= 0 : median === null);
}

function usablePrSample(pulls) {
  return usableMergeGroup(pulls.sample_size, pulls.merged, pulls.median_merge_seconds) &&
    pulls.closed_unmerged === pulls.sample_size - pulls.merged;
}

function usablePrAuthors(pulls) {
  const authors = pulls.author_breakdown;
  return authors && usableMergeGroup(authors.user_prs, authors.user_merged, authors.user_median_merge_seconds) &&
    Number.isInteger(authors.bot_prs) && authors.bot_prs >= 0 &&
    Number.isInteger(authors.unknown_prs) && authors.unknown_prs >= 0 &&
    authors.user_prs + authors.bot_prs + authors.unknown_prs === pulls.sample_size &&
    authors.user_merged <= pulls.merged && authors.user_prs - authors.user_merged <= pulls.closed_unmerged;
}

function renderPrAuthors(pulls, available) {
  const comparison = document.getElementById("pr-author-breakdown");
  const authors = pulls.author_breakdown;
  const hasSample = available && pulls.sample_size > 0;
  const inconsistent = hasSample && !usablePrAuthors(pulls);
  comparison.hidden = !hasSample || inconsistent;
  document.getElementById("pr-comparison-unavailable").hidden = !inconsistent;
  if (comparison.hidden) return;

  function showGroup(group, total, merged, seconds) {
    setText("pr-" + group + "-merged", total ?
      merged + " of " + total + " (" + Math.round(100 * merged / total) + "%)" : "No PRs");
    const median = !total ? "No data" : !merged ? "No merges" :
      duration(seconds) + (merged === 1 ? " · Limited evidence" : "");
    setText("pr-" + group + "-median", median);
  }
  showGroup("all", pulls.sample_size, pulls.merged, pulls.median_merge_seconds);
  showGroup("user", authors.user_prs, authors.user_merged, authors.user_median_merge_seconds);
  setText("pr-author-counts", (pulls.partial ? "Partial sample · " : "") +
    quantity(authors.bot_prs, "bot PR") + " · " + quantity(authors.unknown_prs, "PR") +
    " with unknown author type");
}

function renderPullRequests(issues, pulls) {
  const disabled = pulls.enabled === false;
  const issuesDisabled = issues.enabled === false;
  const estimated = !disabled && issues.open_prs === null;
  partialSummary.hidden = !pulls.error;
  document.getElementById("prs-disabled").hidden = !disabled;
  document.getElementById("pr-summary").hidden = disabled;
  const available = !disabled && !pulls.error && usablePrSample(pulls);
  renderPrAuthors(pulls, available);
  setText("stat-issues", issuesDisabled ? "Disabled" :
    issues.open_issues === null ? "Unavailable" : issues.open_issues.toLocaleString());
  const notes = [];
  if (issuesDisabled) notes.push("Issues are disabled.");
  if (disabled) {
    notes.push(issuesDisabled ? "Pull requests are disabled." :
      "Pull requests are disabled. GitHub’s combined count cannot be split into issues and PRs.");
  } else if (estimated) {
    notes.push(issuesDisabled ? "GitHub omitted the exact PR count." :
      "GitHub omitted the exact PR count, so the open issue count is unavailable.");
  } else if (!issuesDisabled && issues.open_issues === null) {
    notes.push("GitHub’s open item and PR totals disagree. Check again after the cache expires.");
  }
  setText("counts-note", notes.join(" "));
  if (disabled) {
    setText("merge-time", "Disabled");
    setText("merge-basis", "");
    return;
  }
  setText("stat-prs", estimated ? "At least " + issues.open_prs_min.toLocaleString() : issues.open_prs.toLocaleString());
  setText("pr-inactivity", issues.open_prs === 0 ? "No open PRs" :
    issues.longest_inactivity_days == null ? "Unavailable" : age(issues.longest_inactivity_days));
  document.getElementById("inactivity-note").hidden = issues.open_prs === 0;
  const notice = document.getElementById("pr-recovery");
  notice.hidden = !pulls.error;
  document.getElementById("closed-metrics").hidden = !available;
  document.getElementById("merge-note").hidden = !available || !pulls.merged;
  if (!available) {
    setText("merge-time", "Unavailable");
    setText("merge-basis", "");
    setText("pr-sample", "Closed PRs unavailable");
    setText("merge-range", "");
    setText("pr-excluded", pulls.error ? "" : "The merge figures are inconsistent.");
    if (!pulls.error) return;
    if (pulls.error === "github_certificate") {
      setText("pr-diagnosis", "Certificate verification failed. " + certificateChecks.join(" "));
      setText("pr-next", "After correcting the problem, select Check pulse to refresh the summary.");
      return;
    }
    const connectTimeout = pulls.error === "github_timeout" && pulls.phase === "connect";
    const advice = connectTimeout ? "Connection timed out. " + connectionChecks :
      pulls.error === "github_connection" ? "Check your connection to api.github.com." :
      pulls.error === "github_timeout" ? "The request timed out. Check GitHub Status." :
      "GitHub could not return closed PRs. Check GitHub Status.";
    const wait = pulls.retry_after_seconds;
    setText("pr-diagnosis", advice);
    setText("pr-next", (wait ? "After all countdowns end and service recovers," :
      connectTimeout || pulls.error === "github_connection" ? "Once you can reach GitHub," :
      "Once service recovers,") + " select Check pulse to refresh the summary.");
    if (wait) {
      notice.append(cooldown);
      startCooldown(wait, pulls.error);
    }
    return;
  }
  setText("pr-sample", sampleLabel(pulls, "most recently updated closed PR", "No closed PRs"));
  setText("pr-merged", pulls.merged);
  setText("pr-unmerged", pulls.closed_unmerged);
  setText("merge-rate", pulls.sample_size ? Math.round(100 * pulls.merged / pulls.sample_size) + "%" : "");
  setText("merge-time", pulls.merged ? duration(pulls.median_merge_seconds) :
    pulls.partial ? "Unavailable" : "No merges");
  const basis = [];
  if (pulls.sample_size) basis.push(quantity(pulls.merged, "merge") + " from " + quantity(pulls.sample_size, "closed PR"));
  if (pulls.partial) basis.push("Partial sample");
  if (pulls.merged === 1) basis.push("Limited evidence");
  setText("merge-basis", basis.join(" · "));
  renderDates("merge-range", "Merged", pulls.first_merge_at, pulls.last_merge_at);
  const inverted = pulls.inverted || 0;
  const future = pulls.excluded - inverted;
  const exclusions = [];
  if (future) exclusions.push("Excluded " + quantity(future, "future-dated merge") + ".");
  if (inverted) exclusions.push("Excluded " + quantity(inverted, "PR") + " with a merge date before creation.");
  setText("pr-excluded", exclusions.join(" "));
}

function render(data) {
  const banner = document.getElementById("pulse-banner");
  banner.textContent = data.pulse.verdict.toUpperCase() + " — " + data.pulse.reasons.join("; ");
  banner.className = "banner " + data.pulse.verdict;

  setText("repo-name", data.repo.full_name);
  setText("summary-fetched", asOf(data.fetched_at));
  setText("repo-description", data.repo.description || "");
  setText("stat-stars", data.repo.stars.toLocaleString());
  setText("stat-forks", data.repo.forks.toLocaleString());
  setText("stat-watchers", data.repo.watchers.toLocaleString());
  renderActivity(data.activity);
  renderPullRequests(data.issues, data.pull_requests);
  const date = data.release?.published_at;
  setText("stat-release", data.release?.tag || "");
  setText("release-date", utcStamp(date) && data.release.age_days != null ? date.slice(0, 10) : "");
  setText("release-age", !data.release ? "" : data.release.age_days == null ? "Age unavailable" :
    age(data.release.age_days) + " ago");
  document.getElementById("no-release").hidden = Boolean(data.release);
  setText("stat-license", data.repo.license || "none detected");
  document.getElementById("repo-link").href = data.repo.html_url;

  currentRepo = data.repo.full_name;
  dashboard.hidden = false;
}

function sampleLabel(data, unit, empty) {
  const count = data.sample_size;
  if (data.partial) return "Partial sample · " + (count ? quantity(count, unit) : "No eligible records");
  return count ? quantity(count, unit) : empty;
}

function renderIssues(data) {
  const count = data.sample_size;
  setText("issue-sample", data.enabled ?
    sampleLabel(data, "closed issue", "No closed issues") : "Issues are disabled");
  setText("close-time", data.median_close_seconds == null ? "Unavailable" : duration(data.median_close_seconds));
  const closed = data.closed_within_7d;
  setText("closed-week", count ?
    Math.round(100 * closed / count) + "% (" + closed + " of " + count + ")" : "Unavailable");
  document.getElementById("issue-scope").hidden = !count;
  const coverage = [];
  if (data.enabled) coverage.push("Scanned " + quantity(data.items_scanned, "item") + ".");
  if (data.excluded_prs) coverage.push("Excluded " + quantity(data.excluded_prs, "PR") + ".");
  if (count === 1) coverage.push("Limited evidence.");
  setText("issue-coverage", coverage.join(" "));
  renderDates("issue-range", "Closed", data.first_event_at, data.last_event_at);
}

function renderReleases(data) {
  setText("release-sample", sampleLabel(data, "stable release", "No stable releases"));
  const count = data.releases_last_year;
  setText("release-count", data.partial ? (count ? "At least " + count : "Unavailable") : count);
  renderDates("release-range", "Published in the last 365 days ·", data.first_event_at, data.last_event_at);
  document.getElementById("interval-note").hidden = count >= 2;
  setText("interval-label", data.partial ? "Median interval in sample" : "Median interval");
  setText("release-interval", data.median_interval_seconds == null ?
    "Unavailable" : duration(data.median_interval_seconds));
}

function renderCoverage(key, data) {
  const notes = [];
  const inverted = key === "issues" ? data.inverted || 0 : 0;
  const missingOrFuture = data.skipped_dates - inverted;
  if (inverted) notes.push("Excluded " + quantity(inverted, "issue") + " closed before creation.");
  if (missingOrFuture) notes.push("Skipped " + quantity(missingOrFuture, "record") + " with missing or future dates.");
  if (data.has_more) notes.push("More pages available.");
  setText(key + "-coverage-note", notes.join(" "));
  setText(key + "-fetched", asOf(data.fetched_at));
}

const sections = {
  issues: { label: "issue details", render: renderIssues },
  releases: { label: "release details", render: renderReleases },
};
let currentRepo = null;
for (const [key, section] of Object.entries(sections)) {
  section.button = document.getElementById("load-" + key);
  section.result = document.getElementById(key + "-details");
  section.error = document.getElementById(key + "-error");
  section.button.addEventListener("click", () => {
    if (!section.loaded) {
      request(false, key);
      return;
    }
    section.result.hidden = !section.result.hidden;
    section.button.setAttribute("aria-expanded", String(!section.result.hidden));
    section.button.textContent = (section.result.hidden ? "Show " : "Hide ") + section.label;
  });
}

function resetSections() {
  currentRepo = null;
  for (const section of Object.values(sections)) {
    section.loaded = false;
    section.result.hidden = section.error.hidden = true;
    section.button.hidden = false;
    section.button.textContent = "Load " + section.label;
    section.button.setAttribute("aria-expanded", "false");
  }
}

function utcStamp(value) {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(value)
    && Number.isFinite(Date.parse(value));
}

// A malformed response must not turn into a zero count or a disabled tracker.
function usableSection(key, data) {
  if (!data || typeof data.full_name !== "string" || !data.full_name ||
      !utcStamp(data.fetched_at) || typeof data.has_more !== "boolean" ||
      !Number.isInteger(data.skipped_dates) || data.skipped_dates < 0 ||
      data.partial !== (data.has_more || data.skipped_dates > 0) ||
      !Number.isInteger(data.sample_size) || data.sample_size < 0 ||
      data.sample_size + data.skipped_dates > 100) return false;
  const issues = key === "issues";
  const count = issues ? data.closed_within_7d : data.releases_last_year;
  if (!Number.isInteger(count) || count < 0 || count > data.sample_size) return false;
  // Inverted closures are already included in skipped_dates, never additive.
  if (issues && data.inverted !== undefined &&
      (!Number.isInteger(data.inverted) || data.inverted < 1 || data.inverted > data.skipped_dates)) return false;
  if (issues && (typeof data.enabled !== "boolean" || (!data.enabled && (data.items_scanned || data.partial)) ||
      !Number.isInteger(data.excluded_prs) || data.excluded_prs < 0 || data.items_scanned > 100 ||
      data.items_scanned !== data.sample_size + data.excluded_prs + data.skipped_dates)) return false;
  const first = data.first_event_at;
  const last = data.last_event_at;
  if (issues ? data.sample_size : count) {
    if (!utcStamp(first) || !utcStamp(last) || Date.parse(first) > Date.parse(last) ||
        Date.parse(last) > Date.parse(data.fetched_at)) return false;
  } else if (first !== null || last !== null) return false;
  const median = issues ? data.median_close_seconds : data.median_interval_seconds;
  const measurable = issues ? data.sample_size > 0 : count >= 2;
  return measurable ? Number.isFinite(median) && median >= 0 : median === null;
}

const auth = document.getElementById("auth-status");
const verify = document.getElementById("verify-token");
const retry = document.getElementById("retry");
const cooldown = document.getElementById("cooldown");
const sharedLimit = document.getElementById("shared-limit");
const sharedWait = document.getElementById("shared-wait");
const submit = form.querySelector("button[type=submit]");
let pending = false;
let timer = null;
let serviceDeadline = 0;
let quotaDeadline = 0;
let separateQuota = false;
let stopRequired = false;
let sectionStop = null;
let requestId = 0;
let retryVerification = false;

function setAuth(state) {
  const labels = {
    anonymous: "Anonymous",
    configured: "Token configured",
    verified: "Token verified",
    invalid: "Token invalid",
    unknown: "Token status unavailable",
  };
  auth.dataset.state = state;
  auth.textContent = labels[state];
  const note = document.getElementById("verification-note");
  const notes = {
    verified: "Verified at the last check only. After changing tokens, select Verify token again.",
    invalid: "The last token check failed. After replacing the token, restart the server and select Verify token.",
  };
  note.textContent = notes[state] || "";
  note.hidden = !note.textContent;
  if (state === "verified" || state === "anonymous") finishTokenRepair();
}

async function loadAuth(lookupId = null, failed = false) {
  let state = "unknown";
  try {
    const response = await fetch("/api/auth/status");
    const body = await response.json();
    if (response.ok && ["anonymous", "configured"].includes(body.status)) state = body.status;
  } catch {
    // A lookup or manual verification can still work after a server restart.
  }
  // Ignore late startup checks and refreshes superseded by another action.
  if (lookupId === null) {
    if (!auth.dataset.state) setAuth(state);
    return;
  }
  if (lookupId !== requestId) return;
  // A lookup can hit the cache. Only explicit verification proves token validity.
  if (failed && auth.dataset.state === "invalid" && state !== "anonymous") return;
  if (state === "configured" && auth.dataset.state === "verified") return;
  setAuth(state);
}

function updateControls() {
  submit.disabled = verify.disabled = retry.disabled = pending || timer !== null;
  if (stopRequired && !dashboard.hidden && !partialSummary.hidden) {
    setText("pr-next", "Select Check pulse only after all waits end, traffic is under control and GitHub is reachable.");
  }
  if (stopRequired && !retry.hidden) {
    retry.hidden = true;
    // Keep the current diagnosis but remove conflicting retry prompts.
    const steps = document.getElementById("recovery-steps");
    if (recovery.dataset.code === "secondary_rate_limit" || recovery.dataset.code === "primary_rate_limit") {
      steps.firstElementChild.textContent = "Wait for the countdown to end and investigate GitHub traffic.";
    }
  }
  for (const section of Object.values(sections)) {
    section.button.disabled = !section.loaded && (pending || timer !== null);
  }
}

function renderDeadline(id, deadline) {
  const until = new Date(deadline);
  const local = document.getElementById(id);
  local.dateTime = until.toISOString();
  local.textContent = "Local time · " + until.toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit",
  });
}

function remainingTime(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

// The page stays locked until both waits end. A late quota response must
// never take over a service countdown or extend it under the wrong label.
function startCooldown(seconds, code, stop = false, separate = false) {
  if (!Number.isSafeInteger(seconds) || seconds <= 0 || seconds > 9999999999) return;
  const until = Date.now() + seconds * 1000;
  if (code === "github_unavailable") {
    serviceDeadline = Math.max(serviceDeadline, until);
  } else {
    quotaDeadline = Math.max(quotaDeadline, until);
    // A second quota reply can extend a stop but cannot revoke it.
    separateQuota = separate || (stopRequired && !stop);
    stopRequired ||= stop;
  }
  if (separateQuota) {
    setText("shared-advice", stopRequired ?
      "GitHub keeps limiting requests. Stop retrying. Pause other tools using GitHub. Wait for all countdowns to end and bring the traffic under control before making another request." :
      "GitHub rate limit. Pause other tools using GitHub and wait for all countdowns to end.");
    renderDeadline("shared-time", quotaDeadline);
  }
  if (serviceDeadline || !separateQuota) renderDeadline("retry-time", serviceDeadline || quotaDeadline);
  setText("wait-label", serviceDeadline ? "Service wait" : stopRequired ? "Wait remaining" :
    dashboard.contains(cooldown) || recovery.dataset.timed === "true" ? "Retry in" : "GitHub rate limit · Wait remaining");
  if (timer === null) timer = setInterval(tick, 1000);
  tick();
}

function tick() {
  const now = Date.now();
  const left = Math.ceil(((serviceDeadline || quotaDeadline) - now) / 1000);
  const quotaLeft = Math.ceil((quotaDeadline - now) / 1000);
  sharedLimit.hidden = !separateQuota || (!stopRequired && quotaLeft <= 0);
  sharedWait.hidden = quotaLeft <= 0;
  if (separateQuota && quotaLeft > 0) setText("shared-countdown", remainingTime(quotaLeft));
  cooldown.hidden = left <= 0 || (separateQuota && !serviceDeadline);
  partialWait.hidden = cooldown.hidden || cooldown.parentElement.id !== "pr-recovery";
  if (!cooldown.hidden) setText("countdown", remainingTime(left));
  if (!partialWait.hidden) setText("partial-countdown", remainingTime(left));
  if (left > 0 || quotaLeft > 0) return;

  clearInterval(timer);
  timer = null;
  serviceDeadline = quotaDeadline = 0;
  sectionStop = null;
  status.textContent = stopRequired ? "Check other GitHub traffic before starting another request."
    : !dashboard.hidden && cooldown.parentElement.id === "pr-recovery" ? "The wait has ended. Select Check pulse when GitHub recovers."
    : !dashboard.hidden && dashboard.contains(cooldown) ? "The wait has ended. Retry the affected section when ready."
    : recovery.hidden ? "The GitHub wait has ended. Select Check pulse to look up the current address."
    : recovery.dataset.timed !== "true" ? "The GitHub wait has ended. Follow the recovery steps below."
    : retry.hidden ? "Select Check pulse to look up the current address."
    : "The recommended wait has ended. " + retry.textContent + " when ready.";
  // Return the shared timer before a section retry can replace its contents.
  if (dashboard.contains(cooldown)) recovery.querySelector(".actions").before(cooldown);
  updateControls();
}

function guidance(httpStatus, body, verifying, section) {
  if (httpStatus === 404 && !verifying) {
    return ["Repository not found", [
      "Check that the repository is public and opens while signed out of GitHub.",
      "Edit the owner and repository name, or paste the public GitHub URL.",
    ], ["edit-repo"]];
  }
  const wait = body?.retry_after_seconds;
  const restart = "Stop the server with Ctrl+C, restart with make run, then select Verify token.";
  switch (body?.code) {
    case "invalid_repository":
      return ["Check the repository address", [
        "Use owner/repo or a public GitHub repository URL.", "Edit the address and check it again.",
      ], ["edit-repo"]];
    case "invalid_token":
      setAuth("invalid");
      return ["Check your GitHub token", [
        body.malformed
          ? "Repo Pulse caught a formatting error before contacting GitHub. Copy the token again without spaces or extra characters."
          : "GitHub rejected the token. Check whether it expired or was revoked.",
        "Replace GITHUB_TOKEN in .env or your shell, or remove it from both for anonymous access. " +
          "With make run, a value in .env overrides the shell.",
        restart,
      ], ["token-settings", "token-docs"]];
    case "authentication_required":
      setAuth("anonymous");
      return ["Authentication required", [
        "GitHub requested authentication. No token was sent. Check that the repository is public.",
        "If needed, set GITHUB_TOKEN in .env or your shell to a personal token with public read access.",
        restart,
      ], ["edit-repo", "token-docs", "token-settings"]];
    case "primary_rate_limit":
      return ["GitHub API rate limit reached", [
        wait ? "Wait until the countdown ends, then retry."
          : body.reset_elapsed ? "The reported reset time has passed. Check your clock and wait at least one minute before retrying."
          : "No reliable reset time is available. Wait at least one minute before retrying.",
        body.authenticated
          ? "Pause other tools that share your GitHub quota."
          : "For a higher limit, set GITHUB_TOKEN in .env or your shell, restart with make run, then reload this page. " +
            "Even a blank assignment in .env overrides the shell.",
      ], body.authenticated ? ["retry", "rate-docs"] : ["retry", "rate-docs", "token-docs"]];
    case "secondary_rate_limit":
      if (body.stop) {
        return ["GitHub keeps limiting requests", [
          "Stop retrying. Three retries have failed.",
          "Pause other tools using GitHub and check how often they send requests.",
          "Once the traffic is under control and the wait has ended, select " +
            (verifying ? "Verify token" : section ? "Load " + section.label : "Check pulse") + " once.",
        ], ["rate-docs"]];
      }
      return ["GitHub secondary rate limit", [
        "Pause GitHub requests and wait until the countdown ends before retrying.",
        "Pause other tools using GitHub. Repeated limits can increase the wait.",
      ], ["retry", "rate-docs"]];
    case "access_denied": {
      if (body.sso_required) {
        return ["Authorize single sign-on (SSO)", [
          "Sign in to your organization through its single sign-on provider.",
          "Check the token’s organization authorization in GitHub settings. For a classic token, use Configure SSO.",
          "Contact your organization administrator if access is still blocked after authorization.",
        ], ["retry", "token-settings", "token-docs"]];
      }
      const temporary = "After repeated failed sign-ins, GitHub may temporarily block authentication. " +
        "If that happened, wait before trying again.";
      if (verifying) {
        return ["GitHub denied token verification", [
          temporary,
          "Check that GITHUB_TOKEN is a personal access token and review your account’s access restrictions.",
          "If you changed GITHUB_TOKEN, restart with make run before verifying again.",
        ], ["retry", "token-settings", "token-docs"]];
      }
      const steps = ["Open the repository while signed out of GitHub to confirm it is public."];
      if (body.authenticated) {
        steps.push(temporary,
          "Check that your token has read access to " + (body.permission || "this repository") + ".",
          "To try anonymously, remove GITHUB_TOKEN from both .env and your shell and restart with make run.");
      } else {
        steps.push("Check the repository URL. If access is still blocked, contact its owner.");
      }
      return ["Check repository permissions", steps,
        body.authenticated ? ["retry", "token-settings", "token-docs"] : ["retry", "edit-repo"]];
    }
    case "github_unavailable":
    case "github_timeout":
      if (body.phase === "connect") {
        return ["Connection timed out", [
          connectionChecks,
          "Check GitHub Status for an incident affecting API requests.",
        ], ["retry", "github-status"]];
      }
      return [body.code === "github_timeout" ? "Request timed out" : "GitHub service error", [
        "Check GitHub Status for an incident affecting API requests.",
        wait ? "Wait until all countdowns end and the service recovers." : "Wait for the service to recover.",
      ], ["retry", "github-status"]];
    case "github_certificate":
      return ["Check certificate trust", [
        ...certificateChecks,
        "Restart Repo Pulse with make run after changing certificate settings.",
      ], ["retry"]];
    case "github_restricted":
      return ["Access restricted for legal reasons", [
        "An upstream service reported a legal restriction (HTTP 451). Repeating the request won't resolve it.",
        "Check the applicable access policy with your administrator.",
      ], []];
    case "github_connection":
      return ["Check your connection", [
        "Confirm your internet connection and network access to api.github.com.",
        "Check whether a VPN or firewall is blocking the connection.",
      ], ["retry"]];
    case "github_response":
      return [verifying ? "Unexpected GitHub response" : "Unexpected response for this repository URL", [
        "Check GitHub Status for an API incident.",
        verifying ? "Wait for normal API service before verifying again." : "Confirm the public repository URL.",
      ], verifying ? ["retry", "github-status"] : ["retry", "edit-repo", "github-status"]];
    default:
      return ["Lookup failed", [
        "Check that the server is running and the repository address is correct.",
        "If the problem continues, check the Repo Pulse server logs.",
      ], ["retry"]];
  }
}

function renderSteps(list, steps) {
  list.replaceChildren(...steps.map(step => {
    const li = document.createElement("li");
    // Format only known configuration terms. Never render HTML from an error.
    const parts = step.split(/(GITHUB_TOKEN|\.env\b|make run|Ctrl\+C)/g);
    parts.forEach((part, index) => {
      const node = index % 2 ? document.createElement("code") : document.createTextNode("");
      node.textContent = part;
      li.append(node);
    });
    return li;
  }));
}

function showSectionError(section, [title, steps, controls], body) {
  const { error, button } = section;
  if (body?.code === "github_restricted") button.hidden = true;
  section.needsTokenRepair = body?.code === "invalid_token";
  const heading = document.createElement("strong");
  heading.tabIndex = -1;
  heading.textContent = title;
  const list = document.createElement("ol");
  renderSteps(list, steps);
  error.replaceChildren(heading, list);
  const actions = document.createElement("div");
  actions.className = "actions";
  for (const id of controls) {
    if (id === "retry") continue;
    // Reuse only the fixed links and action labels defined in the page.
    const action = document.getElementById(id).cloneNode(true);
    action.removeAttribute("id");
    action.hidden = false;
    if (id === "edit-repo") action.addEventListener("click", editAddress);
    actions.append(action);
  }
  if (actions.childElementCount) error.append(actions);
  if (body?.retry_after_seconds) {
    sectionStop = body.stop ? body : null;
    error.append(cooldown);
    startCooldown(body.retry_after_seconds, body.code, body.stop);
  }
  if (body?.detail) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "API details";
    const detail = document.createElement("p");
    detail.textContent = body.detail;
    details.append(summary, detail);
    error.append(details);
  }
  button.textContent = (body?.stop ? "Load " : "Retry ") + section.label;
  error.hidden = false;
}

function finishTokenRepair() {
  // A status refresh after a section lookup can confirm removal without
  // another explicit verification. Keep any separate GitHub wait in view.
  if (!recovery.hidden && recovery.dataset.code === "invalid_token") {
    if (!cooldown.hidden && recovery.contains(cooldown)) {
      showRecovery(["GitHub rate limit", [
        "Wait until all countdowns end.", "Pause other tools using GitHub before making another request.",
      ], []]);
    } else {
      recovery.hidden = true;
    }
  }
  for (const section of Object.values(sections)) {
    if (section.needsTokenRepair && !section.error.hidden) {
      section.needsTokenRepair = false;
      section.error.textContent = "The previous request failed. Select Retry " + section.label +
        " to check access to this repository.";
    }
  }
}

function showRecovery([title, steps, controls], body, verifying = false) {
  const wait = body?.retry_after_seconds;
  const detail = body?.detail;
  retryVerification = verifying;
  retry.textContent = retryVerification ? "Retry verification" : "Retry lookup";
  status.textContent = "";
  setText("recovery-title", title);
  recovery.dataset.code = body?.code || "";
  renderSteps(document.getElementById("recovery-steps"), steps);
  recovery.querySelector(".actions").before(cooldown);
  for (const action of recovery.querySelectorAll(".actions > *")) {
    action.hidden = !controls.includes(action.id);
  }
  // Keep the server's plain-text explanation available without repeating the steps.
  const details = document.getElementById("api-details");
  details.open = false;
  details.hidden = !detail;
  setText("recovery-detail", detail || "");
  recovery.dataset.timed = String(wait > 0);
  if (wait) startCooldown(wait, body.code, body.stop);
  else if (timer !== null) setText("wait-label", "GitHub rate limit · Wait remaining");
  recovery.hidden = false;
}

function applyLateLimit(body) {
  // An abandoned lookup can impose a page-wide wait, but cannot fail
  // another operation or turn a successful verification into a retry.
  if (pending || serviceDeadline || body.stop || separateQuota) {
    startCooldown(body.retry_after_seconds, body.code, body.stop, true);
  } else if (recovery.hidden) {
    showRecovery(guidance(503, body, false), body);
    useCurrentAddress();
  } else {
    startCooldown(body.retry_after_seconds, body.code);
  }
  updateControls();
}

function useCurrentAddress() {
  if (retryVerification || retry.hidden || recovery.dataset.timed !== "true") return;
  retry.hidden = true;
  document.querySelector("#recovery-steps li").textContent =
    "Wait until all countdowns end, then select Check pulse for the current address.";
}

function clearLookup() {
  dashboard.hidden = true;
  resetSections();
  // Credential verification is independent of the repository input.
  if (pending === "verification") return;
  requestId++;
  pending = false;
  status.textContent = "";
  // Editing a name cannot lift a shared GitHub limit.
  if (timer === null) {
    if (!retryVerification) recovery.hidden = true;
  } else if (dashboard.contains(cooldown)) {
    if (sectionStop) {
      // Move the stop advice to the new lookup without restarting the timer.
      showRecovery(guidance(503, sectionStop, false), { detail: sectionStop.detail });
    } else {
      showRecovery(["Wait before checking another repository", [
        "Wait until all countdowns end.",
        stopRequired ? "Bring GitHub traffic under control before selecting Check pulse." :
          "Select Check pulse for the current address.",
      ], []]);
    }
    setText("wait-label", "Wait remaining");
  } else useCurrentAddress();
  updateControls();
}

function restoreFocus(source, section, verifying) {
  if (!source || document.activeElement !== document.body) return;
  if (!source.disabled && !source.closest("[hidden]")) {
    source.focus();
  } else if (section) {
    (section.error.querySelector("button") || section.error.querySelector("strong"))?.focus();
  } else if (!recovery.hidden) {
    document.getElementById("recovery-title").focus();
  } else if (verifying) {
    (verify.disabled ? status : verify).focus();
  } else if (!dashboard.hidden && !partialSummary.hidden) {
    partialSummary.querySelector("a").focus();
  } else {
    document.getElementById("repo-name").focus();
  }
}

async function request(verifying, key = null) {
  if (pending || timer !== null) return;
  const section = sections[key];
  if (section && !currentRepo) return;
  // Disabling a button drops keyboard focus. Remember it before hiding recovery.
  const source = document.querySelector("button:focus-visible");
  const id = ++requestId;
  separateQuota = stopRequired = false;
  sharedLimit.hidden = true;
  if (!section) recovery.hidden = true;
  let url = "/api/auth/verify";
  let options;
  if (verifying) {
    status.textContent = "Verifying token…";
    options = { method: "POST", headers: { "X-Repo-Pulse": "verify" } };
  } else if (section) {
    section.error.hidden = true;
    section.button.textContent = "Loading " + section.label + "…";
    const [owner, repo] = currentRepo.split("/");
    url = "/api/maintenance/" + encodeURIComponent(owner) + "/" + encodeURIComponent(repo) + "/" + key;
  } else {
    dashboard.hidden = true;
    resetSections();
    const repo = parseRepo(input.value);
    if (repo.error) {
      showRecovery(["Check the repository address", [repo.error, "Check the corrected address."], ["edit-repo"]]);
      return;
    }
    status.textContent = "Checking pulse of " + repo.owner + "/" + repo.repo + " …";
    url = "/api/repo/" + encodeURIComponent(repo.owner) + "/" + encodeURIComponent(repo.repo);
  }
  pending = verifying ? "verification" : "lookup";
  updateControls();
  try {
    const response = await fetch(url, options);
    const body = await response.json().catch(() => null);
    if (id !== requestId) {
      // Discard obsolete results, but a GitHub limit affects newer work too.
      if (response.status === 503 && body?.retry_after_seconds) applyLateLimit(body);
      return;
    }
    if (section) {
      if (!response.ok) {
        showSectionError(section, guidance(response.status, body, false, section), body);
      } else if (!usableSection(key, body)) {
        showSectionError(section, ["Could not display " + section.label, [
          "Repo Pulse returned incomplete data for this section.",
          "Try this section again. If the problem continues, reload the page.",
        ], []]);
      } else if (body.full_name.toLowerCase() !== currentRepo.toLowerCase()) {
        showSectionError(section, ["Repository name changed", [
          "GitHub returned " + body.full_name + " as the public repository.",
          "Confirm the new address, select Edit repository, enter the new name and select Check pulse.",
        ], ["edit-repo"]]);
        section.button.hidden = true;
      } else {
        section.render(body);
        renderCoverage(key, body);
        section.result.hidden = false;
        section.loaded = true;
        section.button.setAttribute("aria-expanded", "true");
        section.button.textContent = "Hide " + section.label;
      }
      if (body?.code !== "invalid_token") loadAuth(id, !response.ok);
    } else if (!response.ok || !body) {
      if (verifying) setAuth("unknown");
      showRecovery(guidance(response.status, body, verifying), body, verifying);
      if (!verifying && body?.code !== "invalid_token") loadAuth(id, true);
    } else if (!verifying) {
      try {
        render(body);
      } catch {
        showRecovery(["Could not display this summary", [
          "Repo Pulse returned data the dashboard could not display.",
          "Reload the page and check the repository again.",
        ], ["retry"]]);
        return;
      }
      status.textContent = body.pull_requests.error ? "Showing " + body.repo.full_name + " without merge data." :
        "Loaded " + body.repo.full_name + ". Pulse is " + body.pulse.verdict + ".";
      loadAuth(id);
    } else if (body.status === "verified") {
      setAuth("verified");
      status.textContent = "GitHub accepted the token. Repository permissions may vary.";
    } else if (body.status === "anonymous") {
      setAuth("anonymous");
      status.textContent = "No token configured. You can check public repositories anonymously.";
    } else {
      setAuth("unknown");
      showRecovery(guidance(response.status, body, verifying), undefined, verifying);
    }
  } catch {
    if (id !== requestId) return;
    if (verifying) setAuth("unknown");
    const message = ["Could not reach Repo Pulse", [
      "Start the local server with make run.", "Check that the server is running on the expected port.",
    ], ["retry"]];
    if (section) showSectionError(section, message);
    else showRecovery(message, undefined, verifying);
  } finally {
    if (id === requestId) {
      pending = false;
      updateControls();
      restoreFocus(source, section, verifying);
    }
  }
}

function editAddress() {
  input.focus();
  input.select();
}
editRepo.addEventListener("click", editAddress);
verify.addEventListener("click", () => request(true));
retry.addEventListener("click", () => request(retryVerification));
input.addEventListener("input", clearLookup);
form.addEventListener("submit", event => {
  event.preventDefault();
  request(false);
});
loadAuth();
