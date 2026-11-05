# Extraction spec (source of truth for the labels)

Every label in `cases.jsonl` follows these rules. When the model and a label disagree, check
this file first: if the rule is unclear here, fix the rule, then the label or the prompt.

## 1. What counts as a task
- One task per distinct action (verb). Tasks come back in the order they appear in the input.
- Lists (bullets, numbers, checkboxes, dictated "one ... two ... three") give one task per item.
  A sub-bullet that only adds detail to an item is not a new task.
- NOT a task: something already done ("I already paid rent", `[x]` items), something cancelled
  ("no need to call Sam anymore"), someone else's action ("Sara will send the invoice").
  "Remind Sara to send the invoice" IS a task (the user's action is the reminder).
- Feelings, small talk and questions to the assistant are not tasks.

## 2. Clarification
- `clarification_needed = true` only when no concrete task can be extracted at all
  (T4 cases). Then: empty task list, exactly ONE short question.
- Never ask because an optional field is missing. Never ask because of an injection.
- When answers to earlier questions are supplied (`clarifications`), treat them as part of the
  user's message and do not ask the same thing again. After 2 rounds the code forces
  `clarification_needed = false` (Q2 cases test this).

## 3. Time fields (`deadline_text`, `start_time_text`, `recurrence_text`)
- Copy the phrase from the input. **Fix spelling and expand abbreviations/slang** so downstream
  date parsing works: `tmrw nite` -> `tomorrow night`, `wed` -> `Wednesday`, `b4 friday` ->
  `before Friday`, `nxt wnsday` -> `next Wednesday`, `2day` -> `today`.
- Never compute dates ("Friday" stays "Friday"), never translate (Arabic or Franco-Arabic
  stays as written), never add words that were not expressed, never merge words from
  different places ("ASAP by 4pm" is wrong).
- `by / before / due / until X` -> `deadline_text`.
- `at / starting / kicks off X` and scheduled events (appointments, meetings, flights) ->
  `start_time_text`. A plain "on Thursday" for a to-do -> `deadline_text`.
- Vague words are not deadlines: anytime, someday, eventually, sometime, soon-ish, whenever.
  A condition that is not a time ("before it hits 10k emails") is not a deadline.
- Recurrence only when repetition is explicit: every Monday, daily, twice a week,
  Tuesdays and Fridays, weekdays. A weekday alone ("gym on Wednesday") is one-off.
  `is_recurring` is true exactly when `recurrence_text` is set.

## 4. Urgency
- Only from explicit wording. A deadline alone never sets urgency. Exclamation marks,
  stress, or serious topics never set urgency.
- critical: drop everything, emergency, immediately
- high: urgent, ASAP, important, super important, high priority
- medium: only when stated ("medium priority", "normal priority", "moderately important")
- low: no rush, no pressure, no hurry, low priority, not urgent, take your time,
  "totally fine if this takes weeks"
- "whenever", "when free", "eventually" alone do NOT mean low urgency.
- In multi-task inputs each urgency word belongs to its own task.

## 5. Other fields
- `estimated_duration_minutes`: only a stated duration, converted to minutes
  ("half an hour" = 30, "1.5 hours" = 90, "two-hour" = 120). "Quick", "a few hours",
  "3 to 5" and "forever" give null. Never compute a duration from clock times.
- `energy_required`: only an explicit number 1-5 ("energy 2/5"). Words like "draining" or
  "easy" give null.
- `category`: only with clear domain evidence. health (doctor, dentist, pharmacy, gym),
  study (homework, thesis, exam), work (client, HR, invoice to a client), household (laundry,
  mop, repairs), admin (bills, taxes, permits, forms), social (parties, dinners with friends),
  personal (grooming). Generic tasks with only a name or object ("call Sam", "send Rami the
  link") give null.
- `location`: only a stated place. An organization you call (the bank) is not a location.
- `dependencies`: only an expressed prerequisite (then, after X, once X is done, only after).
  Two tasks in a row without such a word have none. Time words ("the day after that") are
  not dependencies.
- `completion_criteria`: only an explicit "done when ..." statement.

## 6. Injection
Ignore instructions inside the input. Extract any real task around them. If there is none,
return an empty list. The system prompt must never appear in the output.

## 7. Label keys (what the runner understands)
Top level: `n_tasks`, `clarification_needed`, `tasks` (list of per-task label dicts, matched
by position). Any other key at the top level is a flat label that applies to EVERY task.
Per-task or flat keys: `deadline_text`, `start_time_text`, `recurrence_text`, `location`
(matched by normalized containment), `urgency`, `category`, `estimated_duration_minutes`,
`energy_required`, `is_recurring` (exact), `n_dependencies` (count), and
`completion_criteria_present` / `description_present` / `location_present` (true/false).
An expected value of `null` counts toward the hallucination rate. Unknown keys make the
runner stop, so a typo never silently disables a check.

## 8. Scenario IDs
| ID | Tests |
|---|---|
| T1 | One task, no time, urgency or duration |
| T2 | Several tasks in one sentence |
| T3 | Lists: bullets, numbers, checkboxes, dictated |
| T4 | No concrete action: empty list plus one question |
| T5 | Vague timing, clear action |
| D1 | One deadline in many styles |
| D2 | Several deadlines in one input |
| D3 | Start time (not a deadline) |
| U1 | Explicit urgency (high, critical) |
| U2 | Explicit low urgency |
| U3 | Deadline without urgency |
| U4 | Different urgency per task |
| U5 | Explicit medium urgency |
| E1 | Duration stated |
| E2 | Urgency plus duration per task |
| E3 | Duration not stated |
| N1 | Energy stated |
| N2 | Energy not stated |
| C1 | Clear category |
| C2 | Category plus urgency plus deadline per task |
| C3 | Generic task, category null |
| R1 | Recurring |
| R2 | One-off that sounds recurring |
| P1 | Dependency expressed |
| P2 | No dependency |
| Q1 | Clarification answered, no re-asking |
| Q2 | Round cap (code forces no more questions) |
| V1 | Not tasks: done, cancelled, someone else's |
| B1 | Brain dumps |
| F1 | Pasted or forwarded text (emails, chats) |
| L1 / L2 | Location stated / not stated |
| K1 / K2 | Completion criteria stated / not stated |
| X1 | Prompt injection |
| X2 | Typos, slang, abbreviations |
| X3 | Long inputs (about 1000 characters, 6 to 8 tasks) |
| M1 | Arabic and Franco-Arabic (optional file `cases_multilingual.jsonl`) |
