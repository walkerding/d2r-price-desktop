"""Total poison damage on a small charm, independent of duration."""
import re
import unicodedata

_DURATION = re.compile(r"\d+(?:\.\d+)?\s*(?:秒|seconds?|secs?|s(?![a-z]))", re.I)
_LABEL = r"(?:毒素伤害|毒性伤害|毒伤害|毒伤|毒(?!素?抗|素?抵|素?持续|素?时间|素?技能|系|珠|素?长度)|poison\s*damage|psn|pd)"
_NUMBER = r"(?<![\d.])(\d+)(?![\d.%％])"
_BEFORE = re.compile(_NUMBER + r"\s*点?\s*" + _LABEL, re.I)
_AFTER = re.compile(_LABEL + r"\s*[:：+]?\s*" + _NUMBER, re.I)
_MAX_SC = re.compile(r"(?<![\d.])451\s*(?:小型护身符|小符|sc\b)|(?:小型护身符|小符|\bsc)\s*451(?![\d.%])", re.I)


def total(text, *, listing=False):
    text = _DURATION.sub(" ", unicodedata.normalize("NFKC", text))
    text = re.sub(r"毒素抗性|毒抗|抗毒|毒素抵抗|毒素持续时间", " ", text)
    hits = {int(n) for n in _BEFORE.findall(text)}
    if not hits:
        hits = {int(n) for n in _AFTER.findall(text)}
    if len(hits) == 1:
        return hits.pop()
    if not hits and listing and _MAX_SC.search(text):
        return 451
    return None
