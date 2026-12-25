"""Evaluation-only frozen routing methods from ba9db825 review commit.

Inherit the exact 61-work candidate Index for loading, profile projection and
cohort rules. Only the three previously reviewed retrieval methods are
copied verbatim here; no production defaults are changed.
"""
import json
import math
import time
from studio import references
from studio.references import tokens,finite,exposed_profile,measured_group
from evaluation import frozen_reference_admission_49 as reference_admission


class FrozenRoutingIndex(references.Index):
    def retrieve(self,query,limit=16,measured=False,*,diverse=True,_admission=None,_query_words=None):
        """Rank individually searchable references; measured priors get one vote per reviewed cohort.

        Metadata discovery retains its old creator cap only. A review caller
        can opt out of cohort balancing for individual measured works; normal
        style callers never do. No title/tag similarity invents provenance.
        """
        if limit<=0: return []
        words=sorted(tokens(query))[:24] if _query_words is None else list(_query_words)[:96]
        if not words: return []
        marks=",".join("?" for _ in words)
        clause=" AND r.profile IS NOT NULL" if measured else ""
        balanced=measured and diverse and self._has_grouped_evidence()
        # A long cohort must not consume the pre-ranking candidate cap; retain
        # the historical bound when there are no explicit measured cohorts.
        cap="" if balanced or _admission is not None else " LIMIT 2000"
        rows=self.db.execute(f"""SELECT r.*,count(*) matches FROM terms t JOIN refs r USING(key)
            WHERE t.token IN ({marks}) {clause} GROUP BY r.key
            ORDER BY matches DESC,r.updated DESC{cap}""",words).fetchall()
        scored=[]
        # When a measured example matches several brief terms, a lone
        # shared adjective (e.g. "bright") is not comparable evidence.
        # Such examples can still inspire through general_profiles, but
        # must not silently change the measured style or pacing prior.
        # Gate before lexical thresholding and cohort/creator caps: a highly
        # ranked but unrelated profile must not crowd out relevant evidence.
        if _admission is not None:
            rows=[r for r in rows if r["profile"] and _admission(dict(json.loads(r["payload"]),
                  profile=exposed_profile(json.loads(r["profile"]),r["mode"]),mode=r["mode"]))]
        strongest=rows[0]["matches"] if rows else 0
        min_matches=max(2, math.ceil(strongest/2)) if measured and strongest>=2 else 1
        for r in rows:
            data=json.loads(r["payload"]); matches=r["matches"]
            if matches<min_matches:
                continue
            # Raw views are only a weak proxy. Relevance dominates popularity.
            views=finite(data.get("views")); likes=finite(data.get("likes"))
            try:
                age=max(1.,(time.time()-time.mktime(time.strptime(str(data.get("uploaded")),"%Y%m%d")))/86400)
            except (ValueError,TypeError,OverflowError):
                age=365.
            merit=4*matches/len(words)+.12*math.log10(1+max(0,views)/math.sqrt(age))+min(.25,likes/max(1,views))
            if r["mode"]=="local-authorized": merit+=.2
            if data.get("preferred"): merit+=.35
            # Explicit individual review must distinguish numbered titles
            # even when one-character date/episode tokens are ignored.
            if measured and not diverse and " ".join(str(query).casefold().split())==" ".join(str(data.get("title","")).casefold().split()):
                merit+=5.
            scored.append((merit,r["creator"],dict(data,key=r["key"],mode=r["mode"],
                profile=exposed_profile(json.loads(r["profile"]),r["mode"]) if r["profile"] else None,relevance=matches)))
        result=[]; creators={}; groups=set()
        for _,creator,data in sorted(scored,key=lambda x:(-x[0],x[2]["key"])):
            group=measured_group(data,data.get("mode"),data.get("profile")) if balanced else None
            if creators.get(creator,0)>=2 or (group and group in groups): continue
            result.append(data);creators[creator]=creators.get(creator,0)+1
            if group: groups.add(group)
            if len(result)>=limit: break
        return result

    def retrieve_style(self,query,*,topic="",brief="",subject="",limit=12):
        """Automatic edit priors require measured subject/technique evidence.

        Raw retrieval remains available for explicitly requested individual
        reference lookup and metadata exploration; it is not content proof.
        """
        required=reference_admission.anchors(topic,brief,subject)
        if not required:
            return []
        return self.retrieve(query,limit=limit,measured=True,
                             _admission=lambda row: reference_admission.permits(row,required),
                             _query_words=reference_admission.lookup_terms(required))

    def route_style(self,query,*,topic="",brief="",subject="",limit=12,advisory_limit=3):
        """Separate quantitative votes from unverified topical suggestions.

        Keep the measured source facts for audit; a rejected lexical example
        never becomes a subject or identity match through popularity/title.
        """
        intent=reference_admission.route_intent(topic,brief,subject)
        if intent["kind"] in ("explicit style-only","subject/scene evidence"):
            matched=self.retrieve(query,limit=limit,measured=True,
                _admission=lambda row: reference_admission.route_permits(row,intent),
                _query_words=reference_admission.lookup_terms(intent["required"]|intent["context"]))
        else:
            matched=[]
        excluded={e["key"] for e in matched}
        grouped={measured_group(e,e.get("mode"),e.get("profile")) for e in matched}-{None}
        advisory=[]
        if advisory_limit>0 and (topic or subject):
            for e in self.retrieve(str(topic or subject),limit=12,measured=True):
                group=measured_group(e,e.get("mode"),e.get("profile"))
                if e["key"] in excluded or (group and group in grouped): continue
                if reference_admission.route_permits(e,intent): continue  # extra valid but not selected is not rejected evidence
                advisory.append(e);excluded.add(e["key"])
                if group: grouped.add(group)
                if len(advisory)>=advisory_limit: break
        general=self.general_profiles(exclude=list(excluded),limit=max(0,advisory_limit-len(advisory)))
        return dict(matched=matched,advisory=advisory,general=general,kind=intent["kind"],reason=intent["reason"],
                    required=sorted(intent["required"]),context=sorted(intent["context"]))
