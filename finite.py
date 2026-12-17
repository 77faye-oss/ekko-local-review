"""Bounded integer formulas. No exec/eval, Python object access, imports, strings or I/O."""
import ast,itertools,math,time,operator,re
ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod,ast.BitXor:operator.xor}
cmp={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.Gt:operator.gt,ast.LtE:operator.le,ast.GtE:operator.ge,ast.In:lambda x,y:x in y,ast.NotIn:lambda x,y:x not in y}
fun={'range':range,'sum':sum,'max':max,'min':min,'len':len,'abs':abs,'gcd':math.gcd,'all':all,'any':any,'sorted':sorted,'set':set,'list':list,'int':int}
iters={'permutations':itertools.permutations,'combinations':itertools.combinations,'product':itertools.product,'enumerate':enumerate}
def require(ok):
    if not ok:raise ValueError('formula outside allowed bounds')
def solve(code):
    require(0<len(code)<=2800)
    tree=ast.parse(code)
    nodes=list(ast.walk(tree))
    require(len(nodes)<=650 and any(isinstance(n,(ast.For,ast.ListComp,ast.BinOp,ast.GeneratorExp,ast.AugAssign)) for n in nodes))
    for n in nodes:
        if isinstance(n,ast.Constant):require(type(n.value) in (int,bool) and n.value.bit_length()<=120)
        if isinstance(n,ast.Name):require(re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,28}',n.id))
        if isinstance(n,ast.Attribute):require(n.attr in ('append','index','count','pop','reverse'))
        if isinstance(n,ast.Call):require(isinstance(n.func,ast.Attribute) or isinstance(n.func,ast.Name) and n.func.id in fun.keys()|iters.keys()|{'print'})
        if isinstance(n,(ast.Import,ast.ImportFrom,ast.Lambda,ast.While,ast.With,ast.Try,ast.FunctionDef,ast.ClassDef,ast.NamedExpr)):raise ValueError
    fuel=2000000
    until=time.monotonic()+1.3
    env={};result=[];steps=0
    def pay(units=1):
        nonlocal fuel,steps
        fuel-=units;steps+=1
        if fuel<0 or (steps%1024==0 and time.monotonic()>until):raise ValueError
    def bound(v):
        if type(v) in (int,bool):require(v.bit_length()<=160)
        else:
            require(type(v) in (tuple,list,range,set) and len(v)<=4096)
            pay(1+len(v))
            require(all(type(i) in (int,bool) and i.bit_length()<=160 for i in v))
        return v
    def assign(t,v):
        if isinstance(t,ast.Name):
            require(t.id not in fun and t.id not in iters and t.id!='print')
            env[t.id]=bound(v)
        elif isinstance(t,(ast.Tuple,ast.List)):
            require(type(v) in (list,tuple) and len(t.elts)==len(v))
            for a,b in zip(t.elts,v):assign(a,b)
        elif isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name):
            arr=env[t.value.id];require(type(arr)==list and type(v) in (int,bool))
            arr[expr(t.slice)]=bound(v)
        else:raise ValueError
    def sequence(n):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in iters:
            key=n.func.id
            args=[expr(a) for a in n.args]
            require(1<=len(args)<=8 and type(args[0]) in (list,tuple,range))
            if key=='product':
                repeat=1
                if n.keywords:
                    require(len(n.keywords)==1 and n.keywords[0].arg=='repeat')
                    repeat=expr(n.keywords[0].value)
                require(type(repeat)==int and 0<=repeat<=10 and len(args)*repeat<=12 and all(type(x) in (list,tuple,range) for x in args))
                return itertools.product(*args,repeat=repeat)
            require(not n.keywords and len(args)<=2)
            if key!='enumerate':require((len(args[0]) if len(args)==1 else args[1]) in range(13))
            return iters[key](*args)
        v=expr(n);require(type(v) in (range,list,tuple))
        return v
    def arithmetic(op,x,y):
        if type(x)==type(y)==list and isinstance(op,ast.Add):return bound(x+y)
        if isinstance(op,ast.Mult) and (type(x)==list or type(y)==list):
            if type(y)==list:x,y=y,x
            require(type(y)==int and 0<=y<=4096 and len(x)*y<=4096)
            return bound(x*y)
        require(type(x) in (bool,int) and type(y) in (bool,int))
        return bound(ops[type(op)](x,y))
    def expr(n):
        pay()
        if isinstance(n,ast.Name):return env[n.id]
        if isinstance(n,ast.Constant):return bound(n.value)
        if isinstance(n,(ast.List,ast.Tuple)):
            v=[expr(a) for a in n.elts]
            return bound(v if isinstance(n,ast.List) else tuple(v))
        if isinstance(n,ast.Subscript):
            a=expr(n.value);k=n.slice
            i=slice(*(expr(p) if p else None for p in (k.lower,k.upper,k.step))) if isinstance(k,ast.Slice) else expr(k)
            return bound(a[i])
        if isinstance(n,ast.UnaryOp):
            return bound({ast.Not:operator.not_,ast.USub:operator.neg,ast.UAdd:operator.pos}[type(n.op)](expr(n.operand)))
        if isinstance(n,ast.BinOp):return arithmetic(n.op,expr(n.left),expr(n.right))
        if isinstance(n,ast.Compare):
            v=expr(n.left)
            for op,a in zip(n.ops,n.comparators):
                w=expr(a)
                if not cmp[type(op)](v,w):return False
                v=w
            return True
        if isinstance(n,ast.BoolOp):
            for p in n.values:
                v=expr(p)
                if bool(v)==isinstance(n.op,ast.Or):break
            return v
        if isinstance(n,ast.IfExp):return expr(n.body if expr(n.test) else n.orelse)
        if isinstance(n,(ast.ListComp,ast.GeneratorExp)):
            require(1<=len(n.generators)<=4)
            saved=env.copy();out=[]
            def visit(i):
                if i==len(n.generators):
                    val=expr(n.elt);require(type(val) in (int,bool) and len(out)<4096)
                    out.append(val);return
                g=n.generators[i]
                for v in sequence(g.iter):
                    pay();assign(g.target,v)
                    if all(expr(a) for a in g.ifs):visit(i+1)
            visit(0);env.clear();env.update(saved)
            return bound(out)
        if isinstance(n,ast.Call):
            require(not n.keywords and len(n.args)<=14)
            if isinstance(n.func,ast.Attribute):
                arr=expr(n.func.value);name=n.func.attr
                require(type(arr) in (list,tuple) and name in ('count','index','pop'))
                args=[expr(x) for x in n.args];pay(len(arr)+1)
                if name=='pop':
                    require(type(arr)==list)
                    return bound(arr.pop(*args))
                return bound((arr.count if name=='count' else arr.index)(*args))
            key=n.func.id
            args=[expr(x) for x in n.args]
            for v in args:
                if type(v) not in (int,bool):pay(len(v)+1)
            if key=='sum':require(len(args)==1)
            if key=='int':require(len(args)==1 and type(args[0]) in (int,bool))
            if key in ('list','range','sorted','set'):require(not any(type(a)==set and key=='list' for a in args))
            return bound(fun[key](*args))
        raise ValueError
    class Skip(Exception):pass
    class Stop(Exception):pass
    def block(body,depth):
        require(depth<=12)
        for s in body:
            pay()
            if isinstance(s,ast.Assign) and len(s.targets)==1:assign(s.targets[0],expr(s.value))
            elif isinstance(s,ast.AugAssign) and isinstance(s.target,(ast.Name,ast.Subscript)):
                require(not any(isinstance(p,ast.Call) for p in ast.walk(s.target)))
                assign(s.target,arithmetic(s.op,expr(s.target),expr(s.value)))
            elif isinstance(s,ast.For) and not s.orelse:
                for v in sequence(s.iter):
                    pay();assign(s.target,v)
                    try:block(s.body,depth+1)
                    except Skip:continue
                    except Stop:break
            elif isinstance(s,ast.Continue):raise Skip
            elif isinstance(s,ast.Break):raise Stop
            elif isinstance(s,ast.If):block(s.body if expr(s.test) else s.orelse,depth+1)
            elif isinstance(s,ast.Expr) and isinstance(s.value,ast.Call):
                call=s.value;f=call.func
                require(not call.keywords)
                if isinstance(f,ast.Name) and f.id=='print':
                    require(not result and len(call.args)==1)
                    v=expr(call.args[0]);require(type(v)==list and 0<len(v)<=50 and all(type(x)==int for x in v))
                    result.extend(v)
                elif isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name):
                    arr=env[f.value.id];require(type(arr)==list)
                    if f.attr=='append' and len(call.args)==1:
                        v=expr(call.args[0]);require(type(v) in (int,bool) and len(arr)<4096)
                        arr.append(v)
                    elif f.attr=='reverse' and not call.args:arr.reverse()
                    elif f.attr=='pop':expr(call)
                    else:raise ValueError
                else:raise ValueError
            else:raise ValueError
    try:block(tree.body,0)
    except (Skip,Stop):raise ValueError
    require(result and time.monotonic()<=until and isinstance(tree.body[-1],ast.Expr))
    # The final print must depend on an evaluated quantity, not a literal guess.
    last=tree.body[-1].value
    require(isinstance(last,ast.Call) and isinstance(last.func,ast.Name) and last.func.id=='print')
    require(any(isinstance(x,(ast.BinOp,ast.Name)) for x in ast.walk(last.args[0])))
    return result,ast.unparse(tree)

