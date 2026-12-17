"""이름 다듬기와, 이름 앞뒤에서 '출연했다'는 신호를 찾는 규칙."""
import re
import unicodedata

# ---- 이름 다듬기 ----------------------------------------------------------

TITLES = re.compile(
    r"^(?:(?:dr|prof|professor|sen|senator|rep|representative|gov|governor|congressman|congresswoman|president|former"
    r"|coach|judge|comedian|author|actor|actress|journalist|host|mayor|secretary|attorney|gen|general|lt|col|sir"
    r"|mr|mrs|ms|st|chef|rabbi|pastor|rev)\.?\s+)+", re.I)
DEGREES = re.compile(r"(?:,?\s+(?:phd|ph\.d\.?|md|m\.d\.?|jr\.?|sr\.?|lcsw|lmft|rd|dpt|esq\.?))+$", re.I)
JOB_AFTER = re.compile(r"\s+(?:Actor|Actress|Comedian|Author|Writer|Journalist|DPT|Host|Founder|CEO)$")
NOT_A_NAME = re.compile(
    r"\d|[@/&|:]|\b(podcast|show|episode|book|inc|llc|university|instagram|youtube|patreon|spotify|apple|marathon"
    r"|the|and|of|for|your|my|his|her|adhd|trump'?s|news|daily|club|running|academy|media|network|house|court|street"
    r"|county|amazon|linkedin|facebook|twitter|tiktok|substack|prize|award|medal|substacks|series|season|parts?"
    r"|special|live|olympics?|senate|congress|court|law|center|ted|talk|talks|reset|spring|joy|links?)\b", re.I)
SMALL_WORDS = ("de", "van", "von", "der", "la", "le", "di", "da", "del", "bin", "al")


def clean(name):
    """직함, 학위, 따옴표, 소유격을 걷어낸 이름"""
    name = re.split(r"\n| [-–—|] ", name)[0]
    name = unicodedata.normalize("NFKC", name).replace("’", "'").strip(' \n"“”.,:;|-–—()[]*#')
    name = re.sub(r"'s?$", "", name)
    name = TITLES.sub("", name)
    name = DEGREES.sub("", name)
    name = JOB_AFTER.sub("", name)
    return re.sub(r"\s+", " ", name).strip(" .,")


def looks_like_name(name):
    words = name.split()
    return (2 <= len(words) <= 4 and not NOT_A_NAME.search(name) and not name.isupper()
            and all(w[0].isupper() or w.lower() in SMALL_WORDS for w in words))


def key(name):
    """비교용 이름: 악센트를 떼고 소문자로"""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", name.lower().replace("-", " ")).strip()


# ---- 출연 신호 ------------------------------------------------------------

TITLED = (r"(?:dr|prof|professor|sen|senator|rep|representative|gov|governor|congressman|congresswoman|mayor|coach"
          r"|mr|ms|mrs|gen|general|judge|pastor|lt|col)\.?")

# 이름 바로 앞: "joined by", "sits down with", "our guest is"
BEFORE = re.compile(
    r"(?:joined (?:once again |again |today |this week |in studio |by phone )?by"
    r"|guests?(?: today| this week)?(?: is| are|:|,)?|special guest|welcom(?:e|es|ed|ing)(?: back)?"
    r"|s(?:it|its|at|itting) down(?: again)?(?: today| this week)? with"
    r"|(?:talk|talks|talked|talking|speak|speaks|spoke|speaking|chat|chats|chatted|chatting) (?:to|with)"
    r"|interview(?:s|ed|ing)?(?: with)?|conversation with|featur(?:ing|es|ed)|\bfeat\.?|\bft\.?|\bw/"
    r"|brings? (?:on|in|back)|(?:we['’]ve|we have|i['’]ve) got|brought? on(?: an expert,?)?|hear from"
    r"|guests?(?: links?)?:)\s*(?:with\s+)?$", re.I)

# 이름 바로 뒤: "joins the show", "stops by" (마지막 하나는 Conan 채널이 되풀이하는 문구)
AFTER = re.compile(
    r"^\W{0,3}(?:\([^)]{0,40}\)\s*)?(?:,[^.;!?]{0,110},\s*)?(?:also |now |then |later |both |all )?"
    r"(?:joins\b|joined\b|join (?:me\b|us\b|host\b|the (?:show|pod)|[A-Z][a-z]+ (?:to|for|on)\b|[A-Z][a-z]+ [A-Z])"
    r"|stops? by|stopped by|drops? by|is (?:here|back|my guest|our guest|on the (?:show|podcast))|are (?:here|back)"
    r"|sits? down|returns? to|comes? (?:on|back)|calls? in|feels?\b.{0,60}being Conan)", re.I)

# 이름 뒤 동작: "breaks down", "shares". 약한 신호라 조건을 더 붙여 쓴다
AFTER_WEAK = re.compile(
    r"^(?:[’']s)?\s*(?:\([^)]{0,40}\)\s*)?(?:,[^.;!?]{0,140},\s*)?(?:also |now |then |later |both |all )?"
    r"(?:digs? into|breaks? down|dives? into|weighs? in|discuss(?:es)?|shares?|explains?|talks?|chats?|unpacks?"
    r"|walks? (?:us|me)|tells? (?:us|me)|reacts?|opens? up|reveals?|describes?|reflects?|teaches|offers?|drops? in"
    r"|on the (?:pod|show|podcast)|on (?:his|her|their|the|why|how)\b|about\b)", re.I)

TITLE_WITH = re.compile(
    r"(?:\bwith|\bw/|\bft\.?|\bfeat\.?|featuring|\bguest:?)\s*"
    r"(?:dr\.?|prof\.?|professor|coach|sen\.?|rep\.?|gov\.?)?\s*$", re.I)
TITLE_NUMBER = re.compile(r"^#?\s*\d+\s*[-–:.]\s*$")   # "#12 - 이름"
PROMO = re.compile(r"^\s*(?:introducing:?[^|]{0,60}podcast|trailer|coming soon|listen now)\b", re.I)

# 이름 인식이 놓친 이름을 문맥으로 찾는다: "with Mara Ellison"
NAME_BY_CONTEXT = re.compile(
    r"(?:\b[Ww]ith|\bw/|\b[Jj]oined(?: today)? by|\b[Ww]elcomes?|\b(?:chats?|talks?|speaks?|sits down) with"
    r"|\b[Gg]uest(?: is)?:?|^)\s+(?:Dr\.?\s+)?"
    r"((?:[A-Z][a-z’'\-]+[A-Za-z’'\-]*)(?:\s+(?:de|van|von|der|la|Mc))?(?:\s+[A-Z][A-Za-z’'\-]+){1,2})")


def cue_before(text):
    """이름 앞의 직함과 소속을 한 낱말씩 걷어내며 출연 신호가 나오는지 본다. 문장이 끊기면 멈춘다.

    "joined by Cockroach Labs CEO Spencer Kimball" → CEO, Labs, Cockroach를 걷어내면 "joined by"가 나온다.
    걷어낸 낱말 수를 돌려준다. 신호가 없으면 None.
    """
    for i in range(15):
        if BEFORE.search(text):
            return i
        word = re.search(r"(?:(?:U\.S\.|" + TITLED + r")|[\w\-’'&/]+[,’']?)\s*$", text, re.I)
        if not word or not word.group(0).strip():
            return None
        text = text[:word.start()]
        if re.search(r"[.!?;:]\s*$", text) and not re.search(r"(?:guests?|with):\s*$", text, re.I):
            return i + 1 if BEFORE.search(text) else None
    return None


def names_only_title(title):
    """제목 전체가 이름 나열이면 그 이름들 ("A & B", "A, B & C")"""
    parts = [clean(re.sub(r"^\s*" + TITLED + r"\s+", "", x, flags=re.I))
             for x in re.split(r"\s*(?:,|&|\+| and )\s*", title)]
    return {key(x) for x in parts} if len(parts) >= 2 and all(looks_like_name(x) for x in parts) else set()


def positions(text, name):
    """글에서 이름이 나온 모든 자리"""
    pattern = r"(?<![\w])" + re.escape(name).replace(r"\ ", r"\s+") + r"(?![a-z])"
    return [(m.start(), m.end()) for m in re.finditer(pattern, text)]
