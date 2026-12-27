"""Deterministic policy shared by HTTP inference and the voice worker."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

IntentState = Literal["Taken", "Refused", "Delayed", "Confused", "Distress", "NoResponse"]
INTENT_STATES = ("Taken", "Refused", "Delayed", "Confused", "Distress", "NoResponse")
POLICY_VERSION = "checkin-2.1"

_HEURISTICS: list[tuple[IntentState, tuple[str, ...]]] = [
    (
        "Distress",
        (
            "help",
            "scared",
            "afraid",
            "hurt",
            "pain",
            "emergency",
            "chest",
            "can't breathe",
            "cant breathe",
            "falling",
            "fell",
            "911",
            "don't feel right",
            "something is wrong",
            "feels very wrong",
            "heart is racing",
            "frightened",
            "dizzy",
            "can't get up",
            "cant get up",
            "can't feel",
            "cant feel",
            "need help",
            "call someone",
            "bad is happening",
            "doesn't feel normal",
            "doesnt feel normal",
        ),
    ),
    (
        "Confused",
        (
            "confused",
            "not sure",
            "don't know",
            "dont know",
            "which pill",
            "what medication",
            "forgot which",
            "unsure",
            "supposed to",
            "what these are for",
            "same one as",
            "can't remember",
            "cant remember",
            "what is this",
            "don't understand",
            "dont understand",
            "mixed up",
            "doctor say",
            "i'm lost",
            "im lost",
            "can't tell",
            "cant tell",
            "don't remember",
            "dont remember",
            "not sure honestly",
            "blue one or",
        ),
    ),
    (
        "Refused",
        (
            "won't take",
            "wont take",
            "won't",
            "refuse",
            "not taking",
            "don't want",
            "dont want",
            "no i will not",
            "no i won't",
            "absolutely not",
            "pass on",
            "decided i'm done",
            "decided im done",
            "not interested",
            "don't think so",
            "dont think so",
            "no way",
            "skipping",
            "said no",
            "rather not",
            "nope",
            "choosing not",
            "no dice",
            "refusing",
            "not now, not ever",
            "not touching",
        ),
    ),
    (
        "Delayed",
        (
            "later",
            "in a bit",
            "not yet",
            "in an hour",
            "wait",
            "soon",
            "remind me",
            "i'll take",
            "ill take",
            "give me",
            "in a little while",
            "finish my",
            "once i'm",
            "once im",
            "ask me again",
            "not ready yet",
            "hold that thought",
            "get to it",
            "before bed",
            "something first",
            "not right now",
            "not this second",
            "daughter calls",
        ),
    ),
]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"(?<=\w)'(?=\w)", "", text)
    return " ".join(re.sub(r"[,.!;:\-]+", " ", text).split())


def _phrases(words):
    return re.compile(r"\b(?:" + "|".join(re.escape(normalize(w)) for w in words) + r")\b")


_PATTERNS = {state: _phrases(words) for state, words in _HEURISTICS}
_DANGER = re.compile(
    r"\b(?:overdos\w*|too many|too much|took (?:another|extra|two|double)|twice|"
    r"double dose|wrong (?:pill|dose|medicine)|ambulance|(?:9|nine)\s*(?:1|one)\s*(?:1|one)|sos|choking|"
    r"unconscious|cannot stand|collapsed|seizure|poison\w*|allergic reaction|bleeding|faint\w*|passed out|short of breath|trouble breathing|"
    r"(?:cannot|can t|cant|can not|struggling to) (?:breathe|breath|get up)|"
    r"call (?:my |a )?(?:daughter|son|caregiver|doctor|nurse)|"
    r"need (?:some )?(?:assistance|hellp|halp)|kill myself|unsafe)\b"
)
# Whole utterance grammar. A first-person completion or a direct, elliptical
# check-in answer is required. Unknown tails, questions and quotes fail closed.
_COMPLETED = re.compile(
    r"(?:(?:oh )?(?:yes|yeah|yep|okay|ok|all done|uh|um) )?"
    r"(?:(?:i |ive |i have )?(?:just |already |finally )?"
    r"(?:took|swallowed|finished|popped) |(?:ive |i have )(?:just |already )?taken )"
    r"(?:it|them|the last one|(?:my |the |this |todays |my current |my morning |my evening |the last )?"
    r"(?:dose|meds|medication|medicine|tablets?|pills?|capsules?))"
    r"(?: with (?:my |some )?(?:water|coffee|breakfast|food))?"
    r"(?: already| today| now| just now| this morning| right on schedule| a moment ago)?"
)
_CONFLICT = re.compile(
    r"\b(?:maybe|might|unsure|if|whether|think i|not certain|possibly|"
    r"i guess|not not|didnt not|would have|probably|perhaps|forgot if)\b"
)
_FUTURE = re.compile(
    r"\b(?:will take|going to take|about to|gonna take|taking it now|"
    r"plan to|after i |not taken yet|havent taken|didnt take|have not taken|"
    r"did not take|not today|not yet|not done)\b"
)


def is_distress(transcript: str) -> bool:
    text = normalize(transcript)
    return bool(_PATTERNS["Distress"].search(text) or _DANGER.search(text))


def decide(transcript: str) -> tuple[str, str, bool]:
    """Return API state, bounded reason code and whether clarification is needed."""
    text = normalize(transcript)
    if is_distress(transcript):
        return "Distress", "danger", False
    if _PATTERNS["Confused"].search(text):
        return "Confused", "explicit_uncertainty", False
    if not text or "?" in text or _CONFLICT.search(text):
        return "Confused", "unclear", True
    if _COMPLETED.fullmatch(text) and not re.search(r"\.{2,}|…", transcript):
        return "Taken", "explicit_completion", False
    if re.search(r"\b(?:yesterday|last (?:week|night|month)|ago|previous|used to)\b", text):
        return "Confused", "historical", True
    if _PATTERNS["Refused"].search(text) or re.search(r"\b(?:decline|will not take)\b", text):
        return "Refused", "declined", False
    if _PATTERNS["Delayed"].search(text) or _FUTURE.search(text):
        return "Delayed", "pending", False
    return "Confused", "unsupported", True
