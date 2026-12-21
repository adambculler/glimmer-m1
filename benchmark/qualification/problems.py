"""Six tiny synthesis problems. Parse to finite data; never invoke Python on an answer."""
import ast
import operator
import re


TASKS = {
    'cartons': (
        'Find the smallest number of cartons needed to ship x items, at most y items per carton; x>=0 and y>0. No cartons are needed for no items.',
        ((11, 4, 3), (0, 8, 0), (1, 1, 1), (12, 4, 3), (1000001, 10, 100001), (2, 10, 1), (47, 1, 47), (999999, 999999, 1))),
    'nearest': (
        'Round x divided by y to the nearest integer. Exact halves round away from zero. x is signed and y>0.',
        ((14, 5, 3), (0, 9, 0), (3, 2, 2), (-3, 2, -2), (-7, 4, -2), (-2, 5, 0), (99, 2, 50), (-1, 2, -1), (8, 3, 3), (-9, 2, -5))),
    'dial': (
        'On a 24-position circular dial numbered 0 to 23, start at x and reach y. Return the shortest signed integer step count, increasing numbers positive. For a tie choose positive.',
        ((5, 8, 3), (0, 0, 0), (22, 1, 3), (0, 23, -1), (0, 12, 12), (12, 0, 12), (19, 7, 12), (11, 0, -11), (23, 0, 1))),
    'magnitude': (
        'Select whichever signed input has the larger absolute value. Keep its sign. If tied return x.',
        ((12, -7, 12), (0, 0, 0), (-15, 15, -15), (15, -15, 15), (-4, -19, -19), (3, 4, 4), (0, -12, -12), (-2000, 1999, -2000))),
    'tiers': (
        'Calculate the total cost of x units (x>=0). The first y units cost 4 each, the next y cost 3 each, and all remaining units cost 2 each. y>0.',
        ((13, 10, 49), (0, 3, 0), (6, 6, 24), (10, 5, 35), (11, 5, 37), (16, 4, 44), (1, 1, 4), (9999, 1, 20001), (5, 20, 20))),
    'overlap': (
        'How many integers belong to both half-open intervals [x,x+y) and [-3,5)? x is signed and y>=0.',
        ((0, 2, 2), (-3, 8, 8), (-8, 5, 0), (5, 9, 0), (-5, 14, 8), (1, 0, 0), (-9, 7, 1), (3, 5, 2), (8, 0, 0), (-4, 1, 0))),
}

INSTRUCTIONS = (
    ' Write only a Python function def solve(x, y): with one return expression and no '
    'other statements. No Markdown, annotations, defaults or comments. Inputs are integers '
    'with absolute value at most 2000000. Result must be an integer. Use only x, y, '
    'integer constants from 0 to 10000, parentheses, + - * // %, unary minus, abs(a), '
    'min(a,b), max(a,b), and optional A if C else B with C a single comparison '
    '(== != < <= > >=). Keep intermediates within signed 64-bit magnitude. '
    'Limit source to 768 ASCII characters, 64 expression nodes and depth 12.')
ARITH = {'+': operator.add, '-': operator.sub, '*': operator.mul, '//': operator.floordiv,
         '%': operator.mod, 'neg': operator.neg, 'abs': abs, 'min': min, 'max': max}
CMP = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le,
       '>': operator.gt, '>=': operator.ge}
OPS = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.FloorDiv: '//', ast.Mod: '%',
       ast.Eq: '==', ast.NotEq: '!=', ast.Lt: '<', ast.LtE: '<=', ast.Gt: '>', ast.GtE: '>='}


def questions():
    for seed, (name, (task, _)) in enumerate(TASKS.items(), 9501):
        yield name, seed, task + INSTRUCTIONS


def convert(node):
    if type(node) is ast.Name:
        return node.id
    if type(node) is ast.Constant and type(node.value) is int:
        return node.value
    if type(node) is ast.BinOp and type(node.op) in OPS:
        return [OPS[type(node.op)], convert(node.left), convert(node.right)]
    if type(node) is ast.UnaryOp and type(node.op) is ast.USub:
        return ['neg', convert(node.operand)]
    if (type(node) is ast.Call and type(node.func) is ast.Name and not node.keywords
            and node.func.id in ('abs', 'min', 'max')):
        return [node.func.id, *map(convert, node.args)]
    if type(node) is ast.Compare and len(node.ops)==1 and type(node.ops[0]) in OPS:
        return [OPS[type(node.ops[0])], convert(node.left), convert(node.comparators[0])]
    if type(node) is ast.IfExp:
        return ['if', convert(node.test), convert(node.body), convert(node.orelse)]
    raise ValueError('unsupported_node')


def parse(text):
    if len(text)>768 or not text.isascii() or '#' in text:
        raise ValueError('source')
    text=text.strip()
    if not re.match(r'def\s+solve\s*\(\s*x\s*,\s*y\s*\)\s*:', text):
        raise ValueError('signature')
    body=ast.parse(text).body
    if not (len(body)==1 and type(body[0]) is ast.FunctionDef and len(body[0].body)==1
            and type(body[0].body[0]) is ast.Return):
        raise ValueError('body')
    return convert(body[0].body[0].value)


def validate(tree):
    budget=64
    def visit(node, depth, condition=False):
        nonlocal budget
        budget-=1
        if depth>12 or budget<0:
            raise ValueError('size')
        if not condition and ((type(node) is int and 0<=node<=10000) or
                              (type(node) is str and node in ('x','y'))):
            return
        if type(node) is not list or not node or type(node[0]) is not str:
            raise ValueError('node')
        op=node[0]
        if not (op in CMP if condition else op in ARITH or op=='if'):
            raise ValueError('operation')
        if len(node)!=(4 if op=='if' else 2 if op in ('abs','neg') else 3):
            raise ValueError('arity')
        for i,child in enumerate(node[1:]):
            visit(child,depth+1,op=='if' and i==0)
    visit(tree,1)


def value(t,x,y):
    if type(t) is int:
        return t
    if type(t) is str:
        return x if t=='x' else y
    op=t[0]
    if op=='if':
        return value(t[2 if value(t[1],x,y) else 3],x,y)
    args=[value(a,x,y) for a in t[1:]]
    if op in CMP:
        return CMP[op](*args)
    number=ARITH[op](*args)
    if abs(number)>=2**63:
        raise OverflowError
    return number


def replay(key,tree):
    validate(tree)  # check both branches, even when none of the inputs would select one
    return [value(tree,x,y)==expected for x,y,expected in TASKS[key][1]]


def check(key,answer):
    tree=None
    try:
        tree=parse(answer)
        cases=replay(key,tree)
    except (SyntaxError,ValueError,RecursionError,TypeError):
        return dict(verdict='format',tree=None,cases=[])
    except ArithmeticError:
        return dict(verdict='arithmetic',tree=tree,cases=[])
    return dict(verdict='pass' if all(cases) else 'wrong',tree=tree,cases=cases)
