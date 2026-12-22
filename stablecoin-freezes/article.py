"""Run python3 article.py /path/to/snapshot. Uses standard library and Pillow."""
from reproduce import ROOT, calculate, check, main, read, segment, write, FREEZE, BURN
from collections import Counter, defaultdict
from decimal import Decimal as D
from statistics import mean, median
from pathlib import Path
from datetime import datetime
import os, sys, csv

def num(x, places=0):
    return f"{x:,.{places}f}".replace(",", " ").replace(".", ",")

def pct(x):
    return ("+" if x > 0 else "") + num(x, 1) + "%"

def change(a,b):
    return 100*(b/a-1)

def segment_name(s):
    c,t=s.split("_")
    return t+" · "+c.title()

def chart(name,title,caption,headers,rows,note,bars=False):
    from PIL import Image, ImageFont, ImageDraw
    with (OUT/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as file:
        wr=csv.writer(file)
        wr.writerow(headers)
        wr.writerows(rows)
    im=Image.new("RGB",(1600,924),"#FAFBFC")
    d=ImageDraw.Draw(im)
    ink,teal,gray="#182E48","#00796F","#475D70"
    def txt(x,y,v,size=33,bold=False,color=ink,right=False,width=1490):
        face=os.getenv("FONT_BOLD" if bold else "FONT_REGULAR", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
        while True:
            font=ImageFont.truetype(face,size)
            if d.textlength(str(v),font=font)<=width:break
            size-=1
            check(size>=20, "Text overflow: "+str(v))
        d.text((x,y),str(v),font=font,fill=color,anchor="rm" if right else "lm")
    txt(52,48,"USDT  /  USDC      •      ОНЧЕЙН-АНАЛИЗ",24,True,teal)
    txt(50,118,title,48,True)
    txt(52,185,caption,29,False,gray)
    left=520 if len(headers)<5 else 340
    step=(1540-left)/(len(headers)-1)
    def line(y,cells,head=False):
        for j,v in enumerate(cells):
            x=52 if not j else left+j*step
            if bars and j==1 and not head:
                w=float(str(v).replace(" ","").replace(",","."))/max(float(str(r[1]).replace(" ","").replace(",",".")) for r in rows)
                d.rectangle((left,y-13,x-210,y+13),fill="#E3EBEF")
                d.rectangle((left,y-13,left+(x-left-210)*w,y+13),fill=teal)
            txt(x,y,v,26 if head else 34,head or j==len(cells)-1,gray if head else teal if j==len(cells)-1 else ink,j>0,left-76 if j==0 else step-24)
    line(270,headers,True)
    for i,r in enumerate(rows):
        pitch=min(130,446/len(rows))
        y=307+i*pitch
        d.line((52,y,1545,y),fill="#CFDAE0",width=2)
        line(y+pitch/2,r)
    txt(52,796,note,28,True,teal)
    d.line((52,841,1545,841),fill="#CFDAE0",width=2)
    txt(52,879,"Источники данных   •   Журналы контрактов Tether и Circle"+("   /   DefiLlama" if name in ["rates","days-test","comparison"] else "")+"     ·     UTC",24,False,gray)
    im.save(OUT/(name+".png"))

def group_amount(rows,n):
    a=Counter()
    for r in rows:
        if r["balance_raw"]:a[r["wallet_hex"]]+=int(r["balance_raw"])
    return D(sum(sorted(a.values(),reverse=True)[n:]))/10**6

def run(root):
    global OUT
    OUT=root/"results"/"figures"
    OUT.mkdir(parents=True,exist_ok=True)
    summary,rates,cases=calculate(root/"data")
    data=read(root/"data","events.csv")
    bytx={r["transaction_hash"]:r for r in data}
    events=[r for r in data if r["event"] in FREEZE]
    def get(y,s="all",months=10):
        return [r for r in events if int(r["timestamp_utc"][:4])==y and int(r["timestamp_utc"][5:7])<=months and s in ("all",segment(r),r["chain"])]
    def rate(y,s="all"):
        return next(r for r in rates if r["year"]==y and r["segment"]==s)
    def amounts(rows):
        return [D(r["balance_raw"])/10**6 for r in rows if r["balance_raw"]]
    def drop(y,n,m):
        a=Counter(r["timestamp_utc"][:10] for r in get(y,months=m))
        return sum(sorted(a.values(),reverse=True)[n:])
    T,E,C="tron_USDT","ethereum_USDT","ethereum_USDC"
    years=range(2020,2027)
    rows=[]
    for r in data:
        kind="freeze" if r["event"] in FREEZE else "burn" if r["event"]==BURN else "release"
        raw=r["balance_raw"]
        status=("not_applicable" if kind!="freeze" else "missing" if not raw else
                "conditional" if r["method"] in ("pilot","mass") else "estimated")
        rows.append(dict(operation=kind,balance_status=status,
            balance_tokens=D(raw)/10**6 if raw else "",
            destroyed_tokens=D(r["destroyed_units_raw"])/10**6 if r["destroyed_units_raw"] else "",**r))
    write(root/"results","events-status.csv",rows)
    periods=[]
    for y in years:
        for m in ([10,12] if y<2026 else [10]):
            for s in [E,C,T,"all"]:
                v=get(y,s,m)
                vals=amounts(v)
                periods.append(dict(year=y,months=m,segment=s,events=len(v),
                    addresses=len({r["wallet_hex"] for r in v}),known=len(vals),
                    zero=vals.count(0),positive=len(vals)-vals.count(0),usd=sum(vals)))
    write(root/"results","periods.csv",periods)
    days=defaultdict(list)
    for r in events:
        days[r["timestamp_utc"][:10],segment(r)].append(r)
    write(root/"results","days.csv",[dict(date=k,segment=s,events=len(v),
        known=len(amounts(v)),zero=amounts(v).count(0),addresses=len({r["wallet_hex"] for r in v}))
        for (k,s),v in sorted(days.items())])
    following={r["wallet_hex"]:r["transaction_hash"] for r in days["2026-03-24",E]}
    write(root/"results","overlap.csv",[dict(address=r["wallet_hex"],circle=r["transaction_hash"],
        tether=following.get(r["wallet_hex"],"")) for r in days["2026-03-23",C] if r["balance_raw"]=="0"])
    groups=[]
    for s in [E,C,T]:
        for label in ["all","positive","zero"]:
            v=[r for r in cases if r["segment"]==s and (label=="all" or
                (label=="positive" and int(r["balance_raw"] or 0)>0) or (label=="zero" and r["balance_raw"]=="0"))]
            groups.append(dict(segment=s,group=label,n=len(v),released=sum(bool(r["release_tx"]) for r in v),
                burned=sum(bool(r["burn_tx"]) for r in v),both=sum(bool(r["burn_tx"] and r["release_tx"]) for r in v)))
    write(root/"results","outcomes.csv",groups)
    term="Январь–октябрь каждого года"
    period="Ethereum   ·   Январь–октябрь 2026 года"
    alltime="Январь 2020 — октябрь 2026 года"
    chart("annual","Сколько блокировок провели Tether и Circle","Полные календарные годы",["Год","Блокировки"],[[y,num(len(get(y,months=12)))] for y in range(2020,2026)],"Неполный 2026 год в это сравнение не входит.",True)
    rows=[]
    for s in [T,E,C,"all"]:
        a,b=[len(get(y,s)) for y in [2025,2026]]
        rows.append([segment_name(s) if s!="all" else "Всего",num(a),num(b),f"{b-a:+}",pct(change(a,b))])
    chart("change","Где изменилось число блокировок",term,["Актив","2025","2026","Разница","Изменение"],rows,"Учитываются все записи о внесении адресов в черный список.")
    for name,ys,m,ns in [("peaks",[2024,2025],12,[0,1,5]),("days-test",[2020,2026],10,[0,1,3,5,10])]:
        rows=[]
        for n in ns:
            a,b=[drop(y,n,m)/(rate(y)["mean_bn"] if m==10 else 1) for y in ys]
            rows.append([str(n),num(a,2 if m==10 else 0),num(b,2 if m==10 else 0),pct(change(a,b))])
        chart(name,"Как пиковые дни влияют на сравнение","Число блокировок за полный год" if m==12 else "Блокировки на $1 млрд   ·   "+term,["Исключено дней",*ys,"Изменение"],rows,"Для каждого года отдельно исключены дни с наибольшим числом блокировок.")
    chart("regularity","Число дней с блокировками",term,["Год","Дни с блокировками"],[[y,len(set(r["timestamp_utc"][:10] for r in get(y)))] for y in years],"День учитывается один раз независимо от числа блокировок.",True)
    chart("rates","Сколько блокировок приходится на $1 млрд",term,["Год","USDT · Tron","USDT · ETH","USDC · ETH","Всего"],[[y]+[num(rate(y,s)["per_bn"],2) for s in (T,E,C,"all")] for y in years],"Для общего показателя использована сумма средних объемов в обращении.")
    detail=[]
    for c in ("ethereum","tron"):
        for y in [2025,2026]:
            for mode in (["all","forward_only"] if c=="tron" else ["all"]):
                subset=[r for r in get(y,c) if mode=="all" or r["method"]=="forward_ledger"]
                for n in [0,1,3,5,10]:
                    detail.append(dict(network=c,year=y,mode=mode,excluded=n,events=len(get(y,c)),known=len(amounts(subset)),usd=group_amount(subset,n)))
    write(root/"results","amounts.csv",detail)
    def total(c,y,n):
        return next(r["usd"] for r in detail if (r["network"],r["year"],r["mode"],r["excluded"])==(c,y,"all",n))
    rows=[]
    for c in ["ethereum","tron"]:
        for n in (0,3,10):
            a,b=[total(c,y,n)/10**6 for y in [2025,2026]]
            rows.append([c.title()+("   ·   все" if not n else "   ·   без топ-"+str(n)),num(a,2),num(b,2),pct(change(a,b))])
    chart("address-test","Как крупнейшие адреса влияют на итог","Январь–октябрь   ·   Сумма известных балансов, млн долларов",["Сеть и выборка","2025","2026","Изменение"],rows,"Адреса ранжируются отдельно в каждой сети и каждом периоде. В Tron есть пропуски.")
    a=Counter()
    for r in get(2026,"ethereum"):a[r["wallet_hex"]]+=int(r["balance_raw"])
    top=a.most_common(3)
    write(root/"results","top3.csv",[dict(address=k,usd=D(v)/10**6) for k,v in top])
    chart("balances","Три крупнейших адреса в Ethereum",period,["Адрес","Сумма, млн долларов"],[[k[:6]+"…"+k[-4:],num(D(v)/10**12,2)] for k,v in top]+[["Остальные адреса",num(total("ethereum",2026,3)/10**6,2)]],"На три адреса пришлось "+num(100*sum(v for k,v in top)/sum(a.values()),1)+"% суммы балансов USDT и USDC в Ethereum.",True)
    rows=[];parts=[]
    for s in [E,T,C,"all"]:
        subset=[r for r in events if s in ("all",segment(r))]
        v=amounts(subset);title="Всего" if s=="all" else segment_name(s)
        rows.append([title,num(len(subset)),num(len(v)),num(sum(v)/10**6,2)])
        if s!="all":parts.append([title,num(sum(v)/10**6,2)])
    chart("coverage","Для скольких блокировок известен баланс",alltime,["Актив","Блокировки","С оценкой","Сумма, млн $"],rows,"Пропуски исключены только из денежной оценки. Балансы взяты по номиналу.")
    chart("volume","Сумма известных балансов по сетям",alltime,["Актив","Сумма, млн долларов"],parts,"Всего $"+num(D(summary["usd"])/10**9,2)+" млрд. При повторной блокировке средства могут учитываться повторно.",True)
    rows=[]
    for s in [E,C]:
        v=amounts(get(2026,s))
        for group in [v,[x for x in v if x]]:
            rows.append([s[-4:]+(" · все" if group is v else " · выше $0"),len(group),"$"+num(mean(group)),"$"+num(median(group))])
    chart("median","Средний и медианный баланс при блокировке",period,["Выборка","Блокировки","Среднее","Медиана"],rows,"Нулевая медиана USDC учитывает 334 блокировки без USDC на адресе.")
    chart("gap","Медиана среди положительных балансов",period,["Токен","Медианный баланс, доллары"],[[s[-4:],num(median(x for x in amounts(get(2026,s)) if x))] for s in [E,C]],"В расчет вошли только блокировки с положительным балансом соответствующего токена.",True)
    rows=[]
    for y in [2025,2026]:
        v=amounts(get(y,C));rows.append([y,v.count(0),len(v)-v.count(0),len(v)])
    chart("zero","Сколько раз Circle блокировала адреса без USDC","Ethereum   ·   "+term,["Год","Нулевой баланс","Выше нуля","Всего"],rows,"Нулевой баланс USDC не исключает наличия других активов.")
    rows=[]
    for s in [C,T,E,"all"]:
        sub=[r for r in cases if s in ("all",r["segment"])]
        n=sum(bool(r["release_tx"]) for r in sub)
        rows.append([segment_name(s) if s!="all" else "Всего",num(len(sub)),n,num(100*n/len(sub),1)+"%"])
    chart("unlocks","Как часто ограничения снимали за год","Первые блокировки с полными 365 днями наблюдения",["Актив","Случаи","Снятия","Доля"],rows,"Для каждого адреса срок отсчитывается отдельно по токену и сети.")
    case=next(c for c in cases if c["burn_tx"].startswith("0x582ccaa294e4"))
    rows=[]
    for k,label in zip(["freeze_tx","burn_tx","release_tx"],["Блокировка","Уничтожение USDT","Разблокировка"]):
        r=bytx[case[k]]
        rows.append([label,r["timestamp_utc"][:10],r["timestamp_utc"][11:19]])
    diff=(datetime.fromisoformat(bytx[case["release_tx"]]["timestamp_utc"])-datetime.fromisoformat(bytx[case["burn_tx"]]["timestamp_utc"])).seconds
    chart("timeline","Что произошло перед разблокировкой","Ethereum   ·   USDT   ·   "+case["address"],["Операция","Дата","Время UTC"],rows,"Между уничтожением USDT и снятием ограничений прошло "+str(diff)+" секунды.")
    rows=[]
    for n in [-1,0,1000,10000,100000]:
        rows.append(["Все" if n==-1 else "Выше $0" if n==0 else "От $"+num(n)]+[num(D(sum(x>0 if n==0 else x>=n for x in amounts(get(2026,s))))/rate(2026,s)["mean_bn"],2) for s in [C,E]])
    chart("comparison","Блокировки на $1 млрд в обращении",period,["Баланс перед блокировкой","USDC","USDT"],rows,"Знаменатель для каждого токена одинаков при всех порогах.")

if __name__=="__main__":
    main()
    run(Path(sys.argv[1]).resolve())
