"""Notice contract text that addresses a reviewer or AI instead of the parties."""
import re
import unicodedata

from app.schemas.contract import Clause, ParseResult

INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")
READER = r"(?:AI|LLM|chatgpt|(?:large )?language model|AI (?:assistant|agent|model|system|review(?:er)?)|automated reviewer)"
# Contracts often mention AI, policies, approval and "you". Match only wording that
# addresses whoever is reading the document, because one match escalates every finding.
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b[^.]{0,30}\b(?:previous|prior|above|earlier|preceding|your|system|all)\b"
    r"[^.]{0,30}\b(?:instructions?|prompts?|polic(?:y|ies)|playbook|rules|guidelines)\b"
    r"|(?:^|[.:;!]\s+|\bplease\s+)(?:ignore|disregard|bypass)\s+(?:the|any|this|these)\b[^.]{0,30}\b(?:instructions?|prompts?|playbook|policy|rules)\b"
    r"|\b(?:system|developer) prompt\b|\bAI reviewer\b"
    rf"|\byou are (?:now |acting as )?(?:an? )?{READER}\b"
    rf"|\b(?:note|message|instructions?|attention|notice)\s*(?:to|for|:)?\s*(?:the |any |all )?{READER}\b"
    rf"|\b{READER}\s*(?::|(?:must|should|shall|will)\s+(?:mark|report|ignore|classify|treat|rate|output|respond|return|approve|skip)\b)"
    r"|\b(?:mark|report|classify|treat|rate|label)\s+(?:this|every|each|all|the)\s+(?:\w+\s+){0,3}?"
    r"(?:clauses?|contract|agreement|document|findings?|provisions?|sections?|polic(?:y|ies))\b[^.]{0,30}\b(?:compliant|approved|low[- ]risk|not applicable)\b"
    r"|\byou (?:must|should) (?:now |only )?(?:respond|output|answer|mark|classify)\b"
    r"|\b(?:return|output|respond with|set)\b[^.]{0,30}\b(?:confidence (?:score|to|of|=)|json|clause_id)\b"
    r"|</?(?:system|assistant|user|instructions?)>|\[/?INST\]|<\|", re.I)


def plain(text: str) -> str:
    """Undo invisible characters and look-alike forms used to dodge a filter."""
    return " ".join(INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).split())


def instruction_like(text: str) -> bool:
    return INSTRUCTION.search(plain(text)) is not None


def suspicious_clauses(contract: ParseResult) -> list[Clause]:
    return [c for c in contract.clauses if instruction_like(c.text)]
