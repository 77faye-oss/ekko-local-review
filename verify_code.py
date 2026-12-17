"""Interpret a small, bounded integer Python subset. Never compile or run user code."""
import ast,operator,re,json
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv,
     ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.Gt:operator.gt,ast.LtE:operator.le,ast.GtE:operator.ge}
FUN={'len':len,'sum':sum,'min':min,'max':max,'sorted':sorted,'list':list,'set':set,'abs':abs,'range':range,'enumerate':enumerate}
def need(x):
    if not x:raise ValueError
def interpret(src):
    need(0<len(src)<=5000)
    tree=ast.parse(src)
    need(sum(1 for _ in ast.walk(tree))<=1000)
    env={}
    output=[]
    fuel=30000
    def cost(n=1):
        nonlocal fuel
        fuel-=n
        need(fuel>0)
    def check(x):
        t=type(x)
        if t==int:need(x.bit_length()<=192)
        elif t in (list,tuple,set,range):
            need(len(x)<=1024)
            cost(len(x))
            for v in x:need(type(v)==int and v.bit_length()<=192)
        else:need(t==bool)
        return x
    def assign(target,val):
        if isinstance(target,ast.Name):
            need(target.id not in FUN and target.id!='print')
            env[target.id]=check(val)
        elif isinstance(target,(ast.List,ast.Tuple)):
            need(len(val)==len(target.elts) and type(val) in (list,tuple))
            for k,x in zip(target.elts,val):assign(k,x)
        else:raise ValueError
    def iterate(n):
        e=n.iter
        if isinstance(e,ast.Call) and isinstance(e.func,ast.Name) and e.func.id=='enumerate':
            need(not e.keywords and len(e.args) in (1,2))
            args=[expr(a) for a in e.args]
            need(type(args[0]) in (list,tuple,range))
            return enumerate(*args)
        v=expr(e)
        need(type(v) in (list,tuple,range))
        return v
    def expr(n):
        cost()
        if isinstance(n,ast.Constant):return check(n.value)
        if isinstance(n,ast.Name):return env[n.id]
        if isinstance(n,(ast.List,ast.Tuple)):
            a=[expr(i) for i in n.elts]
            return check(tuple(a) if isinstance(n,ast.Tuple) else a)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            a=expr(n.operand)
            need(type(a)==int)
            return check(-a if isinstance(n.op,ast.USub) else a)
        if isinstance(n,(ast.BinOp,ast.Compare)):
            if isinstance(n,ast.Compare):
                need(len(n.ops)==1)
                op,r=n.ops[0],n.comparators[0]
            else:op,r=n.op,n.right
            l,r=expr(n.left),expr(r)
            need(type(l)==type(r)==int)
            return check(OPS[type(op)](l,r))
        if isinstance(n,ast.Subscript):
            a=expr(n.value)
            idx=n.slice
            i=slice(*(expr(p) if p else None for p in (idx.lower,idx.upper,idx.step))) if isinstance(idx,ast.Slice) else expr(idx)
            return check(a[i])
        if isinstance(n,ast.Call):
            need(isinstance(n.func,ast.Name) and not n.keywords and len(n.args)<=5 and n.func.id!='enumerate')
            args=[expr(a) for a in n.args]
            if args and type(args[0])==set:need(n.func.id in ('sum','sorted','len','min','max','set'))
            if n.func.id=='sorted' and not args:raise ValueError
            return check(FUN[n.func.id](*args))
        if isinstance(n,ast.ListComp):
            need(len(n.generators)==1)
            gen=n.generators[0]
            saved=env.copy()
            a=[]
            for v in iterate(gen):
                assign(gen.target,v)
                if all(expr(test) for test in gen.ifs):a.append(expr(n.elt))
            env.clear()
            env.update(saved)
            return check(a)
        raise ValueError
    def block(nodes,depth=0):
        need(depth<=4)
        for n in nodes:
            cost()
            if isinstance(n,ast.Assign) and len(n.targets)==1:assign(n.targets[0],expr(n.value))
            elif isinstance(n,ast.For) and not n.orelse:
                for v in iterate(n):
                    cost()
                    assign(n.target,v)
                    block(n.body,depth+1)
            elif isinstance(n,ast.If):block(n.body if expr(n.test) else n.orelse,depth+1)
            elif isinstance(n,ast.Assert):
                if not expr(n.test):raise AssertionError(n.lineno)
            elif isinstance(n,ast.Expr):
                call=n.value
                need(isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='print' and len(call.args)==1 and not call.keywords)
                a=expr(call.args[0])
                need(type(a) in (int,list,bool) and len(output)<12)
                output.append(a)
            else:raise ValueError
    block(tree.body)
    need(output)
    result=json.dumps(output[0] if len(output)==1 else output)
    need(len(result)<=1200)
    return result
def snippet(q):
    m=re.findall(r'(?ms)^[ \t]*('+chr(96)+r'{3}|~{3})(?:python|py)?[ \t]*\r?\n(.+?)^\1[ \t]*(?=\r?$)',q,re.I)
    if len(m)!=1:return
    try:return interpret(m[0][1])
    except AssertionError as e:return '受限解释时第 '+str(e.args[0])+' 行断言失败'
    except SyntaxError as e:return 'Python 解析失败，代码块第 '+str(e.lineno)+' 行'
    except (ValueError,KeyError,TypeError,ArithmeticError,RecursionError,IndexError):return
