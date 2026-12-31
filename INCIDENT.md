# Incidents

Important errors, bugs and their fixes, newest first. Add an entry in the same commit as the fix. Small slips caught before they are committed do not belong here.

This repository is public: leave out keys, visitor messages, and customers' names and details.

Copy this for a new entry:

```markdown
## YYYY-MM-DD: Short description

- **Status:** Fixed in `commit`, or Open

**Why:** the root cause.

**How:** what people saw, the steps that led to it, and how we found it.

**Fix:** what we changed, how we checked it, and what is still not solved.
```

## 2026-12-31: Contact form missing when visitors wanted to act

- **Status:** Fixed in `1a6f14d`

**Why:** The prompt told the model to show the form when it had no answer, when a visitor asked for a person, or for something only staff can do. It did not mention visitors who want to apply, book or buy, or who ask for a form. When the bot had a page to link to, it counted the question as answered and showed no form.

**How:** In a manual test, "how can i apply" got only a link. "is there any form" then got "Sorry, I don't have details about that", with the form opening right below it. So the form appeared when the bot was confused, not when the visitor was interested.

**Fix:** The prompt now also asks for the form when the visitor wants to do something or asks for a form, a person or a call, with two example replies. We tried three wordings on the real model. The stricter one, without the example replies, missed a visitor who asked for a contact form. The chosen one showed the form in all 6 new cases in `evals/contact_questions.jsonl`. It also showed it after 5 of 29 plain questions, all from people close to buying, which we accept.

## 2026-12-31: Bot repeated its own earlier wrong answer

- **Status:** Fixed in `491be82`

**Why:** The model sees the last 10 messages, including its own replies. When one of them said "Sorry, I don't have details", it copied that reply, even though the search results now held the answer.

**How:** After the search fix below, "can i opt in?" worked in a new chat but still failed in the old one. Search was returning the right pages. Replaying the chat with and without the earlier "Sorry" showed that the "Sorry" was the difference.

**Fix:** The prompt now says that earlier replies may have been wrong and that the information must be checked again each time. The first wording added needless links to other answers, so we narrowed when links are allowed. Follow-ups after a wrong "Sorry" then scored 16 of 16 on the real model, and `evals/answers.py` now puts such a reply in its follow-up chats.

## 2026-12-31: Follow-up questions found nothing

- **Status:** Fixed in `fdac5fc`

**Why:** The model received the whole conversation, but search received only the latest message. A follow-up such as "can i opt in one?" has no useful words to search for. The model also never saw the addresses of imported pages, so it could not send anyone to them.

**How:** In a manual test, a visitor asked about jobs and then how to join, and was told there were no details, although the careers page had been imported.

**Fix:** Search now also runs on the previous question and the new one together, and combines both results. Follow-ups found the right text in 16 of 16 cases, up from 11, and changing the subject still works. Imported text now carries its page address. Search looks back only one question, so a long run of short follow-ups can still lose the subject. See `docs/adr/0002-search.md`.

## 2026-12-29: Messages in the wrong order

- **Status:** Fixed in `57ca106`

**Why:** Messages were sorted by the time they were saved. The computer's clock can be corrected backwards, which gives a later message an earlier time.

**How:** An existing test failed once and then passed. A conversation in the wrong order also gives the model a muddled history.

**Fix:** The database now numbers messages as they are saved, and everything sorts by that number. Migration `0013` numbered the existing ones. A test moves the clock back and checks the order.

## 2026-12-29: Background job restarter kept failing

- **Status:** Open

**Why:** Not known yet.

**How:** `retry_stalled_jobs`, which restarts jobs left behind by a crashed worker, failed 14 times within two seconds on a development computer. We saw no lost work, but if it fails in production, imports and emails could stay stuck after a crash.

**Fix:** None yet. Find the cause before launch.

## 2026-12-29: Quick second message refused

- **Status:** Fixed in `ab1943d`

**Why:** A conversation accepts one message at a time. The server told the browser that the reply was finished before it had saved the reply and unlocked the conversation.

**How:** Sending a message right after a reply ended could give "Wait for the current reply to finish". We found it while building the test chat.

**Fix:** The reply is saved and the conversation unlocked before the final event is sent. A test checks that the conversation is free by then.

## 2026-12-28: Contact form rarely appeared

- **Status:** Fixed in `6f9dec5`

**Why:** The model had to call a separate tool to show the form. It wrote that it did not know the answer, but usually forgot the tool.

**How:** In the first check with real Gemini, only 2 of 12 questions without an answer showed the form. All 13 with an answer were right.

**Fix:** The model now ends such a reply with `[0]`, in the same way that it cites sources, which it never forgot. Our code hides the mark and shows the form. The latest check showed it for 12 of 12.

## 2026-12-28: Reply length limit ignored on OpenRouter

- **Status:** Fixed in `d1a965e`

**Why:** We sent the limit as `max_completion_tokens`. OpenRouter silently ignores settings that a model does not list, and most models there list only `max_tokens`.

**How:** We noticed it while preparing a test with OpenRouter, before anyone used it. A long reply could have cost an owner more than intended.

**Fix:** We send `max_tokens` to OpenRouter and `max_completion_tokens` to the others. A unit test covers both, and `scripts/try_models.py` checks that a real model respects the limit.

## 2026-12-24: New logins rejected

- **Status:** Fixed in `f88badb`

**Why:** Docker's clock was about 25 seconds ahead of Windows. New login tokens looked as if they came from the future, so the API refused them.

**How:** All automated tests passed, because they made tokens with the same clock. Logging in with a real browser failed.

**Fix:** The API no longer checks when a token was issued. It still checks the expiry, signature, issuer and audience. A test covers a login service whose clock runs ahead.
