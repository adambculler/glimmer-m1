"""Single-user acceptance checks: no shell, no generated code execution, no real tools or media."""
import argparse
import ast
import base64
import json
import struct
import zlib
from compare import execute
from study import warm
from panel import unfence


RESULT='marigold'
TOOL={'type':'function','function':{
    'name':'lookup_shelf','description':'Return the color label on a museum shelf for the named item.',
    'parameters':{'type':'object','properties':{'item':{'type':'string','enum':['maple']}},
                  'required':['item'],'additionalProperties':False}}}


def valid_call(calls):
    if len(calls)!=1:
        return False
    c=calls[0]
    try:
        return bool(c.get('id') and c['type']=='function' and c['function']['name']=='lookup_shelf'
                    and json.loads(c['function']['arguments'])=={'item':'maple'})
    except (KeyError,AttributeError,ValueError,TypeError):
        return False


def panels_png():
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    w,h=384,256
    row=b'\x00'+bytes([0,0,255])*(w//2)+bytes([255,255,0])*(w//2)
    png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+
         chunk(b'IDAT',zlib.compress(row*h))+chunk(b'IEND',b''))
    return base64.b64encode(png).decode('ascii')


def user(text):
    return {'role':'user','content':text}


def log(server,task,row,correct):
    ok=bool(correct and not row['looping'] and row['finish']=='stop')
    server.event('gate',task=task,grade=ok,**row)
    return ok


def functionality(server):
    row,answer,calls=server.chat([user('Reply with only the English name of the day after Tuesday.')],512,6201)
    log(server,'chat',row,answer.strip()=='Wednesday' and not calls)
    text=('A museum had 8 trays with 17 beads each. It donated 29 beads and then obtained 3 trays of 7 beads. '
          'How many beads are there now? Reply only with the integer, without punctuation.')
    row,answer,calls=server.chat([user(text)],1024,6202)
    log(server,'reason',row,answer.strip()==str(8*17-29+3*7) and row['reason_chars']>0 and not calls)
    messages=[user('Use lookup_shelf once for the item maple. Then respond with just the exact lowercase shelf color returned, no punctuation.')]
    row,answer,calls=server.chat(messages,1024,6203,tools=[TOOL])
    ok=valid_call(calls) and row['finish']=='tool_calls' and not row['looping']
    server.event('gate',task='tool_request',grade=ok,**row)
    if ok:
        messages.extend([dict(role='assistant',content=answer or None,tool_calls=calls),
                         dict(role='tool',tool_call_id=calls[0]['id'],content=json.dumps({'shelf_color':RESULT}))])
        row,answer,calls=server.chat(messages,1024,6204,tools=[TOOL])
        log(server,'tool_reply',row,answer.strip()==RESULT and not calls)
    if getattr(server.cfg,'vision',True):
        image=dict(type='image_url',image_url={'url':'data:image/png;base64,'+panels_png()})
        prompt=dict(type='text',text='Name the two solid colors, left to right, in English. Only lowercase color names separated by |, no spaces.')
        row,answer,calls=server.chat([user([image,prompt])],1024,6205)
        log(server,'vision',row,answer.strip()=='blue|yellow' and not calls)


SPEED=('Write a complete standalone Python 3 module for reconciling two ledgers in cents. Provide typed immutable records, '
       'a CSV parser with explicit validation errors, duplicate detection, stable deterministic matching across two lists, '
       'a summary report with discrepancies and totals, and comprehensive unittest tests for all edge cases. '
       'Use only the standard library. Provide working implementations, not placeholders. Aim for 120 to 170 lines. '
       'Return only the complete Python source without fences or external explanation.')


def throughput(server):
    row,answer,_=server.chat([user(SPEED)],None,6241,timed=True)
    try:
        parsed=ast.parse(unfence(answer))
        syntax=bool(parsed.body)
    except (SyntaxError,ValueError,RecursionError):
        syntax=False
    # Parsing is not a semantic test. Performance is tested independently of code utility.
    valid=bool(row['tps30'] and row['tps30']>=21.5 and not row['looping'] and row['finish']=='stop')
    server.event('gate',task='speed',grade=valid,syntax_only=syntax,**row)


def qualify(server,suite):
    warm(server)
    if suite in ('features','all'):
        functionality(server)
    if suite in ('speed','all'):
        throughput(server)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite',choices=['features','speed','all'])
    parser.add_argument('order',nargs='+')
    parser.add_argument('--tag',required=True)
    args=parser.parse_args()
    if args.suite!='features' and any(name.startswith('meta:') for name in args.order):
        parser.error('The first 30 s gate needs llama.cpp counters, not chunk estimates.')
    execute(args.order,args.suite,args.tag,method=qualify)
