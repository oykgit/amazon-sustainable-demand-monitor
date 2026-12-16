"""Offline rule-based customer intelligence. No network, purchasing or raw-text export."""
import argparse
import json
import re
from pathlib import Path
from phase52_architecture import validate, stamp
from phase53_acquisition import demo as acquisition_demo

# Multi-label taxonomy. Matches are hypotheses, not confirmed root causes.
RULES = {
 'DURABILITY': r'\b(weak handle|breaks?|broken|snaps?|cracks?|durab\w*|flimsy|wears? out)\b',
 'ERGONOMICS': r'\b(grip|comfortable|uncomfortable|ergonomic\w*|awkward)\b',
 'MATERIALS': r'\b(materials?|silicone|plastic|metal|odou?r|smell|rust\w*)\b',
 'FUNCTIONALITY': r'\b(function\w*|works?|usability|easy to use|hard to use|difficult to use|clean\w*|leaks?)\b',
 'DIMENSIONS': r'\b(size|dimensions?|too (?:big|small|long|short|wide|narrow)|length|width)\b',
 'DESIGN': r'\b(design|shape|appearance|colou?r\w*|aesthetic\w*)\b',
 'PACKAGING': r'\b(packag\w*|box|wrapper|unboxing)\b',
 'BRANDING': r'\b(brand\w*|logo|typography|labell?ing)\b',
 'VALUE': r'\b(price|expensive|cheap|value for money|overpriced)\b',
 'SUSTAINABILITY': r'\b(recycl\w*|waste|sustainab\w*|environment\w*|reusab\w*)\b',
 'DELIVERY': r'\b(delivery|shipping|courier|arrived late|transit)\b',
 'SELLER_SERVICE': r'\b(seller|customer service|refund|wrong item)\b',
 'SAFETY': r'\b(injury|injured|burns?|fire|choking|sharp edge|toxic|electric shock)\b',
 'INSTRUCTIONS': r'\b(instructions?|manual|directions)\b',
 'QUALITY': r'\b(quality|defect\w*|poor finish|manufacturing)\b',
}

def classify(text):
    labels=sorted(k for k,v in RULES.items() if re.search(v,text,re.I))
    return labels or ['UNCLASSIFIED']

def analyse(rows,now):
    stamp(now)
    if not isinstance(rows,list) or len(rows)>10000: raise ValueError('invalid batch')
    seen={}; findings=[]; review_texts=set(); duplicates=0; possible_duplicates=0
    for row in rows:
        v=validate(row,now); ident=v['identity']; digest=v['digest']
        if ident in seen:
            if seen[ident]!=digest: raise ValueError('conflicting evidence')
            duplicates+=1; continue
        seen[ident]=digest; p=row['payload']; aggregate=row['kind']=='AGGREGATE_TOPIC'
        text=p['topic'] if aggregate else p['text']
        labels=classify(text)
        suspect=False
        if not aggregate:
            key=(row['marketplace'],row['asin'], ' '.join(text.casefold().split()))
            suspect=key in review_texts; review_texts.add(key); possible_duplicates+=int(suspect)
        sentiment=p['sentiment'] if aggregate else {1:'NEGATIVE',2:'NEGATIVE',3:'NEUTRAL_OR_MIXED',4:'POSITIVE',5:'POSITIVE'}[p['rating']]
        # Star-based sentiment is a proxy; do not infer aspect polarity from a review rating.
        negative=sentiment=='NEGATIVE' and aggregate
        if negative and 'SAFETY' in labels: priority='URGENT_SAFETY_REVIEW'
        elif 'SAFETY' in labels: priority='SAFETY_CONTEXT_REVIEW'
        elif negative: priority='INVESTIGATE'
        elif aggregate and sentiment=='POSITIVE': priority='FEATURE_TO_VERIFY'
        else: priority='TEXT_CONTEXT_REVIEW'
        cause='UNRESOLVED'
        if negative:
            if 'PACKAGING' in labels: cause='PACKAGING_OR_DELIVERY_UNRESOLVED'
            elif 'DELIVERY' in labels and len(labels)==1: cause='POSSIBLE_DELIVERY'
            elif 'SELLER_SERVICE' in labels and len(labels)==1: cause='POSSIBLE_SELLER_SERVICE'
            elif set(labels)&{'DURABILITY','MATERIALS','QUALITY','DESIGN','FUNCTIONALITY','DIMENSIONS'} and not set(labels)&{'DELIVERY','SELLER_SERVICE'}: cause='POSSIBLE_PRODUCT_ISSUE'
        findings.append(dict(asin=row['asin'],marketplace=row['marketplace'],source_id=row['source_id'],source_digest=digest,kind=row['kind'],evidence_kind='SIMULATED',period_start=row['period_start'],period_end=row['period_end'],collected=row['collected'],expires=row['expires'],topic=p['topic'] if aggregate else None,labels=labels,sentiment=sentiment,sentiment_basis='PROVIDER_TOPIC' if aggregate else 'STAR_RATING_PROXY',mentions=p['mentions'] if aggregate else None,denominator=p['denominator'] if aggregate else None,denominator_definition=p['denominator_definition'] if aggregate else None,complaint_percentage=None,priority=priority,cause_hypothesis=cause,confirmed_severity=None,possible_duplicate_text=suspect,confidence='UNVALIDATED_RULE_MATCH' if labels!=['UNCLASSIFIED'] else 'UNKNOWN',commercial_eligible=False))
    findings.sort(key=lambda f:(f['asin'],f['source_id']))
    return dict(status='OFFLINE_SENTIMENT_ANALYSIS_READY',findings=findings,aggregate_topics=sum(f['kind']=='AGGREGATE_TOPIC' for f in findings),synthetic_review_records=sum(f['kind']=='INDIVIDUAL_REVIEW' for f in findings),actual_reviews=None,duplicate_records_suppressed=duplicates,possible_duplicate_text_records=possible_duplicates,complaint_rates=None,trend=None,representativeness=None,evaluation={'labelled_external_examples':0,'f1':None,'target_examples':200,'target_f1':0.8,'status':'PENDING_INDEPENDENT_EVALUATION'},provider_requests=0,production_writes=0,authorized_spend_eur=0,live_enabled=False,production_ready=False,purchases_enabled=False)

def demo():
    rows=acquisition_demo()['first']['rows']
    r=analyse(rows+rows,'2026-12-16T12:00:00Z')
    assert r['aggregate_topics']==3 and r['duplicate_records_suppressed']==3
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); a=p.parse_args()
    r=demo(); Path(a.output).write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
