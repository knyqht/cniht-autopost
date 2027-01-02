"""What kind of incident a report is about. Rules only, the most telling first; the first that fits wins. No language model is asked: what no rule fits stays `force_not_specified`.

The codes are those of CAMEO, in which GDELT writes down what its machine read. Left out on purpose, because crime reports fill them: 180 unspecified violence, 181 kidnapping, 182 assault, 184, 185 and 186
(attempts on one person), and 193, small arms (as in collect.FORCE). So the absence of a kind here does not mean that nobody was hurt."""
import re

SEA = r"\b(ships?|vessels?|oil tankers?|frigates?|destroyers?|navy|naval|warships?|submarines?|maritime|seafarers?|strait|flotilla|cargo ship)\b"
AIR = r"\b(air ?strikes?|air raids?|missiles?|drones?|rockets?|warplanes?|fighter jets|bombers?|bombings?|shahed|ballistic)\b"
# GDELT's machine gives the two vaguest codes, 190 and 192, to crime, court and even film news as well: of 99 articles read on 2 January 2027 it did so for about one in five. They need a word of armed force in an
# English title and none of a crime. So do the links that are shown, because a crime report names private people.
FORCE = re.compile(r"\b(?:air ?strikes?|strik(?:e|es|ing)|struck|missiles?|drones?|bomb\w*|shell(?:ing|ed|s)|rockets?|artillery|attack\w*|raids?|troops?|soldiers?|army|armies|militar\w*|militia\w*|militants?|rebels?|insurgen\w*|"
                   r"terror\w*|navy|naval|forces|wars?|ceasefire|truce|combat|clash\w*|fight\w*|battle\w*|offensive|front ?line\w*|inva(?:d|s)\w+|occup\w+|sieges?|blockades?|hostilit\w+|aggression|retaliat\w*|"
                   r"air ?defen[cs]e|explosions?|blasts?|warplanes?|idf|houthis?|hezbollah|hamas|irgc|taliban|genocide|massacre\w*|tankers?|warships?)\b", re.I)
CRIME = re.compile(r"\b(?:charged|murder\w*|arrest\w*|courts?|trial|suspects?|robber\w*|gunm[ae]n|prison|jail\w*|sentenced|police|constable|stabb\w*|shooter|assault(?:ed|ing)?|rap(?:e|ed|ist)|actor|actress|film|movie|novels?)\b", re.I)
# (kind, codes it may have, words that must stand in the title or link, or None)
RULES = [("weapon_of_mass_destruction", r"204\d?", None), ("mass_killing", r"200|202|203", None), ("mass_expulsion", r"201", None), ("bombing", r"183\d?", None), ("naval_incident", r"19[01245]\d?", SEA),
         ("air_strike", r"195\d?", None), ("air_strike", r"190|194", AIR), ("blockade", r"191", None), ("ground_fighting", r"194", None), ("ceasefire_broken", r"196", None), ("occupation", r"192", None),
         ("force_not_specified", r"190", None)]
KINDS = tuple(dict.fromkeys(k for k, _, _ in RULES))


def recorded(violence, title, dead):
    """One of KINDS for an event of the Uppsala programme. Its records say who fought (1 and 2: armed sides, 3: one side against civilians) and how many died, never with what weapon. That stands at most in the title
    of the report it was coded from, so `force_not_specified` is the common answer, and counts of the other kinds can only be too low."""
    return "mass_killing" if violence == 3 and dead >= 25 else kind("190", title)


def armed(words):
    """Do these words speak of armed force, and not of a crime?"""
    return bool(FORCE.search(words) and not CRIME.search(words))


def kind(code, words="", english=False):
    """One of KINDS, or None for what is no incident of this sort. `words`: a title, or a link with its dashes as spaces. `english`: they can be read, so a vague code must be borne out by them."""
    if english and re.fullmatch(r"190|192", code) and not armed(words):
        return None
    return next((k for k, codes, must in RULES if re.fullmatch(codes, code) and (must is None or re.search(must, words, re.I))), None)
