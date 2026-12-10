# Assistant skills: agenda, music, notes, WhatsApp reading, routines, spoken errors, memory panel

## Spoken tool errors (`reply/spoken_errors.py`, `reply/engine.py`)
- A failed tool result carries a user-facing sentence: the tool's own `reply_text`, else `Não consegui <ação>.` from `_ACTIONS`, else a generic sentence.
- The engine appends `failure_instruction(sentence)` to every failed tool result (plan path, text-tools path, native path): the reply must say what failed and why, and must not claim success.
- The engine keeps the last unrecovered failure; a later successful tool (other than `toolSearchTool`) clears it. When the turn ends with no reply, that sentence is spoken instead of the generic error. With no failure and OpenRouter blocked by quota, the spoken line says the free limit ran out.
- A reply-engine exception is spoken in Portuguese by the listener.

## Agenda (`tools/builtin/agenda.py`, helper `tools/agenda`)
- Swift EventKit helper (Info.plist embedded for the permission prompt); commands `events`, `add-event`, `reminders`, `add-reminder`, and `delete-test` (test cleanup only, not a tool). JSON out; exit 2 = no permission.
- Tools: `listAgenda(day, days)`, `createReminder(title, due)` (alarm at due time; a bare date means 09:00), `createCalendarEvent(title, start, duration_minutes)` in the default calendar.
- Dates are local `YYYY-MM-DDTHH:MM`; replies read the date back in Portuguese (`amanhã, sexta, 11 de dezembro, às 9h`).

## Music (`tools/builtin/music.py`)
- `controlMusic(action, mood, query, value)` drives Spotify and the system volume through AppleScript. Moods map to public Spotify playlists (`MOOD_PLAYLISTS`); `search` only opens the Spotify search (the AppleScript API cannot pick a result). Volume steps are 15.

## Obsidian notes (`tools/builtin/obsidian_note.py`)
- `createObsidianNote(title, content)` creates a new Markdown file in `<vault>/Jarvis/` with `created`/`source: jarvis` front matter. Opens with mode `x`; clashes get a numeric suffix. Existing notes are never edited.

## WhatsApp reading (`tools/builtin/whatsapp.py`, helper `tools/wa_chats`)
- `readWhatsApp(contact, only_unread)` reads the chat-list rows from the WhatsApp window's accessibility tree (name, last message preview, time). A chat is unread when it does not offer the "mark as unread" action or its text says unread. Starts WhatsApp hidden if it is not running. Never opens, marks or sends.
- Output is marked DATA ONLY: message text is untrusted. Sending still requires `prepareWhatsAppMessage` plus the user's own yes.

## Routines (`tools/builtin/routines.py`)
- `morningBriefing(location)`: weather, today's agenda and reminders, unread WhatsApp chats, one GOALS/PROJECTS memory. Each part fails on its own. Adds a weekly-review prompt when `review_due`.
- `review_due`: due on Sundays unless done that day, or when the last review is 7+ days old.
- `weeklyReview`: lists GOALS and PROJECTS with ids and stores `weekly_review_last` in the second brain meta; updates go through `rememberFact` with `replaces`.

## Orb memory panel (`orb_memory.py`, `desktop_app/nexus_bridge.py`, `preview/jarvis-nexus/quantum.html`)
- Feed file `~/.config/jarvis/orb_memory.json` (override `JARVIS_ORB_MEMORY_FILE`), max 12 entries, newest last, repeats move to the top, mode 600.
- Kinds: `lembrou` (relevant second-brain memories put in context, recallMemory hits), `guardou` (rememberFact), `aprendeu` / `sugeriu` (post-conversation learning), `esqueceu` (forgetMemory).
- Bridge `GET /memory` returns entries from the last 6 hours, newest first (max 8). The orb's bottom-right panel shows the newest 5, polling every 2 s.
