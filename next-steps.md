# Next steps

The experiment, the grading, the charts, the cards and `results/summary.md` are done. What remains is publishing, then follow-up experiments.

## 1. Check before publishing

- Review the 16 grades in `results/rubric_chat_grades.yaml`. Claude graded them, and the count of 3, 5, 4 and 19 of 21 in section 6.4 of the summary depends on them.
- Add a script for the incremental ROAS of about 1.3 in section 6.4 of the summary, or remove the number. Nothing in the repo reproduces it.
- Fix the trap label of `q11` in `data/questions.yaml`. An unquoted comma splits it in two, so `ste summary` lists an extra trap, "not the platform's number". After the fix, run `uv run ste export`, remove `SPLIT_REST` from `scripts/charts.py` and redraw the charts.
- Decide whether `atm.json` and `recording.md` belong in a public repo.
- Add a license. The repo has none.

## 2. README

The README is the landing page of the repo. The full summary stays in `results/summary.md`, because it is about 1,300 lines long and its results start only at line 426.

The first screen should show, in this order:

1. The finding in one sentence.
2. The accuracy chart, `results/charts/accuracy_cost.png`, which the README does not show yet.
3. The 3 or 4 key results.
4. Links to the blog post and to the summary.
5. How to run it.

## 3. Blog post

The blog post on the website is the main piece and the one to share. It should make sense without the repo, and link directly to both the repo and the summary.

Content, in 1,200 to 1,800 words:

- The June orders example: 146,404 with the schema or the dictionary, 136,993 with the definitions.
- The accuracy chart and what each tier added.
- The surprise: the data dictionary alone barely helped.
- The agent quotes a definition correctly and still writes SQL that does something else (`q17`).
- The limitations, stated plainly: one model, one synthetic warehouse, and one author of the traps, the documentation, the questions and the answer key.

Framing:

- Call it an experiment, not a benchmark or a study.
- Do not lead with "semantic layers improve accuracy from 23% to 87%". It is the easiest claim to attack.
- Title that matches a search: "Does a semantic layer help AI agents write SQL? I tested 4 levels of documentation".
- Hook for social posts: "I gave an AI analyst a data dictionary. It barely helped."

To be found by Google and cited by Gemini, which nobody can guarantee:

- Answer the title's question in the first paragraph, with numbers: 23% with the schema alone, 87% with the full documentation, 432 runs of Claude Haiku 4.5. Put the main limitation right after it.
- Use specific headings, such as "Does a data dictionary improve text-to-SQL accuracy?".
- Put the key numbers in the text, not only in charts, and give every image alt text.
- Aim for narrow searches, such as "data dictionary vs semantic layer for AI agents". Broad ones, such as "semantic layer", belong to the big vendors.
- Serve the post as HTML, include it in the sitemap, submit it in Google Search Console, and check that `robots.txt` does not block crawlers.

## 4. Release and share

1. Make the GitHub repo public. It is private now.
2. Check from a fresh clone, without credentials, that `uv run ste fetch-data` and `uv run ste summary` work.
3. Tag a release, such as `v1.0`, so that the post can link to a fixed version. Archive it on Zenodo to get a DOI.
4. Publish the blog post, then add its link to the README.
5. Post on LinkedIn with the five cards in `results/cards/` as a carousel, linking to the blog post.
6. Share the post where it fits, such as Hacker News, the dbt community and relevant subreddits, with a text written for each place. Links from other sites also help the post get found.
7. Optional: repost on Medium, Substack or dev.to a few days later, with the canonical link set to the website.

## 5. Follow-up experiments

1. More models. The runs used only `claude-haiku-4-5`, and the first reader question is likely "what about a stronger model?". A stronger model at tiers 0 and 3 only is the cheapest way to see whether it needs less documentation.
2. Independent questions. Questions written by people who have not seen the documentation would answer the main criticism, that one author wrote both the documentation and the test.
3. A semantic layer tool against tier 3. The semantic agent in composite-agents (`da --agent semantic`, built on boring-semantic-layer) answers through a semantic layer, never SQL. Comparing it with SQL plus full documentation on the same questions would show whether the delivery matters, not only the knowledge.
4. A length control. Tier 1 padded with irrelevant text up to tier 3's length would separate the effect of content from prompt length.
5. Tiers on their own, such as tier 3 without tier 2, and tier 2 without its canonical SQL. Tiers are only measured cumulatively now.
6. Behaviour fixes as a separate condition: declining when a definition is missing, always calling `submit_answer`, and including the last day of a period.

A paper on arXiv makes sense only after the first two.
