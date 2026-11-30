"""Restricted array evaluator for a deliberately limited Excel formula subset."""
import re
from functools import lru_cache
import numpy as np
from openpyxl.formula import Tokenizer

_FUNCS = {'MIN', 'MAX', 'AVERAGE', 'SUM', 'COUNT', 'STDEV.S', 'STDEV.P',
          'ABS', 'SQRT', 'LN', 'EXP', 'IF', 'IFERROR'}
_PRECEDENCE = {'=':1, '<>':1, '<':1, '>':1, '<=':1, '>=':1,
               '+':2, '-':2, '*':3, '/':3, '^':4}


@lru_cache(maxsize=2048)
def compile_formula(formula, anchor):
    tokens = [t for t in Tokenizer(formula).items if t.type not in ('WHITE-SPACE','WSPACE')]
    pos = 0
    def peek():
        return tokens[pos] if pos < len(tokens) else None
    def take():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError('Incomplete formula')
        t = tokens[pos]; pos += 1
        return t
    def expect(value):
        if take().value != value:
            raise ValueError('Invalid formula syntax')
    def expression(minimum=0):
        t = take()
        if t.type == 'OPERATOR-PREFIX' and t.value in ('+', '-'):
            node = ('unary', t.value, expression(5))
        elif t.type == 'PAREN' and t.subtype == 'OPEN':
            node = expression(); expect(')')
        elif t.type == 'FUNC' and t.subtype == 'OPEN':
            name = t.value[:-1].upper()
            if name not in _FUNCS:
                raise ValueError(f'純數值模式尚不支援函式：{name}')
            args = [expression()]
            while peek() is not None and peek().value == ',':
                take(); args.append(expression())
            expect(')')
            if name in ('IF','IFERROR') and len(args) != (3 if name == 'IF' else 2):
                raise ValueError(f'Invalid argument count: {name}')
            if name not in ('IF','IFERROR') and len(args) != 1:
                raise ValueError(f'純數值模式 {name} 僅支援單一參數')
            node = ('call', name, args)
        elif t.type == 'OPERAND' and t.subtype == 'NUMBER':
            number = float(t.value)
            if not np.isfinite(number): raise ValueError('Nonfinite constant')
            node = ('number', number)
        elif t.type == 'OPERAND' and t.subtype == 'TEXT' and t.value == '""':
            node = ('blank',)
        elif t.type == 'OPERAND' and t.subtype == 'RANGE':
            m = re.fullmatch(r'\$?([C-G])([1-9][0-9]*)(?::\$?([C-G])([1-9][0-9]*))?', t.value.upper())
            if not m or (m[3] and m[1] != m[3]):
                raise ValueError('純數值模式僅支援單欄範圍 C:G')
            a, b = int(m[2])-anchor, int(m[4] or m[2])-anchor
            if a > b: raise ValueError('Reverse range not supported')
            node = ('ref', ord(m[1])-ord('C'), a, b, bool(m[3]))
        else:
            raise ValueError(f'純數值模式尚不支援語法：{t.value}')
        while peek() is not None:
            t = peek()
            if t.type == 'OPERATOR-POSTFIX' and t.value == '%':
                if minimum > 6: break
                take(); node = ('unary','%',node); continue
            p = _PRECEDENCE.get(t.value, -1) if t.type == 'OPERATOR-INFIX' else -1
            if p < minimum: break
            take(); node = ('binary',t.value,node,expression(p+1))
        return node
    root = expression()
    if pos != len(tokens): raise ValueError('純數值模式存在未支援語法')
    # Reject array arithmetic, text coercion and logical result columns rather than guess Excel semantics.
    def kind(n):
        tag=n[0]
        if tag=='ref': return 'range' if n[4] else 'number'
        if tag in ('number','blank'): return tag
        if tag=='unary':
            if kind(n[2])!='number': raise ValueError('Unsupported unary operand')
            return 'number'
        if tag=='binary':
            if kind(n[2])!='number' or kind(n[3])!='number': raise ValueError('Unsupported binary operand')
            return 'bool' if _PRECEDENCE[n[1]]==1 else 'number'
        name=n[1]; ks=[kind(a) for a in n[2]]
        if name=='IF':
            if ks[0]!='bool' or any(k not in ('number','blank') for k in ks[1:]): raise ValueError('Unsupported IF operands')
        elif name=='IFERROR':
            if any(k not in ('number','blank') for k in ks): raise ValueError('Unsupported IFERROR operands')
        elif name in ('MIN','MAX','AVERAGE','SUM','COUNT','STDEV.S','STDEV.P'):
            if ks!=['range']: raise ValueError(f'{name} requires one explicit range')
        elif ks!=['number']: raise ValueError(f'{name} requires a number')
        return 'number'
    if kind(root) not in ('number','blank'): raise ValueError('純數值模式僅支援數值結果')
    return root


def evaluate(node, data, rows):
    """NaN is intentional blank; infinity is an error, including invalid arithmetic."""
    def clean(v): return np.where(np.isfinite(v), v, np.inf)
    def scalar(v): return np.broadcast_to(v, (len(rows),))
    def ev(n):
        tag=n[0]
        if tag=='number': return scalar(n[1])
        if tag=='blank': return scalar(np.nan)
        if tag=='ref':
            if n[4]: return data[rows[:,None]+np.arange(n[2],n[3]+1),n[1]]
            return data[rows+n[2],n[1]]
        if tag=='unary':
            a=ev(n[2]); return clean(a if n[1]=='+' else -a if n[1]=='-' else a/100)
        if tag=='binary':
            a,b=ev(n[2]),ev(n[3]); op=n[1]
            fn={'+':np.add,'-':np.subtract,'*':np.multiply,'/':np.divide,'^':np.power,
                '=':np.equal,'<>':np.not_equal,'<':np.less,'>':np.greater,'<=':np.less_equal,'>=':np.greater_equal}[op]
            v=fn(a,b)
            if op=='^': v=np.where((a==0)&(b<=0),np.inf,v)
            return np.where(np.isfinite(a)&np.isfinite(b),clean(v),np.inf)
        name=n[1]; args=[ev(a) for a in n[2]]; a=args[0]
        if name=='IF': return np.where(np.isfinite(a),np.where(a!=0,args[1],args[2]),np.inf)
        if name=='IFERROR': return np.where(np.isinf(a),args[1],a)
        if name=='COUNT': return np.full(len(rows),a.shape[1],dtype=float)
        if name in ('MIN','MAX','AVERAGE','SUM','STDEV.S','STDEV.P'):
            if name=='STDEV.S' and a.shape[1]<2: return scalar(np.inf)
            fn={'MIN':np.min,'MAX':np.max,'AVERAGE':np.mean,'SUM':np.sum,'STDEV.S':lambda x,axis:np.std(x,axis=axis,ddof=1),'STDEV.P':np.std}[name]
            return clean(fn(a,axis=1))
        return clean({'ABS':np.abs,'SQRT':np.sqrt,'LN':np.log,'EXP':np.exp}[name](a))
    with np.errstate(all='ignore'):
        return ev(node)


def calculate_values(data, observed, specs, anchor, backend):
    """Preserve the existing whole-window missing-session guard."""
    data=np.asarray(data,dtype=float); observed=np.asarray(observed,dtype=bool)
    if not np.isfinite(data[observed]).all(): raise ValueError('Nonfinite observed OHLCV')
    prefix=np.r_[0,np.cumsum(~observed,dtype=np.int64)]
    results=[]
    for name,formula,lo,hi in specs:
        node=compile_formula(formula,anchor)
        out=np.full(len(observed),np.nan)
        rows=np.arange(max(0,-lo),max(0,len(observed)-hi))
        rows=rows[prefix[rows+hi+1]==prefix[rows+lo]]
        chunk=max(1,min(2048,1000000//(hi-lo+1)))
        for i in range(0,len(rows),chunk):
            r=rows[i:i+chunk]; v=_evaluate_backend(node,data,r,backend)
            if np.isinf(v).any(): raise ValueError(f'{name}: 公式計算錯誤（可使用 IFERROR 明確處理）')
            out[r]=v
        results.append(out)
    return results

# Compact scalar instruction program for Python and Numba, using the same
# restricted syntax and missing-session guard as the NumPy implementation.
_BINARY = {'+':10,'-':11,'*':12,'/':13,'^':14,'=':15,'<>':16,'<':17,'>':18,'<=':19,'>=':20}
_UNARY = {'+':30,'-':31,'%':32,'ABS':33,'SQRT':34,'LN':35,'EXP':36}
_REDUCE = {'MIN':40,'MAX':41,'AVERAGE':42,'SUM':43,'COUNT':44,'STDEV.S':45,'STDEV.P':46}


def _program(node):
    result = []
    def emit(n):
        tag=n[0]
        if tag=='number': result.append((0,0,0,0,n[1]))
        elif tag=='blank': result.append((1,0,0,0,0))
        elif tag=='ref': result.append((2,n[1],n[2],0,0))
        elif tag=='binary':
            emit(n[2]); emit(n[3]); result.append((_BINARY[n[1]],0,0,0,0))
        elif tag=='unary':
            emit(n[2]); result.append((_UNARY[n[1]],0,0,0,0))
        elif n[1] in _REDUCE:
            r=n[2][0]; result.append((_REDUCE[n[1]],r[1],r[2],r[3],0))
        else:
            for a in n[2]: emit(a)
            result.append((50 if n[1]=='IF' else 51 if n[1]=='IFERROR' else _UNARY[n[1]],0,0,0,0))
    emit(node)
    return np.asarray(result,dtype=np.float64)


def _scalar_program(program, data, rows):
    out=np.empty(len(rows), dtype=np.float64)
    stack=np.empty(len(program), dtype=np.float64)
    for k in range(len(rows)):
        row=rows[k]; top=0
        for instr in program:
            op=int(instr[0]); col=int(instr[1]); lo=int(instr[2]); hi=int(instr[3])
            if op==0: v=instr[4]
            elif op==1: v=np.nan
            elif op==2: v=data[row+lo,col]
            elif 10<=op<=20:
                b=stack[top-1]; a=stack[top-2]; top-=2
                if not np.isfinite(a) or not np.isfinite(b): v=np.inf
                elif op==10: v=a+b
                elif op==11: v=a-b
                elif op==12: v=a*b
                elif op==13: v=a/b if b!=0 else np.inf
                elif op==14: v=np.power(a,b) if not (a==0 and b<=0) else np.inf
                elif op==15: v=1.0 if a==b else 0.0
                elif op==16: v=1.0 if a!=b else 0.0
                elif op==17: v=1.0 if a<b else 0.0
                elif op==18: v=1.0 if a>b else 0.0
                elif op==19: v=1.0 if a<=b else 0.0
                else: v=1.0 if a>=b else 0.0
                if not np.isfinite(v): v=np.inf
            elif 30<=op<=36:
                a=stack[top-1]; top-=1
                if not np.isfinite(a): v=np.inf
                elif op==30: v=a
                elif op==31: v=-a
                elif op==32: v=a/100
                elif op==33: v=abs(a)
                elif op==34: v=np.sqrt(a)
                elif op==35: v=np.log(a)
                else: v=np.exp(a)
                if not np.isfinite(v): v=np.inf
            elif 40<=op<=46:
                count=hi-lo+1
                if op==44: v=float(count)
                elif op==45 and count<2: v=np.inf
                else:
                    v=data[row+lo,col]
                    if op>=42: v=0.0
                    mean=0.0; m2=0.0; n=0
                    for offset in range(lo,hi+1):
                        a=data[row+offset,col]
                        if op==40: v=min(v,a)
                        elif op==41: v=max(v,a)
                        elif op<=43: v+=a
                        else:
                            n+=1; delta=a-mean; mean+=delta/n; m2+=delta*(a-mean)
                    if op==42: v/=count
                    elif op>=45: v=np.sqrt(max(0.0,m2)/(count-(1 if op==45 else 0)))
                if not np.isfinite(v): v=np.inf
            elif op==50:
                a=stack[top-3]; b=stack[top-2]; c=stack[top-1]; top-=3
                v=(b if a!=0 else c) if np.isfinite(a) else np.inf
            else:
                a=stack[top-2]; b=stack[top-1]; top-=2
                v=b if np.isinf(a) else a
            stack[top]=v; top+=1
        out[k]=stack[0]
    return out


_JIT_PROGRAM=None

def _evaluate_backend(node, data, rows, backend):
    global _JIT_PROGRAM
    if backend=='numpy': return evaluate(node,data,rows)
    if backend=='numba':
        if _JIT_PROGRAM is None:
            from numba import njit
            _JIT_PROGRAM=njit(cache=True,nogil=True,error_model='numpy')(_scalar_program)
        return _JIT_PROGRAM(_program(node),data,rows)
    if backend=='python':
        with np.errstate(all='ignore'):
            return _scalar_program(_program(node),data,rows)
    raise ValueError(f'不支援純數值運算後端：{backend}')
