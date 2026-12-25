"""Conservative explicit sports scene admission for measured style priors.

Narrow post-ranking filter; broad or unrelated advice remains explicitly advisory.
The vocabulary and request logic are exactly the independently measured review policy.
No inference of identity, motion action beyond evidence, or quality.
"""
import re

# Common domain terms, not a threshold fitted to a held-out query's score. A
# named sport family narrows available evidence; generic "football" stays
# ambiguous unless a soccer or gridiron scene term actually resolves it.
FAMILIES={
 'basketball':r'\b(?:basketball|nba|wnba|hoops?|tip.off|three.point|slam.dunk|free.throw)\b',
 'gridiron':r'\b(?:american football|nfl|gridiron|quarterback|wide receiver|touchdown|field goal|minicamp)\b',
 'soccer':r'\b(?:soccer|fifa|uefa|goalkeeper|goalie|spot.kick|penalty shoot.out|offside|var decision)\b',
 'motorsport':r'\b(?:motorsport|motor race|kart(?:ing|s|sport)?|rally|formula (?:1|one)|race car|lowrider|car(?:s)?|automobile|motorcycle|drift(?:ing)?)\b',
 'winter':r'\b(?:winter sport|snowboard(?:er|ing)?|ski(?:er|ing|bob| bicycle| bike)?s?|downhill race on snow)\b',
 'board':r'\b(?:skateboard(?:er|ing)?|longboard(?:ing)?|surf(?:ing|er)?s?)\b',
}
# Action and context evidence is deliberately more specific than the sport.
# Generic edit/hype words don't satisfy one of these explicit scene requests.
SCENES={
 'practice':r'\b(?:practic(?:e|es|ing)|training|warm[ -]?up(?:s)?|training camp|drills?|prep(?:aration|aring)|preseason camp|minicamp|mini camp)\b',
 'fan':r'\b(?:fan(?:s|dom| culture)?|supporters?|spectators?|team supporters?|city celebration)\b',
 'portrait':r'\b(?:portrait|interview|behind.the.scenes|posing|photo shoot|photoshoot)\b',
 'penalty':r'\b(?:penalt(?:y|ies)|spot.kick|shoot.out)\b',
 'goalkeeping':r'\b(?:goalkeeper|goalie|keeper save|goalkeeping)\b',
 'offside':r'\b(?:offside|var decision)\b',
 'touchdown':r'\b(?:touchdown|end zone score)\b',
 'dunk':r'\b(?:dunk(?:s|ing)?|slam dunk)\b',
 'three_point':r'\b(?:three[ -]point(?:er| shot)?|3[ -]point(?:er| shot)?)\b',
 'free_throw':r'\b(?:free[ -]throw(?:s)?|foul shot)\b',
 'match_action':r'\b(?:match highlights?|match action|game action|game replay|game scoring|broadcast match|match possession(?:s)?|game possession(?:s)?)\b',
 'pit_service':r'\b(?:pit[ -]stop|pit crew|pit service|wheel replacement|chang(?:e|ing) ti[ry]es)\b',
 'grid':r'\b(?:starting grid|race grid|grid start|pre-race line.up)\b',
 'podium':r'\b(?:podium|troph(?:y|ies)|medal ceremony|victory ceremony)\b',
 'snowboard_trick':r'\b(?:halfpipe|snowboard tricks?|snowboard aerial)\b',
 'motorcycle':r'\b(?:motorcycl(?:e|es|ist|ing)|motorbike(?:s)?)\b',
 'drifting':r'\b(?:drift(?:ing|s)?|power slide|powerslide)\b',
 'mascot':r'\b(?:mascot(?:s)?|halftime dance)\b',
}
SPORT_CONTEXT=r'\b(?:sport(?:s)?|athlet(?:e|es|ic)|football|soccer|basketball|nba|nfl|rally|race(?:r|rs|s)?|motorsport|kart(?:ing|s|sport)?|snowboard(?:er|ing)?|skibob|ski bicycle|motorcycle|lowrider|automobile|car(?:s)?|goalkeeper|penalty|touchdown|dunk)\b'


def positive_request(text):
    # Don't turn a contrast such as "not a game replay" into a positive
    # scene requirement. This is intentionally a small bounded parser.
    return re.split(r'\b(?:rather than|instead of|not|without|excluding|no)\b',text.casefold(),maxsplit=1)[0]


def present(text,lexicon):
    return {k for k,p in lexicon.items() if re.search(p,text,re.I)}


def admitted(query,row):
    q=positive_request(query)
    need=present(q,SCENES);families=present(q,FAMILIES)
    # Explicit scene plus a recognized sport family is sufficient context.
    # Do not silently bypass terms the same policy already recognizes just
    # because the separate generic context regex omits their spelling.
    if not need:return True
    if not families and not re.search(SPORT_CONTEXT,q,re.I):return True
    ai=(row.get('profile') or {}).get('ai') or {}
    context=' '.join((str(row.get('title','')), ' '.join(map(str,row.get('tags',[]))), str(ai.get('content',''))))
    if families and not (families & present(context,FAMILIES)):return False
    return need<=present(context,SCENES)



def direct_admitted(query,row):
    """Use exactly the tested predicate; malformed inputs cannot cast a vote."""
    try:
        # An authorized owner may deliberately name/rename their own reference.
        # Preserve its existing lexical alias semantics, as an explicit user
        # label (not an inferred or visually verified event). Provider/bundled
        # aliases never receive this owner-only affordance.
        if row.get("mode")=="local-authorized" and isinstance(row.get("aliases"),list):
            aliases=[v for v in row["aliases"] if isinstance(v,str) and v.strip()]
            if aliases:
                row=dict(row,title=" ".join([str(row.get("title","")),*aliases]))
        if not admitted(str(query),row):return False
        from studio.vocal_scene import direct_admitted as verified_vocal_admitted
        return verified_vocal_admitted(str(query),row)
    except (AttributeError,TypeError,ValueError):
        return False
