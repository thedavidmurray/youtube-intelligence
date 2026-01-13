# Marketing Copy & Launch Materials

## Taglines (Ranked by Preference)

1. **Solution-focused**: "Semantic search for your YouTube watch history"
2. **Outcome-focused**: "Turn 100 hours of videos into a searchable knowledge base"
3. **Technical**: "Self-hosted RAG pipeline for YouTube content"
4. **Comparison**: "It's like Readwise, but for YouTube videos"
5. **Problem-focused**: "Stop re-watching videos to find that one tip"

---

## Social Media Copy

### Twitter/X Launch Thread

```
🧵 I built a tool that watches YouTube videos for me.

The problem:
• I watch 10+ technical videos/week
• I forget 90% of what I learn
• YouTube search finds videos, not what's IN them

So I built YouTube Intelligence Pipeline.

Here's how it works: [1/6]

---

[2/6] 📥 INGEST

Subscribe to any YouTube channel via RSS.
No API quotas. No rate limits.

The pipeline auto-fetches new videos and extracts transcripts using yt-dlp.

Works with manual captions, auto-generated, or falls back to descriptions.

---

[3/6] 🤖 SUMMARIZE

Each transcript gets processed by Claude:

• 3-5 sentence summary
• Key takeaways as bullet points
• Extracted entities (tools, repos, papers, people)
• Topic tags for organization

Cost: ~$0.03 per video

---

[4/6] 🔍 SEARCH

Everything goes into ChromaDB (vector database).

Now I can ask questions like:
• "What did @IndyDevDan say about Claude Code hooks?"
• "Which videos mentioned LangChain vs LlamaIndex?"
• "Show me all videos about RAG architecture"

Semantic search, not just keywords.

---

[5/6] 📓 EXPORT

Auto-generates Obsidian markdown notes:

• One note per video
• Organized by channel
• Full frontmatter (date, duration, topics)
• Weekly digest summaries

My second brain now includes YouTube.

---

[6/6] 🚀 GET IT

Fully open source. Self-hosted. Multi-tenant.

GitHub: [link]

Features:
✅ Docker-ready
✅ REST API
✅ Custom prompts
✅ $0 to host (just Claude API costs)

Star it if this is useful! Questions welcome 👇
```

### LinkedIn Post

```
I've watched hundreds of hours of technical YouTube content.

The problem? I remember almost none of it.

So I built something to fix that.

YouTube Intelligence Pipeline:
→ Subscribes to channels automatically
→ Extracts transcripts from every video
→ Uses AI to generate summaries & extract key insights
→ Stores everything in a searchable vector database
→ Exports to Obsidian for my second brain

Now when I think "didn't someone explain RAG architecture really well?" — I can actually find it.

It's open source, self-hosted, and costs about $0.03 per video to run.

Link in comments 👇

#opensource #productivity #ai #youtube #knowledgemanagement
```

### Reddit Posts

**r/selfhosted**
```
Title: Self-hosted YouTube summarizer with semantic search - no cloud required

I got tired of watching technical YouTube videos and forgetting everything, so I built a pipeline that:

✅ Subscribes to channels via RSS (no YouTube API quota needed)
✅ Auto-extracts transcripts with yt-dlp
✅ Generates AI summaries with Claude (~$0.03/video)
✅ Stores everything in ChromaDB for semantic search
✅ Exports to Obsidian markdown

It's fully self-hosted with Docker support. Your data never leaves your machine.

Multi-tenant too, so you could run it for a small team.

GitHub: [link]

Happy to answer questions about the architecture or implementation!
```

**r/ObsidianMD**
```
Title: Auto-generate Obsidian notes from YouTube videos with AI summaries

Built a pipeline that watches YouTube channels and automatically creates Obsidian notes:

For each video you get:
- YAML frontmatter (video_id, channel, published date, duration, topics)
- AI-generated summary
- Key takeaways as bullet points
- Extracted entities (tools, GitHub repos, papers mentioned)
- Proper wiki-links to channel pages

Plus weekly digest notes that aggregate everything.

It's open source and self-hosted. Uses Claude for summarization (~$0.03/video).

GitHub: [link]

Would love feedback from the community on the note format!
```

**r/LocalLLaMA**
```
Title: YouTube → RAG pipeline with ChromaDB (open source)

Built a pipeline that turns YouTube content into a searchable knowledge base:

Architecture:
- RSS feeds for channel subscriptions (no API limits)
- yt-dlp for transcript extraction
- Claude for summarization (swappable - could use local LLM)
- ChromaDB for vector storage
- FastAPI REST interface

The interesting part: semantic search actually works.

"What videos talked about fine-tuning?" returns relevant results even if they never used that exact phrase.

Considering adding Ollama support for fully local operation. Would that be useful?

GitHub: [link]
```

---

## Hacker News

**Title options:**
1. `Show HN: YouTube Intelligence – Semantic search for your video watch history`
2. `Show HN: Turn YouTube videos into a searchable knowledge base (self-hosted)`
3. `Show HN: I built a RAG pipeline for YouTube content`

**Post text:**
```
I watch a lot of technical YouTube content but kept forgetting what I learned. Built this to fix it.

YouTube Intelligence Pipeline:
- Subscribes to channels via RSS (no API quota)
- Extracts transcripts with yt-dlp
- Generates AI summaries with Claude (~$0.03/video)
- Stores in ChromaDB for semantic search
- Exports to Obsidian

It's self-hosted, multi-tenant, and Docker-ready. MIT licensed.

The semantic search is the killer feature for me. "Which video explained attention mechanisms?" actually returns useful results.

Tech stack: FastAPI, ChromaDB, yt-dlp, Claude API

GitHub: [link]

Happy to discuss the architecture or answer questions.
```

---

## Product Hunt

**Tagline:** Semantic search for your YouTube watch history

**Description:**
```
YouTube Intelligence Pipeline transforms hours of video content into searchable knowledge.

🎯 The Problem
You watch technical YouTube videos but can't remember which one explained that concept you need right now. YouTube search finds videos, not what's inside them.

💡 The Solution
A self-hosted pipeline that:
• Auto-subscribes to your favorite channels
• Extracts transcripts from every video
• Generates AI summaries with key takeaways
• Creates a semantic search index
• Exports everything to Obsidian

🔍 Now You Can Search Like This
• "What did IndyDevDan say about Claude Code?"
• "Videos that mentioned LangChain vs LlamaIndex"
• "All content about RAG architecture"

💰 Cost
• Self-hosting: $0
• Per video: ~$0.03 (Claude API)

🛠 Tech
• FastAPI REST API
• ChromaDB vector database
• Docker-ready
• Multi-tenant support
• MIT licensed
```

---

## GitHub Topics

Add these to the repository:
```
youtube
youtube-dl
transcripts
ai
summarization
rag
retrieval-augmented-generation
vector-database
chromadb
obsidian
second-brain
knowledge-management
self-hosted
fastapi
docker
python
nlp
claude
anthropic
```

---

## README Badges

```markdown
[![GitHub stars](https://img.shields.io/github/stars/USERNAME/youtube-intelligence?style=social)](https://github.com/USERNAME/youtube-intelligence)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-ready-blue.svg)](https://www.docker.com/)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
```

---

## Email for Newsletter Mentions

```
Subject: YouTube Intelligence - Open source video summarization pipeline

Hi [Name],

I built an open source tool that your readers might find useful: YouTube Intelligence Pipeline.

It's a self-hosted system that:
- Watches YouTube channels automatically
- Extracts transcripts and generates AI summaries
- Creates a semantic search index so you can find "that video that explained X"
- Exports to Obsidian for knowledge management

Perfect for developers, researchers, and lifelong learners who consume educational YouTube content.

Fully open source (MIT), Docker-ready, costs ~$0.03/video to run.

GitHub: [link]

Would this be a good fit for [Newsletter Name]?

Best,
David
```

---

## Launch Checklist

- [ ] README polished with screenshots/GIFs
- [ ] LICENSE file (MIT)
- [ ] CONTRIBUTING.md
- [ ] Issue templates configured
- [ ] GitHub topics added
- [ ] First release tagged (v1.0.0)
- [ ] Twitter thread drafted
- [ ] HN post drafted
- [ ] Reddit posts drafted (3 subreddits)
- [ ] Product Hunt listing prepared
- [ ] Demo video recorded (optional but high impact)
