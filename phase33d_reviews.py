"""Offline review landscape and structured complaint/visual evidence screening."""
import json
from collections import Counter
from statistics import median
from phase33a_competition import assess as snapshot, token
from phase33c_brands import assess as brands, base, brand_fixture
from phase33b_sellers import context, evidence

THEMES={'DURABILITY':'Test stronger materials','PACKAGING':'Test protective packaging','INSTRUCTIONS':'Test illustrated instructions','SIZE':'Validate dimensions','ACCESSORIES':'Evaluate bundle completeness','ASSEMBLY':'Test simpler assembly','SAFETY':'Investigate safety before proceeding'}
VISUAL={'COLOR','SHAPE','LAYOUT','PACKAGING','BUNDLE','FEATURE'}

def assess(rows, *, brand_evidence=None, seller_units=None, complaints=None, visual=None, **ctx):
    a=snapshot(rows,**ctx); b=brands(rows,brand_evidence=brand_evidence,seller_units=seller_units,**ctx)
    listings=a['listings']; ids={r['asin'] for r in listings}; n=len(ids)
    reasons=list(b['reasons']); hard=list(b['hard_flags'])
    counts=[r['review_count'] for r in listings if r['review_count'] is not None]
    ratings=[float(r['rating']) for r in listings if r['rating'] is not None]
    complete=n==15 and len(counts)==len(ratings)==15 and a['status']=='SYNTHETIC_STRUCTURE_READY'
    under=sum(v<100 for v in counts); soft=sum(v<=300 for v in counts); high=sum(v>=1000 for v in counts); stars=sum(v>=4.8 for v in ratings)
    landscape='UNKNOWN' if not complete else 'FAIL' if high>5 or stars>5 or soft<2 else 'PASS' if under>=2 else 'SOFT_PASS'
    # Scope is explicit; never infer review prevalence from a convenience sample.
    def scope(rec,fields,kind):
        if type(rec) is not dict or set(rec)!=set(fields)|{'market','query','observed_at','scope'}: raise ValueError('INVALID_REVIEW_EVIDENCE')
        if any(rec[k]!=a[k] for k in ('market','query','observed_at')) or rec['scope']!=kind: raise ValueError('REVIEW_SCOPE_MISMATCH')
    complaints=[] if complaints is None else complaints
    if type(complaints) is not list or len(complaints)>1000: raise ValueError('INVALID_COMPLAINT_BATCH')
    seen={}; dup=0; conflicts=set()
    for r in complaints:
        scope(r,('review_ref','asin','theme','stars'),'SYNTHETIC_REVIEW_ANNOTATION')
        token(r['review_ref'],r'FIX-[A-Z0-9]{1,24}')
        if r['asin'] not in ids or r['theme'] not in THEMES or type(r['stars']) is not int or not 1<=r['stars']<=3: raise ValueError('INVALID_COMPLAINT')
        key=r['review_ref']
        if key in seen:
            if seen[key]==r: dup+=1
            else: conflicts.add(key)
        else: seen[key]=r
    usable=[r for k,r in seen.items() if k not in conflicts]
    freq=Counter(r['theme'] for r in usable)
    opportunities=[dict(theme=t,observations=v,distinct_asins=len({r['asin'] for r in usable if r['theme']==t}),hypothesis=THEMES[t]) for t,v in sorted(freq.items()) if v>=3 and len({r['asin'] for r in usable if r['theme']==t})>=2 and t!='SAFETY']
    if conflicts: reasons.append('CONFLICTING_REVIEW_ANNOTATIONS')
    if not usable: reasons.append('COMPLAINT_EVIDENCE_MISSING')
    if freq['SAFETY']: reasons.append('SAFETY_COMPLAINT_REVIEW')
    visual_status='UNKNOWN'; visual_feature=None
    if visual is not None:
        scope(visual,('compared_asins','feature','feasibility'),'SYNTHETIC_VISUAL_ANNOTATION')
        v=visual['compared_asins']
        if type(v) is not list or any(type(x) is not str for x in v) or len(v)!=len(set(v)) or not set(v)<=ids or visual['feature'] not in VISUAL or visual['feasibility'] not in ('PLAUSIBLE','NOT_PLAUSIBLE','UNKNOWN'): raise ValueError('INVALID_VISUAL_EVIDENCE')
        if n==15 and set(v)==ids and visual['feasibility']=='PLAUSIBLE': visual_status='SYNTHETIC_PASS'; visual_feature=visual['feature']
        elif n==15 and set(v)==ids and visual['feasibility']=='NOT_PLAUSIBLE': visual_status='SYNTHETIC_FAIL'
    if not complete: reasons.append('REVIEW_LANDSCAPE_INCOMPLETE')
    if a['engine']=='FBA_LAUNCH':
        if landscape=='FAIL': hard.append('REVIEW_LANDSCAPE_FAIL')
        elif landscape!='PASS': reasons.append('REVIEW_LANDSCAPE_'+landscape)
        if visual_status!='SYNTHETIC_PASS': reasons.append('VISUAL_DIFFERENTIATION_'+visual_status)
    elif complete and median(ratings)<3.5: reasons.append('LOW_MEDIAN_RATING')
    status='SYNTHETIC_REJECT' if b['status']=='SYNTHETIC_REJECT' or (complete and hard) else 'REVIEW_REQUIRED' if b['status']!='SYNTHETIC_SCREENING_CANDIDATE' or reasons else 'SYNTHETIC_SCREENING_CANDIDATE'
    return dict(phase='3.3D',mode='SYNTHETIC_OFFLINE_ONLY',market=a['market'],engine=a['engine'],currency=a['currency'],selected_count=n,review_landscape=landscape,under_100=under,at_most_300=soft,at_least_1000=high,at_least_4_8=stars,median_reviews=median(counts) if counts else None,median_rating=median(ratings) if ratings else None,complaint_sample_count=len(usable),duplicate_annotations=dup,conflicting_annotations=len(conflicts),complaint_counts=dict(freq),improvement_hypotheses=opportunities,visual_status=visual_status,visual_feature=visual_feature,upstream_status=b['status'],reasons=reasons,hard_flags=hard,status=status,review_authenticity_verified=False,complaint_prevalence_verified=False,visual_analysis_performed=False,differentiation_verified=False,return_risk_verified=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,production_ready=False)

def annotations(rows,c):
    s={k:c[k] for k in ('market','query','observed_at')}
    return [dict(s,scope='SYNTHETIC_REVIEW_ANNOTATION',review_ref=f'FIX-R{i}',asin=rows[i%2]['asin'],theme='DURABILITY',stars=2) for i in range(3)]

def visual_fixture(rows,c):
    return dict({k:c[k] for k in ('market','query','observed_at')},scope='SYNTHETIC_VISUAL_ANNOTATION',compared_asins=[r['asin'] for r in rows],feature='PACKAGING',feasibility='PLAUSIBLE')

def demo():
    c=context(); rows=base()
    def run(r=rows,ctx=c,vis=True,units=120,compl=True):
        return assess(r,brand_evidence=brand_fixture(r,ctx),seller_units=evidence(r,ctx,units),complaints=annotations(r,ctx) if compl else [],visual=visual_fixture(r,ctx) if vis else None,**ctx)
    cases=dict(open_landscape=run(),soft_cap=run([dict(r,review_count=200) for r in rows]),high_reviews=run([dict(r,review_count=1000) if i<6 else r for i,r in enumerate(rows)]),high_ratings=run([dict(r,rating='4.8') if i<6 else r for i,r in enumerate(rows)]),missing_visual=run(vis=False),missing_complaints=run(compl=False),upstream_reject=run(units=99),irish_reselling=run(ctx=context('IE','RESELLING'),vis=False),low_rating_reselling=run([dict(r,rating='3.0') for r in rows],context('IE','RESELLING'),False))
    return dict(phase='3.3D',cases=cases,production_ready=False)
if __name__=='__main__': print(json.dumps(demo(),indent=2))
