import pytest
from phase31b_catalogue import identify, normalize_row, isbn13, demo

BASE=dict(marketplace='UK',asin='B000TEST01',gtin='4006381333931',brand='Fixture',model='X1',variant='Blue',pack_count=1)

@pytest.mark.parametrize('value,expected',[('0140328726','9780140328721'),('978-0-14-032872-1','9780140328721'),('080442957X','9780804429573')])
def test_isbn(value,expected): assert isbn13(value)==expected

@pytest.mark.parametrize('value',['0140328727','9780140328722','123','9790000000000',123,None])
def test_bad_isbn(value):
    with pytest.raises(ValueError): isbn13(value)

@pytest.mark.parametrize('patch',[{'asin':'bad'},{'asin':'Ｂ000TEST01'},{'gtin':'4006381333932'},{'gtin':'00000000'},{'gtin':'1234567890123x'},{'isbn':'9780140328721'},{'pack_count':True},{'pack_count':0},{'pack_count':10001},{'marketplace':'US'},{'brand':'\n'},{'seller':'secret'}])
def test_invalid(patch):
    assert identify([dict(BASE,**patch)])['invalid_count']==1

@pytest.mark.parametrize('field',['asin','gtin','brand','model','variant','pack_count'])
def test_missing(field):
    r=identify([dict(BASE,**{field:None})]); assert r['counts']=={'REVIEW_REQUIRED':1}

@pytest.mark.parametrize('field,value',[('gtin','3017620422003'),('brand','Other'),('model','X2'),('variant','Red'),('pack_count',2)])
def test_conflicts(field,value):
    r=identify([BASE,dict(BASE,**{field:value})]); assert r['counts']=={'REJECT_CONFLICT':2}

def test_ambiguous_gtin():
    assert identify([BASE,dict(BASE,asin='B000TEST02')])['counts']=={'REJECT_CONFLICT':2}

def test_normalized_duplicate():
    r=identify([BASE,dict(BASE,asin='b000test01',brand=' fixture ',gtin='04006381333931')]); assert r['duplicates_removed']==1

def test_market_separate():
    assert identify([BASE,dict(BASE,marketplace='IE',pack_count=2)])['counts']=={'STRUCTURED_CATALOGUE_CANDIDATE':2}

def test_book_not_inferred():
    r=normalize_row(dict(BASE,asin=None,gtin=None,isbn='0140328726')); assert r['asin'] is None and r['gtin']=='09780140328721'

@pytest.mark.parametrize('provider',['keepa','authorized_feed','amazon_official','dataforseo','unknown'])
def test_provider_block(provider):
    with pytest.raises(ValueError): identify([BASE],provider=provider)

@pytest.mark.parametrize('engine',['RESELLING','FBA_LAUNCH'])
def test_safety(engine,monkeypatch):
    monkeypatch.setenv('RESEARCH_PROVIDER_NETWORK_ENABLED','true')
    r=identify([BASE],engine=engine); assert r['network_requests']==r['paid_calls']==r['database_writes']==r['verified_opportunities']==0
    assert not r['live_authorized'] and not r['purchases_enabled'] and not r['results'][0]['identity_verified']
    assert BASE['asin'] not in str(r) and BASE['gtin'] not in str(r)

def test_batch_limit():
    with pytest.raises(ValueError): identify([BASE]*1001)

def test_demo():
    r=demo(); assert r['input_count']==7 and r['duplicates_removed']==1 and r['invalid_count']==1 and r['unique_records']==5
    assert r['counts']=={'STRUCTURED_CATALOGUE_CANDIDATE':2,'REVIEW_REQUIRED':1,'REJECT_CONFLICT':2}
