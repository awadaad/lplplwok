"""Conservative admission of measured style priors, not identity verification.

The lexical index still discovers candidates. Admission asks whether the
requested subject has corroboration in the reviewed tags or observed content
of an actual measured example. Creator names, soundtrack titles, popularity,
free-form creative prompts and color/effect descriptions are not corroboration.
"""
import math
import re

# Broad production verbs, visual craft adjectives and words without subject
# discriminating power. Keep actual media/technique genres such as animation,
# typography, stop motion, sports and documentary. Never use these words as
# evidence that an unrepresented subject was measured.
WEAK = frozenset('''a an the and or but for to from in on at into out of with without
as by about around through across during over under up down this that these those
it its their them they you your my me our us i is are be have has want would could
should can please make create give show use using take turn build let get do get
edit editing edits clip clips video videos reel reels film sequence sequences montage
highlight highlights compilation short shorts scene scenes shot shots cut cuts
cutting footage visual visuals cinematic cinema dramatic emotional emotion touching
heartfelt moving beautiful cool interesting dynamic engaging polished quick fast
slow smooth stylish style styling technique techniques creative high quality
professional epic intense aggressive calming calm dark light lighting bright neon
color colour colorful colorful look looks feel feeling mood energy rhythm rhythmic
beat beats sync music song audio soundtrack lyrics lyrical text caption captions
transition transitions effect effects motion movement action camera angles
perspective perspectives format vertical landscape landscape-view horizontal storytelling
story stories narrative journey arc reveal payoff tension timing pacing starts
start end ending intro opening final beginning different best good better viral
popular trending inspire inspiration reference references ideas no particular
specific subject specified independent request requested type example content
thing things work works feature featuring focus centered concentrating centered
portrait person people character characters world group collection lookbook
sample samples process steps detail details closeup close-ups transformation
application preparation preparing trip holiday vacation tour journey travelogue
face facial colony various own local natural live performing performance
'''.split())

# Small general-purpose concept normalizations; no person-name, title, source
# ID or corpus-specific lookup table. Distinct sports and scene genres do not
# inherit each other's meaning (e.g. "court" cannot establish basketball).
CONCEPTS = {
    'cycle': 'bicycle bicycles bike bikes biking cyclist cyclists cycling',
    'football': 'football soccer footballer footballers',
    'basketball': 'basketball basketballer basketballers hoops',
    'rapping': 'rap rapper rappers rapping emcee emcees hiphop',
    'automotive': 'car cars automobile automobiles automotive vehicle vehicles supercar supercars',
    'gym': 'gym fitness bodybuilding weightlifting weightlifter weightlifters',
    'makeup': 'makeup cosmetic cosmetics',
    'pregnancy': 'pregnancy pregnant prenatal maternity childbirth',
    'planetary': 'planet planets planetary',
    'pastry': 'pastry pastries baker bakers baking',
    'animation': 'animation animations animated cartoon cartoons',
    'graphic_design': 'graphics graphic',
    'typography': 'typography typeface typefaces lettering letterform letterforms',
    'athletics': 'athletics athlete athletes athletic',
    'commercial': 'advert advertises advertising advertisement advertisements commercial commercials',
    'coastal': 'coastal coast coasts seaside shore shoreline',
    'urban': 'urban city cities cityscape cityscapes',
    'italy': 'italy italian',
    'norway': 'norway norwegian',
}
ALIASES = {x:k for k,values in CONCEPTS.items() for x in values.split()}
PHRASES = (
    (r'\b(?:stop[ -]frame|stop[ -]motion)\b','stop_motion'),
    (r'\bhip[ -]hop\b','hiphop'),
    (r'\b(?:motion design|motion graphics|graphic motion)\b','graphic_design'),
    (r'\b(?:solar system)\b','planetary'),
    (r'\btime[ -]?lapse\b','timelapse'),
)


def subject_terms(value):
    text = str(value or '')[:1000].casefold()
    text = re.sub(r'https?://\S+', ' ', text)
    # The explicit song option is not a content request; do not treat any
    # soundtrack name as a subject or rely on it for subject corroboration.
    text = re.split(r'\b(?:song|music|sound|audio)\s*[:=]', text, maxsplit=1)[0]
    for pattern, word in PHRASES:
        text = re.sub(pattern, word, text)
    result = set()
    for t in re.findall(r'[^\W]+', text):
        if len(t)<2 or t.isdigit() or t in WEAK or re.fullmatch(r'\d+(?:s|sec|secs|seconds)',t):
            continue
        # Modest plural handling; no fuzzy person-name guessing.
        t=ALIASES.get(t,t)
        if t.endswith('ies') and len(t)>4:
            t=t[:-3]+'y'
        elif t.endswith('s') and len(t)>3 and not t.endswith(('ss','us','is')):
            t=t[:-1]
        if t not in WEAK:
            result.add(t)
    return result


def anchors(topic='', brief='', subject=''):
    """Use explicit topic/person, falling back only to the owner's brief.

    Search expansion (song, suggested style, external metadata) is excluded.
    A generic style-only topic may still have an explicit measured technique;
    unknown subject words remain constraints rather than being guessed away.
    """
    topic_terms=subject_terms(topic)
    subject_words=subject_terms(subject)
    return topic_terms | subject_words or subject_terms(brief)


def lookup_terms(required):
    """Expand only subject concepts for recall; never add soundtrack/style hints.

    This is still metadata retrieval, not proof of match.  The coverage test
    uses normalized content terms separately. Cap expansion deterministically.
    """
    result=[]
    for t in sorted(required):
        variants=[t,t+'s']
        if t.endswith('y'): variants.append(t[:-1]+'ies')
        variants.extend(CONCEPTS.get(t,'').split())
        for v in variants:
            for w in re.findall(r'[^\W_]+',v):
                if len(w)>1 and w not in result:
                    result.append(w)
    return result[:96]


def evidence_terms(row):
    profile=row.get('profile') or {}
    ai=profile.get('ai') or {}
    # Only operator-reviewed curated tags are corroboration; provider
    # metadata from a numeric-only licensed profile cannot establish subject.
    tags=(row.get('tags') or []) if row.get('mode')=='curated-visual-only' else []
    tags=[t for t in tags if isinstance(t,str)] if isinstance(tags,list) else []
    return subject_terms(' '.join([*tags[:25],str(ai.get('content') or '')]))


def permits(row,required,coverage=1.0):
    """Only a measured profile can cast a quantitatively matched style vote."""
    if not required or not row.get('profile') or row.get('mode') not in (
            'local-authorized','licensed-visual-only','curated-visual-only'):
        return False
    matched=len(required & evidence_terms(row))
    return matched>=max(1,math.ceil(len(required)*coverage))
