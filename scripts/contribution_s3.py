"""Odtwarza tabelę w docs/contribution.md z Git i GitHub CLI."""

import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

# Git i GitHub rejestrują te zdarzenia z dokładnością do sekundy.
FIRST = "2026-11-20T06:15:31Z"
LAST = "2026-12-09T08:09:00Z"
HEAD = "859ea43c16f10e3398d0b5234d3693bface87c0f"
TEAM = ("jczaja51", "DawidHnat", "jnazarewiczs", "mglowacki0")
ALIASES = {"Jakub Czaja": "jczaja51", "dawidhstud": "DawidHnat"}


def person(name):
    return ALIASES.get(name, name)


def run(*args):
    return subprocess.check_output(args, text=True, timeout=120).strip()


def shortlog():
    if run("git", "rev-parse", "--is-shallow-repository") == "true":
        raise SystemExit("Niepełna historia. Wykonaj git fetch --unshallow origin.")
    output = run(
        "git", "shortlog", "-sn", "--no-merges",
        f"--since-as-filter={FIRST}", f"--until={LAST}", HEAD,
    )
    counts = Counter()
    for line in output.splitlines():
        count, name = line.split("\t", 1)
        counts[person(name)] += int(count)
    return counts


def pulls(state, search):
    output = run(
        "gh", "pr", "list", "--state", state, "--search", search,
        "--limit", "1000", "--json", "number,author,baseRefName,mergedAt",
    )
    rows = json.loads(output)
    if len(rows) >= 1000:
        raise SystemExit("Osiągnięto limit wyszukiwarki GitHub. Podziel zapytanie.")
    return {pr["number"]: pr for pr in rows}


def reviewers(number):
    endpoint = f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews?per_page=100"
    pages = json.loads(run("gh", "api", "--paginate", "--slurp", endpoint))
    result = Counter()
    for page in pages:
        for review in page:
            date = review.get("submitted_at")
            if date and FIRST <= date <= LAST and review["state"] != "PENDING":
                result[person(review["user"]["login"])] += 1
    return result


def main():
    commits = shortlog()
    merged = pulls("merged", f"merged:{FIRST}..{LAST}")
    candidates = pulls("all", f"created:<={LAST} updated:>={FIRST}")
    expected = {
        n for n, pr in candidates.items() if FIRST <= (pr["mergedAt"] or "") <= LAST
    }
    if set(merged) != expected:
        raise SystemExit("Niezgodne listy scaleń. Sprawdź daty i kompletność wyników gh.")

    total, direct, reviews, distinct = Counter(), Counter(), Counter(), Counter()
    for pr in merged.values():
        author = person(pr["author"]["login"])
        total[author] += 1
        if pr["baseRefName"] == "main":
            direct[author] += 1

    with ThreadPoolExecutor(max_workers=3) as pool:
        for number, counts in zip(candidates, pool.map(reviewers, candidates)):
            author = person(candidates[number]["author"]["login"])
            for reviewer, count in counts.items():
                if reviewer in TEAM and reviewer != author:
                    reviews[reviewer] += count
                    distinct[reviewer] += 1

    print(f"Scalone PR-y: {len(merged)}. PR-y sprawdzone pod kątem review: {len(candidates)}.")
    print("Login", "Commity", "PR", "main", "inne", "Review", "Różne PR", sep="\t")
    columns = (commits, total, direct, total - direct, reviews)
    for login in TEAM:
        print(login, *(col[login] for col in columns), distinct[login], sep="\t")
    print("Zespół", *(sum(col[k] for k in TEAM) for col in columns), "—", sep="\t")
    for name in sorted((set(commits) | set(total)) - set(TEAM)):
        print(f"Poza zespołem: {name}, commity {commits[name]}, PR-y {total[name]}")


if __name__ == "__main__":
    main()
