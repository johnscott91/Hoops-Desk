# Morning report: instructions

Hoops Desk publishes one in-depth NBA report each morning, written by Claude. This file is
the whole job description; the scheduled task points here.

## Steps

1. Work in the `NBA` folder (the git repo). Run `git pull --ff-only` first. If it fails, stop and
   report why; don't force anything.
2. Gather the day: `python scripts/daily_context.py` prints last night's results, the Daily Brief's
   ranked findings, standings, last-7-days form, recent headlines and articles, new podcast
   episodes, and the reports already published.
3. Pick the **3–4 most important storylines**. Weigh: results that change the standings picture,
   big upsets, long streaks, playoff and play-in races, major injuries, trades or signings,
   milestones, and anything dominating the headlines. Skip angles already covered in the last
   three reports unless something new happened.
4. Check facts. Every number must come from the context digest or a source you open. Open the
   key articles (ESPN, CBS, Yahoo, The Guardian, etc.) for anything beyond the numbers, such as
   injuries or quotes. Never invent quotes, injuries, trades or statistics. If a claim can't be
   confirmed, leave it out.
5. Write the report from `scripts/templates/daily_report_template.html`:
   - Replace every ALL-CAPS placeholder and delete the HTML comments.
   - `<title>`: 2–5 words. `<h1>`: the main finding. `<p class="deck">`: 1–2 sentences, under
     220 characters.
   - 3–4 storyline sections, most important first, each with a heading that states its point
     and one `.take` paragraph of analysis (what it means, what to watch).
   - At least one table of real numbers. Link every source in the footer.
   - Plain, confident sports-desk writing. About 600–1,000 words. No hype, no emoji.
6. Save it as `Analysis/YYYY-MM-DD <Title>.html` using today's date. Never overwrite or edit an
   existing report; if the name is taken, add " (2)".
7. Publish:
   ```
   git add "Analysis/<file name>"
   git commit -m "Morning report: <Title>"
   git push
   ```
   Commit only the new report. If the push fails, leave the commit in place and say so.
8. Finish with a 2–3 line summary: the title, the storylines covered, and whether it was pushed.

## If there's nothing to write

On days with no games in the last two days (All-Star break, offseason), write a shorter
report on the biggest news story instead, or skip the day and say why. Don't pad.
