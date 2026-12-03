"""Offline phase 3 check. The real paper ledger is never modified."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from hermes_trading import REFLECTIONS_ENABLED, ROOT, config
from hermes_trading import loop
from hermes_trading.adapters import result, SchemaError
from hermes_trading.portfolio import initial, tick
from hermes_trading.score import score

async def check():
    goal, strategy = config("goal"), config("strategy")
    assets = goal["asset"]
    assert not REFLECTIONS_ENABLED
    assert assets == ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    assert [goal[k] for k in ("target_return_30d","max_drawdown","min_sharpe","reflection_every")]==[.3,.2,1.5,5]
    rows=[dict(t=60*i,o=130-i,h=130-i,l=130-i,c=130-i) for i in range(30)]
    tape={asset:list(rows) for asset in assets}
    book=initial(strategy,assets)
    tick(book,tape,strategy,goal)
    assert len(book["positions"])==3 and 0<book["cash"]<book["equity"]<1000
    for series in tape.values():
        series.append(dict(t=1800,o=60,h=60,l=60,c=60))
    tick(book,tape,strategy,goal)
    assert book["halted"] and not book["positions"] and len(book["closed"])==3
    assert abs(sum(t["net_usdt"] for t in book["closed"])+1000-book["cash"])<1e-8
    assert score(book["closed"],goal)==-1
    tick(book,tape,strategy,goal)
    assert len(book["closed"])==3
    exact=initial(strategy,assets)
    exact["cash"]=800
    tick(exact,tape,strategy,goal)
    assert exact["halted"] and not exact["positions"]
    try:
        await loop.pull("price",AsyncMock(return_value={"schema_version":2}),{"price":0})
    except SchemaError:
        pass
    else:
        raise AssertionError("Schema mismatch must halt execution")
    with TemporaryDirectory(dir=ROOT) as temp:
        path=Path(temp)
        (path/"trades.jsonl").touch()
        with patch.object(loop,"STATE",path), patch.object(loop,"pull",AsyncMock(
                side_effect=lambda name,*_:result("synthetic",tape if name=="price" else {}))):
            await loop.worker(assets,goal,True)
            snapshot=(path/"portfolio.json").read_bytes()
            await loop.worker(assets,goal,True)
            assert (path/"portfolio.json").read_bytes()==snapshot
    print("OK: portfolio, fees, 20% halt, score, schema and restart.")

if __name__=="__main__":
    asyncio.run(check())
