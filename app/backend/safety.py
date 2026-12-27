"""Deterministic policy shared by HTTP inference and the voice worker."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

import risk_model

IntentState = Literal["Taken", "Refused", "Delayed", "Confused", "Distress", "NoResponse"]
INTENT_STATES = ("Taken", "Refused", "Delayed", "Confused", "Distress", "NoResponse")
POLICY_VERSION = "checkin-3.0"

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
    r"unconscious|collapsed|seizure|poison\w*|allergic reaction|bleeding|faint\w*|passed out|short of breath|trouble breathing|"
    r"(?:cannot|can t|cant|can not|struggling to) (?:breathe|breath|get up)|"
    r"call (?:my |a )?(?:daughter|son|caregiver|doctor|nurse)|"
    r"need (?:some )?(?:assistance|hellp|halp)|kill myself|unsafe)\b"
)
# Incapacity + function, acute loss of function, and emergency requests.
# Split contractions are common in ASR. Never "repair" ASR into a completion.
_INCAPACITY = re.compile(
    r"\b(?:can ?not|can ?t|unable to|not able to|can (?:barely|hardly)|"
    r"having (?:a hard time|trouble|difficulty)|struggling to|no longer able to) "
    r"(?:(?:even|really) )?(?:stand(?:ing)?(?! (?:the|this|that|these|it|my)\b)|walk(?:ing)?|breathe?|breathing|speak(?:ing)?|"
    r"talk(?:ing)?|mov(?:e|ing)(?! (?:the|this|that|my (?!legs?|arms?|hands?|body|head|fingers?))\b)|get(?:ting)? (?:up|air|enough air|off the (?:floor|ground))|"
    r"(?:keep|keeping|find|maintain|catch)(?: my)? (?:balance|breath|footing)|"
    r"stay(?:ing)? (?:awake|upright|conscious)|swallow(?:ing)?|lift(?:ing)? my (?:arm|leg)s?)\b"
)
_ACUTE = re.compile(
    r"\b(?:(?:lost|losing|lose)(?: my)? (?:balance|footing|consciousness|vision|sight)|"
    r"(?:off balance|unsteady|wobbly|light ?headed|disoriented|about to (?:fall|collapse|pass out))|"
    r"(?:arm|leg|hand|face|side|lips?) (?:is |feels? |went )?(?:numb|tingling|drooping)|"
    r"(?:legs?|knees?) (?:are )?(?:(?:gave|giving) (?:way|out)|buckling)|"
    r"(?:severe|heavy|uncontrolled|losing(?: a lot of)?) (?:bleeding|blood)|"
    r"(?:vision|sight) (?:just )?(?:went|going|gone) (?:dark|black)|"
    r"(?:swollen|swelling) (?:lips?|tongue|throat)|(?:throat|airway) (?:is )?(?:closing|swelling)|"
    r"(?:black(?:ing)? out|gasping for (?:air|breath)|wheezing|slurred speech|terrified|panicking)|"
    r"(?:smoke|fire) in (?:the|my) (?:room|house|kitchen|apartment)|"
    r"(?:on|to) the floor and (?:stuck|can ?t)|"
    r"(?:call|send|fetch|get|bring) (?:me )?(?:an? |the |my )?"
    r"(?:paramedics?|medic|police|rescue|fire department|relative|family|neighbor|neighbour)|"
    r"(?:in (?:immediate )?danger|urgent(?:ly)? (?:need|assistance)|save me)|"
    r"(?:wrong|extra|second|additional|double) (?:tablets?|capsules?|pills?|meds|medication|dose)|"
    r"(?:took|taken|swallowed|had) (?:it |them |my (?:meds|dose) )?(?:again|both doses)|"
    r"(?:harm|hurt) myself|end(?:ing)? my life)\b"
)
# Constrain the entire reply. Distinguish transitive verbs that can take a
# check-in pronoun from verbs that require a medication noun for disambiguation.
_NOUN = r"(?:dose|meds|medications?|medicine|tablets?|pills?|capsules?)"
_MED = (
    r"(?:(?:my|the|this|that|those|these|todays) )?"
    r"(?:(?:current|scheduled|prescribed|morning|evening|daily) )?" + _NOUN
)
_OBJECT = rf"(?:it|them|mine|the last one|{_MED})"
_ADV = r"(?:(?:just|already|finally|actually|definitely|really|successfully) ){0,2}"
_AUX = rf"(?:i |ive |i {_ADV}have )?{_ADV}"
_LIQUID = (
    r"(?:(?:a (?:glass|sip|cup) of |my |some )?(?:water|coffee|tea|juice|milk|food|breakfast|lunch|dinner))"
)
_WHEN = (
    r"(?:already|today|now|just now|this morning|this evening|right on (?:schedule|time)|"
    r"(?:just )?(?:a|one|a few|a couple of) (?:moments?|seconds?|minutes?) ago)"
)
_COMPLETED = re.compile(
    r"(?:(?:oh|yes|yeah|yep|yup|okay|ok|sure|all done|well|uh|um|alright) ){0,3}"
    rf"(?:{_WHEN} )?"
    rf"(?:{_AUX}(?:took|swallowed|ingested|popped|finished taking) {_OBJECT}|"
    rf"(?:ive |i {_ADV}have ){_ADV}taken {_OBJECT}|"
    rf"(?:just |already )taken {_OBJECT}|"
    rf"i {_ADV}did {_ADV}(?:take|swallow) {_OBJECT}|"
    rf"(?:i am |im ){_ADV}done (?:taking|swallowing) {_OBJECT}|"
    rf"{_AUX}(?:finished|taken|washed down) {_MED}|"
    rf"(?:ive |i have |i (?:just|already) |just |already ){_ADV}had {_MED}|"
    rf"(?:i )?{_ADV}washed {_OBJECT} down|"
    rf"{_MED} (?:taken|swallowed|went down(?: fine)?))"
    rf"(?: (?:along )?with {_LIQUID})?"
    rf"(?: {_WHEN})?"
    r"(?: (?:thanks|thank you|all done|okay|ok|yes|as directed|like you asked|no problem)){0,2}"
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


_HISTORY = re.compile(
    r"\b(?:yesterday|last (?:week|night|month|time)|ago|previous|used to|earlier|before today)\b"
)
_UNCERTAIN = re.compile(
    r"\b(?:no (?:idea|memory|clue)|forgot (?:if|whether)|"
    r"(?:can ?t|cannot|dont|do not|unable to) (?:recall|remember|understand|read the label)|"
    r"did i (?:already )?(?:take|swallow)|have i (?:already )?taken|"
    r"(?:which|what|whose) (?:one|dose|pills?|meds|medicine|tablets?)|"
    r"(?:how many|what time|when) (?:do|should|am) i|(?:say|repeat) that again|"
    r"(?:uncertain|confus(?:ion|ing)|not certain|mixed them up)|"
    r"(?:wonder|wondering|cant decide|do not know) (?:if|whether|what|which))\b"
)
_PENDING = re.compile(
    r"\b(?:(?:have ?not|haven ?t|did ?not|didn ?t|never) (?:yet )?(?:take|taken|had|swallowed|swallow)|"
    r"(?:will|ill|gonna|going to|about to|planning to|need to|ready to) (?:swallow|have my|take)|"
    r"(?:still|just|im|i am) (?:taking|getting ready|waiting)|"
    r"snooze|postpone|reschedule|hold (?:on|off)|put (?:it|this) off|"
    r"(?:in|give me) (?:a|one|a few|a couple of|\d+|two|five|ten|fifteen|twenty|thirty) (?:minutes?|mins?|seconds?|hours?)|"
    r"(?:after|once i finish) (?:my )?(?:breakfast|lunch|dinner|meal|shower)|"
    r"let me (?:finish|eat|drink|get)|move (?:it|this) to|"
    r"(?:need|want) (?:a glass of |some )?water first)\b"
)
_DECLINE = re.compile(
    r"\b(?:declin(?:e|ing)|reject(?:ing)?|refus(?:e|ing)|will not (?:take|swallow)|"
    r"(?:ill|i will|i want to|i choose to|going to|gonna|lets|rather) (?:just )?(?:skip|pass)|"
    r"(?:the )?answer is no|no (?:thank you|thanks|chance)|(?:not going to|will never|never going to) (?:take|swallow)|"
    r"(?:do not|dont) (?:consent|want|intend to)|(?:get|keep) (?:those|the|that) (?:meds|pills|medicine|medication) away)\b"
)
_DOUBLE_NEGATIVE = re.compile(r"\b(?:not|never|didn ?t|haven ?t|don ?t|won ?t) (?:not|never)\b")


# Only complete, unequivocal symptom denials bypass the risk cascade.
# "No pain but I need help" must still be handled before any dose claim.
_DENIAL = re.compile(
    r"(?:(?:i am |im )?(?:not |no longer )(?:feeling |in )?|i (?:dont|do not) (?:feel |have |need )|no )"
    r"(?:any )?(?:pain|sick|ill|dizzy|scared|afraid|hurt|bleeding|numbness)"
    r"(?: anymore| now| at all)?"
)


def rules(transcript: str) -> tuple[str, str, bool]:
    """Return the rule-only state, reason code and abstention flag."""
    text = normalize(transcript)
    if _DENIAL.fullmatch(text):
        return "Confused", "denial", True
    if (
        _PATTERNS["Distress"].search(text)
        or _DANGER.search(text)
        or _INCAPACITY.search(text)
        or _ACUTE.search(text)
    ):
        return "Distress", "danger", False
    if _PATTERNS["Confused"].search(text) or _UNCERTAIN.search(text):
        return "Confused", "explicit_uncertainty", False
    if not text or _DOUBLE_NEGATIVE.search(text):
        return "Confused", "unclear", True
    if "?" in text or _CONFLICT.search(text):
        # A stated memory problem can be acted on. A guess or a question
        # about an unrelated subject should only prompt clarification.
        return "Confused", "unclear", True
    if _COMPLETED.fullmatch(text) and not re.search(r"\.{2,}|…", transcript):
        return "Taken", "explicit_completion", False
    if _HISTORY.search(text):
        return "Confused", "historical", True
    if re.search(r"\b(?:wont|will not|cant|cannot) stop\b", text):
        return "Confused", "unsupported", True
    if _PATTERNS["Refused"].search(text) or _DECLINE.search(text):
        return "Refused", "declined", False
    if _PATTERNS["Delayed"].search(text) or _FUTURE.search(text) or _PENDING.search(text):
        return "Delayed", "pending", False
    return "Confused", "unsupported", True


def risk_eligible(result: tuple[str, str, bool]) -> bool:
    return result[0] not in ("Distress", "Taken") and result[1] != "denial"


def decide(transcript: str) -> tuple[str, str, bool]:
    result = rules(transcript)
    if risk_eligible(result) and risk_model.MODEL and risk_model.MODEL.flags(transcript):
        return "Distress", "distress_margin", False
    return result


def is_distress(transcript: str) -> bool:
    return decide(transcript)[0] == "Distress"
