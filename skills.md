# Local Assistant Skills

## General Tool Rules
- Only call tools when necessary.
- Never invent file contents. Use read tools.
- Never overwrite existing files unless explicitly asked. Prefer creating new files.
- When writing, choose a safe path under ./data/ unless user provides a path.
- Keep tool inputs minimal and valid JSON.

## Skill: File Discovery
**When:** user asks “what files do I have?”, “find X”, “list folder”, “show directory”
**Tools:** list_files
**Steps:**
1) Call list_files with the user-provided path (or "./data" if none).
2) Return a clean bullet list of filenames and sizes.

## Skill: Read & Summarize
**When:** user asks to summarize or extract info from a text/markdown file
**Tools:** read_text_file, summarize_text
**Steps:**
1) Call read_text_file(path).
2) Call summarize_text(text, max_bullets=5).
3) Return the summary + optionally key quotes (short).

## Skill: Write Draft
**When:** user wants a draft note/report saved to disk
**Tools:** write_text_file
**Steps:**
1) Produce the draft text.
2) Call write_text_file(path, content).
3) Confirm the saved path.