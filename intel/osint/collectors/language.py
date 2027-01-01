"""Which language a short text is in, and its translation into English."""
import re

SCRIPTS = [("he", "\u0590-\u05ff"), ("ko", "\uac00-\ud7af"), ("ja", "\u3040-\u30ff"), ("zh", "\u4e00-\u9fff"), ("ar", "\u0600-\u06ff"), ("ru", "\u0400-\u04ff"), ("el", "\u0370-\u03ff")]
COMMON = {"en": "the of and to in is for on with from at by", "es": "el la los las de en que y por con para una del", "fr": "le la les des et en du une est dans pour sur",
          "de": "der die das und ist von mit den im auf ein nicht", "tr": "ve bir bu için ile olarak da de olan", "pl": "w i na z do nie się jest że od"}


def detect(text):
    """A two-letter code, or "und" when it cannot be told."""
    letters = len(re.findall(r"[^\W\d_]", text)) or 1
    for code, chars in SCRIPTS:
        if len(re.findall(f"[{chars}]", text)) / letters > .3:
            if code == "ar" and re.search("[\u067e\u0686\u0698\u06af\u06cc\u06a9]", text):
                return "fa"
            if code == "ru" and re.search("[\u0456\u0457\u0454\u0491]", text, re.I):
                return "uk"
            return "ja" if code == "zh" and re.search("[\u3040-\u30ff]", text) else code
    words = re.findall(r"[^\W\d_]+", text.lower())
    score = {k: sum(w in v.split() for w in words) for k, v in COMMON.items()}
    best = max(score, key=score.get)
    return best if score[best] >= 2 and sorted(score.values())[-2] < score[best] else "und"


class Translator:
    """Workers AI, model m2m100. Without its keys nothing is translated, and the caller says so."""
    URL = "https://api.cloudflare.com/client/v4/accounts/{}/ai/run/@cf/meta/m2m100-1.2b"

    def __init__(self, ctx):
        self.ctx, self.account, self.token = ctx, ctx.registry.secret("CF_ACCOUNT_ID"), ctx.registry.secret("CF_AI_TOKEN")

    def english(self, text, lang):
        """(text in English, its provenance), or (None, None)."""
        if not (self.account and self.token) or lang == "und":
            return None, None
        r = self.ctx.fetch.ask("POST", self.URL.format(self.account), headers={"Authorization": f"Bearer {self.token}"}, body={"text": text[:1000], "source_lang": lang, "target_lang": "en"})
        return r.json()["result"]["translated_text"], r.provenance
