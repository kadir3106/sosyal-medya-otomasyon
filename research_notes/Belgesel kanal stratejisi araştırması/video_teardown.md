# Faceless business/money-history documentary videos: teardown, title/thumbnail patterns, topic saturation

Data source for everything below: yt-dlp flat-playlist metadata and ytsearch20 results collected earlier (views are rounded public counts as of 2026-12-09; no upload dates in flat data). All video links are YouTube watch URLs: https://www.youtube.com/watch?v=<id>.

## 1. Beat-by-beat teardown of the top video per channel (subtitles, chapters, hook, act structure)

### Takeaway
BLOCKED. The transcript and info.json fetch failed for all 6 videos: YouTube returned "Sign in to confirm you're not a bot" on every per-video request (yt-dlp 2026.12.6, run with a 120 s timeout, 6 attempts). I did not use browser cookies, because that would mean reading the user's saved login store and would bypass bot detection. No words-per-minute, hook, open-loop or chapter data was collected. Only metadata, thumbnails and title patterns are real data. Do not cite any teardown numbers from this file.

### Cited Findings
Selected videos (most-viewed >6 min in each channel's popular list), with views and duration from yt-dlp metadata:
- Magnates Media: "The $47 Billion Cult", about 2.0M views, 7506 s (125 min) — [video](https://www.youtube.com/watch?v=c9Xm1bT50DQ)
- Company Man: "The Root Beer Wars", about 770K views, 681 s (11.4 min) — [video](https://www.youtube.com/watch?v=-nALpjW4QyE)
- Modern MBA: "Why Buffets Suddenly Disappeared", about 855K views, 2314 s (38.6 min) — [video](https://www.youtube.com/watch?v=PU1zr8ka-0s)
- How Money Works: "Why A National Debt Default Now Looks Genuinely Possible... (sort of)", about 3.1M views, 1118 s (18.6 min) — [video](https://www.youtube.com/watch?v=QmWyQ-BCD8E)
- Business Casual: "J.P. Morgan Documentary: How One Man Financed America", about 5.3M views, 2422 s (40.4 min) — [video](https://www.youtube.com/watch?v=5jjdErDkDZE)
- ColdFusion: "The NVIDIA Scandal Goes Deeper than You Think", about 2.9M views, 1583 s (26.4 min) — [video](https://www.youtube.com/watch?v=PptRrzYY61w)
- Duration alone is a verified craft signal. Company Man's top videos are all 11-12 minutes (top 15 range 661-752 s). Modern MBA's are 25-60 minutes. Magnates Media ranges from 15 to 125 minutes. The channels do not share one length. Each holds a consistent format.

### Inferences
- The Magnates Media top video is a 2-hour video (WeWork, judging by its thumbnail) with 2M views. Long-form can work for a mid-size channel, but it is the outlier in that channel's list. Its other top videos are 15-60 minutes.
- Business Casual's two biggest videos are biography documentaries (J.P. Morgan 5.3M, Carnegie 4.0M, 14 min). Person-centred money history has the highest ceiling in this sample.

### Gaps
- Chapters, upload dates, words per minute, first-60-second hook type, title-promise restatement, open-loop phrases and timestamps, act structure and ending type for all 6 videos. Cause: YouTube bot check blocked yt-dlp. To retry, give yt-dlp a cookies file the user exports themselves, or use the built-in browser to open the transcript panel manually. Neither was done here.
- Magnates Media's thumbnail shows WeWork, but I did not verify from the video that it is the topic.

## 2. Thumbnail analysis (6 thumbnails read as images)

### Takeaway
Thumbnails are simple: one dominant subject, at most 2-6 words of big text, high contrast, no clutter. The exception is Company Man's four-logo grid. Text states the tension or topic, not the full title.

### Cited Findings
Fetched from https://i.ytimg.com/vi/<id>/hqdefault.jpg and viewed directly (480x360 version); descriptions are mine:
- Magnates Media ($47 Billion Cult): the WeWork founder's face (smiling, red-tinted eyes) holding a bloodied WeWork membership card. Behind him is a fiery explosion in orange and yellow. The "WeWork" logo text sits at the top. About 1-2 words of text. Dark, saturated, cinematic, with a menacing tone. — [thumbnail](https://i.ytimg.com/vi/c9Xm1bT50DQ/hqdefault.jpg)
- Company Man (Root Beer Wars): a flat 2x2 grid of four brand logos (A&W, Mug, Hires, Barq's) on brown, red, red and grey tiles, with "VS" in the centre. No face and no added text beyond the logos. — [thumbnail](https://i.ytimg.com/vi/-nALpjW4QyE/hqdefault.jpg)
- Modern MBA (Buffets): a photo of a buffet counter with plates and hands in the foreground, in warm, appetising colours. The text is the 2-line headline "THE ECONOMICS OF BUFFETS" in a red, retro, outlined font, plus a small channel badge. A "$5.99 All You Can Eat" sign is the nostalgic detail. — [thumbnail](https://i.ytimg.com/vi/PU1zr8ka-0s/hqdefault.jpg)
- How Money Works (Debt Default): a black-bordered news-style photo of the Treasury Secretary with a blurred Trump in the foreground. White all-caps text across the top: "EVEN THE ADULTS ARE SCARED". The text is not in the title; it adds an emotional hook. — [thumbnail](https://i.ytimg.com/vi/QmWyQ-BCD8E/hqdefault.jpg)
- Business Casual (J.P. Morgan): a black-and-white portrait of J.P. Morgan over a dollar bill, in a dark scheme. Large condensed type: "THE GREAT" in white, "FINANCIER" in purple, "BC DOCUMENTARY" smaller. About 4-5 words. — [thumbnail](https://i.ytimg.com/vi/5jjdErDkDZE/hqdefault.jpg)
- ColdFusion (NVIDIA): a close-up of Jensen Huang's serious face on a muted, blurred background, with a small ColdFusion logo top left. Text is the italic phrase "It's getting worse." (3 words). Muted teal and brown. — [thumbnail](https://i.ytimg.com/vi/PptRrzYY61w/hqdefault.jpg)

### Inferences
- Common pattern: 0-6 words of large text; one face or one object filling the frame; strong figure/ground contrast; a short emotional or tension phrase not repeated from the title; a channel logo as a small corner mark. Full-colour cartoon art, which many faceless channels use, does not appear in these six. All use real photos or archival images.
- A solo creator can copy this with stock or archival images, one large crop, and 2-5 words of text.
- Of the 6, 4 show a person (3 of them real faces), and 2 show products or brands. For history topics, a single archival portrait with a bold label is the proven template (Business Casual).

### Gaps
- These are single frames with no A/B variants. Magnates Media and others test thumbnails, so the frame shown may differ from the one at upload.

## 3. Title patterns (top 15 long-form videos per channel)

### Takeaway
Each channel has one repeated title formula. Titles are short (about 20-50 characters) and frame a mystery, a conflict or a counterintuitive economic claim. Money-history titles name the actor and the stake. Few use digits.

### Cited Findings
From the yt-dlp popular-list JSON (top 15 by views, >6 min):
- Magnates Media: superlative-and-curiosity titles. Words such as INSANE, Disturbing, HATED, Scariest, Evil Scam, World's Most (11 of 15 contain a superlative or emotional word or "Truth"). Numbers are rare ("$47 Billion Cult" is the only dollar figure in the top 15). Typical length is 25-45 characters. Titles about brand origins are specific ("How 2 Bullied Kids Became Ice Cream Millionaires", "The Nazi Brothers Who Started Rival Shoe Companies"). Top video 2.0M; 15th video about 265K.
- Company Man: a rigid template. "The Decline of X...What Happened?", "X - The Rise and Fall?", "X vs. Y". 13 of the top 15 titles match one of these three templates. Topics are US consumer brands (restaurants, drinks, games). All videos are 11-12 minutes. Titles are about 30-45 characters. Top video 770K; 15th about 168K.
- Modern MBA: "Why/How + business-model claim", often counterintuitive. Examples are "Why Buffets Suddenly Disappeared", "Bars Have 90% Margins. Most Still Go Broke.", "How a Single Hedge Fund Killed Chipotle", "Nobody Makes Money Renting Cars". About 30-55 characters. Numbers appear in a minority ("$113 Billion", "90%", "$60 vs. $250"). 11 of 15 begin with "Why" or "How". Top 855K; 15th 153K.
- How Money Works: a conversational macro commentary voice. 10 of 15 titles use "...", or a question mark or exclamation, or odd capitalisation ("tHe pOpULaTiOn iS CoLlapSiNg!"). Phrases such as "Genuinely Possible... (sort of)", "WTF" and "For Now". Topics are current events (debt, AI bubble, Canada, Meta). Top 3.1M; 15th 507K. It is news-driven, so not evergreen.
- Business Casual: biography-and-history documentary framing. Examples are "J.P. Morgan Documentary: How One Man Financed America", "How Andrew Carnegie Became The Richest Man In The World", "America's Forgotten Titan: George Westinghouse", "The Biggest Stock Bubble You've Never Heard Of". Hidden-history framing ("Forgotten", "Never Heard Of") recurs. Titles are longer when documentary-style (50-65 chars). Top 5.3M; 14th 182K. The channel has only 14 results over 6 min in this list.
- ColdFusion: "Why X..." and trouble framing ("is in Serious Crisis", "is Dying", "is a Complete Mess", "Goes Deeper than You Think", "Something Strange is Going on With"). About 20-50 characters, almost no numbers except "$35 Billion". Heavy on tech, AI and big-company news. Top 2.9M; 15th 598K.
- Cross-channel: the most-viewed items (J.P. Morgan 5.3M, Carnegie 4.0M, Enron 8.8M in the saturation data) are person or scandal stories. Titles state who and what, not a how-to.

### Inferences
- Reusable formulas: "How [one actor] [did extreme thing]", "The Decline of X...What Happened?", "Why [common thing] [counterintuitive outcome]", "[Name] Documentary: How One Man [big verb]", "The [Biggest/Forgotten] [thing] You've Never Heard Of".
- Keep titles under about 55 characters and name the stake or the villain.

### Gaps
- Channel subscriber counts and upload dates were not in the flat data, so views per day or per subscriber cannot be computed.
- Comments such as 15th-video views mean the lists are short for some channels (Business Casual 14, Company Man 20, Magnates Media 15 over 6 min), so "top 15" is the whole list there.

## 4. Topic saturation table (from ytsearch20 results, 7 topics)

### Takeaway
For these money-history topics, demand is proven (several results above 1M views), but strong long-form results of 20+ minutes with over 1M views are few for most. The best-served topics are Theranos and Enron. Mississippi Bubble, South Sea Bubble and Tulip Mania are demand-proven but thin in modern faceless long-form.

### Cited Findings
Counts come from the saved search JSON (top 20 results per topic; Tulip Mania returned 14). "Long" means more than 20 minutes. "Strong" counts results above 1M views.

| Topic | Results | >1M views | Long (>20 min) | >1M and long | Median duration | Top results (views, length, channel) | Verdict |
|---|---|---|---|---|---|---|---|
| 1929 crash | 20 | 7 | 11 | 3 | 29 min | 3.97M 5 min The Plain Bagel; 3.50M 12 min Casual Economics; 1.77M 58 min The History Room; 1.76M 17 min Investigate Money; 1.64M 50 min Real History | Saturated for short explainers; long documentaries exist (58, 50 min) |
| Blockbuster | 20 | 2 | 7 | 1 | 16 min | 2.13M 12 min Company Man; 1.80M 57 min Patrick (H) Willems (a different subject, streaming films); 510K 8 min Business Insider | Moderately served; one clear 12-min winner, nothing strong in 20-40 min |
| Enron | 20 | 4 | 12 | 1 | 33 min | 8.83M 19 min ColdFusion; 1.90M 10 min Company Man; 1.21M 13 min Crayon Capital; 1.03M 81 min (2003 documentary) | Saturated at the top (ColdFusion 8.8M); 4 results over 1M |
| Mississippi Bubble / John Law | 20 | 1 | 10 | 1 | 21 min | 1.85M 32 min hoser; 583K 44 min Patrick Boyle; 174K 9 min NFB | Underserved: one strong video, then a steep drop (583K) |
| South Sea Bubble | 20 | 5 | 8 | 0 | 10 min | Extra History series, 1.9M-3.5M each (5 parts, 6-9 min) | Strong demand but served by one animated series; no strong single long-form video |
| Theranos | 20 | 14 | 10 | 7 | 20 min | 24.7M A24 trailer; 13.0M Hulu trailer; 12.97M 24 min ColdFusion; 4.89M 84 min Hank Green; 4.87M 6 min CBS | Saturated, heavily boosted by film and TV tie-ins (trailers inflate the count) |
| Tulip Mania | 14 | 1 | 5 | 0 | 11 min | 1.54M 2 min truTV (Adam Ruins Everything); 719K 10 min Extra History; 339K 42 min Extra History; 266K 26 min Patrick Boyle | Underserved: demand is low-to-moderate, with no strong long-form video |

All data is from the saved results in `yt_research/sat/*.json` and `yt_research/sat.txt` (summarised by script), search query = topic name.

### Inferences
- High demand with few strong videos: Mississippi Bubble / John Law (one 1.85M video from a small-name channel, hoser; the next is 583K). This is the clearest gap. Note that its top result covers "finance bro" framing, which suggests modern-voice reframing of old history performs.
- Saturated: Enron (ColdFusion 8.8M), Theranos, 1929 crash (short explainers). Entering needs a new angle.
- South Sea Bubble and Tulip Mania: demand exists, but the only strong results are short or serialised. A single 20-35 minute documentary has little direct competition, though absolute demand is lower (Tulip Mania's best long video is 339K).
- Size of channels (subscribers) was not in the data, so "small channel got 1M+" cannot be confirmed except by inference: the Mississippi Bubble winner is a non-brand channel name ("hoser").

### Gaps
- Subscriber counts for the result channels (not in the search JSON).
- Upload dates, so recency (whether competing videos are old) is unknown.
- ytsearch20 returns an algorithm-ranked top 20, not all videos on the topic, so the counts understate how many videos exist.
- Theranos and Blockbuster counts include trailers and a different-subject video, which inflate "demand".
