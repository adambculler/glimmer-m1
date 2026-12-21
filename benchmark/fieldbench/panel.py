"""Pinned public text, controlled transforms, no eval/exec or tool execution."""
import ast
import hashlib
from pathlib import Path
from workload import SQL, check_query
import re


def document():
    raw = (Path(__file__).with_name('data')/'apache-2.0.txt').read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30':
        raise ValueError('document_changed')
    return raw.decode()


def edit_source():
    return '''from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    label: str
    posted: bool
    cents: int


def summarize(entries):
    results = {}
    for entry in entries:
        if not entry.posted:
            continue
        key = entry.label.strip()
        if not key:
            continue
        results[key] = results.get(key, 0) + entry.cents
    return sorted(results.items(), key=lambda item: (item[0], item[1]))


def as_rows(entries):
    for label, amount in summarize(entries):
        yield {"label": label, "net_cents": amount}


def reconcile(entries, expected):
    actual = sum(item[1] for item in summarize(entries))
    return {"actual": actual, "expected": expected, "difference": actual - expected}'''


def edit_result():
    return edit_source().replace('entry.label.strip()', 'entry.label.strip().casefold()')


def unfence(text):
    text = text.strip()
    m = re.fullmatch(r'```(?:python|py)?\s*\n(.*)\n```', text, flags=re.S)
    return m[1].strip() if m else text


def grade(task, answer):
    if task=='sql':
        return check_query(answer)
    if task=='document':
        return answer.strip() == 'Definitions|Redistribution|Accepting Warranty or Additional Liability'
    if task=='edit':
        return unfence(answer) == edit_result()
    if task=='code':
        try:
            tree = ast.parse(unfence(answer))
        except (SyntaxError, ValueError, RecursionError):
            return False
        for expr in ('min(hi, max(value, lo))','max(lo, min(value, hi))',
                     'min(hi, max(lo, value))','max(lo, min(hi, value))',
                     'min(max(value, lo), hi)','max(min(value, hi), lo)',
                     'min(max(lo, value), hi)','max(min(hi, value), lo)'):
            reference = ast.parse('def clamp(value, lo, hi): return ' + expr)
            if ast.dump(tree) == ast.dump(reference):
                return True
        return False
    if task=='warmup':
        return answer.strip().lower() == 'cobalt'
    raise ValueError('unexpected_task')


def prompt(task):
    if task=='sql':
        return SQL
    if task=='code':
        return ('Write Python: def clamp(value, lo, hi): for integers with lo <= hi. Return the value '
                'limited to that inclusive range. Use a single return statement nesting min and max. '
                'Output the function only, no annotations, docstring, examples or markdown.')
    if task=='document':
        return ('Read the complete public document below. Extract the exact headings of numbered '
                'sections 1, 4 and 9 in that order, without the numbers or final periods. '
                'Separate with a single | and no padding. Return only that line.\n\n'+document())
    if task=='edit':
        return ('Apply exactly one edit to the Python file below: append .casefold() to entry.label.strip(). '
                'Copy the complete file with no other modifications. Preserve whitespace. No markdown or explanation.\n\n'
                +edit_source())
    raise ValueError('unknown_workload')


def cases(suite):
    tasks = {'screen':('code','document'), 'edits':('edit',), 'coding':('code',),
             'mixed':('code','document','edit'), 'practical':('sql','edit')}[suite]
    return [(task,1701+10*i+offset, f'Trial {i+1}. '+prompt(task))
            for i in range(3) for offset,task in enumerate(tasks)]
