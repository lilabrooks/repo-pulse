# Log

## 2026-12-30

- Moved the README quickstart ahead of the screenshots and put detailed
  recovery steps under expandable headings. The light and dark examples
  show how bot PRs can affect the median. Refreshed the issue and partial
  results screenshots, added the CodeQL workflow badge and updated the
  GitHub description and topics. The static Markdown preview showed the
  light image in both themes, so the README also links to each image.
  The dashboard and API contracts are unchanged.
- PR #71 initially failed one of 277 browser checks. On a cached lookup,
  the hidden dashboard still held the previous timestamp. Delaying the
  response body locally showed Enter reaching the page body. The rollover
  test now waits for the time control to be visible before checking the
  timestamp and pressing Enter. The same probe then opened the local time
  with no additional GitHub calls. Dashboard behavior is unchanged.
- Made **Find a repository on GitHub** available while editing a filled
  field, before an error. Only one search link appears at a time. The
  open issue definition now moves from the calculation notes to the
  top of expanded issue details. It remains in the notes if details
  cannot load. Updated the README, frontend contract and browser checks.
- Retested with 24 fresh simulated first visits using public GitHub
  data. All 20 visits on the revision and all four on the preceding
  build completed unaided. The eight repeated scenarios improved from
  15 of 16 to 16 of 16. All four description users tried search before
  submitting an address. Median inputs rose from 12 to 18.5 including
  GitHub search. In a separate matched triage task, users checked the
  counts and timing in one and two inputs, down from five and seven.
  This small simulation does not establish a human success rate.
  All 277 browser checks passed. The 30 saved readings in both themes
  at three widths kept their original collapsed positions and showed
  no horizontal overflow.
- Added an address hint while editing and a link to blank GitHub search
  on local validation errors. The link sends neither the entry nor a
  referrer. **Local time & cache** shows the observation in the browser's
  time zone and explains why repeat checks can keep the same timestamp.
  Moved the cache note out of the calculation details, which now explain
  how open issues exclude PRs. Updated the frontend spec and README.
  The ADR helper flagged caching. The change explains the existing
  five-minute policy in ADR 0002 without changing cache behavior, input
  parsing, GitHub requests or the API.
- The first new browser check found that clicking a still-focused field
  after Enter failed to restore the format hint. Fixed the click path.
  All 439 core tests and 275 browser tests passed, including the new
  local midnight, expiry, link privacy and open count checks. The same
  30 saved public readings passed at three widths in both themes without
  horizontal overflow. At 320 × 760 all 26 applicable PR tables fit,
  though only 12 of 28 full PR panels fit, down from 18.
- Compared independent simulated first visits with live public data.
  Eleven of twelve matched tasks succeeded unaided, up from ten. One
  user still selected a plausible alternative and flagged the uncertainty.
  Two attempts stopped at the test remote's text filter before submitting
  anything. Excluded both and used a fresh session on the same initial
  screen after correcting the remote. In a separate comparison starting
  on a format error, both users reached the intended project through
  search, versus one of two on the earlier build. The four additional
  issue and time tasks succeeded. These visits do not measure human
  success rates or isolate the effect of the changes.

## 2026-12-29

- Replaced the dashboard at `/` with the GNOME-inspired layout. Connection
  opens above search, release and issue details expand within their own
  rows, and the PR comparison precedes Development and the calculation
  notes. Kept live public repository lookups and the existing recovery
  actions. Updated the frontend spec and all 12 README screenshots.
  The offline preview's saved project picker stays outside the app.
- Checked 30 saved repository responses in Chromium at 320, 390 and
  1200 px in both themes. The first run tried to open Development on a
  repository with zero commits. Corrected the local script to check that
  the empty section stays hidden. All 180 summaries, 180 release views
  and 162 enabled issue views then passed without horizontal overflow.
  No GitHub requests were needed for these checks.
- Added three layout cases to the Chromium suite already required by
  CI under ADR 0004. All 439 offline tests and 272 browser tests passed
  locally. A clean Python 3.12 copy served the staged HTML, CSS and JS.
  Checked the example, Connection, both detail actions and invalid input
  at 320 and 1200 px in Chromium, Firefox and WebKit with saved data.
- Reviewed CI under ADRs 0004, 0008 and 0009. The required Python tests
  job includes browser coverage and CodeQL remains required on main.
  The local CLI lacked `gh actions-lock --verify`. Compared both workflow
  files to the lockfile and checked all three owner IDs, repository IDs
  and tagged commits through GitHub's API. All matched. Kept workflow
  permissions and triggers unchanged. The initial ADR suggestion concerned
  caching. No cache policy, API or architecture changed.

- Explained why the user-account PR figures cannot establish an outside
  contributor’s chances. Kept the guidance under **How PRs are counted**
  for an all-user sample. The push banner now spells out a capped commit
  count as **At least 100 commits**. Development retains the compact
  **100+** label with a lower-bound explanation. Updated the frontend
  spec and extended browser assertions under ADRs 0012, 0014, 0024 and
  0027. The ADR helper suggested caching for the wider working tree.
  This change affects only presentation. Verification passed with 439
  offline tests, 269 mocked browser tests, compilation, whitespace,
  environment-file ignore and OKF checks.

- Put the limitation beside the dashboard’s issue outcomes. Even a
  “completed” label cannot verify a fix or tell when someone first
  replied. Updated the frontend spec and checked the message on first
  expansion and reopening at 320 and 390 px. Both dashboard buttons
  already showed chevrons before loading. The API, sampling and caching
  rules remain unchanged under ADRs 0013, 0014 and proposed ADR 0028.
  The ADR helper flagged caching in the wider working tree. Verification
  passed with 439 offline tests, 269 mocked browser tests, Python
  compilation, whitespace, environment-file ignore and OKF checks.

- Applied the GNOME test findings to the existing dashboard. **Checked
  again** appears below the same verified repository name beside the
  original **As of** time. Opening **Connection** keeps both in view.
  The API supplies no cache-hit flag, so the dashboard confirms a repeat
  lookup without claiming that GitHub returned new data. Kept the primary
  button legible on hover and press in both color schemes.
- Labeled GitHub's reasons with the number of sampled issues closed
  within seven days. Explained the 100-item page and exclusions in the
  calculation notes, and that user accounts can include maintainers.
  Updated the frontend spec and README under ADRs 0013, 0014, 0024,
  0027 and proposed ADR 0028. The initial ADR suggestion concerned
  caching. Only the presentation changed. Requests, cache policy,
  authentication and the API remain unchanged.
- A separate 320 px check found a separator left behind when the time
  wrapped. Replaced it with spacing. The sandbox blocked Chromium startup,
  so browser tests ran outside it with mocked GitHub responses.
  Verification covered 439 offline and 269 browser tests, Python
  compilation, whitespace, environment-file ignore and OKF mappings.

- Moved **Go to Connection** below both paths in issue and release
  token errors. One button remains available with the server steps
  expanded or collapsed. Kept **Anonymous** on one line at 320 px and
  grouped the local clock with AM or PM in both countdowns. Updated
  the frontend spec, README and browser tests under ADRs 0005, 0007,
  0010, 0011, 0013, 0019 and 0025. The ADR helper flagged API and
  security changes in the wider worktree. These two presentation
  changes preserve credential handling, request timing and API behavior.
- Six new independent AI testers used Chromium at 1366 × 768, 390 × 844
  and 320 × 720. Operators and browser-only testers each completed 15/15
  tasks, matching the previous round. All 12 panel token recoveries
  used the shortcut. It was fully visible when each error appeared.
  The 320 px operator scrolled back up before both panel checks last
  round and neither this round. All 18 interrupted panels kept the other
  result. All 12 timed retries succeeded on the first tap. One browser-only
  tester navigated to Connection after acknowledgement and waited for
  restart confirmation before checking. GitHub responses, credential
  changes, restarts, waits and operator contact were simulated.
- Both phone operators still scrolled up to verify after reading the
  initial lookup instructions and wanted the anonymous choice earlier.
  All three browser-only testers assumed they knew how to reach the
  operator. These are follow-up observations. No contact settings or
  new recovery actions were added. Shorter 320 × 568 and 360 × 640
  scripted checks also kept the shortcut in view and preserved release
  results. Verification passed with 439 offline tests, 262 browser tests,
  compilation, whitespace, environment-file ignore and OKF checks.

- Renamed the post-check links to **Back to Issues** and **Back to
  Releases**. They focus the corresponding manual retry without making
  a request. On anonymous primary limits, **Increase the limit with a
  GitHub token** now keeps setup instructions and the guide below the
  countdown and retry controls. Updated the frontend spec, README,
  screenshot and browser coverage. The ADR helper flagged the broader
  worktree. These presentation changes leave the API, authentication,
  caching and retry policies under the existing ADRs unchanged.
- Six new AI testers completed five tasks each on desktop, 390 px and
  320 px Chromium viewports. Operators completed 15/15, including three
  replacements in a session that required authentication and six switches
  to anonymous access for public data. Browser-only testers completed
  15/15, including nine requests for a simulated operator to replace
  the token and restart. One waited through an acknowledgement for
  confirmation. GitHub responses, waits and server changes were simulated.
  The prior browser-only group also finished all 12 comparable tasks.
- All 12 timed retries succeeded on the first tap. All 18 interrupted
  panels kept the other result. The four phone testers used **Back to
  Issues** and one used **Back to Releases**. The others went directly
  to the visible buttons. All three operators found **Go to Connection**
  misplaced under **Don’t have server access?**. Browser-only testers
  assumed an operator contact was available. At 320 px, **Anonymous**
  and the time suffix wrapped awkwardly. One tester misread the secondary
  limit reminder after expiry. The recorded message said the wait had ended.
- Verification passed with 439 offline tests, 260 browser tests, compilation,
  whitespace, environment-file ignore and OKF checks. An initial session
  audit ran before the last tester retried releases. The same audit passed
  on all 30 completed tasks.

- Separated **Don’t have server access?** from the operator instructions
  for malformed and rejected tokens. The browser steps include what to
  request, when to check authentication and a reminder to keep credentials
  private. Local commands, both configuration choices and GitHub settings
  links are in a closed disclosure. Updated the README, screenshots,
  frontend spec and browser coverage. ADRs 0005, 0007, 0010, 0011, 0013
  and 0025 still apply. The ADR helper considered earlier worktree edits.
  This change affects presentation only and keeps the API, server access,
  authentication, retry and caching policies intact.
- Three fresh browser-only AI participants completed 12/12 controlled
  tasks on desktop and phone viewports. The previous browser-only session
  completed 4/4. All six token recoveries used a simulated operator and
  the full guidance fit on screen without opening server setup. One
  participant waited for confirmation after an initial acknowledgement.
  All six timed retries succeeded and all six interrupted issue checks
  kept their release results. The sessions used mocked GitHub responses
  and simulated waiting. They assume the operator can be reached.
- Adjusted the confirmation sentence because Connection may already be
  open. Replayed all 107 recorded steps after the wording and spacing
  refinements. Requests, focus and results matched. Remaining feedback
  concerned the return link's repeated retry wording and optional server
  instructions before the primary-limit timer. Final verification passed
  with 439 offline tests, 256 browser tests, compilation, whitespace,
  environment-file ignore and OKF checks.

- Implemented the first-use P1 and P2 changes under ADRs 0005, 0007,
  0010, 0011, 0013, 0019, 0020 and 0025. The dashboard keeps retry
  targets in place when timers end. It distinguishes quota readiness
  from the end of a service delay. **Check authentication** confirms
  a token or anonymous access. People without server access see how to
  ask the operator for help. Links focus the connection check or the
  failed panel's retry control without submitting. **Issues** now labels
  the count as open and keeps closure statistics together. Updated the
  frontend contract, README and screenshots. The ADR helper flagged the
  broader worktree. These UI changes preserve the API, credential handling,
  access policy, caching and retry rules.
- Three new independent AI participants answered the same four questions
  each, using Chromium at the prior desktop and phone widths. Both rounds
  completed 12/12 tasks and kept the release result for all six interrupted
  issue requests. The prior 68-pixel jump caused one missed tap. All six
  new quota retries stayed in place and succeeded on the first tap.
  Two credential recoveries used a local replacement, two used anonymous
  access and two relied on a simulated operator. The browser-only tester
  had to read through local setup instructions to find the next step.
  The authenticated tester checked credentials before every lookup and
  encountered one rejection before the search. The same questions produced
  different request sequences. GitHub responses, restarts and waits were
  simulated. These observations are not human success rates.
- The initial full browser run passed 251 tests and exposed one keyboard
  focus failure on a quick issue retry. Reproduced the problem with a
  queued scroll event, distinguished actual movement during a request
  and added a regression check. The final run passed 439 offline tests
  and 256 browser tests. Replayed the 115 recorded session steps after
  the focus and service-wait changes. Requests, focus states and results
  matched. Compilation, whitespace, ignore and documentation checks passed.

- Completed P0 and P1 recovery improvements under ADRs 0005, 0007,
  0010, 0011, 0019 and 0025. The dashboard gives separate anonymous and
  replacement instructions, keeps verification explicit and names the
  interrupted lookup or section after a successful check. Editing the
  address clears the old target. Narrow screens reveal the steps and
  countdowns. Quota guidance separates optional setup, unknown reset
  times and manual retries. After review, put the traffic precaution
  before the retry and label the original API response. Updated the
  frontend spec, README, screenshots and browser coverage. No change to
  credential handling, API fields, caching or wait policy.
- Rechecked the same 30 public projects through the local app. All 30
  summaries, 30 release histories and 27 enabled issue requests succeeded.
  For each of the three viewport sizes the measured layout matched the
  prior dashboard with both saved and fresh data. In separate controlled
  320 × 720 replays, both versions could complete all 87 interrupted
  requests with scripted help. The new interface named the original
  lookup after verification in 30/30 cases, up from 0/30. Fully visible
  section countdowns went from 25/57 to 57/57. These checks use simulated
  failures and establish no human completion rate.
- A first local screenshot check matched the two new option labels as
  well as the error heading. Scoped that inspection to the heading and
  reran it at all three sizes. Final verification passed with 439 offline
  tests and 245 browser tests, compilation, whitespace and OKF checks.

- Implemented the three dashboard priorities from the 30-repository review.
  [ADR 0028](adr/0028-maintenance-context.md) is proposed for owner review.
  It adds seven-day closure reason counts and distinct UTC release dates
  to the existing optional responses. No change to request limits, caching,
  authentication or the prior response fields. Updated the API reference,
  frontend contract, README and dashboard examples.
- Prioritized read-only status for archives and README guidance when a
  latest release is missing. Kept history on demand. Clarified single
  observations, old merge dates and publication clusters. Linked live PR
  lists, grouped inactivity with the draft caveat and removed repeated
  links and counts. Kept all seven meaningful author comparisons.
- Replayed the original 30 summaries with supplemental counts from the
  earlier matching GitHub checks, then verified the same set using 30 fresh
  summaries, 27 issue samples and 30 release histories. All 57 optional
  aggregates agreed apart from fetch times. Six summaries changed in
  activity, PR history, count or inactivity. At 320 × 720 the full issue
  interpretation note fit after expansion in 27/27 cases, up from 0/27.
  Open PR counts fit initially in 26/26 applicable unarchived projects,
  up from 22/26. Merge fractions still require scrolling at this size.
  They fit at 390 × 844 and 1366 × 768 on unarchived projects. These were
  Chromium checks with saved data, without human usability testing.
- Initial browser checks exposed two rename assertions expecting a second
  license link. Replaced them with verified destination and unique link
  checks. Gave the delayed response fixture enough content to test scrolling.
  Fixed narrow control placement, archive waits and text overlap at enlarged
  sizes. Final verification passed with 439 offline tests and 233 browser
  tests. Checked Python compilation, whitespace and OKF mappings.

## 2026-12-28

- Accepted [ADR 0027](adr/0027-conditional-pr-comparison.md) with owner
  approval. It supersedes only the display rule in ADR 0024. Show one
  overall result when GitHub identified all or none of the sampled PRs
  as coming from user accounts. Compare distinct groups even when their
  medians agree. The API, calculations and request budget are unchanged.
  Replayed the same ten saved repository responses at three widths. Eight
  showed one summary, psf/requests showed both groups and torvalds/linux
  kept its disabled PR notice.

- Removed stars, forks and watchers from the dashboard and renamed the
  remaining section **How these metrics are calculated**. The repository
  API still returns all three counts. Added checks for both behaviors.

- Moved open PR counts, sampled merge dates and counts ahead of merge
  times. Kept both author groups and reduced repetitive sample notes.
  Clarified the difference between elapsed time and first review or
  response. Annual releases and eligible issue closures now precede
  historical totals and durations. Added README guidance for unavailable
  GitHub features, a license check for `NOASSERTION`, and counts in
  place of single-commit share graphics. Updated the
  [frontend spec](specs/frontend.md) and [examples](../README.md).
  The API and request budget are unchanged.
- Rechecked ten public repositories on 2026-12-29 UTC. All ten
  summaries, ten release histories and seven enabled issue histories
  loaded. Replayed both saved data sets after refining the reporting
  link and narrow search layout. At 390 × 844, fully visible open PR
  counts went from zero of nine to nine of nine. All 17 maintenance
  controls remained visible. At 320 × 720 the medians still require
  scrolling. Agent reviews suggested moving README guidance to the
  disabled tracker. Human comprehension remains unverified.
  Five new regression cases bring the browser suite to 211 passing
  tests. All 436 offline tests, compilation, long-text and recovery
  checks passed. No new ADR was indicated.

- Reorganized the [dashboard](specs/frontend.md#result-layout) around
  release recency, open issues and pull requests. Put each optional
  action beside its result. Label the verdict as push activity, flag
  bot majorities and single merges, and keep secondary statistics and
  connection settings collapsed. Omit empty charts and unavailable
  actions. If a tracker turns off between requests, hide the earlier
  count and move keyboard focus to the explanation. Refreshed the
  [README examples](../README.md) with simulated GitHub responses.
  The API, authentication, cache and request budgets are unchanged.
- Verified 436 offline tests and 206 Chromium tests with GitHub mocked.
  The sandbox blocked Chromium at launch. Stopped the initial outside
  baseline when edits began, then ran the integrated suite to completion
  outside the sandbox. Both maintenance actions and PR medians fit the
  first viewport in the bot-heavy example at 1366 × 768 and 390 × 844.
  Also checked touch interaction, long text at 320–1280 pixels, keyboard
  focus, light and dark modes, and narrow recovery states. Python
  compilation and OKF mapping checks passed. No new ADR was needed.

- Clarified when the [dashboard](../README.md#partial-results) offers
  a retry for one maintenance section. [ADR 0026](adr/0026-dependency-documentation.md)
  now names the decision to update for each requirements file.
  Application behavior, CI rules and ADR statuses are unchanged.

- Accepted [ADR 0026](adr/0026-dependency-documentation.md) for validating
  dependency updates against documented package roles while keeping exact
  versions in the requirements files.
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.

- Reorganized the [README](../README.md) around the dashboard preview,
  quickstart, maintenance questions and recovery actions. Captured separate
  Chromium examples for the PR comparison and expanded issue and release
  details. The former combined screenshot showed independently simulated
  samples together. The dashboard and API are unchanged.

- Proposed [ADR 0026](adr/0026-dependency-documentation.md) after the
  documentation failure on PR #50. The requirements files hold the
  current Python pins. Linked package roles in the ADRs are checked
  even when the log changes. Local and CI checks now recognize routine
  same-major upgrades per file. Other manifest changes need a decision
  update. The workflow permissions, required checks and Actions lockfile
  policy are unchanged. ADR 0003 remains proposed.
- Four regression cases exposed that matching only named pins missed
  standalone version claims. The validator now checks all four governing
  decisions for three-part versions. The CI wrapper rejected a comparison
  against the same commit as designed. Run it against the PR base after
  committing changes.

- Updated FastAPI to 0.168.4, Uvicorn to 0.58.0, HTTPX to 0.29.0 and
  pytest to 9.2.0 in [Dependabot PR #50](https://github.com/lilabrooks/repo-pulse/pull/50).
  The original CI run passed 359 tests but stopped before Chromium because
  the dependency versions in [ADR 0001](adr/0001-python-web-stack.md) and
  [ADR 0016](adr/0016-testclient-httpx2.md) were stale. The GitHub client
  still uses HTTPX and the API tests still use HTTPX2. Both suites passed
  with deprecation warnings treated as errors in a clean Python 3.15.3
  environment. The generated OpenAPI schema matched v3.0.0.
- In the existing Python 3.14 environment, the strict test run stopped
  during collection because AnyIO 4.14.1 imported pytest’s deprecated
  `CallSpec2` alias. Updating only AnyIO to 4.16.0, the version selected
  by both clean installs, cleared the warning and all 402 offline tests
  passed. AnyIO remains a transitive dependency.

- Set the FastAPI version and its OpenAPI assertion to `3.0.0`. Finalized
  the [release notes](releases/v3.0.0.md) and documented the two HTTP 502
  codes from [ADR 0022](adr/0022-upstream-diagnostics.md) that strict v2
  clients must handle. The release introduces no new cache or security
  policy. ADR 0003 remains proposed.
- Tested the release candidate in a clean clone with Python 3.15.3 and
  no token. The README quickstart served health and anonymous status.
  `/openapi.json` reported API version `3.0.0`. Chromium loaded `psf/requests` by name and
  GitHub URL, then both maintenance sections. Empty, malformed and
  non-GitHub inputs made no lookup. A second server reported the occupied
  port. All 402 offline tests and 22 focused Chromium recovery tests passed.

- Clarified the README so readers can keep partial results visible
  during a service wait, understand which rate-limit delay doubles and
  find the [token file syntax](adr/0025-safe-token-startup.md#decision).
  Application behavior and ADR statuses are unchanged.

- Accepted [ADR 0025](adr/0025-safe-token-startup.md) for loading the server
  token without executing shell code. The cache policy in
  [ADR 0002](adr/0002-in-memory-ttl-cache.md) is unchanged.
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.

- Aligned the published disabled issue schemas with
  [ADR 0020](adr/0020-issue-and-release-evidence.md) and the existing
  responses. The dashboard checks PR counts and medians before
  displaying them. Inconsistent author figures leave the overall
  metrics visible. Added regression coverage for dropped connections
  during metadata lookup and prepared [draft v3.0.0 notes](releases/v3.0.0.md).
  The published version and API version label remain unchanged.
  CodeQL flagged unescaped dots in the new browser assertion. Escaped
  the hostname and added an exact check of the connection guidance.

- Fixed combined primary and secondary rate limits under
  [ADR 0011](adr/0011-recovery-policy.md). Three regression cases
  reproduced an inflated second wait or a shortened fallback. The
  server now enforces the longer deadline without counting the primary
  reset toward the next secondary delay. Chromium confirmed 600 then
  150 seconds with both hints, and 60 then 120 without a secondary delay.

- Proposed [ADR 0025](adr/0025-safe-token-startup.md) for the owner-authorized
  revision of [ADR 0002](adr/0002-in-memory-ttl-cache.md)'s file loading
  rule. `make run` reads a literal token assignment and stops on invalid
  input without echoing it. The cache and API error contracts are unchanged.

- Clarified the median release interval in the README screenshot
  description and the merge date exclusions in both PR columns.
  Updated [ADR 0012](adr/0012-maintenance-analytics.md) to distinguish
  linked commit authors from the [PR author comparison](adr/0024-pr-author-breakdown.md).
  Application behavior and ADR statuses are unchanged.

- Accepted [ADR 0024](adr/0024-pr-author-breakdown.md) for comparing
  merge rates and times across all sampled PRs and the subset opened
  by user accounts. [ADR 0003](adr/0003-homepage-to-repo-resolution.md)
  remains proposed.

- Proposed [ADR 0024](adr/0024-pr-author-breakdown.md) for comparing
  all closed PRs with those opened by user accounts. Added aggregate
  counts and merge times to the summary, OpenAPI and dashboard. In
  Chromium, a simulated sample with 40 bot PRs showed a 10-minute
  overall median and a 20-day median across three user-account merges.
  The lookup still used five GitHub requests. The first browser run
  collected the previous label for an empty group while the mobile
  wording changed to “No data”, causing one assertion to fail. With
  the final wording in place, all 191 browser and 365 offline tests passed.

- Clarified the README’s recovery steps for anonymous access, token
  permissions, single sign-on and unexpected token verification responses.
  Updated [ADR 0001](adr/0001-python-web-stack.md) to list the test-only
  jsonschema dependency from [ADR 0023](adr/0023-validate-openapi.md).
  Application behavior and ADR statuses are unchanged.

- Accepted [ADR 0022](adr/0022-upstream-diagnostics.md) for certificate
  verification failures and legal access restrictions, and
  [ADR 0023](adr/0023-validate-openapi.md) for offline OpenAPI validation.
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.

- Proposed [ADR 0023](adr/0023-validate-openapi.md) for the pinned
  jsonschema test dependency. Constrained OpenAPI recovery variants and
  documented cache and retry headers without changing runtime responses.
  Added [unreleased notes](releases/v3.0.0.md) and refreshed four
  README screenshots. The published release and version are unchanged.
- The integrated build passed 359 offline tests and 184 Chromium tests
  in a fresh Python 3.14 environment. Checked 22 response schemas and 29
  examples, rejected contradictory fields and compared headers with
  simulated API responses. Verified six narrow-screen recovery states
  at 320 pixels. A loopback HTTPS check confirmed the certificate remedy
  with a temporary trust store isolated to the test client.

- The initial Python job on PR #46 failed two clock tests. Reproduced
  the 601-second result for a 600-second wait on a fractional clock.
  Corrected the calculation for quota and service waits while preserving
  the original deadlines and assertions. All 292 core tests passed.
  Verified both countdowns through expiry in Chromium without an
  automatic request.

- Explained the last failed token check and kept verification steps
  visible during address edits. Anonymous status now retires obsolete
  token instructions without dropping a wait or discarding loaded
  sections. Used system foreground colors for chart bars in forced
  colors mode. These display changes preserve ADR 0010 and leave the
  cache unchanged. Passed 291 offline and 184 Chromium tests, including
  token replacement, removal and both forced color schemes.

- Proposed [ADR 0022](adr/0022-upstream-diagnostics.md) to distinguish
  certificate trust failures and upstream HTTP 451. Kept failed TLS
  checks on the closed PR request inside partial summaries. Classified
  malformed redirect hosts and corrupt compression as unexpected
  responses. Kept TLS verification, visibility and caching rules intact.
  Passed 291 offline tests and 177 Chromium tests, including all four
  failures for lookups, verification, issue details and closed PRs.

- Preserved the longer wait and secondary stop advice when quota
  responses overlap. Kept the timer attached after a section retry,
  separated service waits from retry prompts and restored keyboard focus
  when a late limit blocks Verify. These fixes enforce ADRs 0011 and 0019
  without changing the cache or API fields. Regression tests reproduced
  lost advice before the fix. After macOS blocked the sandboxed browser,
  the offline run outside the sandbox passed 271 core and 161 Chromium
  tests, including both response orders across tabs.

- Clarified which action to take after a delayed rate limit in the
  [README](../README.md#github-secondary-rate-limit). Updated
  [ADR 0011](adr/0011-recovery-policy.md) and
  [ADR 0019](adr/0019-service-retry-deadlines.md) to explain when
  [ADR 0021](adr/0021-verified-rename-waits.md) requires a public
  metadata check for an unfamiliar repository name. Existing behavior
  and ADR statuses are unchanged.

- Accepted [ADR 0020](adr/0020-issue-and-release-evidence.md) for issue
  analytics and release dates, and [ADR 0021](adr/0021-verified-rename-waits.md)
  for service waits across verified repository renames. Both shipped in
  [PR #40](https://github.com/lilabrooks/repo-pulse/pull/40).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.

- Documented summary and maintenance responses in OpenAPI, including
  disabled features, partial results, nullable counts and retry headers.
  Added separate examples for token, access, service and rate-limit
  failures. Tests caught missing schemas and required nulls that FastAPI
  stripped from examples. Chromium also exposed misleading combinations
  of optional fields in Swagger's generated examples.
- Updated the [v2.0.0 compatibility notes](releases/v2.0.0.md#breaking-api-changes)
  against both release tags. Linked them from the README, refreshed six
  screenshots and added the closed PR recovery card. Checked the local
  README preview at 320, 375 and 1080 pixels and followed the recovery
  link through a manual refresh with simulated GitHub responses.
- Passed 267 offline tests and 152 Chromium tests. Checked 22 schemas,
  23 examples and 50 simulated HTTP responses with an offline validator.
  Verified example selection in the interactive docs. The ADR helper
  flagged API files. These changes describe existing behavior and leave
  response payloads, status codes, timing and dependencies unchanged.
  No new architectural decision was needed.

## 2026-12-27

- Proposed [ADR 0020](adr/0020-issue-and-release-evidence.md). At Lila's
  direction, changed the inverted closure policy and replaced its error
  expectation with tests for partial results. Count unusable rows once,
  preserve usable closures and keep the five-minute section cache. The
  summary distinguishes disabled trackers and normalizes release dates
  to UTC for browser display.
- Proposed [ADR 0021](adr/0021-verified-rename-waits.md). Share service
  waits across verified public names for the affected operation only.
  Display a verified new name when an optional section would mix data
  from two addresses. ADR 0003 remains proposed.
- Regression tests reproduced incorrect counts, a display error for
  compact release dates and bypassed waits. During implementation a
  new test caught a change in token validation order. Restored the
  wait check before token validation. Checked both rename directions,
  manual recovery, partial and empty samples, cached data and narrow
  screens in Chromium.
- The first CI run passed 151 of 152 Chromium tests. The keyboard
  focus test blocked the thread that forwarded a delayed browser
  request. Reproduced this with a delayed fetch. Intercept only
  requests outside the test origin so local requests proceed while
  the test waits. Verified that a second loopback port stayed blocked.
  Kept all keyboard assertions and timeouts unchanged.
- Passed 253 offline tests and 152 Chromium tests locally with mocked
  GitHub. Python compilation, whitespace and OKF mapping checks passed.

- Kept late rate limits separate from the current recovery action. The
  dashboard now retains stop advice, shows overlapping service and quota
  waits independently and returns users to failed sections after token
  verification. Long local deadlines wrap on small screens.
- Reproduced a dropped connection being reported as an invalid response.
  The closed PR sample now reports a connection failure and preserves
  the summary. Invalid redirect destinations still block the lookup.
  Added a regression test for the secondary limit increasing from 75 to
  150 seconds across a failed closed PR sample.
- An additional Chromium case caught conflicting retry instructions
  alongside a stop warning. Removed the conflicting service retry prompt.
- Passed 233 offline tests and 141 Chromium tests with mocked GitHub.
  All 14 new browser cases also passed after replacing a timing-sensitive
  test setup with explicit control over response order. Compilation and
  OKF checks passed.

## 2026-12-26

- Accepted [ADR 0019](adr/0019-service-retry-deadlines.md) after checking
  the service waits implemented in PR #37. Clarified how service delays
  interact with rate limits and how disabled PRs and incomplete merge
  samples affect request counts and caching. ADR 0003 remains proposed.
- Updated the README with separate dashboard and maintenance screenshots,
  an example of partial results and an anonymous primary rate limit.
  Checked the local rendering at 375px and 960px, the links and badges,
  and the dashboard and API examples with mocked GitHub responses.
- Accepted [ADR 0017](adr/0017-disabled-pull-requests.md) and
  [ADR 0018](adr/0018-partial-merge-samples.md) at Lila's direction.
  ADR 0003 remains proposed.
- Proposed [ADR 0019](adr/0019-service-retry-deadlines.md). A GitHub
  service delay now applies across tabs and reloads for the failed
  operation in one server process. Early retries report the remaining
  wait locally. Rate limits continue to apply independently.
- Added a partial-results notice near search with a synchronized timer
  and keyboard link to the closed PR recovery steps. Connection timeouts
  now suggest network checks and read timeouts point to GitHub Status.
- Passed 228 offline tests and 127 Chromium tests with deprecation
  warnings treated as errors. Checked the mobile layout, keyboard focus,
  both timeout messages, cross-tab waits and manual recovery with mocked
  GitHub responses. Python compilation and OKF mapping checks passed.
- Removed the standalone upgrade guide at Lila's request. The release
  notes summarize the API changes.
- Rechecked the release review after PR #35. The stop guidance and
  rename handling were already in place. Restored keyboard
  focus after verification, retries and section loads, including when an
  action disappears. Initial keyboard probes pressed hidden buttons or
  matched the timer. Waiting for visible controls confirmed the bug on
  the previous build and verified the fix in Chromium.
- Proposed [ADR 0017](adr/0017-disabled-pull-requests.md) after confirming
  that three public repositories with PRs disabled returned 404 for both
  lists. An anonymous lookup of `torvalds/linux` now returned a summary
  with that setting. Ordinary 404 responses remain private.
- With Lila's approval, proposed [ADR 0018](adr/0018-partial-merge-samples.md)
  for the exception to ADR 0012. A transient closed-list failure preserves
  the other results. Merges dated before creation are counted and excluded.
  Overlapping callers share these responses without caching them.
  ADR 0003 remains proposed.
- All 222 offline tests and 121 Chromium tests passed. Compile and
  documentation mapping checks passed.

- Prepared the [v2.0.0 release notes](releases/v2.0.0.md) and an
  upgrade guide for nullable counts and the new
  verdict in [ADR 0014](adr/0014-analytics-evidence.md). Updated OpenAPI
  to 2.0.0 and documented the verification header and error responses.
  The existing API validation, credential policy, cache and storage
  behavior are unchanged. ADR 0003 remains proposed.
- Fixed two recovery paths for both issue and release details. Editing
  an address preserves the stop advice and deadline after repeated
  throttling. A name mismatch now offers **Edit repository** and hides
  the ineffective section retry until a new summary loads. Four Chromium
  cases reproduced these problems before the fixes and passed afterward.
- Ran the README quickstart in a fresh clone and repeated installation
  from a clean export of the v2 changes on Python 3.15. Verified health,
  anonymous verification in Swagger UI, a live public `psf/requests`
  lookup by name and URL, both detail sections, invalid input and recovery
  from a missing repository. Checked both fixes in a narrow Chromium
  viewport with mocked GitHub responses. All 209 offline tests and 116
  Chromium tests passed in the clean environment. Dependency, compile
  and documentation mapping checks passed.

- Lila Brooks accepted [ADR 0016](adr/0016-testclient-httpx2.md) for the
  test client change in [PR #33](https://github.com/lilabrooks/repo-pulse/pull/33).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.
- Clarified when to enter a renamed repository's new address and select
  **Check pulse** in the [README](../README.md#error-recovery). The
  dashboard's recovery behavior is unchanged.

- Lila Brooks accepted [ADR 0015](adr/0015-concurrent-lookups.md) for the
  concurrent lookups and cache cleanup shipped in
  [PR #32](https://github.com/lilabrooks/repo-pulse/pull/32).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.
- Pinned HTTPX2 and Starlette to remove the deprecated test client fallback.
  GitHub calls still use HTTPX. Proposed [ADR 0016](adr/0016-testclient-httpx2.md)
  for the dependency change. With deprecation warnings treated as errors,
  all 207 offline tests passed on Python 3.12 and 3.14, and all 113
  Chromium tests passed on Python 3.14. Both environments passed `pip check`.

- Combined simultaneous lookups for the same summary or maintenance
  section. One fetch supplies the result or error to all waiting callers.
  Cache reads and writes now reclaim expired entries in batches of eight.
  Proposed [ADR 0015](adr/0015-concurrent-lookups.md) for the cache change
  flagged by OKF. The API spec and mapping now cover the concurrent HTTP
  tests. ADR 0003 remains proposed.
- All 207 offline tests and 113 Chromium tests passed with mocked GitHub
  responses. Two tabs shared five calls for a cold summary and two per
  optional section. Verified shared throttling, manual retry, independent
  expiry and cleanup. The existing Starlette test client warning remains.

- Clarified how to recover from a token error without losing expanded
  results and how the release sample relates to the 365-day metrics.
  Updated [ADR 0002](adr/0002-in-memory-ttl-cache.md) to explain separate
  cache keys and when expired entries leave memory. Verified in Chromium
  with simulated GitHub responses that replacing or removing a token
  preserves the other results across a server restart. No behavior or
  policy changed. ADR 0003 remains proposed.

- Lila Brooks accepted [ADR 0014](adr/0014-analytics-evidence.md) for the
  analytics coverage and time window checks shipped in
  [PR #29](https://github.com/lilabrooks/repo-pulse/pull/29).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.

- Corrected uncertain PR and issue totals, excluded out-of-window commits
  and future merges, and marked future pushes unknown unless archived.
  Updated the future-commit test with owner approval. The dashboard shows
  sample sizes, limitations, event dates and separate UTC fetch times.
  Refreshed the README screenshots. Proposed [ADR 0014](adr/0014-analytics-evidence.md)
  for the API changes. ADR 0003 remains proposed.
- An intermediate test run caught two exact response assertions while the
  maintenance schema was changing. Extended both with the new fields.
  All 199 offline tests passed with the existing Starlette deprecation
  warning. All 111 Chromium tests passed with mocked GitHub responses.
  Also checked 320px dark mode, inconsistent pagination and the five-call
  summary plus two calls per optional section. Compilation and OKF passed.

- Documented how to retry issue and release details without clearing
  other results. Clarified the Python backend and static JavaScript
  frontend in [ADR 0004](adr/0004-github-actions-ci.md) and the public
  visibility check before fetching issues in [ADR 0006](adr/0006-public-repository-visibility.md).
  No application or policy changes. ADR 0003 remains proposed.

- Lila Brooks accepted [ADR 0013](adr/0013-optional-maintenance-details.md)
  for the optional issue and release analytics shipped in
  [PR #26](https://github.com/lilabrooks/repo-pulse/pull/26).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.
  The application and API are unchanged.

- Added separate maintenance indicators and optional issue closure and
  release frequency panels. Each panel checks public visibility, samples
  up to 100 items and caches successful aggregates separately for five
  minutes. A failed panel offers a targeted retry alongside the other
  results. The summary still takes five GitHub calls before redirects.
  Proposed [ADR 0013](adr/0013-optional-maintenance-details.md) for the
  new API and cache keys, covering the OKF caching suggestion. Updated
  both specs and README screenshots. ADR 0003 remains proposed.
- Verified in Chromium with simulated GitHub responses at widths from
  320 to 980 pixels. Checked full, partial, missing and disabled data,
  single releases, permissions, rejected tokens, upstream failures and
  primary and secondary limits. Fixed a service delay label that could
  imply rate limiting. Tested stale responses, renames, shared waits,
  cache reuse and retries confined to the failed section. All 190 core
  tests and 103 browser tests passed, including malformed section data
  and local disconnects. Compilation and OKF checks passed. The existing
  Starlette deprecation warning remains.

- Clarified which README examples contact GitHub, how Repo Pulse validates
  repository paths in [ADR 0001](adr/0001-python-web-stack.md) and when
  the shared cooldown blocks verification in [ADR 0010](adr/0010-guided-recovery.md).
  These corrections describe existing behavior. ADR 0003 remains proposed.

- Lila Brooks accepted [ADR 0012](adr/0012-maintenance-analytics.md)
  for the maintenance analytics shipped in [PR #23](https://github.com/lilabrooks/repo-pulse/pull/23).
  [ADR 0003](adr/0003-homepage-to-repo-resolution.md) remains proposed.
  This records the decision without changing the dashboard or API.

- Added a rolling 30-day commit chart, active days, linked author share,
  release age, longest open PR inactivity and median time to merge among
  up to 50 recently updated closed PRs. Suppress incomplete charts and
  distinguish exactly 100 commits from 100+. Proposed [ADR 0012](adr/0012-maintenance-analytics.md)
  for the API extension. Updated the README screenshot and specs. The OKF
  cache suggestion reflects the new five-request test count. The cache
  policy, visibility guard, verdict criteria and retry controls are unchanged.
  Checked light and dark Chromium layouts at widths from 320 to 980 pixels
  with simulated GitHub responses, including empty and truncated results
  and a fifth-request throttle. The sandboxed installer stalled. Installation
  with access to the browser cache succeeded. A new missing-date test
  initially received the empty fixture. Added the missing mock response.
  All 165 core tests and 83 browser tests passed, along with compilation
  and OKF checks. The existing Starlette deprecation warning remains.

- Moved the README quickstart above the first screenshot and grouped
  recovery instructions by dashboard message. Added expandable Chromium
  screenshots of a rejected token during a wait, repeated throttling and
  a verified token without repository access. No application or contract
  changes. Verified startup, health and anonymous status in a fresh clone.
  Checked sample lookups with GitHub mocked, all four badges, external
  links, local targets and a local GitHub-flavored Markdown preview at
  320, 375 and 1080 pixels. Long commands scroll within their blocks on
  phones. All 148 core and 79 browser tests passed. The existing Starlette
  warning remains.

- Consolidated the two follow-up reviews at `6749ec3`. Compare exact
  overlapping deadlines, use a valid GitHub response date for quota resets
  and count suspend time on supported clocks. Protect cache expiry and
  reuse summaries across case variants. The OKF suggestion flagged cache
  files. These corrections preserve ADR 0002's process-local five-minute
  policy and ADR 0011's shared waits. Primary exhaustion without usable
  timing gets one-minute advice only. A primary limit after expiry breaks
  a consecutive secondary streak.
- Keep current repair instructions when older requests return limits.
  Refresh local configuration after lookup failures, preserve known
  rejection on unrelated failures and describe verification as the last
  account check. Keep the specified cached-success badge. A replacement
  token still requires explicit verification. Clarified stop actions,
  announced successful lookups, rejected unusable text, dates, links and
  JSON before caching, and refreshed examples. No new API fields,
  credential tracking or ADR changes. Reload still clears the form.
  The behavior of disabled pull requests on GitHub remains unverified.
- All 206 original tests passed with four deliberate regressions in a
  disposable copy. New assertions caught all four. The updated app passed
  148 core and 79 Chromium tests with GitHub mocked, including a three-tab
  overlap, clock skew, token removal and stop guidance for both operations.
  Compile, changed-file Ruff, diff and OKF checks passed after resolving
  lint findings and updating the mapped specs. A scratch screenshot run
  initially imported the archived app. Repeated it against the checkout
  and verified the captures. The Starlette deprecation warning and unmapped
  local CodeGraph path remain. Sleep was simulated. No live credentials,
  real GitHub failures or screen reader were used.

- Lila Brooks accepted ADR 0011 for GitHub cooldowns, validation and diagnostics, implemented in PRs #17–#19. Updated the decision index and both agent playbooks. The documentation audit clarified cache expiry, retry timing, redirect costs, blocked token verification and display errors in the README, API spec and decisions. ADR 0003 remains proposed and unimplemented. The OKF helper flagged caching because ADR 0002 was edited. The cache policy and implementation are unchanged.

- The first CodeQL check on PR #19 flagged a hostname substring assertion in the new connection timeout test. Strengthened the assertion to compare the complete expected guidance. No scanner rule, production logic or branch protection changed.

- Completed diagnostics under proposed ADR 0011. Distinguish connection timeouts from slow responses, handle explicit SSO requirements and safe permission hints, and explain possible temporary authentication restrictions. Follow bounded repository redirects only within the trusted GitHub API, checking public visibility and cooldowns. One new retry case initially failed because the mock repeated the timeout for every related endpoint. Limited the simulated failure to the first metadata call. All 137 core and 69 Chromium cases then passed with GitHub mocked, including mobile recovery, renamed repositories and rejected redirects. Compilation, changed-file Ruff and mapping checks passed. The existing Starlette warning remains. ADR 0010 stays accepted.

- Implemented input and response validation under proposed ADR 0011. Reject invalid path segments before cache or network access, retain the public-only 404 and reject unusable summaries before caching. Separate display errors from disconnects. An initial regression case found a decoded trailing newline in a catch-all route, fixed by validating the two segments and rejecting unmatched paths. Chromium verified correction, fresh retries after bad metadata and rendering failures. All 111 core tests and 60 browser tests passed offline. Compilation, changed-file Ruff and mapping checks passed. The existing Starlette warning remains.

- Proposed ADR 0011 to extend accepted ADR 0010. Enforce rate-limit waits before every GitHub call, increase secondary waits and preserve the page lock across overlapping requests. Name the retry action and distinguish missing and past reset times. Browser checks covered repeated waits, manual retry, edits, cache hits, reloads, verification, credential changes and a delayed 429. All 83 core and 46 Chromium tests passed with GitHub mocked. Compilation, mapping checks and Ruff on changed Python files passed. A wider Ruff scan found four existing issues in app/pulse.py and tests/test_ci_docs.py. The Starlette warning remains. ADR 0003 stays proposed.

- Confirmed the four recovery review findings. Anonymous quota guidance now explains when to reload after adding a token. Rejected and malformed token instructions explain that `make run` gives a value in `.env` precedence over the shell. Successful lookups refresh local token status without verifying credentials. Updated the README, screenshot and specs. Chromium tests keep the page open across Uvicorn restarts, check badge changes and verify recovery through a fresh lookup. Seven regression cases failed against the original code. The tests also caught removed and swapped quota advice in temporary copies. The sandboxed browser installer stalled and was stopped. Installation with an isolated Chromium cache succeeded. All 80 core tests and 37 browser tests passed with GitHub mocked. Compilation, Ruff and documentation checks passed. The existing Starlette warning remains. Retry locking and ADR 0010 are unchanged.

- Lila Brooks accepted ADR 0010 for guided recovery, implemented in PR #14. Audited all ten decisions and the README. Updated the index and both agent playbooks, clarified browser dependencies and CI coverage, and reconciled retry guidance and the switch to advanced CodeQL. ADR 0003 remains proposed and unimplemented. No application, workflow or project goal changes.

- Proposed ADR 0010 for guided recovery. Added structured errors, numbered remedies, local retry deadlines, a manual retry action and server-side verification of a configured personal token. Malformed tokens fail locally. A 401 with no credentials now explains anonymous access. Updated the specs and README screenshots. CI runs the new Python Playwright suite against local FastAPI with mocked GitHub responses. An intermediate run had 16 failures while the API was changing. The first browser run exposed ambiguous verification-denied wording, now fixed. The macOS sandbox blocked Chromium startup, so browser checks ran outside it. Corrected lint findings. All 80 core tests and 31 Chromium tests passed, including mobile layouts, local server failure, retry timing, token verification and recovery after correcting an input. Compilation, mapping, actionlint, Ruff, lockfile and diff checks passed. The existing Starlette deprecation warning remains. No live credentials were used.

- Lila Brooks accepted ADR 0009 for read-only CodeQL scans on pull requests from forks. The workflow shipped in PR #12. Updated the decision index and both agent playbooks. ADR 0003 remains proposed and unimplemented.

- Proposed ADR 0009 for the owner-authorized switch to advanced CodeQL setup. Added a locked workflow for pull requests into main, pushes to main and weekly scans. PR jobs use read-only permissions, including for forks. Only the trusted main jobs can write security events. The existing Python tests and CodeQL requirements stay in place. Actionlint and GitHub’s lockfile verifier passed. A same-repository PR can verify the read-only upload path. A contributor fork and its approval flow remain untested.

- Audited ADRs 0001–0008 against the application, tests, workflows and live GitHub settings. Lila Brooks accepted the implemented recovery panel (0007) and CI and security controls (0008). Main now requires both Python tests and CodeQL. Clarified direct dependency pins, conditional request accounting, repository search, CI comparisons and dashboard guidance. ADR 0003 remains proposed and unimplemented. No application or goal changes.

- Proposed ADR 0008 for CI and repository security. The OKF scaffold treated --help as a slug, so I removed the empty draft and regenerated it with the intended title. Locked both v7 actions with GitHub’s generator, verified the lockfile and disabled checkout credential persistence. Added a dependency stamp, pip check and a check that Git ignores .env. CI now checks the comparison base and map before calling the unchanged OKF helper. Manual runs use the first parent. Intermediate mapping checks flagged the Makefile and workflow before ADR 0008 was mapped. The final checks passed, including 54 offline tests, compilation and the mapping check. The existing Starlette warning remains. Verified offline reuse and retries after failed installs in a temporary environment. Enabled private vulnerability reporting and CodeQL. The first Python, JavaScript and Actions analyses reported zero findings.

- Added the same post-merge cleanup rule to both agent playbooks and enabled automatic deletion of merged branches on GitHub. Verified five remote and four local branch tips against merged PRs and main before removing them. Pruned two obsolete Dependabot tracking refs. This changes repository maintenance only. No application spec or ADR changed.

- Proposed ADR 0007 for repository lookup recovery. Added an accessible dashboard panel for editing a missing repository, checking read permissions, and responding to GitHub service failures, timeouts and network or response problems. Preserved identical missing and non-public 404s, invalid-token instructions and separate primary and secondary limit guidance. Updated the API and frontend specs, mappings and README screenshot. An intermediate test run had 13 failures before the API handlers landed. All 50 offline tests, compilation, mapping and diff checks then passed. The Starlette TestClient deprecation warning remains. Verified in a browser using mocked GitHub responses, including missing and private lookups, a successful correction, access denials with and without a token, upstream 502 and 503, timeout, connection failure, invalid JSON, unexpected status, rejected token and both rate limits. The permission panel also fit at 375 pixels.

- Lila Brooks accepted ADR 0005 (GitHub API recovery guidance) and ADR 0006 (public repository visibility) for v1.0.0. Both decisions were already implemented. Updated the ADR index and both agent playbooks. ADR 0003 remains proposed and unimplemented. The project scope is unchanged.

- Enforced public-only lookups before fetching related data, including when a token can read private or internal repositories. Proposed ADR 0006 for owner review. A cached public summary still expires after five minutes. Added eight regression cases and aligned the API spec. Rewrote the README with a copyable quickstart, four badges, corrected activity ranges and two browser captures using fictional data. Updated the GitHub description and verified all 12 topics. Checked the README links and badges, confirmed both visibility fields on psf/requests, and passed 37 offline tests, compilation and the mapping check. The Starlette TestClient deprecation warning remains.

- Proposed ADR 0005 for GitHub recovery guidance. The dashboard now explains how to replace or remove a rejected token and when to retry a primary or secondary rate limit. Only anonymous primary exhaustion suggests adding a token. Updated the API spec, README, mapping and pending decision summaries. All 29 offline tests, compilation and the mapping check passed with the new pins. In a local browser with mocked GitHub responses, verified a rejected token, primary exhaustion with and without a token, a secondary 429 with a 75-second delay and a secondary 403 with the one-minute fallback. The two secondary cases previously returned 500. The existing Starlette TestClient deprecation warning remains.

- Updated the pins in ADR 0001 for FastAPI 0.141.1 and uvicorn 0.52.0 in #4. The original PR failed the local stale-map check. After the same symlink restriction as #3, a fresh environment with a copied Python interpreter passed all 21 tests, compilation and the mapping check against the updated main.

- Updated ADR 0004 for setup-python v7 in #3. Reproduced the stale mapping on the original PR. The initial local Makefile setup could not touch a symlink to system Python in the sandbox. With a copied interpreter, all 21 tests, compilation and the mapping check passed. Protected remote main with up-to-date PRs, the GitHub Actions Python tests check and resolved conversations, including for admins. No minimum reviewer count. Force pushes and deletion are disabled.

## 2026-07-19

- Kit upgrade 0.1.1 → 0.3.6 via the safe updater — the first pre-manifest long-drift upgrade in the kit's dogfood fleet, and the run that exposed a kit classifier bug. A first attempt (kit 0.3.5) misclassified this repo's `CLAUDE.md` playbook as an import shim through a pipefail/SIGPIPE race in the updater's `is_import_shim` and staged the wrong candidates; the attempt was fully reset, the race fixed upstream as part of kit 0.3.6, and this upgrade re-run on the fixed updater classified correctly. What landed: `.codex/hooks` declared in a new top-level `mirrors:` list in `docs/okf-map.yml` (kit ADR 0021) so the updater now syncs the Codex hook mirrors; both `.claude` and `.codex` hook copies plus `scripts/okf` adopted from kit candidates after verifying our 2026-07-11 local hook hardening was fully absorbed upstream (kit 0.1.2's shipped-hook union — no local-only content lost) and mirrors confirmed byte-identical; the six `okf-*` skills installed (new since 0.1.3–0.3.5); `docs/index.md` restamped in place; and the provenance manifest seeded so future upgrades refresh unedited kit files in place. `CLAUDE.md` rebuilt from the kit 0.3.6 template with this repo's master objective and verification commands carried over; `AGENTS.md` rebuilt from it through the established Codex transform, now with explicit session-start reads replacing the `@`-import claim (Codex resolves no imports — the old wording overpromised) and the second-agent paragraph reframed as this port itself. New `tests/test_agent_parity.py` guards hook-mirror byte-parity and `hooks.json` wiring, skipped when the Codex stack is absent (kit ADR 0021 belt-and-suspenders). The `docs/okf-map.2.yml` starter candidate was dropped (our map carries real mappings plus the declaration). Verified: `make test` green (21 tests, including the two new parity guards), `bash scripts/okf check-stale` current, kit `verify-install` passed with zero warnings, and the SessionStart hook reports only the genuine ADR 0003 review inbox. ADR 0003 remains proposed, awaiting the owner's `docs/GOAL.md` scope decision.

## 2026-07-11

- Hardened both docs-sync Stop hooks (`.claude/hooks/check-docs-sync.sh` and the `.codex` copy) after a hook review found two pre-existing robustness gaps, inherited by the Codex port: (1) the hooks now parse `stop_hook_active` from the hook stdin payload — after a prior block in the same stop cycle they warn on stderr and allow the stop instead of blocking again, so a turn that cannot write to `docs/` (e.g. a read-only sandbox) can never loop; manual runs without a stdin payload behave exactly as before. (2) File entries in the exclusion regex are now end-anchored, so e.g. `LICENSE-MIT` or `CLAUDE.md.bak` count as code instead of silently skipping the docs check; directory prefixes (`docs/`, `.claude/`, `.codex/`) keep prefix semantics. Verified with a nine-case matrix in a scratch clone covering block, warn-and-yield, no-stdin back-compat, anchoring, and the stale-mapping path on both copies. The review also confirmed no cross-agent conflicts (each agent loads only its own hook config) and that Codex's hook output protocol matches the JSON these scripts emit. Guardrail files touched again — flagged for owner review; worth upstreaming to claude-okf-repo-kit so the next kit update does not revert it. No app code change.
- Accepted ADRs 0001 (Python web stack) and 0002 (in-memory TTL cache) at the owner's direction after verifying both are fully implemented: the pinned `requirements.txt` matches 0001's versions exactly and the suite passes on that stack; `app/cache.py` implements 0002's 300-second TTL cache with tests, `GITHUB_TOKEN` is read from the environment, `.env.example` is committed, and `.env` is git-ignored. ADR 0003 (homepage-to-repo resolution) stays proposed: it is explicitly review-only, not implemented, and acceptance requires a `docs/GOAL.md` constraint amendment reserved for the owner. Refreshed the Current state line in CLAUDE.md and AGENTS.md to say one proposed ADR remains. Docs-only change.
- Finished and committed the Codex agent-config port left in flight by the last Codex session: `AGENTS.md` (the CLAUDE.md playbook ported for Codex, which resolves the same `@docs` imports) and `.codex/` (hooks.json plus the two guardrail hook scripts). Fixed the port's broken find-and-replace references (`.Codex/` casing, a nonexistent `.codex/settings.json`, `Codex.local.md`, `Codex.2.md`), replaced the machine-specific absolute hook paths in `.codex/hooks.json` with git-root resolution per the Codex hooks docs, adapted the hook script copies to Codex (git-root `ROOT` instead of `CLAUDE_PROJECT_DIR`, AGENTS.md wording in hook messages), and corrected the `.env` guardrail claim: the mechanical read-denial exists only in Claude Code's settings, so AGENTS.md instructs Codex by policy instead. Both docs-sync hook copies now treat both agents' config (`.claude/`, `.codex/`, `CLAUDE.md`, `AGENTS.md`) as agent config rather than code — this touched the committed Claude-side guardrail `.claude/hooks/check-docs-sync.sh` (exclusion-list addition only; real source files still trigger it), flagged here for owner review. No app code, API, or frontend change.
- Updated the README badges to mirror the Skywatch two-row style, added the Claude Code provenance badge, and added an Origins note that Codex assisted with licensing, dependency pinning, Dependabot, CI, badges, and repository metadata.
- Accepted ADR 0004 (GitHub Actions CI). The workflow, README badge, `.github` OKF mappings, and Dependabot coverage for GitHub Actions were already implemented, so no extra CI changes were needed.
- Added a GitHub Actions CI workflow for pushes to `main`, pull requests, and manual runs. It runs `make test`, Python compile checks, and the OKF stale-map check on Python 3.12. Added the README CI badge, Dependabot coverage for GitHub Actions versions, and proposed ADR 0004 to record the CI decision.
- Added README badges for the MIT license, Python requirement, FastAPI stack, OKF documentation, and included specs/ADRs. The CI badge was added once a real workflow existed.
- Pinned the existing Python dependency manifest to the versions already installed in the project virtual environment (`fastapi==0.139.0`, `uvicorn==0.51.0`, `httpx==0.28.1`, `pytest==9.1.1`) so installs are repeatable and Dependabot can propose explicit version bump pull requests. Updated ADR 0001 to record the pinned-manifest policy.
- Added `.github/dependabot.yml` to check the root Python dependency manifest weekly and group available updates into one pull request. No runtime dependency, app behavior, or public API contract changed.
- Added the MIT license for the repository (`LICENSE`) with 2026 Lila Brooks copyright, and linked it from the README. No app behavior or public API contract changed.

## 2026-07-09

- Kit upgrade to claude-okf-repo-kit 0.1.1 (config and docs only, no app code). Live immediately: `.claude/settings.json` merged with `permissions.deny` rules (`Read(./.env)`, `Read(./**/.env)`) so secrets in local env files stay out of Claude Code's context mechanically; refreshed `scripts/okf` (new `new-adr`/`new-spec` scaffolds, `pending` review inbox, non-blocking unmapped-file note in `check-stale`) and SessionStart hook (now also reports kit-version drift); `.DS_Store` appended to `.gitignore`. Merged from the updater's review candidates: `docs/index.md` gained the `kit_version: 0.1.1` stamp (activates drift reporting) plus Log and Source-map links; `CLAUDE.md` ported to the 0.1.1 template — filled objective, constraints, and verification commands preserved, Current state refreshed to goal-met — gaining the example-interactions interview question, the pre-goal-met acceptance pass, the post-goal proposal protocol and ADR review mechanics, the kit-version policy, and the `.env.example`/read-denial guardrails. Remaining starter candidates deleted (repo files win); backups under `.okf-kit-backups/`. Verified: `make test` passes offline and `verify-install` passes with the stamp present. Three proposed ADRs (0001-0003) still await owner review via `bash scripts/okf pending`.
- Proposed scope change + README provenance (docs only, no code): recorded proposed ADR 0003 (homepage-to-repo resolution) for review — mapping non-GitHub URLs like `lenshq.io/products/lens-k8s-ide` to a repo, recommending the GitHub Search API behind user confirmation, and flagging that it needs a `docs/GOAL.md` constraint change (owner-reserved); not implemented. Added it to `docs/adr/index.md`. README gained an "Origins" section noting the repo was scaffolded from the `claude-okf-repo-kit` (https://github.com/lilabrooks/claude-okf-repo-kit) and documenting the widened URL input parsing, and the quickstart now lists the accepted input formats.
- Frontend input parsing (post-milestone usability fix): the form was rejecting anything but bare `owner/repo` — the HTML `pattern` attribute (one slash) plus a strict two-segment `split("/")` blocked pasted GitHub URLs before any fetch. Reported case: pasting `lenshq.io/products/lens-k8s-ide`. Added a `parseRepo()` helper (`static/app.js`) that accepts `owner/repo`, `github.com/owner/repo`, and full `https://github.com/owner/repo[/...]` URLs (stripping scheme, `www.`, host, `.git`, and any trailing path/query/fragment), removed the stale `pattern` attribute, and updated the placeholder/aria-label. Non-GitHub hosts are rejected with a clear message rather than silently mis-parsed, since the goal fixes external data to the GitHub REST API only — so `lenshq.io/...` (a product homepage, not a GitHub URL, no REST-derivable owner/repo) gets a helpful error, not a confusing 404. `docs/specs/frontend.md` updated to describe the accepted forms. No backend/API change. Verified with a Node DOM-stub harness driving the real submit handler (7 wiring cases: URL/host/.git/bare/space-encoding resolve to the right encoded fetch; non-GitHub and single-segment inputs fetch nothing and show an error; 404 detail shown verbatim) plus a 18-case pure-logic table, and live against the running server (served `app.js` carries `parseRepo`, `/` has no `pattern`, `github.com`-style query resolves through to the GitHub API). JS still has no automated harness in `make test` per the no-Node constraint; these checks were throwaway scripts.

- Milestone 1 (skeleton): FastAPI app with `/api/health` and the static index shell, pytest harness, and Makefile (`make test`, `make run`). Stack decision recorded as proposed ADR 0001 (FastAPI/uvicorn/httpx/pytest) per the decision policy — awaiting owner review. API contract started in `docs/specs/api.md` (health + index routes). Project ignores added for `.venv/`, `__pycache__/`, bytecode, and pytest cache.
- Known deprecation: starlette TestClient warns that `httpx` support is deprecated in favor of `httpx2`; tests pass, revisit with ADR 0001 if it breaks.
- Milestone 2 (GitHub summary API): `GET /api/repo/{owner}/{repo}` normalizes repo facts, open issues vs PRs (Link-header count), latest release, 30-day commit activity, and the pulse verdict; 404 and rate-limit errors mapped per spec. `docs/specs/api.md` carries the full contract and testability note; suite runs offline via httpx.MockTransport.
- Milestone 3 (frontend dashboard): form plus pulse banner and stat cards rendering the summary, loading/error states, dark-mode aware; served from `/` with assets under `/static/`. New `docs/specs/frontend.md` contract; `static/**` mapped to it. JS behavior has no automated harness (no Node, per constraints) — manual browser check is the documented verification.
- Milestone 4 (rate-limit friendliness): 300s in-memory TTL cache on repo summaries (proposed ADR 0002) and optional `GITHUB_TOKEN` from the environment; `.env.example` committed, `.env`/`.env.*` git-ignored with `!.env.example` kept trackable, ignore rules added before any env file existed per the security guardrail. Errors are never cached. API spec gained the caching/rate-limit section; `app/**` mapping now includes ADR 0002.
- Milestone 5 (polish): README quickstart added and reproduced on a clean checkout — fresh venv, `make test` (19 passed), live `make run` with `/api/health`, `/`, and static assets 200, plus a live anonymous query of `psf/requests` returning the full summary and an unknown repo returning 404. Verdict edge cases covered end-to-end with mocks: empty repo (commits 409, `pushed_at` null) -> dormant with "no recorded pushes", archived overriding recent activity, and a `quiet` unit test (no-release -> null was already covered). Two gaps found and fixed during verification: (1) the commits call bypassed the shared status handling, so a rate-limited commits fetch returned 500 instead of the spec's 503 — status checks unified in `app/github.py`; (2) an invalid `GITHUB_TOKEN` surfaced as an unhandled 500 — now mapped to 502 with guidance (new error case in `docs/specs/api.md`, verified live with a dummy token). `make run` now sources `.env` when present, making the copy-and-fill flow in `.env.example` real (ADR 0002 updated; Makefile mapping extended to ADR 0002). All milestones are checked and every success criterion in `docs/GOAL.md` passes, including `git check-ignore .env`.
