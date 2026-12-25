"""Experimental, offline explicit-brief assembly; not a visual truth estimator.

Only externally confirmed literal brief requirements and independently verified
sample facts can narrow the feasible story arc. No creative score, filename,
source ordinal, model confidence or arbitrary tie-break participates.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import re
import unicodedata


MAX_CARDS, MAX_STAGES, MAX_FIELDS, MAX_NODES = 48, 8, 8, 10000
_SHA = re.compile(r"[0-9a-f]{64}")
_FIELD = re.compile(r"[a-z][a-z0-9_]{0,47}")
_UNKNOWN = {"unknown", "unspecified", "uncertain", "not visible", "not-visible",
            "not_visible", "unobservable", "unverified", "n/a", "none", "null"}
_CONNECTOR = re.compile(r"(?:and )?(?:then|next|finally|after that|followed by)"
                        r"(?: (?:show|include|cut to))?(?: (?:the|a|an))?")
_FROM = re.compile(r"\bfrom(?: (?:the|a|an))?$")
_THROUGH = re.compile(r"through(?: (?:the|a|an))?")
_TO = re.compile(r"to(?: (?:the|a|an))?")
_NONLINEAR = re.compile(r"\b(?:out of order|any order|either order|no particular order|not from|"
                        r"not in (?:that |this )?order|not necessarily|reverse order|"
                        r"nonlinear|non-linear|flashback|intercut)\b")


@dataclass(frozen=True)
class Requirement:
    field: str
    value: str
    quote: str


@dataclass(frozen=True)
class Stage:
    quote: str
    required: tuple[Requirement, ...]
    unspecified: tuple[str, ...] = ()


@dataclass(frozen=True)
class BriefProposal:
    brief_sha256: str
    stages: tuple[Stage, ...]  # ordered exact, contiguous literal spans
    producer: str
    request_sha256: str


@dataclass(frozen=True)
class BriefConfirmation:
    proposal_sha256: str
    verifier: str
    request_sha256: str


@dataclass(frozen=True)
class Sample:
    card_id: int
    source_sha256: str
    source_frame: int
    source_time_us: int  # source-relative decoded presentation time; independently verified origin, not FPS
    image_sha256: str    # exact image supplied for this observation
    source_video_stream: int = 0  # global stream index; legacy standalone single-video controls


@dataclass(frozen=True)
class Card:
    sample: Sample
    fits: tuple[int, ...]  # independently established feasible stage numbers (1-based)


@dataclass(frozen=True)
class FactObservation:
    sample: Sample
    field: str
    value: str
    producer: str
    request_sha256: str


@dataclass(frozen=True)
class FactConfirmation:
    observation_sha256: str
    verifier: str
    request_sha256: str


@dataclass(frozen=True)
class Assembly:
    status: str
    reason: str
    arc: tuple[Sample, ...] = ()


def brief_digest(brief):
    return hashlib.sha256(brief.encode("utf-8")).hexdigest()


def record_digest(record):
    """Stable digest binding the complete structured record, including provenance."""
    body = json.dumps(asdict(record), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)
    return brief_digest(body)


def _norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def _text(x, max_len=160):
    return type(x) is str and 0 < len(x) <= max_len and bool(x.strip())


def _sha(x):
    return type(x) is str and bool(_SHA.fullmatch(x))


def _field(x):
    return type(x) is str and bool(_FIELD.fullmatch(x))


def _value(x):
    return _text(x, 120) and _norm(x) not in _UNKNOWN


def _integer(x, lo, hi=2**53-1):
    return type(x) is int and lo <= x <= hi


def _tuple(x, lo, hi):
    return type(x) is tuple and lo <= len(x) <= hi


def _literal(needle, haystack):
    # No substring laundering: "open" must not mean "unopened".
    left = r"(?<!\w)" if needle[0].isalnum() else ""
    right = r"(?!\w)" if needle[-1].isalnum() else ""
    return list(re.finditer(left + re.escape(needle) + right, haystack))


def _independent(verifier, request, producer, original_request, trusted):
    # Membership is an out-of-band caller decision, NEVER supplied by a model reply.
    return (_text(verifier) and verifier in trusted and verifier != producer
            and _sha(request) and request != original_request)


def _brief_ok(brief, proposal, confirmation, trusted):
    if (not _text(brief, 4096) or type(proposal) is not BriefProposal
            or type(confirmation) is not BriefConfirmation
            or proposal.brief_sha256 != brief_digest(brief)
            or not _tuple(proposal.stages, 2, MAX_STAGES)
            or not _text(proposal.producer) or not _sha(proposal.request_sha256)
            or _NONLINEAR.search(_norm(brief))):
        return False
    last_end = first_start = None
    gaps = []
    for stage in proposal.stages:
        if (type(stage) is not Stage or not _text(stage.quote, 512)
                or not _tuple(stage.required, 1, MAX_FIELDS)
                or not _tuple(stage.unspecified, 0, MAX_FIELDS)
                or not all(_field(f) for f in stage.unspecified)
                or len(set(stage.unspecified)) != len(stage.unspecified)):
            return False
        spans = _literal(stage.quote, brief)
        if len(spans) != 1:
            return False
        start, end = spans[0].span()
        if last_end is None:
            first_start = start
        else:
            if start <= last_end:
                return False
            gaps.append(_norm(brief[last_end:start]).strip(" ,;:.!?–—-"))
        last_end = end
        fields = set()
        for req in stage.required:
            if (type(req) is not Requirement or not _field(req.field)
                    or not _value(req.value) or not _text(req.quote, 120)
                    or _norm(req.quote) != _norm(req.value)
                    or len(_literal(req.quote, stage.quote)) != 1
                    or req.field in fields or req.field in stage.unspecified):
                return False
            fields.add(req.field)
    # A second narrowly explicit sequence syntax is one complete literal
    # from → through (one or more) → to chain. "To" alone is not order.
    ordinary = all(_CONNECTOR.fullmatch(g) for g in gaps)
    prefix = _norm(brief[:first_start]).strip(" ,;:.!?–—-")
    through_chain = (len(gaps) >= 2 and _FROM.search(prefix)
                     and all(_THROUGH.fullmatch(g) for g in gaps[:-1])
                     and _TO.fullmatch(gaps[-1]))
    if not (ordinary or through_chain):
        return False
    return (confirmation.proposal_sha256 == record_digest(proposal)
            and _independent(confirmation.verifier, confirmation.request_sha256,
                             proposal.producer, proposal.request_sha256, trusted))


def _sample_ok(s):
    return (type(s) is Sample and _integer(s.card_id, 1) and _sha(s.source_sha256)
            and _integer(s.source_frame, 0) and _integer(s.source_time_us, 0)
            and _integer(s.source_video_stream,0) and _sha(s.image_sha256))


def _pool(cards, stage_count):
    """Reject duplicate physical source frames and inconsistent decoded PTS ordering."""
    if not _tuple(cards, 1, MAX_CARDS):
        return None
    by_id, frames, sources, source_streams = {}, set(), {}, {}
    for card in cards:
        if (type(card) is not Card or not _sample_ok(card.sample)
                or not _tuple(card.fits, 0, stage_count)
                or not all(_integer(i, 1, stage_count) for i in card.fits)
                or len(set(card.fits)) != len(card.fits)):
            return None
        s = card.sample
        physical = (s.source_sha256, s.source_video_stream, s.source_frame)
        if s.source_sha256 in source_streams and source_streams[s.source_sha256]!=s.source_video_stream:return None
        source_streams[s.source_sha256]=s.source_video_stream
        if s.card_id in by_id or physical in frames:
            return None
        by_id[s.card_id] = s
        frames.add(physical)
        sources.setdefault(s.source_sha256, []).append(s)
    for samples in sources.values():
        samples.sort(key=lambda s: s.source_frame)
        if any(b.source_time_us <= a.source_time_us
               for a, b in zip(samples, samples[1:])):
            return None
    return by_id


def _facts(observations, confirmations, samples, trusted):
    # An unattested fact never creates a match or eliminates a possible arc.
    if not _tuple(observations, 0, MAX_CARDS * MAX_FIELDS * 2):
        return None
    if not _tuple(confirmations, 0, MAX_CARDS * MAX_FIELDS * 4):
        return None
    observed = {}
    for o in observations:
        if (type(o) is not FactObservation or not _sample_ok(o.sample)
                or samples.get(o.sample.card_id) != o.sample or not _field(o.field)
                or not _text(o.value, 120) or not _text(o.producer)
                or not _sha(o.request_sha256)):
            return None
        observed[record_digest(o)] = o
    facts = {}
    for c in confirmations:
        if (type(c) is not FactConfirmation or not _sha(c.observation_sha256)
                or not _text(c.verifier) or not _sha(c.request_sha256)):
            return None
        o = observed.get(c.observation_sha256)
        if o is not None and _independent(c.verifier, c.request_sha256,
                                        o.producer, o.request_sha256, trusted):
            facts.setdefault((o.sample.card_id, o.field), set()).add(_norm(o.value))
    return facts


def assemble(brief, proposal, brief_confirmation, cards, observations,
             confirmations, *, trusted_verifiers, max_nodes=MAX_NODES):
    """Return a unique, fully attested feasible arc, otherwise explicit abstention.

    Caller must independently check literal requirements, semantic fact truth,
    sample hashes/decoded times and stage-window feasibility before attesting.
    Uniqueness is scoped to the supplied eligible card pool, not unseen footage.
    Unknown or conflicting evidence stays POSSIBLE, not a reason to discard a
    clip and manufacture a unique winner. Stages connect by explicit brief order,
    only repeated occurrences within the same source must advance in source time.
    """
    def abstain(reason):
        return Assembly("abstain", reason)

    if (type(trusted_verifiers) is not frozenset or not 1 <= len(trusted_verifiers) <= 64
            or not all(_text(v) for v in trusted_verifiers)
            or not _integer(max_nodes, 1, MAX_NODES)
            or not _brief_ok(brief, proposal, brief_confirmation, trusted_verifiers)):
        return abstain("brief_not_independently_confirmed")
    samples = _pool(cards, len(proposal.stages))
    if samples is None:
        return abstain("invalid_card_provenance")
    facts = _facts(observations, confirmations, samples, trusted_verifiers)
    if facts is None:
        return abstain("invalid_fact_provenance")

    possible = []
    for i, stage in enumerate(proposal.stages, 1):
        choices = []
        for card in cards:
            if i not in card.fits:
                continue
            proved = True
            for req in stage.required:
                values = facts.get((card.sample.card_id, req.field), set())
                if len(values) != 1 or any(v in _UNKNOWN for v in values):
                    # Missing, conflicting or unconfirmed facts cannot disqualify.
                    proved = False
                elif _norm(req.value) not in values:
                    break
            else:
                choices.append((card.sample, proved))
        possible.append(choices)
    if any(not choices for choices in possible):
        return abstain("no_legal_arc")

    arcs, visits = [], 0
    exhausted = False

    def search(depth, path, used, latest, proved):
        nonlocal visits, exhausted
        if exhausted or len(arcs) > 1:
            return
        visits += 1
        if visits > max_nodes:
            exhausted = True
            return
        if depth == len(possible):
            arcs.append((tuple(path), proved))
            return
        for s, fact_proved in possible[depth]:
            previous = latest.get(s.source_sha256)
            if (s.card_id in used or (previous is not None and
                    (s.source_frame <= previous.source_frame or
                     s.source_time_us <= previous.source_time_us))):
                continue
            search(depth + 1, path + [s], used | {s.card_id},
                   {**latest, s.source_sha256: s}, proved and fact_proved)
            if exhausted or len(arcs) > 1:
                return

    search(0, [], set(), {}, True)
    if exhausted:
        return abstain("search_budget")
    if len(arcs) > 1:
        return abstain("ambiguous_possible_arcs")
    if not arcs:
        return abstain("no_legal_arc")
    if not arcs[0][1]:
        return abstain("unconfirmed_required_fact")
    return Assembly("unique", "independently_attested_explicit_arc", arcs[0][0])


def choose_alternative(result, rows):
    """Unique exact anchor match only; no aesthetic preference or render approval.

    Rows are caller-verified (alternative positive integer ID, ordered Samples).
    An alternative's real rendered source-time retention still needs validation.
    """
    if (type(result) is not Assembly or result.status != "unique"
            or not _tuple(result.arc, 2, MAX_STAGES)
            or not all(_sample_ok(s) for s in result.arc)
            or not _tuple(rows, 1, 16)):
        return None
    ids, matches = set(), []
    for row in rows:
        if (not _tuple(row, 2, 2) or not _integer(row[0], 1)
                or row[0] in ids or not _tuple(row[1], 0, MAX_STAGES)
                or not all(_sample_ok(s) for s in row[1])):
            return None
        i, arc = row
        ids.add(i)
        if arc == result.arc:
            matches.append(i)
    return matches[0] if len(matches) == 1 else None
