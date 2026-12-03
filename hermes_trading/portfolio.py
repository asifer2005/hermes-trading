from .score import metrics

def rsi(bars, period):
    close = [r["c"] for r in bars]
    delta = [b-a for a,b in zip(close,close[1:])]
    if len(delta)<period:
        raise ValueError("Historial insuficiente para RSI")
    gain=sum(max(d,0) for d in delta[:period])/period
    loss=sum(max(-d,0) for d in delta[:period])/period
    for d in delta[period:]:
        gain=(gain*(period-1)+max(d,0))/period
        loss=(loss*(period-1)+max(-d,0))/period
    return 100*gain/(gain+loss) if gain+loss else 50

def initial(strategy, assets):
    capital=strategy["initial_usdt"]
    return dict(initial=capital,cash=capital,peak=capital,equity=capital,max_dd=0,assets=assets,
                positions={},closed=[],halted=False,last=0,start=None)

def tick(book, data, strategy, goal):
    """One synchronized closed minute. Costs apply to buys and liquidations."""
    t=next(iter(data.values()))[-1]["t"]+60
    if t<=book["last"] or book["halted"]:
        return
    if book["positions"] and t-book["last"]!=60:
        raise RuntimeError("Faltan minutos con posiciones abiertas. Revisa el historial antes de continuar.")
    if book["start"] is None:
        book["start"]=t
    book["last"]=t
    fee=strategy["fee_pct_per_side"]/100
    slip=strategy["slippage_pct_per_side"]/100
    stop=strategy["stop_loss_pct"]/100
    signals={a:rsi(rows,strategy["rsi_period"]) for a,rows in data.items()}
    positions=book["positions"]
    previously_open=set(positions)
    first_close=len(book["closed"])

    def sell(a,price,reason):
        p=positions.pop(a)
        fill=price*(1-slip)
        proceeds=p["qty"]*fill*(1-fee)
        book["cash"]+=proceeds
        book["closed"].append(dict(**p,asset=a,closed=t,exit=fill,net_usdt=proceeds-p["cost"],
            exit_fee=p["qty"]*fill*fee,reason=reason,initial_usdt=book["initial"],portfolio_start=book["start"]))

    def mark():
        equity=book["cash"]+sum(p["qty"]*data[a][-1]["c"]*(1-slip)*(1-fee) for a,p in positions.items())
        book["equity"]=equity
        book["peak"]=max(book["peak"],equity)
        dd=(book["peak"]-equity)/book["peak"]
        book["max_dd"]=max(book["max_dd"],dd)
        if equity<=book["peak"]*(1-goal["max_drawdown"]):
            book["halted"]=True
            for a in list(positions):
                sell(a,data[a][-1]["c"],"portfolio_drawdown")

    for a in list(positions):
        bar=data[a][-1]
        if bar["l"]<=positions[a]["stop"]:
            sell(a,min(bar["o"],positions[a]["stop"]),"stop")
        elif signals[a]>=strategy["exit_rsi"]:
            sell(a,bar["c"],"rsi_exit")
    mark()
    for a in data:
        if book["halted"] or a in previously_open or signals[a]>strategy["entry"]["threshold"]:
            continue
        # 1R = 1% of equity. Cap each position at its equal share of the portfolio.
        risk=book["equity"]*strategy["position_size_r"]/100
        stop_cost=1-(1-stop)*(1-slip)*(1-fee)/(1+fee)
        cost=min(book["cash"],book["equity"]/len(data),risk/stop_cost)
        if cost<=0:
            continue
        fill=data[a][-1]["c"]*(1+slip)
        qty=cost/(fill*(1+fee))
        positions[a]=dict(opened=t,entry=fill,qty=qty,entry_fee=qty*fill*fee,cost=cost,
                          stop=fill*(1-stop),version=strategy["version"])
        book["cash"]-=cost
        mark()
    for trade in book["closed"][first_close:]:
        trade["portfolio_drawdown"]=book["max_dd"]
    book["metrics"]=metrics(book["closed"],goal,t,book["start"],book["max_dd"])
