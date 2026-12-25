"""Direct numeric-prior safety for explicit rap vocal performance scenes.

A generic visual style or soundtrack cue is not a request for a vocal scene.
Current curated evidence has no independently affirmed actual rap performance.
Never infer such evidence from source titles/tags, still text, aliases, metadata,
or user-specified artist identity. This is abstention from a reference's
quantitative style vote, not exclusion of source footage or broad advice.
"""
import re
from studio import sports_scene

# A rapper/genre alone may name soundtrack/style. Require an explicit positive
# role and performance action or genre vocal-performance phrase, plus visual
# context. Do not equate hip-hop choreography with rap vocals.
ROLE=r'(?:rappers?|rap artists?|hip[ -]hop (?:artists?|emcees?))'
ACTION=r'(?:perform(?:ance|ing|s|ed)?|rapping|recording vocals|delivering verses|freestyl(?:e|ing)|on[ -]stage|on (?:a |the )?stage|with (?:a |the )?microphone|at (?:a |the )?microphone|at (?:a |the )?mic)'
ROLE_ACTION=re.compile(r'\b'+ROLE+r'\s+'+ACTION+r'\b',re.I)
GENRE_SCENE=re.compile(r'\b(?:rap (?:concert|performance|battle|freestyle|cypher|vocal performance|artist performance)|hip[ -]hop vocal performance)\b',re.I)
VISUAL=re.compile(r'\b(?:visuals?|footage|shot(?:s)?|close[ -]?up(?:s)?|camera(?:s)?|angles?|crowd|audience|stage|onstage|microphones?|mics?|recording booths?|concert hall|studio|portrait|performers?|cypher)\b',re.I)
AUDIO_PREFIX=re.compile(r'\b(?:audio from|soundtrack from|song from|track from|music from|set to|cut to|soundtrack by|backing track by)\s+(?:a |the )?$',re.I)
AUDIO_SUFFIX=re.compile(r'^\s*(?:audio|soundtrack|song|track|lyrics|recording\s+(?:as|for)\s+(?:background|backing))\b',re.I)

def explicit_vocal_scene(query):
    q=sports_scene.positive_request(str(query))
    for pattern in (ROLE_ACTION,GENRE_SCENE):
        if pattern is GENRE_SCENE and not VISUAL.search(q):continue
        for m in pattern.finditer(q):
            # One locally scoped soundtrack phrase doesn't silence a distinct
            # positive visual request elsewhere in the brief.
            if AUDIO_PREFIX.search(q[max(0,m.start()-64):m.start()]):continue
            if AUDIO_SUFFIX.match(q[m.end():m.end()+64]):continue
            return True
    return False


# No separately approved affirmative source bindings currently exist.
# This is intentionally empty/read-only: no runtime or owner-facing freeform
# metadata can append to it. A future nonempty registry requires an independently
# reviewed source-bound binding verifier, real visual evidence and tests;
# do not infer eligible source IDs from arbitrary titles or aliases.
APPROVED_SOURCE_BINDINGS=frozenset()


def direct_admitted(query,row):
    if not explicit_vocal_scene(query):return True
    # Until an actual reviewed affirmative source and its bound verifier exist,
    # even a plausible label or sampled mic image is insufficient. Fail closed
    # if someone mechanically mutates the empty registry as well.
    return False
