/* Repo Pulse dashboard. API contract in docs/specs/api.md. */

const form = document.getElementById("repo-form");
const input = document.getElementById("repo-input");
const repoFormat = document.getElementById("repo-format");
const status = document.getElementById("status");
const connection = document.getElementById("connection");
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

function showStatus(message, announceOnly = false) {
  status.classList.toggle("sr-only", announceOnly);
  status.textContent = message;
}

function validSegments(owner, repo) {
  return /^[A-Za-z0-9_-]{1,255}$/.test(owner) && /^[A-Za-z0-9._-]{1,255}$/.test(repo) &&
    repo !== "." && repo !== "..";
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
  if (!validSegments(owner, repo)) return invalid;
  return { owner, repo };
}

function renderLinks(repo) {
  // Follow the public name verified by the server, even after a rename.
  const parts = repo.full_name.split("/");
  if (parts.length !== 2 || !validSegments(...parts)) throw new Error("Invalid repository name");
  const base = "https://github.com/" + repo.full_name;
  document.getElementById("repo-link").href = base;
  const identified = Boolean(repo.license) && repo.license !== "NOASSERTION";
  setText("stat-license", identified ? repo.license : "Unconfirmed");
  document.getElementById("issues-link").href = base + "/issues";
  document.getElementById("prs-link").href = base + "/pulls";
  // These live lists can change after the sample is fetched.
  document.getElementById("pr-closed-link").href =
    base + "/pulls?" + new URLSearchParams({q: "is:pr is:closed sort:updated-desc"});
  document.getElementById("pr-idle-link").href =
    base + "/pulls?" + new URLSearchParams({q: "is:pr is:open sort:updated-asc"});
  document.getElementById("releases-link").href = base + "/releases";
  document.getElementById("readme-link").href = base + "#readme";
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
  const days = hours / 24;
  return quantity(days >= 100 ? Math.round(days) : Math.round(days * 10) / 10, "day");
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
  document.getElementById("development").hidden = !count && !unavailable;
  setText("participation", partial ? "Participation · sample" : "Participation · 30d");
  setText("stat-commits", unavailable ? "Unavailable" : count + (partial ? "+" : ""));
  setText("commit-unit", unavailable ? "" : count === 1 && !partial ? "commit" : "commits");
  setText("active-days", partial ? "Partial sample" :
    activity.active_days == null ? "Active days unavailable" : quantity(activity.active_days, "active day"));

  // Missing dates and older commits beyond the first page are not zero-activity days.
  const chart = document.getElementById("commit-chart");
  chart.hidden = partial || !count || !daily;
  const notes = [];
  if (partial && count) notes.push("The first page shows at least " + quantity(count, "commit") + " in this period.");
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
  const soleAuthor = authors.linked_authors === 1;
  setText("author-basis", count && !soleAuthor ?
    linked + " of " + quantity(count, "commit") + " linked to users" : "");
  document.getElementById("author-share-row").hidden = soleAuthor;
  const share = linked > 1 && !soleAuthor ? Math.round(100 * authors.top_author_commits / linked) + "%" : null;
  setText("author-share", share || "Unavailable");
  document.getElementById("share-track").hidden = authors.linked_authors < 2;
  document.getElementById("share-bar").style.width = share || "0%";
  let detail = "";
  if (linked === 1) detail = count === 1 ? "1 linked commit" : "1 linked commit out of " + count + ".";
  if (linked > 1) {
    detail = "One author made " + (soleAuthor ? "all " : authors.top_author_commits + " of ") +
      quantity(linked, "linked commit") + ".";
  }
  setText("author-detail", detail);
  const exclusions = [];
  if (authors.bot_commits) exclusions.push(quantity(authors.bot_commits, "bot commit"));
  if (authors.unlinked_commits) exclusions.push(quantity(authors.unlinked_commits, "unlinked commit"));
  setText("author-exclusions", exclusions.length ? "Excluded " + exclusions.join(" and ") + "." : "");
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

function prAuthorNote(pulls, botMajority) {
  const authors = pulls.author_breakdown;
  const outside = authors.user_merged > 0 && authors.user_merged < authors.user_prs ?
    "Outside contributors’ merge rate could be higher or lower." :
    "This sample can’t predict an outside contributor’s chances.";
  if (authors.user_prs === pulls.sample_size) {
    const group = pulls.sample_size === 1 ? "A user account opened this PR." :
      "All " + pulls.sample_size + " sampled PRs came from user accounts.";
    return group + " User accounts can belong to maintainers and can run automation. " + outside;
  }
  const notes = [];
  if (authors.bot_prs && !botMajority) {
    let bots = "Bots opened " + authors.bot_prs + " of " + pulls.sample_size + " PRs";
    // Only a complete classification lets us attribute the other merges to bots.
    if (!authors.unknown_prs && pulls.merged) {
      bots += ", including " + (pulls.merged - authors.user_merged) + " of " + pulls.merged + " that merged";
    }
    notes.push(bots + ".");
  }
  if (authors.unknown_prs) notes.push("Author type is unknown for " + quantity(authors.unknown_prs, "PR") + ".");
  notes.push(authors.user_prs ? "GitHub user accounts can also run automation. Some may belong to maintainers. " + outside :
    "GitHub identified no user accounts among the sampled PR authors.");
  return notes.join(" ");
}

function renderPrAuthors(pulls, available) {
  const comparison = document.getElementById("pr-author-breakdown");
  const authors = pulls.author_breakdown;
  const hasSample = available && pulls.sample_size > 0;
  const inconsistent = hasSample && !usablePrAuthors(pulls);
  const methods = document.getElementById("pr-methods");
  methods.hidden = !hasSample;
  methods.open = inconsistent;
  document.getElementById("pr-fallback").hidden = !inconsistent;
  comparison.hidden = !hasSample || inconsistent;
  document.getElementById("pr-comparison-unavailable").hidden = !inconsistent;
  const latest = document.getElementById("pr-latest");
  latest.replaceChildren();
  setText("pr-years", "");
  if (hasSample && pulls.merged > 1 && utcStamp(pulls.last_merge_at)) {
    const date = document.createElement("time");
    date.textContent = pulls.last_merge_at.slice(0, 10);
    latest.append("Latest sampled merge ", date);
    if (utcStamp(pulls.first_merge_at)) {
      const first = pulls.first_merge_at.slice(0, 4);
      const last = pulls.last_merge_at.slice(0, 4);
      if (first !== last) setText("pr-years", first + "–" + last);
    }
  }
  const observation = document.getElementById("pr-observation");
  const single = hasSample && pulls.merged === 1 && utcStamp(pulls.first_merge_at);
  const botMajority = !comparison.hidden && authors.bot_prs > pulls.sample_size / 2;
  const notes = [];
  if (single) notes.push("Only one merge, on " + pulls.first_merge_at.slice(0, 10) + ".");
  if (botMajority) notes.push("Bots opened " + authors.bot_prs + " of " + pulls.sample_size + " sampled PRs.");
  observation.textContent = notes.join(" ");
  observation.hidden = !notes.length;
  setText("pr-author-note", "");
  document.getElementById("pr-author-counts").hidden = comparison.hidden;
  if (comparison.hidden) return;

  // Compare membership, even if the rounded percentages or medians match.
  const allUsers = authors.user_prs === pulls.sample_size;
  const compare = authors.user_prs > 0 && !allUsers;
  // A single group with zero merges has no elapsed time to compare.
  const noMerges = !compare && pulls.merged === 0;
  document.getElementById("pr-median-row").hidden = noMerges;
  setText("pr-merged-label", noMerges ? "Merged on GitHub" : "Merged");
  const table = comparison.querySelector("table");
  table.setAttribute("aria-label", compare ? "Closed PRs by author type" : "Closed PR summary");
  for (const cell of table.querySelectorAll("[data-comparison]")) cell.hidden = !compare;

  function showGroup(group, total, merged, seconds) {
    setText("pr-" + group + "-merged",
      merged + " of " + total + " (" + Math.round(100 * merged / total) + "%)");
    const median = !merged ? "No merges" :
      duration(seconds) + (merged === 1 ? " · Limited evidence" : "");
    setText("pr-" + group + "-median", median);
  }
  showGroup("all", pulls.sample_size, pulls.merged, pulls.median_merge_seconds);
  if (compare) {
    showGroup("user", authors.user_prs, authors.user_merged, authors.user_median_merge_seconds);
  } else {
    setText("pr-user-merged", "");
    setText("pr-user-median", "");
  }
  const note = prAuthorNote(pulls, botMajority);
  if (!allUsers) setText("pr-author-note", note);
  setText("pr-author-counts", allUsers ? note : (pulls.partial ? "Partial sample · " : "") +
    quantity(authors.bot_prs, "bot PR") + " · " + quantity(authors.unknown_prs, "PR") +
    " with unknown author type");
}

function renderIssueCount(issues) {
  const disabled = issues.enabled === false;
  const link = document.getElementById("issues-link");
  const count = document.getElementById("issue-count");
  const value = document.getElementById("stat-issues");
  sections.issues.button.hidden = disabled;
  count.hidden = false;
  link.hidden = disabled;
  // Even when the API cannot separate issues and PRs, users can browse the list.
  if (disabled || issues.open_issues === null) {
    count.append(value);
    value.textContent = disabled ? "Disabled" : "Unavailable";
    link.textContent = "View issues";
    link.removeAttribute("aria-label");
    document.getElementById("issues-title").after(link);
  } else {
    value.textContent = issues.open_issues.toLocaleString();
    link.replaceChildren(value, " open");
    link.setAttribute("aria-label", "View " + quantity(issues.open_issues, "open issue") + " on GitHub");
    count.append(link);
  }
}

function renderPullRequests(issues, pulls) {
  const disabled = pulls.enabled === false;
  const issuesDisabled = issues.enabled === false;
  const estimated = !disabled && issues.open_prs === null;
  partialSummary.hidden = !pulls.error;
  document.getElementById("prs-disabled").hidden = !disabled;
  document.getElementById("pr-summary").hidden = disabled;
  const available = !disabled && !pulls.error && usablePrSample(pulls);
  const empty = available && !pulls.partial && !pulls.sample_size && issues.open_prs === 0;
  document.getElementById("pr-empty").hidden = !empty;
  document.getElementById("prs-link").hidden = disabled || empty;
  document.getElementById("pr-closed-link").hidden = !available || !pulls.sample_size;
  const inactivity = document.getElementById("pr-inactivity-details");
  inactivity.hidden = disabled || issues.open_prs === 0;
  inactivity.open = false;
  renderIssueCount(issues);
  renderPrAuthors(pulls, available);
  const notes = [];
  if (issuesDisabled) notes.push("Issues are disabled.");
  if (disabled) {
    if (!issuesDisabled) notes.push("GitHub’s combined count cannot be split into issues and PRs.");
  } else if (estimated) {
    notes.push(issuesDisabled ? "GitHub omitted the exact PR count." :
      "GitHub omitted the exact PR count, so the open issue count is unavailable.");
  } else if (!issuesDisabled && issues.open_issues === null) {
    notes.push("GitHub’s open item and PR totals disagree. Check again after the cache expires.");
  }
  setText("counts-note", notes.join(" "));
  // The issue and PR headings already explain disabled features.
  document.getElementById("counts-note").hidden = issuesDisabled && !estimated;
  if (disabled) {
    setText("merge-time", "Disabled");
    setText("merge-basis", "");
    return;
  }
  setText("stat-prs", estimated ? "At least " + issues.open_prs_min.toLocaleString() : issues.open_prs.toLocaleString());
  const open = estimated ? "at least " + quantity(issues.open_prs_min, "open PR") :
    quantity(issues.open_prs, "open PR");
  document.getElementById("prs-link").setAttribute("aria-label", "View " + open + " on GitHub");
  setText("pr-inactivity", issues.open_prs === 0 ? "No open PRs" :
    issues.longest_inactivity_days == null ? "Unavailable" : age(issues.longest_inactivity_days));
  document.getElementById("inactivity-note").hidden = issues.longest_inactivity_days == null;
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

function renderHistory(archived, hasRelease) {
  const overview = document.getElementById("archive-overview");
  const history = document.getElementById("archive-history");
  const indicators = document.getElementById("indicators");
  const development = document.getElementById("development");
  const release = document.getElementById("archive-release");
  const summary = document.getElementById("release-summary");
  history.hidden = overview.hidden = !archived;
  history.open = false;
  release.hidden = !hasRelease;
  // Reuse the same controls, state and recovery notices in both layouts.
  if (archived) history.append(indicators, development);
  else history.after(indicators, development);
  if (archived && hasRelease) release.append(summary);
  else sections.releases.button.before(summary);
  setText("releases-title", archived && hasRelease ? "Release history" : "Stable release");
}

partialSummary.querySelector("a").addEventListener("click", () => {
  // Reveal the recovery target before following the fragment link.
  const history = document.getElementById("archive-history");
  if (!history.hidden) history.open = true;
});

function render(data) {
  const banner = document.getElementById("pulse-banner");
  const verdict = document.createElement("strong");
  verdict.textContent = (data.pulse.verdict === "archived" ? "" : "Push activity · ") + data.pulse.verdict.toUpperCase();
  const reasons = document.createElement("span");
  const archived = data.pulse.verdict === "archived";
  reasons.textContent = archived ? "Read-only" : data.pulse.reasons.map(reason => {
    if (!reason.includes("commit")) return reason;
    const count = reason.replace(/^(\d+)\+ commits\b/, (_, n) => "At least " + quantity(Number(n), "commit"));
    return count.replace("in the last 30 days", "in 30 days") + " (default branch)";
  }).join(" · ");
  banner.replaceChildren(verdict, reasons);
  banner.className = "banner " + data.pulse.verdict;

  renderLinks(data.repo);
  // Prefer a break at the owner/repository boundary on narrow screens.
  const [owner, name] = data.repo.full_name.split("/");
  document.getElementById("repo-name").replaceChildren(owner + "/", document.createElement("wbr"), name);
  setText("summary-fetched", asOf(data.fetched_at));
  setText("summary-local", new Date(data.fetched_at).toLocaleString(undefined, {
    year: "numeric", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short",
  }));
  setText("repo-description", data.repo.description || "");
  renderActivity(data.activity);
  renderPullRequests(data.issues, data.pull_requests);
  renderHistory(archived, Boolean(data.release));
  const date = data.release?.published_at;
  sections.releases.topic = data.release ? "release frequency" : "GitHub release history";
  sections.releases.button.textContent = data.release ? "Show release frequency" : "Check GitHub release history";
  setText("stat-release", data.release?.tag || "");
  setText("release-date", utcStamp(date) && data.release.age_days != null ? date.slice(0, 10) : "");
  setText("release-age", !data.release ? "" : data.release.age_days == null ? "Age unavailable" :
    age(data.release.age_days) + " ago");
  setText("no-release", "No latest stable release found on GitHub");
  document.getElementById("no-release").hidden = Boolean(data.release);
  const pulls = data.pull_requests;
  const noMerges = pulls.sample_size > 0 && usablePrSample(pulls) && pulls.merged === 0;
  renderProjectGuidance(data.issues.enabled === false, data.release?.age_days > 365 || noMerges);

  currentRepo = data.repo.full_name;
  dashboard.hidden = false;
}

function renderProjectGuidance(issuesDisabled, suggestReadme = false) {
  setText("issues-title", issuesDisabled ? "GitHub Issues" : "Issues");
  // Keep one link next to the missing evidence, even when both features are absent.
  const archived = !document.getElementById("archive-overview").hidden;
  const noRelease = !document.getElementById("no-release").hidden;
  const readme = document.getElementById("readme-link");
  readme.hidden = !archived && !noRelease && !issuesDisabled && !suggestReadme;
  readme.textContent = issuesDisabled && !archived ? "Check README for reporting guidance" : "Read project README";
  document.getElementById(archived ? "archive-overview" :
    issuesDisabled ? "issues-panel" : "release-summary").append(readme);
}

function sampleLabel(data, unit, empty) {
  const count = data.sample_size;
  if (data.partial) return "Partial sample · " + (count ? quantity(count, unit) : "No eligible records");
  return count ? quantity(count, unit) : empty;
}

// Older responses and incomplete breakdowns still provide usable closure times.
function closureReasons(reasons, closed) {
  if (!closed || !reasons || typeof reasons !== "object" || Array.isArray(reasons) ||
      Object.keys(reasons).length !== 4) return "";
  const labels = {
    completed: "completed", not_planned: "not planned",
    duplicate: reasons.duplicate === 1 ? "duplicate" : "duplicates", unknown: "unknown",
  };
  let sum = 0;
  const parts = [];
  for (const [key, label] of Object.entries(labels)) {
    const value = reasons[key];
    if (!Number.isInteger(value) || value < 0 || value > closed) return "";
    sum += value;
    if (value) parts.push(value + " " + label);
  }
  return sum === closed ? parts.join(" · ") : "";
}

function renderIssues(data) {
  const count = data.sample_size;
  if (!data.enabled) {
    // The detail and summary can have different fetch times. Avoid showing
    // an open count next to a conflicting disabled state.
    document.getElementById("issue-count").hidden = true;
    document.getElementById("counts-note").hidden = true;
    document.getElementById("issues-link").hidden = true;
    sections.issues.button.hidden = true;
    renderProjectGuidance(true);
  }
  document.getElementById("issue-metrics").hidden = !count && !data.partial;
  setText("issue-sample", data.enabled ?
    sampleLabel(data, "closed issue", "No closed issues") : "Issues are disabled");
  setText("close-label", count === 1 ? "Time to close" : "Median time to close");
  setText("close-time", data.median_close_seconds == null ? "Unavailable" : duration(data.median_close_seconds));
  const closed = data.closed_within_7d;
  document.getElementById("weekly-metric").hidden = count === 1;
  setText("closed-week", count > 1 ?
    Math.round(100 * closed / count) + "% (" + closed + " of " + count + ")" : "Unavailable");
  const reasons = closureReasons(data.closed_within_7d_reasons, closed);
  document.getElementById("reason-metric").hidden = !reasons;
  setText("reason-label", count === 1 ? "Closure reason" :
    (closed === 1 ? "Reason for " : "Reasons for ") + quantity(closed, "issue") + " closed within 7 days");
  setText("issue-reasons", reasons);
  document.getElementById("issue-scope").hidden = !count;
  document.getElementById("issue-order").hidden = !data.items_scanned;
  const coverage = [];
  if (data.enabled) coverage.push("Scanned " + quantity(data.items_scanned, "item") + ".");
  if (data.excluded_prs) coverage.push("Excluded " + quantity(data.excluded_prs, "PR") + ".");
  if (count === 1) coverage.push("Limited evidence.");
  setText("issue-coverage", coverage.join(" "));
  renderDates("issue-range", "Closed", data.first_event_at, data.last_event_at);
}

function renderReleases(data) {
  const missing = document.getElementById("no-release");
  const empty = !missing.hidden && !data.partial && !data.sample_size;
  if (empty) {
    // A complete empty history leaves only the check time, nothing to expand.
    missing.textContent = "No stable releases found on GitHub";
    sections.releases.button.hidden = true;
  }
  document.getElementById("release-sample").hidden = empty;
  setText("release-sample", sampleLabel(data, "stable release", "No stable releases"));
  document.getElementById("release-total-label").hidden = data.partial || !data.sample_size;
  const count = data.releases_last_year;
  document.getElementById("release-metrics").hidden = !data.sample_size && !data.partial;
  setText("release-count", data.partial ? (count ? "At least " + count : "Unavailable") : count);
  renderDates("release-range", "Published", data.first_event_at, data.last_event_at);
  // Count dates only in the same 365-day sample as the displayed publications.
  const days = data.release_days_last_year;
  const first = data.first_event_at?.slice(0, 10);
  const last = data.last_event_at?.slice(0, 10);
  const clustered = Number.isInteger(days) && days > 0 && days < count &&
    (first === last ? days === 1 : days >= 2 && days <= (Date.parse(last) - Date.parse(first)) / 86400000 + 1);
  document.getElementById("release-days").hidden = !clustered;
  setText("release-days", clustered ? quantity(days, "distinct UTC date") + " in sample" : "");
  const details = document.getElementById("interval-details");
  const metric = document.getElementById("interval-metric");
  details.open = false;
  details.hidden = !clustered;
  if (clustered) details.append(metric);
  else details.after(metric);
  metric.hidden = count < 2;
  document.getElementById("interval-note").hidden = count >= 2;
  const interval = count === 2 ? "Gap between two releases" : "Median interval";
  setText("interval-label", data.partial ? interval + " in sample" : interval);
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

// Do not move the page after someone has continued reading elsewhere.
function watchExpansion() {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  // A scroll from revealing the last error can arrive after a fast retry.
  // Only abandon focus restoration if the viewport has actually moved since.
  const top = window.scrollY;
  window.addEventListener("scroll", () => {
    if (window.scrollY !== top) cancel();
  }, { signal: controller.signal });
  for (const event of ["focusin", "pointerdown", "keydown"]) {
    window.addEventListener(event, cancel, { signal: controller.signal });
  }
  return controller;
}

function revealPanel(start, end) {
  if (!start.getClientRects().length || !end.getClientRects().length) return;
  const overflow = end.getBoundingClientRect().bottom - window.innerHeight;
  if (overflow <= 0) return;
  // Keep the initiating control in view even at large text sizes. Never animate.
  const room = start.getBoundingClientRect().top - 12;
  if (room > 0) window.scrollBy({ top: Math.min(overflow + 12, room), behavior: "instant" });
}

function revealResult(section) {
  const { button, result, error } = section;
  if (!error.hidden) {
    revealPanel(button.hidden ? error : button, error);
    return;
  }
  if (result.hidden || ![button, document.body].includes(document.activeElement)) return;
  const scope = document.getElementById("issue-scope");
  revealPanel(button, section === sections.issues && !scope.hidden ? scope : result);
}

const sections = {
  issues: { label: "issue details", topic: "issue closure times", render: renderIssues },
  releases: { label: "release details", topic: "release frequency", render: renderReleases },
};

function setSectionExpanded(section, expanded) {
  if (section === sections.issues) {
    // Keep the definition available without a fetch when issue details are closed.
    const rule = document.getElementById("open-issue-rule");
    if (expanded && !section.button.hidden) section.result.prepend(rule);
    else document.getElementById("issue-method").before(rule);
  }
  section.result.hidden = !expanded;
  section.button.setAttribute("aria-expanded", String(expanded));
  section.button.textContent = (expanded ? "Hide " : "Show ") + section.topic;
}

let currentRepo = null;
// A repeat check can return cached data. Only the server supplies the observation time.
let lastCheckedRepo = null;
for (const [key, section] of Object.entries(sections)) {
  section.button = document.getElementById("load-" + key);
  section.result = document.getElementById(key + "-details");
  section.error = document.getElementById(key + "-error");
  section.button.addEventListener("click", () => {
    if (!section.loaded) {
      request(false, key);
      return;
    }
    setSectionExpanded(section, section.result.hidden);
    if (!section.result.hidden) revealResult(section);
  });
}

function resetSections() {
  currentRepo = null;
  document.getElementById("summary-time").open = false;
  document.getElementById("development").open = false;
  document.getElementById("repo-details").open = false;
  for (const section of Object.values(sections)) {
    section.loaded = false;
    section.error.hidden = true;
    section.button.hidden = false;
    setSectionExpanded(section, false);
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
// Keep only the parsed public name while the user repairs a failed lookup.
let interruptedLookup = null;

function setAuth(state) {
  const labels = {
    anonymous: "Anonymous",
    configured: "Token configured",
    verified: "Token verified",
    invalid: "Last check failed",
    unknown: "Token status unavailable",
  };
  auth.dataset.state = state;
  auth.textContent = labels[state];
  if (state === "invalid") connection.open = true;
  const note = document.getElementById("verification-note");
  const notes = {
    configured: "Check whether GitHub accepts the server’s token or confirm anonymous access after removing it.",
    verified: "Verified at the last check only. After changing tokens, select Check authentication again.",
    invalid: "After a restart, select Check authentication to verify the new token or confirm anonymous access.",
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
      const prompt = recovery.dataset.timed === "true" ? steps.firstElementChild : steps.lastElementChild;
      prompt.textContent = "Investigate GitHub traffic before starting another request.";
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
  const date = until.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const clock = document.createElement("span");
  clock.textContent = until.toLocaleTimeString(undefined, {
    hour: "numeric", minute: "2-digit", second: "2-digit",
  });
  local.replaceChildren("Local time · " + date + ", ", clock);
}

function remainingTime(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

// The page stays locked until both waits end. A late quota response must
// never take over a service countdown or extend it under the wrong label.
function startCooldown(seconds, code, stop = false, separate = false) {
  if (!Number.isSafeInteger(seconds) || seconds <= 0 || seconds > 9999999999) return;
  document.querySelector(".wait-ended")?.remove();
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
  // Keep the page from shrinking under a user scrolled to the bottom while
  // measuring the new line wraps at expiry. Never force layout on timer ticks.
  const retryTop = left <= 0 && quotaLeft <= 0 && !retry.hidden && !recovery.hidden
    ? retry.getBoundingClientRect().top : null;
  if (retryTop !== null) recovery.style.minHeight = recovery.getBoundingClientRect().height + "px";
  cooldown.hidden = left <= 0 || (separateQuota && !serviceDeadline);
  partialWait.hidden = cooldown.hidden || cooldown.parentElement.id !== "pr-recovery";
  if (!cooldown.hidden) setText("countdown", remainingTime(left));
  if (!partialWait.hidden) setText("partial-countdown", remainingTime(left));
  if (left > 0 || quotaLeft > 0) return;

  clearInterval(timer);
  timer = null;
  serviceDeadline = quotaDeadline = 0;
  sectionStop = null;
  finishWait(retryTop);
  if (retryTop !== null) recovery.style.minHeight = "";
  // Return the shared timer before a section retry can replace its contents.
  if (dashboard.contains(cooldown)) recovery.querySelector(".actions").before(cooldown);
  updateControls();
}

function finishWait(retryTop) {
  // Keep a late limit from replacing another error's remedy. The timer can
  // temporarily move out of an archived section when history is collapsed.
  const collapsed = archiveWait.contains(cooldown);
  const panel = collapsed ? document.getElementById(archiveWait.dataset.origin) : cooldown.parentElement;
  if (panel === recovery && recovery.dataset.code === "temporary_wait") recovery.hidden = true;
  if (stopRequired) {
    if (separateQuota) setText("shared-advice",
      "GitHub keeps limiting requests. Stop retrying. Pause other tools using GitHub and bring the traffic under control.");
    showStatus("Check other GitHub traffic before starting another request.");
    return;
  }
  const service = panel.dataset.code === "github_unavailable";
  if (!panel.hidden && panel.dataset.timed === "true" &&
      (service || panel.dataset.code === "primary_rate_limit" || panel.dataset.code === "secondary_rate_limit")) {
    const section = Object.values(sections).find(item => item.error === panel);
    const action = section ? section.button.textContent : retry.hidden ? "Check pulse" : retry.textContent;
    const steps = panel.querySelector("ol");
    if (service) {
      // A retry deadline says nothing about whether GitHub is back online.
      steps.lastElementChild.textContent = "When GitHub recovers, select " + action + " once.";
    } else {
      steps.firstElementChild.textContent = "The wait has ended. Select " + action +
        (section || !retry.hidden ? " once." : " for the current address.");
      // Traffic advice is a prerequisite. Optional token setup stays last.
      if (steps.hasAttribute("data-pause-tools")) steps.append(steps.firstElementChild);
    }
    panel.dataset.timed = "false";
    if (section || !retry.hidden) {
      const ready = document.createElement("div");
      ready.className = service ? "wait-ended" : "wait-ended retry-ready";
      ready.textContent = service ? "Service wait ended" : "Ready to retry";
      if (section) {
        steps.before(ready);
      } else {
        cooldown.after(ready);
        // Fill exactly the space released by the timer and updated steps.
        const shift = retryTop - retry.getBoundingClientRect().top;
        ready.style.minHeight = ready.getBoundingClientRect().height + shift + "px";
      }
    }
    // Each panel already announces its update. Only a collapsed archive
    // needs an additional message directing users back to the section.
    showStatus(collapsed ? (service ? "When GitHub recovers, open" : "The wait has ended. Open") +
      " View history and select " + action + " once." : "");
    return;
  }
  showStatus(!dashboard.hidden && cooldown.parentElement.id === "pr-recovery" ? "The wait has ended. Select Check pulse when GitHub recovers."
    : !dashboard.hidden && dashboard.contains(cooldown) ? "The wait has ended. Retry the affected section when ready."
    : recovery.hidden ? "The GitHub wait has ended. Select Check pulse to look up the current address."
    : recovery.dataset.timed !== "true" ? "The GitHub wait has ended. Follow the recovery steps below."
    : retry.hidden ? "Select Check pulse to look up the current address."
    : "The recommended wait has ended. " + retry.textContent + " when ready.");
}

function guidance(httpStatus, body, verifying, section) {
  if (httpStatus === 404 && !verifying) {
    return ["Repository not found", [
      "Check that the repository is public and opens while signed out of GitHub.",
      "Edit the owner and repository name, or paste the public GitHub URL.",
    ], ["edit-repo"]];
  }
  const wait = body?.retry_after_seconds;
  const restart = "Stop the server with Ctrl+C, restart with make run, then select Check authentication.";
  switch (body?.code) {
    case "invalid_repository":
      return ["Check the repository address", [
        "Use owner/repo or a public GitHub repository URL.", "Edit the address and check it again.",
      ], ["edit-repo"]];
    case "invalid_token":
      setAuth("invalid");
      return ["GitHub token error", [
        body.malformed
          ? "Repo Pulse caught a formatting error in the server token before contacting GitHub."
          : "GitHub rejected the server token. It may have expired or been revoked.",
        document.getElementById("token-repair"),
      ], []];
    case "authentication_required":
      connection.open = true;
      setAuth("anonymous");
      return ["Authentication required", [
        "GitHub requested authentication. No token was sent. Check that the repository is public.",
        "If needed, set GITHUB_TOKEN in .env or your shell to a personal token with public read access.",
        restart,
      ], ["edit-repo", "token-docs", "token-settings"]];
    case "primary_rate_limit": {
      const advice = body.authenticated
        ? "Pause other tools that share your GitHub quota."
        : "You can retry without a token.";
      const steps = [wait ? "Wait until the countdown ends, then retry."
        : body.reset_elapsed ? "The reported reset time has passed. Check your clock."
        : "No reliable reset time is available.", advice];
      if (!wait) {
        // Without a deadline, keep manual retry enabled and place the
        // recommendation next to it. Section buttons precede their errors.
        const action = section ? "Retry " + section.label : verifying ? "Retry verification" : "Retry lookup";
        const caution = "Wait at least one minute before selecting " + action + ".";
        if (section) steps.unshift(caution);
        else steps.push(caution);
      }
      return ["GitHub API rate limit reached", steps, ["retry", "rate-docs"]];
    }
    case "secondary_rate_limit":
      if (body.stop) {
        return ["GitHub keeps limiting requests", [
          "Stop retrying. Three retries have failed.",
          "Pause other tools using GitHub and check how often they send requests.",
          "Once the traffic is under control and the wait has ended, select " +
            (verifying ? "Check authentication" : section ? "Show " + section.topic : "Check pulse") + " once.",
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

// Reuse only the fixed links and action labels defined in the page.
function copyAction(id) {
  const action = document.getElementById(id).cloneNode(true);
  action.removeAttribute("id");
  action.hidden = false;
  if (id === "edit-repo") action.addEventListener("click", editAddress);
  return action;
}

function showQuotaSetup(panel, body) {
  panel.querySelector(".quota-setup")?.remove();
  if (body?.code !== "primary_rate_limit" || body.authenticated !== false) return;
  const setup = document.getElementById("quota-setup").content.cloneNode(true);
  setup.querySelector("details").append(copyAction("token-docs"));
  panel.querySelector(".actions").after(setup);
}

function renderSteps(list, steps, body) {
  list.toggleAttribute("data-pause-tools", body?.code === "secondary_rate_limit" ||
    (body?.code === "primary_rate_limit" && body.authenticated));
  list.replaceChildren(...steps.map(step => {
    if (step instanceof HTMLTemplateElement) {
      const repair = step.content.cloneNode(true);
      repair.querySelector(".token-links").append(copyAction("token-settings"), copyAction("token-docs"));
      return repair;
    }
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

// A section wait blocks the entire form, including when history is collapsed.
const archiveHistory = document.getElementById("archive-history");
const archiveWait = document.getElementById("archive-wait");
function placeArchiveWait() {
  if (archiveHistory.hidden || dashboard.hidden || cooldown.hidden) return;
  if (archiveHistory.open && archiveWait.contains(cooldown)) {
    const panel = document.getElementById(archiveWait.dataset.origin);
    panel.insertBefore(cooldown, panel.querySelector(".actions, details"));
  } else if (!archiveHistory.open && archiveHistory.contains(cooldown) &&
             cooldown.parentElement.classList.contains("detail-error")) {
    archiveWait.dataset.origin = cooldown.parentElement.id;
    archiveWait.append(cooldown);
  }
}
archiveHistory.addEventListener("toggle", placeArchiveWait);

function showSectionError(section, [title, steps, controls], body) {
  const { error, button } = section;
  error.dataset.code = body?.code || "";
  error.dataset.timed = String(body?.retry_after_seconds > 0);
  if (body?.code === "github_restricted") button.hidden = true;
  section.needsTokenRepair = body?.code === "invalid_token";
  const heading = document.createElement("strong");
  heading.tabIndex = -1;
  heading.textContent = title;
  const list = document.createElement("ol");
  renderSteps(list, steps, body);
  error.replaceChildren(heading, list);
  if (section.needsTokenRepair) {
    const jump = document.createElement("button");
    jump.type = "button";
    jump.className = "outline verify-repair";
    jump.textContent = "Go to Connection";
    jump.addEventListener("click", () => {
      connection.open = true;
      (verify.disabled ? connection.querySelector("summary") : verify).focus();
    });
    error.append(jump);
  }
  const actions = document.createElement("div");
  actions.className = "actions";
  for (const id of controls) {
    if (id === "retry") continue;
    actions.append(copyAction(id));
  }
  if (body?.retry_after_seconds) {
    sectionStop = body.stop ? body : null;
    error.append(cooldown);
    startCooldown(body.retry_after_seconds, body.code, body.stop);
    placeArchiveWait();
  }
  if (actions.childElementCount) error.append(actions);
  showQuotaSetup(error, body);
  if (body?.detail) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = body.retry_after_seconds ? "API details (original response)" : "API details";
    const detail = document.createElement("p");
    detail.textContent = body.detail;
    details.append(summary, detail);
    error.append(details);
  }
  button.textContent = body?.stop ? "Show " + section.topic : "Retry " + section.label;
  error.hidden = false;
}

function finishTokenRepair() {
  // A status refresh after a section lookup can confirm removal without
  // another explicit verification. Keep any separate GitHub wait in view.
  if (!recovery.hidden && recovery.dataset.code === "invalid_token") {
    if (!cooldown.hidden && recovery.contains(cooldown)) {
      showRecovery(["GitHub rate limit", [
        "Wait until all countdowns end.", "Pause other tools using GitHub before making another request.",
      ], []], { code: "temporary_wait" });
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

function showVerificationResult(state) {
  // setAuth replaces obsolete section instructions, so capture the affected
  // controls first. A standalone verification has no request to resume.
  const affected = Object.values(sections).filter(section => section.needsTokenRepair && !section.error.hidden);
  setAuth(state);
  let message = state === "verified" ? "GitHub accepted the token. Repository permissions may vary." :
    "No token configured. You can check public repositories anonymously.";
  if (timer === null && !stopRequired) {
    if (interruptedLookup) {
      submit.textContent = "Retry lookup";
      message += " Select Retry lookup to check " + interruptedLookup + ".";
    } else if (affected.length) {
      showStatus(message);
      for (const { button } of affected) {
        const link = document.createElement("a");
        link.href = "#" + button.id;
        link.textContent = button === sections.issues.button ? "Back to Issues" : "Back to Releases";
        link.addEventListener("click", event => {
          event.preventDefault();
          if (button.disabled || button.hidden || dashboard.hidden) return;
          if (!archiveHistory.hidden) archiveHistory.open = true;
          button.focus({ preventScroll: true });
          button.scrollIntoView({ block: "center", behavior: "instant" });
        });
        status.append(" ", link);
      }
      return;
    }
  }
  showStatus(message);
}

function showRecovery([title, steps, controls], body, verifying = false) {
  recovery.querySelector(".wait-ended")?.remove();
  const wait = body?.retry_after_seconds;
  const detail = body?.detail;
  retryVerification = verifying;
  retry.textContent = retryVerification ? "Retry verification" : "Retry lookup";
  showStatus("");
  setText("recovery-title", title);
  recovery.dataset.code = body?.code || "";
  renderSteps(document.getElementById("recovery-steps"), steps, body);
  recovery.querySelector(".actions").before(cooldown);
  for (const action of recovery.querySelectorAll(".actions > *")) {
    action.hidden = !controls.includes(action.id);
  }
  showQuotaSetup(recovery, body);
  // Keep the server's plain-text explanation available without repeating the steps.
  const details = document.getElementById("api-details");
  details.querySelector("summary").textContent = wait ? "API details (original response)" : "API details";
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
  if (!pending && (interruptedLookup || body.stop)) showStatus("");
  submit.textContent = "Check pulse";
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
  interruptedLookup = null;
  submit.textContent = "Check pulse";
  dashboard.hidden = true;
  resetSections();
  // Credential verification is independent of the repository input.
  if (pending === "verification") return;
  requestId++;
  pending = false;
  showStatus("");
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
      ], []], { code: "temporary_wait" });
    }
    setText("wait-label", "Wait remaining");
  } else useCurrentAddress();
  updateControls();
}

function restoreFocus(source, section, verifying) {
  if (!source || document.activeElement !== document.body) return;
  if (!source.disabled && !source.closest("[hidden], details:not([open])")) {
    source.focus();
  } else if (section?.loaded) {
    const target = section === sections.releases && section.button.hidden ?
      document.getElementById("no-release") : section.result;
    target.tabIndex = -1;
    target.focus();
  } else if (section) {
    (section.error.querySelector("button") || section.error.querySelector("strong"))?.focus();
  } else if (!recovery.hidden) {
    document.getElementById("recovery-title").focus();
  } else if (verifying) {
    (verify.disabled || !connection.open ? status : verify).focus();
  } else if (!dashboard.hidden && !partialSummary.hidden) {
    partialSummary.querySelector("a").focus();
  } else {
    document.getElementById("repo-name").focus();
  }
}

async function request(verifying, key = null) {
  if (pending || timer !== null) return;
  const section = sections[key];
  if (section && (!currentRepo || section.button.hidden)) return;
  // Disabling a button drops keyboard focus. Remember it before hiding recovery.
  const source = document.querySelector("button:focus-visible");
  const id = ++requestId;
  separateQuota = stopRequired = false;
  sharedLimit.hidden = true;
  if (!section) recovery.hidden = true;
  submit.textContent = "Check pulse";
  let url = "/api/auth/verify";
  let options;
  let lookupName;
  if (verifying) {
    // Before the first search, keep the response next to Connection instead
    // of putting the whole welcome screen between Verify and its instructions.
    const lookup = document.getElementById("lookup");
    if (!lookup.hasAttribute("data-searched")) lookup.before(status, sharedLimit, recovery);
    showStatus("Checking authentication…");
    options = { method: "POST", headers: { "X-Repo-Pulse": "verify" } };
  } else if (section) {
    showStatus("");
    section.error.hidden = true;
    section.button.textContent = "Loading " + section.topic + "…";
    const [owner, repo] = currentRepo.split("/");
    url = "/api/maintenance/" + encodeURIComponent(owner) + "/" + encodeURIComponent(repo) + "/" + key;
  } else {
    interruptedLookup = null;
    dashboard.hidden = true;
    resetSections();
    repoFormat.hidden = true;
    const repo = parseRepo(input.value);
    if (repo.error) {
      showRecovery(["Check the repository address", [
        repo.error,
        "Only have a description? Search GitHub, then paste the repository URL here.",
      ], ["edit-repo", "find-repo"]]);
      return;
    }
    lookupName = repo.owner + "/" + repo.repo;
    showStatus("Checking pulse of " + lookupName + " …");
    url = "/api/repo/" + encodeURIComponent(repo.owner) + "/" + encodeURIComponent(repo.repo);
  }
  pending = verifying ? "verification" : "lookup";
  updateControls();
  const expansion = watchExpansion();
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
        section.loaded = true;
        setSectionExpanded(section, true);
      }
      if (body?.code !== "invalid_token") loadAuth(id, !response.ok);
    } else if (!response.ok || !body) {
      if (verifying) setAuth("unknown");
      else if (body?.code === "invalid_token") interruptedLookup = lookupName;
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
      const checkedAgain = lastCheckedRepo === currentRepo.toLowerCase();
      lastCheckedRepo = currentRepo.toLowerCase();
      setText("summary-check", checkedAgain ? "Checked again" : "Checked");
      showStatus(body.pull_requests.error ? "Showing " + currentRepo + " without merge data." :
        "Loaded " + currentRepo + (checkedAgain ? " again" : "") + ". Push activity is " + body.pulse.verdict + ".", true);
      loadAuth(id);
    } else if (body.status === "verified" || body.status === "anonymous") {
      showVerificationResult(body.status);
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
    const stayed = !expansion.signal.aborted;
    expansion.abort();
    if (id === requestId) {
      pending = false;
      updateControls();
      if (stayed) {
        restoreFocus(source, section, verifying);
        if (section) revealResult(section);
        else if (!recovery.hidden) {
          const start = connection.open && (verifying || recovery.dataset.code === "invalid_token") ? verify : submit;
          revealPanel(start, recovery);
        }
      }
    }
  }
}

function editAddress() {
  input.focus();
  input.select();
}
editRepo.addEventListener("click", editAddress);
document.getElementById("try-example").addEventListener("click", () => {
  input.value = "psf/requests";
  clearLookup();
  editAddress();
});
verify.addEventListener("click", () => request(true));
retry.addEventListener("click", () => request(retryVerification));
// Keep the format visible once the placeholder disappears. Wait for submission
// to hide the hint so clicking a control below the form cannot move it mid-click.
function showRepoFormat() {
  repoFormat.hidden = !input.value;
}
input.addEventListener("focus", showRepoFormat);
// Enter can submit without moving focus out of the field.
input.addEventListener("click", showRepoFormat);
input.addEventListener("input", showRepoFormat);
input.addEventListener("input", clearLookup);
form.addEventListener("submit", event => {
  event.preventDefault();
  const lookup = document.getElementById("lookup");
  if (!lookup.hasAttribute("data-searched")) {
    lookup.dataset.searched = "true";
    lookup.after(status, sharedLimit, recovery);
  }
  request(false);
});
loadAuth();
