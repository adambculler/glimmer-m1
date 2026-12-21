"""Three noninferable exhibit labels in a measured, varied synthetic field journal."""
import argparse
import random
from compare import execute
from study import warm
from trial import digest


SITES=('Juniper Quay','Saffron Point','Violet Reach')
SHADES='amber silver violet russet cobalt golden teal scarlet jade ivory copper crimson pearl navy quartz sienna willow azure misty maroon plum yellow'.split()
THINGS='thimble kettle compass cradle basket canoe vase bell scarf lantern bench telescope card spool pencil flask brooch teapot medal easel fan plate key bowl comb vase'.split()
PLANTS='acorn fern spruce reed cherry crocus peach poppy lime iris tulip orchid almond maple birch fig apple sage sagebrush myrtle cedar lilac mint laurel'.split()


def target(window,point):
    if not 16384<=window<=262144 or point not in ('half','gate','full'):
        raise ValueError('unknown_check')
    return {'half':window//2,'gate':round(window*.85),'full':window-1024}[point]


def within(window,point,tokens):
    return abs(tokens-target(window,point))<=max(256,window//500) and tokens+768<window


def exact(answer,expected):
    return answer.strip()==expected


def build(count,window,point,seed):
    # Only count() determines the allocation. The final authority is the server's prompt_tokens.
    budget=target(window,point)-220
    rng=random.Random(f'journal::{window}::{point}::{seed}')
    def label():
        return ' '.join(rng.choice(b) for b in (SHADES,PLANTS,THINGS))
    answers=[]
    while len(answers)<3:
        word=label()
        if word not in answers:
            answers.append(word)
    def ordinary(i):
        name=label()
        while name in answers:
            name=label()
        crew=rng.choice(('crew','guide','conservator','curator','driver','trainee','archivist','clerk'))
        verb=rng.choice(('filed','verified','catalogued','inspected','repacked','measured','received'))
        zone=rng.choice(('near the jetty','by the pier','at the gallery','above the quay','in the depot','at the annex'))
        return f'Record {i}: the {crew} {verb} the {name} {zone} in bay {rng.randrange(1,81)}.\n'
    def compose(n):
        while len(lines)<n:
            lines.append(ordinary(len(lines)+1))
        data=lines[:n]
        for j,(place,value) in enumerate(zip(SITES,answers)):
            data[round((.1+.4*j)*n)]=f'Museum register for {place}. Featured exhibit: {value}. End of museum register.\n'
        return ('Read this journal. There are three museum registers among ordinary records.\n'+''.join(data)+
                '\nList the featured exhibit at Juniper Quay, Saffron Point, and Violet Reach, in this order. '+
                'Use each exact lowercase three-word exhibit label, no punctuation except for a single | between '+
                'labels, no padding or other text. Do not include the site names.')
    lines=[]
    n=160
    for _ in range(6):
        text=compose(n)
        length=count(text)
        if length<=0:
            raise ValueError('tokenizer_failure')
        if abs(length-budget)<=32:
            break
        n=max(50,round(n*budget/length))
    else:
        raise RuntimeError('token_budget_not_reached')
    positions=[count(text[:text.index(value)])/length for value in answers]
    if any(text.count(v)!=1 or abs(pos-p)>.02 for v,pos,p in zip(answers,positions,(.1,.5,.9))):
        raise RuntimeError('bad_placement')
    return text,'|'.join(answers),dict(positions=positions,body_tokens=length,records=n)


def measure_long(server,suite):
    warm(server)
    window=server.verified_context
    def count(text):
        return len(server.request('/tokenize',{'content':text,'add_special':False,'parse_special':False},timeout=75)['tokens'])
    for point in suite.split('_'):
        seed={'half':9331,'gate':9463,'full':9689}[point]
        text,expected,detail=build(count,window,point,seed)
        server.event('placement',point=point,goal=target(window,point),seed=seed,**detail)
        row,answer,_=server.chat([dict(role='user',content=text)],768,seed,return_progress=True)
        size_ok=within(window,point,row['prompt_tokens'])
        ok=(exact(answer,expected) and size_ok and not row['looping'] and row['finish']=='stop' and row['cached']==0)
        server.event('gate',task='needle_'+point,grade=ok,expected_sha256=digest(expected),
                     stripped_sha256=digest(answer.strip()),window_size=window,size_ok=size_ok,**row)
        if not ok:
            raise RuntimeError('retrieval_failed_'+point)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite',choices=['half','gate','full','half_gate_full','gate_full'])
    parser.add_argument('engine')
    parser.add_argument('--tag',required=True)
    args=parser.parse_args()
    if args.engine.startswith('meta:'):
        parser.error('Requires the server tokenizer and progress API of llama.cpp.')
    execute([args.engine],args.suite,args.tag,method=measure_long)
