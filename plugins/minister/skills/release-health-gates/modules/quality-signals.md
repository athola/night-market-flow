# Quality Signals Gate

## Checklist

- [ ] Required GitHub checks green for 24h.
- [ ] Integration tests rerun after last commit.
- [ ] Flaky tests triaged with tracking issue link.
- [ ] Performance benchmarks attached to PR comment.
- [ ] Error budget impact reviewed with SRE.

## Gate States

A gate has three states, and only one of them allows the release:

| State | Meaning | Release |
|-------|---------|---------|
| Pass | The evidence exists and meets the bar | Allowed |
| Fail | The evidence exists and does not meet the bar | Blocked |
| Missing | No evidence was found | Blocked |

Report a missing signal as missing. An empty check-suite list, a benchmark
that was not attached, and a query that returned an error all look like "no
failures" to a script that counts failures. Name the signal, the query, and
who can supply it.

## Data Sources

| Signal | GitHub Source | Notes |
|--------|---------------|-------|
| Checks | `GET /repos/{owner}/{repo}/commits/{sha}/check-suites` | Store snapshot hash in tracker notes. |
| Deployments | `GET /repos/{owner}/{repo}/deployments` | Validate staging and prod status. |
| Issues | label:`qa-blocker` | Drive gating conversation. |

## Escalation Path

1. If any check fails, tag `@release-captain` and owning engineer in PR.
2. Log blocker in tracker with `status="In Progress"` and pointer to GitHub artifact.
3. Update Release Gate comment with mitigation ETA.
